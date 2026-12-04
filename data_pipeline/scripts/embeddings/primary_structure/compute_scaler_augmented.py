#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
compute_scaler_augmented.py — TRAIN scaler for the AUGMENTED chain.

Note on naming: the `.npz` keys (`mean_canal`, `std_canal`, `mean_pos`,
`std_pos`, `mean_pool`, `std_pool`, `ventana`, `n_filas`), the manifest keys and
the output file suffixes (`_todas`, `_originales`) stay in Spanish. They name
data written to disk and read back by `train_fragments.py` and
`train_allele.py`, so translating them would only desynchronise the code from
the files.

WHY A SEPARATE SCRIPT AND NOT A MODE OF compute_scaler.py
---------------------------------------------------------
`compute_scaler.py` relies on `FragmentDataset`, which requires
`fragments_ss.parquet` with the `ss`, `contradictorio` and `alelo` columns. The
chain of 27 Nov (`fragments_w25_*_20261127` -> `augment_blosum62.py` ->
`embed_fragments_prott5.py --augmented`) **has neither secondary structure nor a
contradiction mark**: secondary structure is set aside (Laura's decision of 30
Nov, with seven converging lines of evidence against it, §0.19.3). Touching
`compute_scaler.py` would put at risk the path with which the w21 and w25
scalers were fitted, which are certified with their SHA-256. This script
reproduces **the same mathematics and the same output format**, reading the
augmented table directly.

THE AUGMENTED TABLE IS ALREADY TRAIN ONLY
-----------------------------------------
`augment_blosum62.py` writes TRAIN rows only (`solo_train: true` in its
manifest) because a variant sits at cosine 0.9883 from its original and
spreading them across partitions would be direct leakage (§0.21.2). That is why
`--splits` is not needed here: the partition is already applied upstream. The
script **checks** that claim in the manifest and aborts if it does not find it,
so it cannot be fitted on VALIDATION or TEST without anyone noticing.

TWO SCALERS IN A SINGLE PASS
----------------------------
The pass costs reading the whole embedding store (2.0 TB in the centred one), so
both possible TRAIN sets are computed at once:

  * `_todas`      — originals + BLOSUM62 variants, which is what the model sees
                    if it is trained with augmentation;
  * `_originales` — only the rows with `es_original`, which is the control arm
                    without augmentation.

They are two different datasets and §13.7 requires the scaler to describe the
one that is actually trained on, so reusing one for the other would mean using
somebody else's statistics. Doing them together costs no second read: the weight
enters as a (2, B) matrix in the same GEMM.

WEIGHTING BY MULTIPLICITY
-------------------------
The embeddings store the **unique** fragment (40,448,250 unique for 51,637,846
rows in the centred one), because the same sequence is a decoy in several
families. The TRAIN distribution is that of the ROWS, so each fragment enters
with a weight equal to its number of rows. The weights are counted over the
augmented table and located through the `chunk_*_seq.txt` written by the
embedding generator, which carries the sequences in the exact order of the rows
of the `.npy`. `index.parquet` is not used: joining 40 M rows by string would
cost more RAM, and the sequence file gives the correspondence directly, row by
row, with no join.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/embeddings/primary_structure/compute_scaler_augmented.py \\
        --augmented data/augmented_w25_centrado_repo_20261127 \\
        --embeddings data/embeddings_prott5_w25_centrado_repo_20261127 \\
        --out data/scalers_w25_centrado_repo_20261127/scaler
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

DIM = 1024
STD_FLOOR = 1e-6
ARMS = ("todas", "originales")


def _git_commit(repo: Path) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        h = r.stdout.strip()
        if not h:
            return None
        # §19 asks for the commit AND the state: a manifest pointing at a clean
        # commit when the tree was modified makes what actually ran
        # irreproducible.
        s = subprocess.run(["git", "-C", str(repo), "status", "--porcelain",
                            "--untracked-files=no"],
                           capture_output=True, text=True, timeout=10)
        return h + ("-sucio" if s.stdout.strip() else "")
    except Exception:
        return None


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def count_weights(augmented: Path, verbose: bool = True) -> dict[str, int]:
    """Number of TRAIN rows per sequence, packing the two arms together.

    The value is `n_all * SCALE + n_originals`. A single dictionary instead of
    two saves half the keys, which with 40 M sequences amounts to several GB of
    Python overhead.
    """
    count: dict[str, int] = {}
    files = sorted(augmented.rglob("augmented.parquet"))
    if not files:
        raise SystemExit(f"no augmented.parquet under {augmented}")
    total = 0
    t0 = time.time()
    for i, f in enumerate(files, 1):
        for batch in pq.ParquetFile(f).iter_batches(
                batch_size=1 << 20, columns=["fragmento", "es_original"]):
            d = batch.to_pydict()
            for s, orig in zip(d["fragmento"], d["es_original"]):
                count[s] = count.get(s, 0) + (SCALE + 1 if orig else SCALE)
            total += len(d["fragmento"])
        if verbose:
            print(f"  weights {i}/{len(files)} {f.parent.name}: "
                  f"{total:,} rows, {len(count):,} sequences "
                  f"({time.time()-t0:.0f} s)", flush=True)
    return count


SCALE = 1 << 20  # plenty of room: the maximum multiplicity measured is 341


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--augmented", required=True, type=Path)
    ap.add_argument("--embeddings", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path,
                    help="prefix; <prefix>_todas.npz and <prefix>_originales.npz "
                         "are written with their .json")
    ap.add_argument("--block", type=int, default=2000,
                    help="rows per block; 2000 are ~205 MB in float32 at w=25")
    ap.add_argument("--max-chunks", type=int, default=0,
                    help="only to measure the rate; 0 = all of them")
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[4]
    args.out.parent.mkdir(parents=True, exist_ok=True)

    # The partition is already applied by augment_blosum62.py. It is checked
    # instead of assumed: fitting the scaler on VALIDATION or TEST would violate
    # §13.7 and would leave no sign that it happened.
    man_aug = json.loads((args.augmented / "manifest.json").read_text())
    if not man_aug.get("solo_train"):
        print("ERROR: the augmentation manifest does not say solo_train=true. "
              "§13.7 requires fitting the scaler on TRAIN ONLY.", file=sys.stderr)
        return 2

    chunks = sorted(int(p.name.split("_")[1])
                    for p in args.embeddings.glob("chunk_*_residues.npy"))
    if not chunks:
        raise SystemExit(f"no chunk_*_residues.npy in {args.embeddings}")
    w = int(np.load(args.embeddings / f"chunk_{chunks[0]:06d}_residues.npy",
                    mmap_mode="r").shape[1])
    print(f"window {w}, dim {DIM}, {len(chunks):,} chunks")

    print("counting TRAIN rows per sequence...")
    count = count_weights(args.augmented)
    n_all = sum(v // SCALE for v in count.values())
    n_orig = sum(v % SCALE for v in count.values())
    print(f"  unique sequences {len(count):,} | rows all {n_all:,} | "
          f"rows originals {n_orig:,}")

    S = np.zeros((2, w * DIM), dtype=np.float64)
    S2 = np.zeros((2, w * DIM), dtype=np.float64)
    Sp2 = np.zeros((2, DIM), dtype=np.float64)
    seen = np.zeros(2, dtype=np.float64)
    found = 0
    if args.max_chunks:
        chunks = chunks[:args.max_chunks]
        print(f"  WARNING: only {len(chunks)} chunks, the scaler is NOT valid")
    t0 = time.time()
    for k, c in enumerate(chunks, 1):
        arr = np.load(args.embeddings / f"chunk_{c:06d}_residues.npy",
                      mmap_mode="r")
        seqs = (args.embeddings / f"chunk_{c:06d}_seq.txt"
                ).read_text().splitlines()
        if len(seqs) != arr.shape[0]:
            print(f"ERROR: chunk {c:06d} has {arr.shape[0]} rows and "
                  f"{len(seqs)} sequences", file=sys.stderr)
            return 3
        wv = np.zeros((2, arr.shape[0]), dtype=np.float32)
        for r, s in enumerate(seqs):
            v = count.get(s)
            if v:
                wv[0, r] = v // SCALE
                wv[1, r] = v % SCALE
        found += int((wv[0] > 0).sum())
        for a in range(0, arr.shape[0], args.block):
            b = min(a + args.block, arr.shape[0])
            wb = wv[:, a:b]
            if not wb.any():
                continue
            # The products run in float32 (BLAS) and are accumulated in float64.
            # Mixing float64 and float32 in the `@` takes numpy out of BLAS and
            # sends it down a path two orders of magnitude slower (§0.17.4).
            X3 = np.asarray(arr[a:b], dtype=np.float32)
            P = X3.mean(axis=1)
            X = X3.reshape(b - a, -1)
            S += (wb @ X).astype(np.float64)
            np.square(P, out=P)
            Sp2 += (wb @ P).astype(np.float64)
            np.square(X, out=X)
            S2 += (wb @ X).astype(np.float64)
        seen += wv.sum(axis=1, dtype=np.float64)
        if k % 25 == 0 or k == 1 or k == len(chunks):
            secs = time.time() - t0
            eta = (len(chunks) - k) * secs / k / 3600
            print(f"  chunk {c:06d} ({k}/{len(chunks)}) | "
                  f"{seen[0]:,.0f} rows | {secs/60:.1f} min | "
                  f"ETA {eta:.2f} h", flush=True)

    if found < len(count):
        print(f"WARNING: {len(count)-found:,} sequences of the augmented "
              f"table do not appear in any embedding chunk")
    commit = _git_commit(repo)
    for j, arm in enumerate(ARMS):
        n = float(seen[j])
        if n <= 1:
            print(f"ERROR: arm {arm} without rows", file=sys.stderr)
            return 4
        n_res = n * w
        mean_pos = (S[j] / n).reshape(w, DIM)
        var_pos = np.maximum((S2[j] / n).reshape(w, DIM) - mean_pos ** 2, 0.0)
        mean_channel = S[j].reshape(w, DIM).sum(axis=0) / n_res
        var_channel = np.maximum(S2[j].reshape(w, DIM).sum(axis=0) / n_res
                                 - mean_channel ** 2, 0.0)
        std_channel = np.sqrt(var_channel)
        degenerate = int((std_channel < STD_FLOOR).sum())
        std_channel = np.maximum(std_channel, STD_FLOOR)
        std_pool = np.sqrt(np.maximum(Sp2[j] / n - mean_channel ** 2, 0.0))
        deg_pool = int((std_pool < STD_FLOOR).sum())
        std_pool = np.maximum(std_pool, STD_FLOOR)
        shrinkage = float(np.median(std_pool / std_channel))
        rel_dev = np.abs(mean_pos - mean_channel) / std_channel
        target = args.out.with_name(args.out.name + f"_{arm}.npz")
        print(f"\n[{arm}] rows {n:,.0f} | residues {n_res:,.0f}")
        print(f"  degenerate channels {degenerate} | "
              f"mean std {std_channel.mean():.4f} "
              f"(min {std_channel.min():.4f}, max {std_channel.max():.4f})")
        print(f"  |mean_pos - mean_channel|/std: median "
              f"{np.median(rel_dev):.4f} | p99 "
              f"{np.percentile(rel_dev,99):.4f} | max {rel_dev.max():.4f}")
        print(f"  mean pooling: median std {np.median(std_pool):.4f}, "
              f"shrinkage {shrinkage:.4f} "
              f"(1/sqrt(w) = {1/np.sqrt(w):.4f} would be full independence)")
        np.savez(target,
                 mean_canal=mean_channel.astype(np.float32),
                 std_canal=std_channel.astype(np.float32),
                 mean_pos=mean_pos.astype(np.float32),
                 std_pos=np.sqrt(var_pos).astype(np.float32),
                 mean_pool=mean_channel.astype(np.float32),
                 std_pool=std_pool.astype(np.float32),
                 ventana=np.int32(w), dim=np.int32(DIM),
                 n_filas=np.float64(n))
        man = {
            "generado_por": "data_pipeline/scripts/embeddings/primary_structure/"
                            "compute_scaler_augmented.py",
            "fecha_utc": datetime.now(timezone.utc).isoformat(),
            "commit_git": commit,
            "aumentado": str(args.augmented),
            "embeddings": str(args.embeddings),
            "brazo": arm,
            "brazo_nota": ("todas = originales + variantes BLOSUM62; "
                           "originales = solo es_original, brazo de control"),
            "split_ajustado": "train",
            "split_garantizado_por": ("augment_blosum62.py con solo_train=true; "
                                      "este script lo verifica y aborta si no"),
            "estructura_secundaria": ("no se usa: la linea queda cerrada "
                                      "(§0.19.3); no hay canales one-hot"),
            "contradicciones": ("no marcadas en esta cadena; el scaler es sobre "
                                "TRAIN completo"),
            "ventana": int(w),
            "dim": DIM,
            "filas_train": int(n),
            "secuencias_unicas_en_tabla": int(len(count)),
            "secuencias_halladas_en_embeddings": int(found),
            "residuos": int(n_res),
            "politica": ("por canal, compartido entre las w posiciones; "
                         "ponderado por el numero de filas de TRAIN de cada "
                         "fragmento unico"),
            "canales_degenerados": degenerate,
            "piso_std": STD_FLOOR,
            "desviacion_posicion_vs_canal": {
                "mediana": float(np.median(rel_dev)),
                "p99": float(np.percentile(rel_dev, 99)),
                "max": float(rel_dev.max()),
            },
            "std_canal": {"media": float(std_channel.mean()),
                          "min": float(std_channel.min()),
                          "max": float(std_channel.max())},
            "mean_pooling": {
                "nota": ("mean_pool es identica a mean_canal por construccion; "
                         "lo que cambia es la desviacion. Promedio sobre los w "
                         "residuos, SIN el token </s>"),
                "std_mediana": float(np.median(std_pool)),
                "encogimiento_mediano": shrinkage,
                "encogimiento_si_independientes": float(1 / np.sqrt(w)),
                "canales_degenerados": deg_pool,
            },
            "sha256_npz": _sha256(target),
            "segundos": round(time.time() - t0, 1),
        }
        target.with_suffix(".json").write_text(
            json.dumps(man, indent=2, ensure_ascii=False))
        print(f"  -> {target}")
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

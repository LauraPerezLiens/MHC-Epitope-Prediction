#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
compute_scaler.py — Standardisation of the ProtT5 embeddings, fitted on TRAIN ONLY.

WHY IT IS NEEDED
----------------
ProtT5's hidden states are not normalised: the scale varies a lot from one
channel to another. With AdamW that does not prevent convergence, but it drags:
the channels of larger magnitude dominate the initial gradient and the
effective learning rate stops being comparable across dimensions. CLAUDE.md §8
already fitted a StandardScaler and §13.7 requires fitting it **exclusively on
TRAIN**; this is the same for the per-residue representation.

THE DESIGN DECISION: PER CHANNEL, NOT PER (POSITION, CHANNEL)
-------------------------------------------------------------
The input is `(w, 1024)`, so there are two ways to standardise:

  * **per channel** (1024 means and 1024 deviations, shared by the `w`
    positions) — the one adopted;
  * per (position, channel) (21,504 or 25,600 parameters).

Per channel is chosen for two reasons. First, it is what any model that
**shares weights across positions** needs —1D CNN, LSTM, attention—: if each
position is normalised with its own mean, two identical residues at different
positions stop giving the same vector and the equivariance that justifies
sharing weights is destroyed. Second, because it has been measured that it
barely changes anything: the script **also** stores the per-position statistics
and reports how far they deviate from the global ones, so the decision is
checked rather than assumed.

**The 3 secondary-structure channels are NOT standardised.** They are one-hot:
their mean and deviation are the C/H/E frequencies, and dividing by them would
turn an indicator into a number with no interpretation and with a different
scale per class. They stay at 0/1.

ONE SCALER PER TRAIN SET, NOT ONE FOR EVERYTHING
------------------------------------------------
`primary` and `primary_secondary` share exactly the same TRAIN rows (secondary
structure is required in both arms, §0.15.1), so they share a scaler. The arm
that **keeps the contradictions** has a different TRAIN —2,666,904 rows instead
of 2,494,946— and therefore needs its own. Reusing the clean arm's would mean
using statistics from a dataset other than the one being trained on, which is
exactly what §13.7 forbids.

WEIGHTING BY MULTIPLICITY
-------------------------
The embeddings store the **unique** fragment, but the same sequence can be a
training example several times (a decoy in several families). TRAIN's
distribution is that of the ROWS, not of the sequences, so each fragment enters
with weight equal to its number of rows in TRAIN. Without that the scaler would
describe a set other than the one being trained on.

Note on naming: the `.npz` array names and the manifest keys stay in Spanish.
They name artefacts already written to disk and read by the training scripts,
so renaming them here would only desynchronise the code from the files.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/embeddings/primary_structure/compute_scaler.py \\
        --fragments data/fragments_w21_ss --embeddings data/embeddings_prott5_w21 \\
        --splits data/splits_w21/splits.parquet \\
        --out data/scalers_w21/scaler_no_contradictions.npz \\
        --exclude-contradictory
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
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fragment_dataset import FragmentDataset  # noqa: E402

DIM = 1024
STD_FLOOR = 1e-6


def _git_commit(repo: Path) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        h = r.stdout.strip()
        if not h:
            return None
        # §19 asks for the commit AND the state of the repository: returning
        # the bare hash with a modified tree points at code that is not what
        # ran, and whoever reproduces from that commit will not see the changes.
        s = subprocess.run(["git", "-C", str(repo), "status", "--porcelain",
                            "--untracked-files=no"],
                           capture_output=True, text=True, timeout=10)
        return h + ("-dirty" if s.stdout.strip() else "")
    except Exception:
        return None


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--fragments",
                        help="fragment chain with secondary structure; needs "
                             "--embeddings and --splits")
    source.add_argument("--table",
                        help="compact table from allele_dataset.py --build; it "
                             "carries the embedding store in its manifest, so it "
                             "needs neither --embeddings nor --splits")
    ap.add_argument("--embeddings")
    ap.add_argument("--splits")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--split", default="train",
                    help="train by default; do NOT use val or test (§13.7)")
    ap.add_argument("--exclude-contradictory", action="store_true")
    ap.add_argument("--block", type=int, default=2000,
                    help="rows per block; 2000 are ~172 MB in float32")
    ap.add_argument("--max-chunks", type=int, default=0,
                    help="only to measure the pace; 0 = all of them")
    args = ap.parse_args()

    if args.split != "train":
        print(f"WARNING: fitting the scaler on '{args.split}'. §13.7 requires "
              f"TRAIN; this is only good for diagnosis.", file=sys.stderr)

    repo = Path(__file__).resolve().parents[4]
    args.out.parent.mkdir(parents=True, exist_ok=True)

    if args.table:
        # The chain with allele: the compact table already carries chunk and
        # row as integers, and its manifest says which store they came from, so
        # there is no way to pair it with the wrong store without the loader
        # aborting.
        from allele_dataset import AlleleDataset

        ds = AlleleDataset(args.table, split=args.split, verbose=True)
        w = ds.w
        emb = ds.emb
        weights = (pd.DataFrame({"chunk": ds.chunk, "fila": ds.row})
                   .groupby(["chunk", "fila"]).size()
                   .rename("peso").reset_index())
    else:
        if not args.embeddings or not args.splits:
            print("ERROR: --fragments needs --embeddings and --splits",
                  file=sys.stderr)
            return 2
        ds = FragmentDataset(
            fragments=args.fragments, embeddings=args.embeddings,
            splits=args.splits, split=args.split, features="primary",
            exclude_contradictory=args.exclude_contradictory, verbose=True)
        w = ds.w
        emb = Path(args.embeddings)

        # Weight of each unique fragment = number of TRAIN rows that use it.
        weights = (ds.table.groupby(["chunk", "fila"]).size()
                   .rename("peso").reset_index())
    print(f"  unique fragments in {args.split}: {len(weights):,} | "
          f"rows: {int(weights.peso.sum()):,} | "
          f"mean multiplicity {weights.peso.mean():.3f}, max {int(weights.peso.max())}")

    S = np.zeros((w, DIM), dtype=np.float64)
    S2 = np.zeros((w, DIM), dtype=np.float64)
    # Sum of squares of the vector AVERAGED over the w positions, for the mean
    # pooling control arm. The mean of the average is identical to the per
    # channel mean, so only the second moment is needed; what changes is the
    # deviation, because averaging 21 correlated values reduces it.
    Sp2 = np.zeros(DIM, dtype=np.float64)
    n_rows = 0.0
    t0 = time.time()
    chunks = sorted(weights.chunk.unique())
    if args.max_chunks:
        chunks = chunks[:args.max_chunks]
        print(f"  WARNING: only {len(chunks)} chunks, the scaler is NOT valid")
    for k, c in enumerate(chunks, 1):
        arr = np.load(emb / f"chunk_{c:06d}_residues.npy", mmap_mode="r")
        pc = weights[weights.chunk == c]
        wv = np.zeros(arr.shape[0], dtype=np.float32)
        wv[pc.fila.values] = pc.peso.values
        for a in range(0, arr.shape[0], args.block):
            b = min(a + args.block, arr.shape[0])
            wb = wv[a:b]
            if not wb.any():
                continue
            # The products are done in float32 (BLAS sgemv) and accumulated in
            # float64. Mixing float64 and float32 in the `@` takes numpy out of
            # BLAS and onto a path two orders of magnitude slower: measured, 2.5
            # min without finishing the first chunk.
            Xb3 = np.asarray(arr[a:b], dtype=np.float32)
            Pb = Xb3.mean(axis=1)
            Xb = Xb3.reshape(b - a, -1)
            S += (wb @ Xb).astype(np.float64).reshape(w, DIM)
            np.square(Pb, out=Pb)
            Sp2 += (wb @ Pb).astype(np.float64)
            np.square(Xb, out=Xb)
            S2 += (wb @ Xb).astype(np.float64).reshape(w, DIM)
        n_rows += float(wv.sum(dtype=np.float64))
        if k % 5 == 0 or k == 1 or k == len(chunks):
            print(f"  chunk {c:06d} ({k}/{len(chunks)}) | "
                  f"{n_rows:,.0f} rows | {time.time()-t0:.0f} s", flush=True)

    if n_rows <= 1:
        print("ERROR: no rows", file=sys.stderr)
        return 2

    n_res = n_rows * w
    mean_pos = S / n_rows
    var_pos = np.maximum(S2 / n_rows - mean_pos ** 2, 0.0)
    mean_canal = S.sum(axis=0) / n_res
    var_canal = np.maximum(S2.sum(axis=0) / n_res - mean_canal ** 2, 0.0)
    std_canal = np.sqrt(var_canal)
    degenerate = int((std_canal < STD_FLOOR).sum())
    std_canal = np.maximum(std_canal, STD_FLOOR)
    std_pool = np.sqrt(np.maximum(Sp2 / n_rows - mean_canal ** 2, 0.0))
    deg_pool = int((std_pool < STD_FLOOR).sum())
    std_pool = np.maximum(std_pool, STD_FLOOR)
    # How much the deviation shrinks on averaging. 1/sqrt(w) would be total
    # independence between positions; near 1 would mean the average loses
    # nothing.
    shrinkage = float(np.median(std_pool / std_canal))

    # How much is lost by sharing the statistics across positions. If this were
    # large, the decision to standardise per channel would need revisiting.
    rel_dev = np.abs(mean_pos - mean_canal) / std_canal
    print(f"\n  channels with deviation ~0 (degenerate): {degenerate}")
    print(f"  |mean_position - mean_channel| / std_channel: "
          f"median {np.median(rel_dev):.4f} | p99 {np.percentile(rel_dev, 99):.4f} "
          f"| max {rel_dev.max():.4f}")
    print(f"  mean std per channel {std_canal.mean():.4f} "
          f"(min {std_canal.min():.4f}, max {std_canal.max():.4f})")
    print(f"  mean pooling: median std {np.median(std_pool):.4f}, "
          f"shrinkage {shrinkage:.4f} (1/sqrt(w) = {1/np.sqrt(w):.4f} would be "
          f"total independence between positions) | degenerate {deg_pool}")

    np.savez(args.out, mean_canal=mean_canal.astype(np.float32),
             std_canal=std_canal.astype(np.float32),
             mean_pos=mean_pos.astype(np.float32),
             std_pos=np.sqrt(var_pos).astype(np.float32),
             mean_pool=mean_canal.astype(np.float32),
             std_pool=std_pool.astype(np.float32),
             ventana=np.int32(w), dim=np.int32(DIM),
             n_filas=np.float64(n_rows))
    man = {
        "generado_por": "data_pipeline/scripts/embeddings/primary_structure/"
                        "compute_scaler.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit_git": _git_commit(repo),
        "fragmentos": str(args.fragments) if args.fragments else None,
        "tabla": str(args.table) if args.table else None,
        "embeddings": str(emb),
        "splits": (str(args.splits) if args.splits
                   else ds.man["particion"] if args.table else None),
        "split_ajustado": args.split,
        "excluir_contradictorios": bool(args.exclude_contradictory),
        "ventana": int(w),
        "dim": DIM,
        "filas_train": int(n_rows),
        "fragmentos_unicos": int(len(weights)),
        "residuos": int(n_res),
        "politica": ("per channel, shared across the w positions; the 3 secondary "
                     "structure channels are NOT standardised because they are one-hot"),
        "canales_degenerados": degenerate,
        "piso_std": STD_FLOOR,
        "desviacion_posicion_vs_canal": {
            "mediana": float(np.median(rel_dev)),
            "p99": float(np.percentile(rel_dev, 99)),
            "max": float(rel_dev.max()),
        },
        "std_canal": {"media": float(std_canal.mean()),
                      "min": float(std_canal.min()),
                      "max": float(std_canal.max())},
        "mean_pooling": {
            "nota": ("mean_pool is identical to mean_canal by construction; what "
                     "changes is the deviation. Average over the w residues, "
                     "WITHOUT the </s> token: the historical pipeline INCLUDED it "
                     "(§0.11.2), so this control is not bit-for-bit the historical "
                     "one"),
            "std_mediana": float(np.median(std_pool)),
            "encogimiento_mediano": shrinkage,
            "encogimiento_si_independientes": float(1 / np.sqrt(w)),
            "canales_degenerados": deg_pool,
        },
        "sha256_npz": _sha256(args.out),
        "segundos": round(time.time() - t0, 1),
    }
    p = args.out.with_suffix(".json")
    p.write_text(json.dumps(man, indent=2, ensure_ascii=False))
    print(f"\nOutput: {args.out}\nManifest: {p}\nDONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

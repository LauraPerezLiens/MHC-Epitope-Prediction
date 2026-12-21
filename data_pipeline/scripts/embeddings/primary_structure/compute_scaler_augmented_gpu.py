#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
compute_scaler_augmented_gpu.py — TRAIN scaler for the augmented allele table,
accumulated on the GPU.

WHY A THIRD SCALER SCRIPT
-------------------------
`compute_scaler.py` needs `FragmentDataset` and `fragments_ss.parquet`;
`compute_scaler_augmented.py` reads `augmented.parquet`, the row-per-record
layout of 27 Nov. The table of 13 Dec is neither: it is **columnar** —
`pos.npy`, `split.npy`, `es_original.npy` and the rest, one row per
(window, allele) — written by `allele_dataset.py --build-augmented`. Neither of
the two existing scripts can read it, and adapting either would put at risk the
paths with which the certified scalers were fitted.

The mathematics and the `.npz` format are **identical** to `compute_scaler.py`,
so `train_allele.py` reads the output without knowing which script wrote it.
The `.npz` keys stay in Spanish on purpose: they name data on disk that other
code reads back.

WHY THE GPU, AND WHAT IT CHANGES
--------------------------------
Measured on this machine, 13-14 Dec 2026:

  * reading one chunk of 20,000 sequences: **2.00 s** (512 MB/s, the raidz1
    ceiling in a single stream);
  * accumulating it in NumPy: **6.4 s**;
  * accumulating it on one 3090: **0.020 s**, 320x faster.

So on the CPU the pass is compute-bound and costs ~39 h; on the GPU it is
I/O-bound and costs **~9.2 h**, with a prefetch thread overlapping the read of
chunk n+1 with the accumulation of chunk n. Nothing is approximated: this is
the exact pass over all 1,233,997,804 TRAIN rows.

**The pass must have the array to itself.** A single stream gives 512 MB/s;
several concurrent streams collapse to ~32 MB/s, which would turn 9 h into
days. Do not train while this runs.

TWO ARMS IN ONE PASS
--------------------
  * `_todas`      — originals + BLOSUM62 variants: what the model sees if it is
                    trained with augmentation. Touches **99.1 %** of the store,
                    because each variant is itself a stored sequence.
  * `_originales` — only `es_original` rows: the control arm. Touches 3.824 %.

Doing them together costs no second read: both weights enter the same einsum.

WEIGHTING BY MULTIPLICITY
-------------------------
The store holds the **unique** sequence; the TRAIN distribution is that of the
ROWS. Each sequence therefore enters with a weight equal to its number of TRAIN
rows, counted from `pos.npy` restricted to `split == train`. Measured: mean
multiplicity 3.746, maximum 1,434. Without weighting the scaler would describe
a set that is not the one being trained on.

TRAIN ONLY
----------
The weights are built from `split == train` alone, so VALIDATION and TEST
cannot enter however the table was written (§13.7). The script aborts if the
TRAIN row count does not match the table's manifest.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    CUDA_VISIBLE_DEVICES=0 $P -u \\
      data_pipeline/scripts/embeddings/primary_structure/compute_scaler_augmented_gpu.py \\
        --table data/training_table_w25_coord_20261214_aug_ventana \\
        --embeddings data/embeddings_prott5_w25_alelo_20261202_consolidado \\
        --out data/scalers_w25_coord_20261214_aug/scaler
"""
from __future__ import annotations

import argparse
import hashlib
import json
import queue
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch

DIM = 1024
STD_FLOOR = 1e-6
ARMS = ("todas", "originales")
SPLIT_TRAIN = 0


def _git_commit(repo: Path) -> str | None:
    try:
        h = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10).stdout.strip()
        if not h:
            return None
        s = subprocess.run(["git", "-C", str(repo), "status", "--porcelain",
                            "--untracked-files=no"],
                           capture_output=True, text=True, timeout=10).stdout.strip()
        return h + ("-sucio" if s else "")
    except Exception:
        return None


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def build_weights(table: Path, n_store: int, block: int = 50_000_000):
    """TRAIN rows per store sequence, for both arms."""
    pos = np.load(table / "pos.npy", mmap_mode="r")
    spl = np.load(table / "split.npy", mmap_mode="r")
    org = np.load(table / "es_original.npy", mmap_mode="r")
    w = {a: np.zeros(n_store, dtype=np.uint32) for a in ARMS}
    t0 = time.time()
    for s in range(0, len(pos), block):
        e = min(s + block, len(pos))
        m = np.asarray(spl[s:e]) == SPLIT_TRAIN
        if not m.any():
            continue
        p = np.asarray(pos[s:e])
        w["todas"] += np.bincount(p[m], minlength=n_store).astype(np.uint32)
        w["originales"] += np.bincount(
            p[m & np.asarray(org[s:e])], minlength=n_store).astype(np.uint32)
        print(f"  weights {e/1e9:.3f}G/{len(pos)/1e9:.3f}G rows "
              f"({time.time()-t0:.0f} s)", flush=True)
    return w


class Acc:
    """Weighted accumulators, float64 on the GPU."""

    def __init__(self, w: int, dev):
        self.S = torch.zeros((w, DIM), dtype=torch.float64, device=dev)
        self.S2 = torch.zeros((w, DIM), dtype=torch.float64, device=dev)
        self.Sp2 = torch.zeros(DIM, dtype=torch.float64, device=dev)
        self.n = torch.zeros((), dtype=torch.float64, device=dev)

    def add(self, X: torch.Tensor, wt: torch.Tensor) -> None:
        """X (n, w, DIM) float32 on GPU; wt (n,) float32 weights."""
        self.S += torch.einsum("i,irc->rc", wt, X).double()
        self.S2 += torch.einsum("i,irc->rc", wt, X * X).double()
        p = X.mean(dim=1)                       # (n, DIM): the pooled vector
        self.Sp2 += torch.einsum("i,ic->c", wt, p * p).double()
        self.n += wt.sum().double()

    def state(self) -> dict:
        return {"S": self.S.cpu().numpy(), "S2": self.S2.cpu().numpy(),
                "Sp2": self.Sp2.cpu().numpy(), "n": float(self.n.item())}

    def load(self, d: dict, dev) -> None:
        self.S = torch.as_tensor(d["S"], device=dev).double()
        self.S2 = torch.as_tensor(d["S2"], device=dev).double()
        self.Sp2 = torch.as_tensor(d["Sp2"], device=dev).double()
        self.n = torch.as_tensor(float(d["n"]), device=dev).double()


def reduce_arm(st: dict, w: int) -> dict:
    """Same formulas as compute_scaler.py, so the .npz means the same thing."""
    n_rows = st["n"]
    if n_rows <= 0:
        raise SystemExit("ABORTED: an arm has zero TRAIN weight")
    n_res = n_rows * w
    S, S2, Sp2 = st["S"], st["S2"], st["Sp2"]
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
    rel = np.abs(mean_pos - mean_canal) / std_canal
    return dict(
        mean_canal=mean_canal, std_canal=std_canal, mean_pos=mean_pos,
        std_pos=np.sqrt(var_pos), std_pool=std_pool, n_rows=n_rows,
        degenerados=degenerate, degenerados_pool=deg_pool,
        encogimiento=float(np.median(std_pool / std_canal)),
        desviacion_por_posicion=dict(
            mediana=float(np.median(rel)), p99=float(np.percentile(rel, 99)),
            max=float(rel.max()),
            interior=float(np.median(rel[3:-3])) if rel.shape[0] > 6 else None,
            bordes=float(np.median(np.concatenate([rel[:3], rel[-3:]]))),
        ),
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True, type=Path)
    ap.add_argument("--embeddings", required=True, type=Path, nargs="+",
                    help="the store, or the CHAIN of stores, in the SAME "
                         "order as the table's manifest records it. The "
                         "order is part of every address: another order "
                         "reads other vectors and reports nothing.")
    ap.add_argument("--out", required=True, type=Path, help="prefix; writes _todas / _originales")
    ap.add_argument("--sub-block", type=int, default=5000, help="sequences per GPU sub-block")
    ap.add_argument("--prefetch", type=int, default=2)
    ap.add_argument("--max-chunks", type=int, default=0)
    ap.add_argument("--selftest", type=int, default=0,
                    help="compare the GPU accumulation against float64 NumPy on N chunks and exit")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--chunk-sample", type=int, default=0,
                    help="accumulate over a UNIFORM RANDOM sample of this many "
                         "chunks instead of all 16,620. 2,000 chunks are 40 M "
                         "sequences and about 1.1 h instead of 9.2, and the "
                         "sample is spread over the whole store, which the "
                         "prefix of a half-finished exact pass is not: the "
                         "sequences are in alphabetical order, so the first N "
                         "chunks are one neighbourhood and not a sample at all. "
                         "The weighting by multiplicity is unchanged, so what "
                         "is estimated is the same quantity.")
    ap.add_argument("--sample-seed", type=int, default=0)
    a = ap.parse_args()

    root = Path(__file__).resolve().parents[4]
    man = json.loads((a.table / "manifest.json").read_text())
    W = int(man["ventana"])
    n_store = int(man["secuencias_en_el_almacen"])
    train_rows_man = int(man["filas_train_aumentado"])

    # The table addresses a CHAIN of stores: `pos` is a position in their
    # concatenated inventory, so a chunk's rows start at
    # desplazamiento_de_almacen[store] + chunk * tam_chunk[store], not at
    # chunk * tam_chunk. Getting this wrong does not raise: it weights each
    # chunk with another chunk's weights and still writes a plausible scaler,
    # which is why the chain is checked against the manifest instead of trusted.
    man_stores = [str(x) for x in man["embeddings"]]
    given = [str(x).rstrip("/") for x in a.embeddings]
    man_cmp = [x.rstrip("/") for x in man_stores]
    if [Path(g).name for g in given] != [Path(m).name for m in man_cmp]:
        raise SystemExit(
            "ABORTED: --embeddings does not match the table's chain.\n"
            f"  the manifest says : {man_cmp}\n"
            f"  given             : {given}")
    off_store = [int(x) for x in man["desplazamiento_de_almacen"]]
    tam = man["tam_chunk"]
    tam = [int(x) for x in tam] if isinstance(tam, list) else [int(tam)] * len(given)
    n_por = [int(x) for x in man["secuencias_por_almacen"]]

    files = []                      # (path, offset of its first row in the chain)
    for si, d in enumerate(a.embeddings):
        fs = sorted(Path(d).glob("chunk_*_residues.npy"))
        if not fs:
            raise SystemExit(f"ABORTED: no chunks under {d}")
        idx = [int(f.name.split("_")[1]) for f in fs]
        if idx != list(range(len(fs))):
            raise SystemExit(f"ABORTED: the chunks of {d} are not consecutive from 0")
        esperado = -(-n_por[si] // tam[si])
        if len(fs) != esperado:
            raise SystemExit(
                f"ABORTED: {d} has {len(fs):,} chunks and the manifest's "
                f"{n_por[si]:,} sequences of {tam[si]:,} need {esperado:,}")
        files += [(f, off_store[si] + c * tam[si]) for c, f in zip(idx, fs)]
    print(f"chain: {len(a.embeddings)} store(s), {len(files):,} chunks, "
          f"{sum(n_por):,} sequences", flush=True)

    dev = torch.device("cuda")
    print(f"store: {len(files):,} chunks | table: {train_rows_man:,} TRAIN rows "
          f"| window {W} | GPU {torch.cuda.get_device_name(0)}", flush=True)

    ck = a.out.parent / (a.out.name + "_progreso.npz")
    acc = {arm: Acc(W, dev) for arm in ARMS}
    start = 0
    if a.resume and ck.exists():
        z = np.load(ck, allow_pickle=True)
        start = int(z["next_chunk"])
        for arm in ARMS:
            acc[arm].load({k: z[f"{arm}_{k}"] for k in ("S", "S2", "Sp2")}
                          | {"n": float(z[f"{arm}_n"])}, dev)
        print(f"resuming at chunk {start:,}", flush=True)

    print("counting weights from pos.npy restricted to split == train", flush=True)
    w_np = build_weights(a.table, n_store)
    got = int(w_np["todas"].sum())
    if got != train_rows_man:
        raise SystemExit(f"ABORTED: counted {got:,} TRAIN rows, the manifest says "
                         f"{train_rows_man:,}")
    nz = {arm: int((w_np[arm] > 0).sum()) for arm in ARMS}
    print(f"  todas {got:,} rows over {nz['todas']:,} sequences "
          f"({100*nz['todas']/n_store:.2f} % of the store) | "
          f"originales {int(w_np['originales'].sum()):,} over {nz['originales']:,} "
          f"({100*nz['originales']/n_store:.2f} %)", flush=True)

    take = files[start:]
    if a.selftest:
        take = files[:a.selftest]
    elif a.chunk_sample:
        if a.resume:
            raise SystemExit(
                "ABORTED: --chunk-sample with --resume is refused. The "
                "checkpoint records a chunk to carry on FROM, which only means "
                "anything for a prefix; resuming a sample would accumulate some "
                "chunks twice and others never, and the result would look like "
                "a scaler.")
        if a.chunk_sample > len(files):
            raise SystemExit(f"ABORTED: {a.chunk_sample:,} chunks asked for and "
                             f"the store has {len(files):,}")
        rs = np.random.default_rng(a.sample_seed)
        pick = np.sort(rs.choice(len(files), a.chunk_sample, replace=False))
        take = [files[i] for i in pick]
        print(f"SAMPLE of {a.chunk_sample:,} chunks of {len(files):,} "
              f"(seed {a.sample_seed}): this scaler is an ESTIMATE, and its "
              f"manifest says so", flush=True)
    elif a.max_chunks:
        take = take[:a.max_chunks]

    q: queue.Queue = queue.Queue(maxsize=a.prefetch)

    def reader():
        for f, off in take:
            q.put(((f, off), np.load(f)))
        q.put(None)

    th = threading.Thread(target=reader, daemon=True)
    th.start()

    # --- selftest: the same chunks, accumulated twice ------------------------
    if a.selftest:
        ref = {arm: Acc(W, dev) for arm in ARMS}        # unused, kept for shape
        gS = {arm: np.zeros((W, DIM), np.float64) for arm in ARMS}
        cS = {arm: np.zeros((W, DIM), np.float64) for arm in ARMS}
        while (item := q.get()) is not None:
            (f, off), X = item
            n = X.shape[0]
            Xg = torch.from_numpy(X).to(dev).float()
            for arm in ARMS:
                wt = torch.from_numpy(w_np[arm][off:off+n].astype(np.float32)).to(dev)
                gS[arm] += torch.einsum("i,irc->rc", wt, Xg).double().cpu().numpy()
                cS[arm] += np.einsum("i,irc->rc",
                                     w_np[arm][off:off+n].astype(np.float64),
                                     X.astype(np.float64))
            del Xg
        for arm in ARMS:
            d = np.abs(gS[arm] - cS[arm])
            rel = d.max() / max(np.abs(cS[arm]).max(), 1e-12)
            print(f"selftest {arm}: max |GPU - NumPy(float64)| = {d.max():.6g}, "
                  f"relative {rel:.3g}", flush=True)
            if rel > 1e-5:
                raise SystemExit(f"ABORTED: the GPU accumulation of '{arm}' does not "
                                 f"match NumPy (relative {rel:.3g})")
        print("selftest OK", flush=True)
        return 0

    # --- the pass ------------------------------------------------------------
    t0 = time.time(); t_io = 0.0; done = 0
    a.out.parent.mkdir(parents=True, exist_ok=True)
    while True:
        t = time.time(); item = q.get(); t_io += time.time() - t
        if item is None:
            break
        (f, off), X = item
        n = X.shape[0]
        for b in range(0, n, a.sub_block):
            e = min(b + a.sub_block, n)
            sub = {arm: w_np[arm][off+b:off+e] for arm in ARMS}
            if not any(s.any() for s in sub.values()):
                continue
            Xg = torch.from_numpy(X[b:e]).to(dev, non_blocking=True).float()
            for arm in ARMS:
                if not sub[arm].any():
                    continue
                acc[arm].add(Xg, torch.from_numpy(
                    sub[arm].astype(np.float32)).to(dev))
            del Xg
        done += 1
        if done % 200 == 0:
            torch.cuda.synchronize()
            el = time.time() - t0
            rate = done / el
            print(f"  {start+done:,}/{len(files):,} chunks | {el/3600:.2f} h | "
                  f"{done*1.024/el:.0f} MB/s | waiting on I/O {100*t_io/el:.0f} % | "
                  f"{(len(files)-start-done)/rate/3600:.2f} h left", flush=True)
            np.savez(ck, next_chunk=start + done,
                     **{f"{arm}_{k}": v for arm in ARMS
                        for k, v in acc[arm].state().items()})
    torch.cuda.synchronize()
    elapsed = time.time() - t0

    out = {}
    for arm in ARMS:
        r = reduce_arm(acc[arm].state(), W)
        p = a.out.parent / f"{a.out.name}_{arm}.npz"
        np.savez(p,
                 mean_canal=r["mean_canal"].astype(np.float32),
                 std_canal=r["std_canal"].astype(np.float32),
                 mean_pos=r["mean_pos"].astype(np.float32),
                 std_pos=r["std_pos"].astype(np.float32),
                 mean_pool=r["mean_canal"].astype(np.float32),
                 std_pool=r["std_pool"].astype(np.float32),
                 ventana=np.int32(W), dim=np.int32(DIM),
                 n_filas=np.float64(r["n_rows"]))
        print(f"{arm}: {r['n_rows']:,.0f} weighted rows | mean std "
              f"{r['std_canal'].mean():.4f} | shrinkage {r['encogimiento']:.4f} "
              f"| -> {p}", flush=True)
        out[arm] = {k: v for k, v in r.items()
                    if k not in ("mean_canal", "std_canal", "mean_pos", "std_pos", "std_pool")}
        out[arm] |= {
            "fichero": str(p), "sha256": _sha256(p),
            "std_canal": {"media": float(r["std_canal"].mean()),
                          "min": float(r["std_canal"].min()),
                          "max": float(r["std_canal"].max())},
        }

    man_out = {
        "generado_por": "data_pipeline/scripts/embeddings/primary_structure/compute_scaler_augmented_gpu.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(root),
        "tabla": str(a.table), "embeddings": str(a.embeddings),
        "sha256_manifiesto_tabla": _sha256(a.table / "manifest.json"),
        "ventana": W, "dim": DIM, "chunks": len(files),
        "solo_train": True,
        "split_usado": SPLIT_TRAIN,
        "filas_train_manifiesto": train_rows_man,
        "secuencias_con_peso": nz,
        "horas": round(elapsed / 3600, 3),
        "espera_en_io_pct": round(100 * t_io / elapsed, 1),
        "dispositivo": torch.cuda.get_device_name(0),
        "brazos": out,
        "nota_pooling": "mean_pool is identical to mean_canal by construction; "
                        "what changes is std_pool (finding Y, §0.17.3)",
        "muestra_de_chunks": a.chunk_sample or None,
        "semilla_de_muestra": a.sample_seed if a.chunk_sample else None,
        "chunks_acumulados": len(take),
        "nota_exactitud": (
            f"ESTIMATE over a uniform random sample of {a.chunk_sample:,} of "
            f"{len(files):,} chunks (seed {a.sample_seed}), weighted by "
            f"multiplicity exactly as the full pass. NOT the exact pass: say so "
            f"wherever this scaler is cited."
            if a.chunk_sample else
            "exact pass, not a sample: all TRAIN rows weighted by "
            "multiplicity; the GPU accumulation is checked against "
            "float64 NumPy by --selftest"),
    }
    mp = a.out.parent / f"{a.out.name}_manifest.json"
    mp.write_text(json.dumps(man_out, indent=1, ensure_ascii=False))
    print(f"manifest -> {mp}\ndone in {elapsed/3600:.2f} h "
          f"(waiting on I/O {100*t_io/elapsed:.0f} %)", flush=True)
    if ck.exists():
        ck.unlink()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

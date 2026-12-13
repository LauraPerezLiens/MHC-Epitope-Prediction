#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
extract_store_subset.py — A compact store with only the vectors a table uses.

WHAT PROBLEM THIS SOLVES
------------------------
`consolidate_embeddings.py merge` put the originals and their BLOSUM variants
into one store of 332,389,002 vectors, which is the right layout for the
augmented arm: it uses all of them. The control arm uses only the 15,703,220
original windows, and after the merge those sit **scattered one in twenty-six**
among the variants: every one of the 16,620 chunks holds 765 of them and
19,235 the arm does not want.

That matters because the loader reads **whole chunks** — measured on 8 Dec, a
sequential chunk read gives 328-361 MB/s while a memmap gather gives 28 MB/s of
useful bytes, so reading whole and discarding is eleven times faster than
picking. With one vector in twenty-six wanted, one epoch then reads **17.0 TB
to use 651 GB**, and the epoch goes from 4.5 h to some 13 h.

This script writes those 15.7 M vectors into a store of their own, 804 GB, in
the same order. The arm's epoch goes back to reading 804 GB, and the one-off
cost is paid once instead of every epoch.

It copies; it does not recompute. Passing the sequences through ProtT5 again
would be faster (5-6 h against 8-9 h, because the GPU does not have to read
this pool), but fp16 is not bit-for-bit across runs with different batching —
measured on 13 Dec, two embeddings of the same sequence differed by 1 ULP — and
then the control arm and the augmented arm would no longer come from the same
computation. Copying keeps them identical.

WHAT IT WRITES
--------------
    chunk_NNNNNN_residues.npy   (n, w, 1024) fp16, chunks of --chunk rows
    chunk_NNNNNN_seq.txt        the sequences of those rows, in order
    sequences.txt               the inventory, sorted, one sequence a line
    manifest.json               provenance, counts and SHA-256

and, with --table-out, a copy of the table whose `pos` addresses the new store.
That remap needs no search: both inventories are sorted by sequence, so a
sequence's position in the new one is its **rank among the selected
positions**, which is what `searchsorted` returns.

NO `chunk_*_eos.npy`
--------------------
Same as the merge: the `</s>` vector only served to rebuild the historical mean
pooling, and this chain does not average (finding Z).

USAGE
-----
    python extract_store_subset.py \\
        --table data/training_table_w25_alelo_20261213 \\
        --source data/embeddings_prott5_w25_alelo_20261202_consolidado \\
        --out data/embeddings_prott5_w25_alelo_20261213_control \\
        --table-out data/training_table_w25_alelo_20261213_control
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
SEQ_RECORD = None  # deduced from the source: sequence length + newline


def _git_commit() -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        h = r.stdout.strip()
        if not h:
            return None
        s = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain",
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
    ap.add_argument("--table", required=True, type=Path,
                    help="allele_dataset.py --build output, for its pos.npy")
    ap.add_argument("--source", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--table-out", type=Path,
                    help="write a copy of the table addressing the new store")
    ap.add_argument("--chunk", type=int, default=20000)
    ap.add_argument("--resume", action="store_true",
                    help="continue from the output chunks already written")
    ap.add_argument("--max-out-chunks", type=int, default=0,
                    help="stop after this many output chunks, to rehearse. The "
                         "bytes written are the same the full run would write, "
                         "so --resume continues from there")
    a = ap.parse_args()

    a.out.mkdir(parents=True, exist_ok=True)

    src_man = json.loads((a.source / "manifest_fusion.json").read_text()) \
        if (a.source / "manifest_fusion.json").exists() else {}
    src_chunk = int(src_man.get("tam_chunk", a.chunk))

    # The source inventory: fixed-length records, so a line is a seek.
    seqf = a.source / "sequences.txt"
    size = seqf.stat().st_size
    n_src = int(src_man.get("secuencias", 0))
    if not n_src:
        raise SystemExit("the source manifest does not say how many sequences "
                         "it holds; refusing to guess the record length")
    if size % n_src:
        raise SystemExit(f"{seqf} is {size} bytes for {n_src} sequences: not "
                         f"fixed-length records, which this script relies on")
    rec = size // n_src
    w = rec - 1

    pos = np.load(a.table / "pos.npy")
    sel = np.unique(pos)          # sorted, which is also the output order
    n_out = len(sel)
    print(f"source: {n_src:,} sequences, record {rec} B, window {w}", flush=True)
    print(f"table: {len(pos):,} rows -> {n_out:,} distinct vectors "
          f"({100 * n_out / n_src:.2f} % of the store)", flush=True)
    n_chunks = int(np.ceil(n_out / a.chunk))
    print(f"output: {n_chunks:,} chunks of {a.chunk:,} "
          f"= {n_out * w * 1024 * 2 / 1e9:.0f} GB", flush=True)

    done = 0
    prog = a.out / "progreso.json"
    if a.resume and prog.exists():
        done = int(json.loads(prog.read_text())["chunks_escritos"])
        print(f"resuming at output chunk {done:,}", flush=True)

    # The inventory is written whole up front: it is 400 MB and it is what the
    # loader binary-searches, so a half-written one would be worse than none.
    if done == 0 or not (a.out / "sequences.txt").exists():
        src_seq = np.memmap(seqf, dtype=f"S{rec}", mode="r")
        with (a.out / "sequences.txt").open("wb") as o:
            for i in range(0, n_out, 1_000_000):
                o.write(b"".join(bytes(s) for s in src_seq[sel[i:i + 1_000_000]]))
        del src_seq
        print("inventory written", flush=True)

    seq_all = np.memmap(a.out / "sequences.txt", dtype=f"S{rec}", mode="r")

    t0 = time.time()
    buf = np.empty((a.chunk, w, 1024), dtype=np.float16)
    filled = 0
    out_i = done
    # Where to start reading: the first selected position of the first output
    # chunk still to write.
    start_row = done * a.chunk
    src_open: dict[int, np.memmap] = {}

    for c in range(int(sel[start_row]) // src_chunk if start_row < n_out else 0,
                   (int(sel[-1]) // src_chunk) + 1 if n_out else 0):
        lo = np.searchsorted(sel, c * src_chunk, side="left")
        hi = np.searchsorted(sel, (c + 1) * src_chunk, side="left")
        if hi <= max(lo, start_row):
            continue
        take = sel[max(lo, start_row):hi]
        if not len(take):
            continue
        p = a.source / f"chunk_{c:06d}_residues.npy"
        if not p.exists():
            raise SystemExit(f"{p} is missing and the table needs "
                             f"{len(take)} vectors from it")
        arr = np.load(p, mmap_mode="r")
        rows = (take % src_chunk).astype(np.int64)
        got = arr[rows]
        del arr
        i = 0
        while i < len(got):
            room = a.chunk - filled
            n = min(room, len(got) - i)
            buf[filled:filled + n] = got[i:i + n]
            filled += n
            i += n
            if filled == a.chunk:
                _flush(a.out, out_i, buf, filled, seq_all, w)
                out_i += 1
                filled = 0
                prog.write_text(json.dumps({"chunks_escritos": out_i}))
                if a.max_out_chunks and out_i >= done + a.max_out_chunks:
                    print(f"rehearsal: stopping at output chunk {out_i:,}",
                          flush=True)
                    return 0
                if out_i % 20 == 0:
                    el = time.time() - t0
                    frac = (out_i - done) / max(1, n_chunks - done)
                    print(f"  chunk {out_i:06d} | {out_i * a.chunk:,}/{n_out:,}"
                          f" | {(out_i - done) * a.chunk / el:,.0f} vec/s"
                          f" | {el / max(frac, 1e-9) / 3600 * (1 - frac):.1f} h"
                          f" left", flush=True)
    if filled:
        _flush(a.out, out_i, buf, filled, seq_all, w)
        out_i += 1
        prog.write_text(json.dumps({"chunks_escritos": out_i}))

    man = {
        "generado_por": "data_pipeline/scripts/embeddings/primary_structure/"
                        "extract_store_subset.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(),
        "fuente": str(a.source),
        "tabla": str(a.table),
        "secuencias": int(n_out),
        "secuencias_en_la_fuente": int(n_src),
        "fraccion_de_la_fuente_pct": round(100 * n_out / n_src, 4),
        "ventana": int(w),
        "tam_chunk": int(a.chunk),
        "chunks": int(out_i),
        "segundos": round(time.time() - t0, 1),
        "sha256_sequences": _sha256(a.out / "sequences.txt"),
        "nota_copia": "the vectors are COPIED from the source, not recomputed: "
                      "fp16 is not bit-for-bit across ProtT5 runs with "
                      "different batching, so recomputing would make this arm "
                      "and the augmented one come from different computations",
        "nota_eos": "no chunk_*_eos.npy: the </s> vector only served to rebuild "
                    "the historical mean pooling, and this chain does not "
                    "average (finding Z)",
    }
    (a.out / "manifest.json").write_text(json.dumps(man, indent=1,
                                                    ensure_ascii=False))
    print(f"store written: {out_i:,} chunks in "
          f"{(time.time() - t0) / 3600:.2f} h", flush=True)

    if a.table_out:
        a.table_out.mkdir(parents=True, exist_ok=True)
        for f in a.table.glob("*.npy"):
            if f.name != "pos.npy":
                shutil.copy2(f, a.table_out / f.name)
        for f in ("alelos.json",):
            shutil.copy2(a.table / f, a.table_out / f)
        # Both inventories are sorted, so the new address is the rank.
        np.save(a.table_out / "pos.npy",
                np.searchsorted(sel, pos).astype(np.int32))
        tman = json.loads((a.table / "manifest.json").read_text())
        tman["embeddings"] = str(a.out)
        tman["secuencias_en_el_almacen"] = int(n_out)
        tman["tam_chunk"] = int(a.chunk)
        tman["reapuntada_por"] = man["generado_por"]
        tman["tabla_de_origen"] = str(a.table)
        (a.table_out / "manifest.json").write_text(
            json.dumps(tman, indent=1, ensure_ascii=False))
        print(f"table rewritten at {a.table_out}", flush=True)
    return 0


def _flush(out: Path, i: int, buf: np.ndarray, n: int,
           seq_all: np.memmap, w: int) -> None:
    np.save(out / f"chunk_{i:06d}_residues.npy", buf[:n])
    lo = i * buf.shape[0]
    (out / f"chunk_{i:06d}_seq.txt").write_bytes(
        b"".join(bytes(s) for s in seq_all[lo:lo + n]))


if __name__ == "__main__":
    raise SystemExit(main())

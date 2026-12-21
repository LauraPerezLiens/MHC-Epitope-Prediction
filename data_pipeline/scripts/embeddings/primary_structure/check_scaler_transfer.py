#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
check_scaler_transfer.py — Can a scaler fitted on one TRAIN set serve another?

WHAT FOR
--------
The augmented arm's TRAIN is the originals plus their BLOSUM62 variants, and
§13.7 asks for a scaler that describes the set being trained on. Fitting one
costs reading the whole store — 17.0 TB, some 13 h — so before paying that it
is worth measuring whether the existing scaler already describes the augmented
data: every variant differs from its original in **one residue out of 25**, so
the per-channel statistics may well be the same to within noise.

Reusing it is not leakage: `data/scalers_w25_alelo_20261202/scaler.npz` was
fitted on TRAIN original windows only, which are a **subset** of the augmented
TRAIN. It never saw VALIDATION or TEST.

WHAT IT MEASURES, AND THE CRITERION
-----------------------------------
Not the raw means and deviations, which say little on their own, but **how far
the candidate scaler leaves the data from mean 0 and deviation 1**:

    shift = (mean_sample - mean_scaler) / std_scaler      in units of sigma
    ratio = std_sample / std_scaler

The threshold is fixed **before** seeing the numbers, which is the point of
having it in a script: reuse only if the shift stays under `--max-shift-median`
in the median and `--max-shift-p99` at the p99, **and** the ratio is within
`--max-ratio-dev` for at least `--min-channels-ok` of the channels.

Exit code 0 means reusable, 1 means not. A caller can chain on it.

WHAT IT SAMPLES
---------------
Whole chunks drawn at random from the store, which **is** the augmented TRAIN to
within 0.9 %: it holds the TRAIN variants plus every original, and the
VALIDATION/TEST originals are 3.0 M of 332.4 M. Two honest caveats, which the
report records: the sample is **unweighted by allele multiplicity**, while the
fitted scaler weights by row, and whole chunks are an alphabetical
neighbourhood each, so the sample is of chunks and not of rows.

USAGE
-----
    python check_scaler_transfer.py \\
        --store data/embeddings_prott5_w25_alelo_20261202_consolidado \\
        --scaler data/scalers_w25_alelo_20261202/scaler.npz \\
        --chunks 200 --out reports/audits/scaler_transfer_20261213.json
"""
from __future__ import annotations

import argparse
import json
import random
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

DIM = 1024


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", required=True, type=Path)
    ap.add_argument("--scaler", required=True, type=Path)
    ap.add_argument("--chunks", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20261213)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--max-shift-median", type=float, default=0.01)
    ap.add_argument("--max-shift-p99", type=float, default=0.05)
    ap.add_argument("--max-ratio-dev", type=float, default=0.01)
    ap.add_argument("--min-channels-ok", type=float, default=0.99)
    a = ap.parse_args()

    files = sorted(a.store.glob("chunk_*_residues.npy"))
    if not files:
        raise SystemExit(f"ABORTED: no chunks under {a.store}")
    random.seed(a.seed)
    take = random.sample(files, min(a.chunks, len(files)))

    n = 0
    s1 = np.zeros(DIM, dtype=np.float64)
    s2 = np.zeros(DIM, dtype=np.float64)
    t0 = time.time()
    for i, p in enumerate(take, 1):
        x = np.load(p).reshape(-1, DIM).astype(np.float32)
        s1 += x.sum(axis=0, dtype=np.float64)
        s2 += np.square(x, dtype=np.float32).sum(axis=0, dtype=np.float64)
        n += x.shape[0]
        del x
        if i % 40 == 0:
            print(f"  {i}/{len(take)} chunks, {n:,} residues, "
                  f"{time.time() - t0:.0f} s", flush=True)

    mean = s1 / n
    std = np.sqrt(np.maximum(s2 / n - mean ** 2, 0.0))

    sc = np.load(a.scaler)
    m0 = sc["mean_canal"].astype(np.float64)
    s0 = sc["std_canal"].astype(np.float64)

    shift = np.abs(mean - m0) / s0
    ratio = std / s0
    ok_ratio = float(np.mean(np.abs(ratio - 1.0) <= a.max_ratio_dev))

    med = float(np.median(shift))
    p99 = float(np.percentile(shift, 99))
    reusable = (med <= a.max_shift_median and p99 <= a.max_shift_p99
                and ok_ratio >= a.min_channels_ok)

    rep = {
        "generado_por": "data_pipeline/scripts/embeddings/primary_structure/"
                        "check_scaler_transfer.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "almacen": str(a.store),
        "scaler_candidato": str(a.scaler),
        "chunks_muestreados": len(take),
        "residuos": int(n),
        "segundos": round(time.time() - t0, 1),
        "desplazamiento_media_en_sigmas": {
            "mediana": med, "p99": p99, "max": float(shift.max()),
            "canales_sobre_0.01": int((shift > 0.01).sum())},
        "cociente_desviaciones": {
            "mediana": float(np.median(ratio)), "min": float(ratio.min()),
            "max": float(ratio.max()),
            "fraccion_dentro_de_tolerancia": ok_ratio},
        "criterio": {
            "max_shift_median": a.max_shift_median,
            "max_shift_p99": a.max_shift_p99,
            "max_ratio_dev": a.max_ratio_dev,
            "min_channels_ok": a.min_channels_ok,
            "nota": "fixed before seeing the numbers"},
        "reutilizable": bool(reusable),
        "cautelas": [
            "the sample is of whole chunks, so of alphabetical neighbourhoods "
            "and not of rows",
            "unweighted by allele multiplicity, while the fitted scaler "
            "weights by row",
            "the store is the augmented TRAIN to within 0.9 %: it adds the "
            "VALIDATION/TEST originals, 3.0 M of 332.4 M",
        ],
    }
    print(json.dumps(rep, indent=1, ensure_ascii=False), flush=True)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    print("VERDICT: " + ("REUSABLE" if reusable else "NOT REUSABLE"), flush=True)
    return 0 if reusable else 1


if __name__ == "__main__":
    raise SystemExit(main())

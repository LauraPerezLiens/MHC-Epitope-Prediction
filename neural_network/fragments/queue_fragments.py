#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
queue_fragments.py — The arm matrix of §0.16, defined ONCE, and its execution in
waves on two GPUs.

WHY THIS FILE EXISTS
--------------------
The w21 matrix was launched on 25 November with an ad hoc queue that was not
version controlled and that **reported `code 0` for arms that had ended with a
traceback** (the two of wave D, which crashed while writing `resultado.json`).
A queue that does not see failures is worse than the failure: the record says
everything went fine. Here the exit code of every arm is checked, recorded, and
decides the exit code of the whole queue.

The other reason is that the arms are **arguments**, not different datasets
(§0.16), so the matrix is a table and the window is a parameter. The same
definition serves to train w21, score its TEST and run w25.

THE FIVE WAVES
--------------
  A  primary / primary_secondary, without contradictions  the reference
  B  the same ones WITH contradictions                    what they cost (§0.13)
  C  primary_sbert, both                                  SecondaryBERT per residue
  D  sbert / secondary separately                         ablation by modality
  E  primary / primary_secondary at 50/50                 the balancing (§0.18.5)

TWO MODES
---------
  `--mode train`  trains and picks the epoch by VALIDATION AP.
  `--mode test`   does NOT train: loads the best_*.pt already on disk and
                  scores TEST with them (`--test-only`). That is what makes
                  scoring TEST cost minutes instead of repeating the ~11 h of
                  training per arm.

**TEST is scored once and the configuration is chosen beforehand, on
VALIDATION.** Scoring the ten arms on TEST is legitimate as an ablation table,
but only if the primary configuration was already fixed: picking the best of
the ten on TEST after the fact would be selecting on TEST through the back door
(§0.18.2).

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u neural_network/fragments/queue_fragments.py --window 21 --mode test
    $P -u neural_network/fragments/queue_fragments.py --window 25 --mode train
    $P -u neural_network/fragments/queue_fragments.py --window 21 --mode test --waves D
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = "/home/nap/miniconda3/envs/nap_env/bin/python"
TRAINER = "neural_network/fragments/train_fragments.py"

# (wave, name suffix, features, exclude contradictory, frac_pos)
MATRIX = [
    ("A", "primary_limpio",        "primary",           True,  None),
    ("A", "primsec_limpio",        "primary_secondary", True,  None),
    ("B", "primary_contra",        "primary",           False, None),
    ("B", "primsec_contra",        "primary_secondary", False, None),
    ("C", "primsbert_limpio",      "primary_sbert",     True,  None),
    ("C", "primsbert_contra",      "primary_sbert",     False, None),
    ("D", "sbert_limpio",          "sbert",             True,  None),
    ("D", "secondary_limpio",      "secondary",         True,  None),
    ("E", "primary_limpio_5050",   "primary",           True,  0.5),
    ("E", "primsec_limpio_5050",   "primary_secondary", True,  0.5),
]

# The arms without ProtT5 carry no scaler (one-hot is 0/1 and SecondaryBERT
# comes out of a LayerNorm), and those that do not use SecondaryBERT do not
# need its tensor.
WITHOUT_PROTT5 = {"sbert", "secondary"}
WITH_SBERT = {"primary_sbert", "sbert"}


def command(w: int, name: str, features: str, clean: bool,
            frac_pos: float | None, mode: str) -> list[str]:
    out = f"results/w{w}_{name}"
    cmd = [PY, "-u", TRAINER,
           "--fragments", f"data/fragments_w{w}_ss",
           "--embeddings", f"data/embeddings_prott5_w{w}",
           "--splits", f"data/splits_w{w}/splits.parquet",
           "--features", features, "--out", out]
    if features not in WITHOUT_PROTT5:
        # The scaler file names stay in Spanish: they name files already on
        # disk, written by compute_scaler.py.
        suffix = "sin" if clean else "con"
        cmd += ["--scaler",
                f"data/scalers_w{w}/scaler_{suffix}_contradicciones.npz"]
    if features in WITH_SBERT:
        cmd += ["--embeddings-sbert", f"data/embeddings_sbert_w{w}"]
    if clean:
        cmd += ["--exclude-contradictory"]
    if frac_pos is not None:
        cmd += ["--frac-pos", str(frac_pos)]
    cmd += ["--test-only"] if mode == "test" else []
    return cmd


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", type=int, required=True, choices=(21, 25))
    ap.add_argument("--mode", required=True, choices=("train", "test"))
    ap.add_argument("--waves", default="ABCDE",
                    help="letters of the waves to run, e.g. AB or D")
    ap.add_argument("--gpus", default="0,1",
                    help="§0.0.4: two at most, and always one left free")
    ap.add_argument("--log", default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    w = args.window
    gpus = [g.strip() for g in args.gpus.split(",") if g.strip()]
    if len(gpus) > 2:
        print("ERROR: §0.0.4 limits this to two GPUs", file=sys.stderr)
        return 2

    arms = [a for a in MATRIX if a[0] in args.waves.upper()]
    if not arms:
        print(f"ERROR: no wave matches {args.waves!r}", file=sys.stderr)
        return 2

    suffix = "test" if args.mode == "test" else "train"
    log = Path(args.log or f"logs/cola_w{w}_{suffix}.log")
    log.parent.mkdir(parents=True, exist_ok=True)

    if args.mode == "test":
        missing = [f"results/w{w}_{a[1]}" for a in arms
                   if not (ROOT / f"results/w{w}_{a[1]}"
                           / "best_mlp_residuo.pt").exists()]
        if missing:
            print("ERROR: --mode test needs the best_*.pt already trained; "
                  f"they are not in: {missing}", file=sys.stderr)
            return 2

    def mark(text: str) -> None:
        line = f"[{datetime.now():%H:%M:%S}] {text}"
        print(line, flush=True)
        with log.open("a") as fh:
            fh.write(line + "\n")

    mark(f"queue w{w} mode {args.mode} | waves {args.waves.upper()} | "
         f"{len(arms)} arms | GPU {','.join(gpus)}")

    pending = list(arms)
    running: dict[str, tuple] = {}          # gpu -> (name, Popen, fh, t0)
    results: list[tuple[str, int, float]] = []

    while pending or running:
        for g in gpus:
            if g in running or not pending:
                continue
            wave, name, features, clean, frac = pending.pop(0)
            cmd = command(w, name, features, clean, frac, args.mode)
            if args.dry_run:
                mark(f"[dry] wave {wave} GPU {g}: {' '.join(cmd)}")
                results.append((f"w{w}_{name}", 0, 0.0))
                continue
            p_log = Path(f"logs/{suffix}_w{w}_{name}.log")
            fh = p_log.open("a")
            fh.write(f"\n===== {datetime.now().isoformat()} | {' '.join(cmd)}\n")
            fh.flush()
            proc = subprocess.Popen(
                cmd, cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT,
                env={**os.environ, "CUDA_VISIBLE_DEVICES": g})
            running[g] = (f"w{w}_{name}", proc, fh, time.time())
            mark(f"wave {wave} GPU {g} -> w{w}_{name} (pid {proc.pid}, "
                 f"log {p_log})")

        if not running:
            continue
        time.sleep(5)
        for g, (name, proc, fh, t0) in list(running.items()):
            rc = proc.poll()
            if rc is None:
                continue
            fh.close()
            del running[g]
            mins = (time.time() - t0) / 60
            results.append((name, rc, mins))
            state = "OK" if rc == 0 else f"FAILED code {rc}"
            mark(f"GPU {g} <- {name}: {state} | {mins:.1f} min")

    failures = [r for r in results if r[1] != 0]
    mark(f"SUMMARY: {len(results) - len(failures)}/{len(results)} OK"
         + ("" if not failures else
            " | FAILED: " + ", ".join(f"{n} (code {c})"
                                      for n, c, _ in failures)))
    if failures:
        mark("QUEUE WITH FAILURES")
        return 1
    mark(f"QUEUE w{w} {args.mode} COMPLETE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

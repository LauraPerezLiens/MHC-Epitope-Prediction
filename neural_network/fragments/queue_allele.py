#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
queue_allele.py — The arms of the allele line, defined ONCE, and their execution
on two GPUs.

WHY THIS FILE, AND NOT `queue_fragments.py`
-------------------------------------------
`queue_fragments.py` encodes the matrix of §0.16, whose arms are *features* over
`fragments_wW_ss` + `embeddings_prott5_wW` + `splits_wW`. The allele line has
other axes and other paths: a single feature configuration (ProtT5 per residue,
no mean pooling) and the allele pseudosequence as input, with the control and
the augmented arm as separate tables. Mixing the two matrices in one file would
force every arm to declare which of the two worlds it belongs to, which is
exactly the kind of conditional that turns a table into a maze.

What IS inherited from `queue_fragments.py`, because it is the lesson of
§0.19.6: **the exit code of every arm is checked, recorded, and decides the
queue's own**. A queue that reports `code 0` for an arm that died with a
traceback is worse than the failure, because the record says everything went
fine.

THE ARMS
--------
  control    the unaugmented table. The four models in ONE pass.
  augmented  the same table with the BLOSUM62 variants in TRAIN and VALIDATION /
             TEST untouched (§0.21.2). Needs the consolidated store.
  only_lr    the two linear models, to have the cheap reference before spending
             a night on the MLP.
  only_mlp   the two MLPs.

**The four models in one pass is the default mode, and it is better not to
break it without a reason**: the bottleneck is I/O (one epoch moves ~800 GB),
so training them together costs almost the same as training one, and it
guarantees they see the same batches in the same order. `only_lr` and
`only_mlp` exist so a night can be split in two, not because separating them is
better.

TWO MODES
---------
  `--mode train`  trains and picks the epoch by VALIDATION AP.
  `--mode test`   adds `--test`: scores TEST at the end of the pass.

**TEST is scored once, with the configuration already chosen on VALIDATION**
(§0.18.2).

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u neural_network/fragments/queue_allele.py --arms control --dry-run
    $P -u neural_network/fragments/queue_allele.py --arms only_lr only_mlp
    $P -u neural_network/fragments/queue_allele.py --arms control --mode test
"""
from __future__ import annotations

import argparse
from datetime import datetime
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
PY = "/home/nap/miniconda3/envs/nap_env/bin/python"
TRAINER = "neural_network/fragments/train_allele.py"

# Rebuilt on 13 Dec 2026 against the single embedding store: the 2 Dec table
# addressed the 15,703,251-sequence store that the merge consumed, so every
# `pos` in it points somewhere else now.
CONTROL_TABLE = "data/training_table_w25_alelo_20261213"
AUGMENTED_TABLE = "data/training_table_w25_alelo_20261202_justo_aug"
CONTROL_SCALER = "data/scalers_w25_alelo_20261202/scaler.npz"
AUGMENTED_SCALER = "data/scalers_w25_alelo_20261202/scaler_aumentado.npz"

# name -> (table, scaler, models or None for all four, epochs)
ARMS: dict[str, tuple[str, str, tuple[str, ...] | None, int]] = {
    "control":   (CONTROL_TABLE, CONTROL_SCALER, None, 6),
    "only_lr":   (CONTROL_TABLE, CONTROL_SCALER, ("lr", "lr_pseudo"), 6),
    "only_mlp":  (CONTROL_TABLE, CONTROL_SCALER, ("mlp", "mlp_pseudo"), 6),
    "augmented": (AUGMENTED_TABLE, AUGMENTED_SCALER, None, 3),
}


def command(name: str, mode: str, extra: list[str]) -> list[str]:
    table, scaler, models, epochs = ARMS[name]
    cmd = [PY, "-u", TRAINER,
           "--table", table,
           "--scaler", scaler,
           "--out", f"results/w25_alelo_{name}",
           "--epochs", str(epochs)]
    if models:
        cmd += ["--models", *models]
    if mode == "test":
        cmd += ["--test"]
    return cmd + extra


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", nargs="+", required=True,
                    choices=sorted(ARMS), metavar="ARM")
    ap.add_argument("--mode", default="train", choices=("train", "test"))
    ap.add_argument("--gpus", default="0,1",
                    help="§0.0.4: two at most, and always one left free")
    ap.add_argument("--log", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--extra", nargs=argparse.REMAINDER, default=[],
                    help="loose arguments for train_allele.py, at the end")
    args = ap.parse_args()

    gpus = [g.strip() for g in args.gpus.split(",") if g.strip()]
    if len(gpus) > 2:
        print("ERROR: §0.0.4 limits this to two GPUs", file=sys.stderr)
        return 2

    # The inputs are checked BEFORE taking a GPU: an arm that starts and dies in
    # the first second because of a path that does not exist would have waited
    # its turn behind another one of several hours.
    if not args.dry_run:
        missing = []
        for a in args.arms:
            table, scaler, _, _ = ARMS[a]
            for path in (Path(ROOT, table, "manifest.json"),
                         Path(ROOT, scaler)):
                if not path.exists():
                    missing.append(f"{a}: missing {path.relative_to(ROOT)}")
        if missing:
            print("ERROR: inputs that are not there:\n  " + "\n  ".join(missing),
                  file=sys.stderr)
            return 2

    log = Path(args.log or f"logs/cola_alelo_{args.mode}.log")
    log.parent.mkdir(parents=True, exist_ok=True)

    def mark(text: str) -> None:
        line = f"[{datetime.now():%H:%M:%S}] {text}"
        print(line, flush=True)
        with log.open("a") as fh:
            fh.write(line + "\n")

    mark(f"allele queue mode {args.mode} | {len(args.arms)} arms | "
         f"GPU {','.join(gpus)}")

    pending = list(args.arms)
    running: dict[str, tuple] = {}
    results: list[tuple[str, int, float]] = []

    while pending or running:
        for g in gpus:
            if g in running or not pending:
                continue
            name = pending.pop(0)
            cmd = command(name, args.mode, args.extra)
            if args.dry_run:
                mark(f"[dry] GPU {g}: {' '.join(cmd)}")
                results.append((name, 0, 0.0))
                continue
            p_log = Path(f"logs/{args.mode}_w25_alelo_{name}.log")
            fh = p_log.open("a")
            fh.write(f"\n===== {datetime.now().isoformat()} | {' '.join(cmd)}\n")
            fh.flush()
            proc = subprocess.Popen(
                cmd, cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT,
                env={**os.environ, "CUDA_VISIBLE_DEVICES": g})
            running[g] = (name, proc, fh, time.time())
            mark(f"GPU {g} -> {name} (pid {proc.pid}, log {p_log})")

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
            mark(f"GPU {g} <- {name}: "
                 f"{'OK' if rc == 0 else f'FAILED code {rc}'} | {mins:.1f} min")

    failures = [r for r in results if r[1] != 0]
    mark(f"SUMMARY: {len(results) - len(failures)}/{len(results)} OK"
         + ("" if not failures else
            " | FAILED: " + ", ".join(f"{n} (code {c})"
                                      for n, c, _ in failures)))
    if failures:
        mark("QUEUE WITH FAILURES")
        return 1
    mark("ALLELE QUEUE COMPLETE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

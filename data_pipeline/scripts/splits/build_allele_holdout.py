#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
build_allele_holdout.py — A partition that holds out WHOLE ALLELES, derived
from a training table that already exists.

WHAT THIS ANSWERS
-----------------
The per-allele breakdown of 17 Dec 2026 (`results/alelo_codificacion_20261216`)
showed the three allele encodings gaining +0.10 ROC-AUC globally and +0.0015
within the allele: what they learn is each allele's base rate, not peptide-MHC
specificity. One thing that breakdown cannot settle is which encoding to keep,
because **the partition by protein-fragment component puts every allele in
TRAIN**: 450 alleles, and not one of VALIDATION's 449 nor TEST's 450 is absent
from it. In that regime the allele one-hot pays nothing for being unable to
score an allele it never saw, which is its only real weakness, and it is
precisely why it came out 0.006 ahead of the pseudosequence.

Holding out whole alleles puts that weakness on the scoreboard:

  `*_onehot`   has no column for a held-out allele. Its weights were never
               updated, so the arm degrades to "no allele information" — which
               is the honest consequence of the encoding, not a bug.
  `*_pseudo`   has the groove of the held-out allele, and alleles with similar
               grooves WERE in TRAIN. This is the mechanism NetMHCpan calls
               pan-specific, and the only way we have of testing whether it
               works for us.
  `*_familia`  keeps its family, so it becomes the floor: "all I know is which
               family measured this peptide".
  `*_prior`    has no base rate for a held-out allele either; with the
               smoothing of `train_allele.py` it falls back to the global
               prevalence, which is the right fallback and makes it the
               baseline of "I know nothing about this allele".

WHY NOT `build_splits.py --unit alelo`
--------------------------------------
Because nothing about the data changes: the windows, their labels, their
alleles and their embedding addresses are all the same. The ONLY thing a
partition by allele changes is which split each row belongs to, and the allele
of every row is already on disk as `alelo.npy`. Rebuilding the table through
`allele_dataset.py --build-augmented` would re-derive 1,121 M rows of `pos`,
`label`, `familia` and `pseudo_idx` identically, at the cost of a full pass
over the stores, to end up changing one array of 1.1 GB.

So the output is a table DIRECTORY that symlinks every file of the source and
replaces `split.npy` and `manifest.json`. Nothing is copied, and the two
tables are byte-identical in everything but the partition, which is what makes
the comparison between the two runs a comparison of the partition and of
nothing else.

THE PEPTIDE IS HELD OUT TOO, ON PURPOSE
---------------------------------------
Holding out alleles alone would leak the peptide: the same window is presented
by several alleles, so a window of a held-out allele would very likely also sit
in TRAIN under another allele. The arms would all enjoy it equally, so the
comparison between them would survive, but the absolute figure would be
inflated and unreportable. It costs nothing to avoid, because the source table
already marks which windows fell in the component split's VALIDATION and TEST:

    TRAIN   allele NOT held out  AND  source split == train
    VAL     allele held out to val   AND  source split in (val, test)
    TEST    allele held out to test  AND  source split in (val, test)
    (everything else is excluded, with split 3, which no split name matches)

A row of VAL is therefore BOTH an allele that TRAIN never saw AND a protein
component that TRAIN never saw. That is the strictest of the partitions we
have, and the figures it gives are not comparable with those of the component
partition — the point is not the level, it is the gap between the arms.

VARIANTS NEVER LEAVE TRAIN
--------------------------
Only rows with `es_original` go to VALIDATION or TEST, the same rule
`build_augmented_table` applies: a BLOSUM variant sits at cosine 0.9883 from
its original (§0.21.2).

HOW THE ALLELES ARE CHOSEN
--------------------------
Per family, never globally, so that no family loses every allele it has — a
family with nothing in TRAIN would confound "unseen allele" with "unseen
family", and the `*_familia` arm would stop being a floor and become a second
unseen-thing arm. Within a family the alleles are shuffled with the seed and
taken greedily until the target share of rows is reached, subject to:

  * an allele worth more than `--tope-por-alelo` of its family's rows is never
    held out (by default 25 %): holding out H2-Db, which is 39 % of H2-D, would
    cost more TRAIN than the measurement is worth;
  * at least `--min-alelos-en-train` alleles of the family stay in TRAIN;
  * an allele with fewer than `--min-filas` eligible rows is not held out,
    because its ROC-AUC would be noise either way.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/splits/build_allele_holdout.py \\
        --table data/training_table_w25_coord_20261214_aug_ventana \\
        --out   data/training_table_w25_coord_20261214_aug_alelofuera

Then train on it exactly as on the source table; `--table` is the only change.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

SPLITS = ("train", "val", "test")
EXCLUDED = 3  # no split name maps to it, so the loader sees those rows as none

# Which bucket an allele went to. `split.npy` uses the same 0/1/2 for the
# source partition, so these are deliberately the same numbers: a row is kept
# only when its allele's bucket and its source split agree.
TRAIN, VAL, TEST = 0, 1, 2


def _git_commit(repo: Path) -> str | None:
    """The commit AND whether the tree was dirty (§19 of CLAUDE.md)."""
    try:
        h = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, check=True
                           ).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                               capture_output=True, text=True, check=True
                               ).stdout.strip()
        return h + ("-sucio" if dirty else "")
    except Exception:
        return None


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def census(table: Path, n_al: int, step: int) -> tuple[np.ndarray, np.ndarray,
                                                       np.ndarray]:
    """Rows per (allele, source split), the eligible ones, and the total.

    `eligible` counts only ORIGINAL rows whose source split is val or test,
    which is exactly the pool a held-out allele can contribute to VALIDATION or
    TEST. `by_family` comes out of the same pass instead of being assumed:
    an allele belongs to one family, but that is a property of the data and
    this is where it gets checked.
    """
    al = np.load(table / "alelo.npy", mmap_mode="r")
    sp = np.load(table / "split.npy", mmap_mode="r")
    orig = np.load(table / "es_original.npy", mmap_mode="r")
    fam = np.load(table / "familia.npy", mmap_mode="r")
    n = len(al)
    rows = np.zeros((n_al, len(SPLITS)), dtype=np.int64)
    eligible = np.zeros(n_al, dtype=np.int64)
    family_of = np.full(n_al, -1, dtype=np.int64)
    for s0 in range(0, n, step):
        a = np.asarray(al[s0:s0 + step]).astype(np.int64)
        s = np.asarray(sp[s0:s0 + step]).astype(np.int64)
        o = np.asarray(orig[s0:s0 + step])
        f = np.asarray(fam[s0:s0 + step]).astype(np.int64)
        for k in range(len(SPLITS)):
            rows[:, k] += np.bincount(a[s == k], minlength=n_al)
        m = o & (s != TRAIN)
        eligible += np.bincount(a[m], minlength=n_al)
        # First family seen wins, and a second different one is an error: it
        # would mean the allele id does not determine the family, and the
        # per-family choice below would be meaningless.
        seen = np.bincount(a, weights=f, minlength=n_al)
        cnt = np.bincount(a, minlength=n_al)
        with np.errstate(invalid="ignore"):
            mean_f = np.where(cnt > 0, seen / np.maximum(cnt, 1), -1)
        fresh = (family_of < 0) & (cnt > 0)
        family_of[fresh] = np.rint(mean_f[fresh]).astype(np.int64)
        clash = (family_of >= 0) & (cnt > 0) & (
            np.abs(mean_f - family_of) > 1e-9)
        if clash.any():
            raise SystemExit(
                f"ABORTED: allele {int(np.where(clash)[0][0])} appears under "
                f"more than one family. The per-family choice assumes it does "
                f"not, so the partition would be built on a false premise.")
    return rows, eligible, family_of


def choose(rows: np.ndarray, eligible: np.ndarray, family_of: np.ndarray,
           names: list[str], families: list[str], frac: float, cap: float,
           min_train: int, min_rows: int, seed: int) -> np.ndarray:
    """Which bucket each allele goes to, chosen family by family."""
    rng = np.random.default_rng(seed)
    bucket = np.full(len(names), TRAIN, dtype=np.int64)
    total = rows.sum(axis=1)
    print(f"\nchoosing held-out alleles per family "
          f"(target {100 * frac:.0f} % of rows to VAL and as much to TEST)")
    for fi, fname in enumerate(families):
        idx = np.where((family_of == fi) & (total > 0))[0]
        if len(idx) == 0:
            continue
        fam_rows = float(total[idx].sum())
        order = idx[rng.permutation(len(idx))]
        target = frac * fam_rows
        got = {VAL: 0.0, TEST: 0.0}
        taken = 0
        for a in order:
            # Stop before the family runs out of TRAIN alleles. Checked on
            # every candidate and not once at the end, because the greedy walk
            # would otherwise empty a family of three alleles.
            if len(idx) - taken <= min_train:
                break
            if eligible[a] < min_rows or total[a] > cap * fam_rows:
                continue
            if got[VAL] >= target and got[TEST] >= target:
                break
            # The emptier of the two, so VAL and TEST end up with a comparable
            # number of rows and of alleles.
            dest = VAL if got[VAL] <= got[TEST] else TEST
            bucket[a] = dest
            got[dest] += float(total[a])
            taken += 1
        held = [names[a] for a in idx if bucket[a] != TRAIN]
        print(f"  {fname:<8s} {len(idx):>4d} alleles, {int(fam_rows):>13,d} "
              f"rows -> {len(held):>3d} held out "
              f"({100 * (got[VAL] + got[TEST]) / max(fam_rows, 1):>5.1f} % of "
              f"rows) | {', '.join(held[:4])}"
              + (" ..." if len(held) > 4 else ""))
    return bucket


def write_split(table: Path, out: Path, bucket: np.ndarray,
                step: int) -> np.ndarray:
    """The new `split.npy`, row by row, straight into a memmap."""
    al = np.load(table / "alelo.npy", mmap_mode="r")
    sp = np.load(table / "split.npy", mmap_mode="r")
    orig = np.load(table / "es_original.npy", mmap_mode="r")
    n = len(al)
    dst = np.lib.format.open_memmap(out / "split.npy", mode="w+",
                                    dtype=np.int8, shape=(n,))
    counts = np.zeros(len(SPLITS) + 1, dtype=np.int64)
    for s0 in range(0, n, step):
        a = np.asarray(al[s0:s0 + step]).astype(np.int64)
        s = np.asarray(sp[s0:s0 + step]).astype(np.int64)
        o = np.asarray(orig[s0:s0 + step])
        b = bucket[a]
        new = np.full(len(a), EXCLUDED, dtype=np.int8)
        # TRAIN keeps the augmentation; VAL and TEST take originals only.
        new[(b == TRAIN) & (s == TRAIN)] = TRAIN
        new[(b == VAL) & (s != TRAIN) & o] = VAL
        new[(b == TEST) & (s != TRAIN) & o] = TEST
        dst[s0:s0 + len(a)] = new
        counts += np.bincount(new.astype(np.int64), minlength=len(SPLITS) + 1)
        print(f"\r  {s0 + len(a):,} / {n:,} rows", end="", flush=True)
    print()
    dst.flush()
    del dst
    return counts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True, type=Path,
                    help="source training table (its files are symlinked)")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--frac", type=float, default=0.10,
                    help="share of each family's rows held out to VAL, and as "
                         "much again to TEST (default 0.10)")
    ap.add_argument("--tope-por-alelo", type=float, default=0.25,
                    dest="cap",
                    help="an allele worth more than this share of its "
                         "family's rows is never held out (default 0.25)")
    ap.add_argument("--min-alelos-en-train", type=int, default=2,
                    dest="min_train")
    ap.add_argument("--min-filas", type=int, default=2000, dest="min_rows",
                    help="an allele with fewer eligible rows than this is not "
                         "held out: its ROC-AUC would be noise")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--bloque", type=int, default=100_000_000, dest="step")
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]
    man_src = json.loads((args.table / "manifest.json").read_text())
    meta = json.loads((args.table / "alelos.json").read_text())
    names, families = meta["alelos"], list(man_src["familias"])

    print(f"source table: {args.table}")
    print(f"  {len(names)} alleles, {len(families)} families")
    rows, eligible, family_of = census(args.table, len(names), args.step)
    print(f"  alleles with rows: {int((rows.sum(axis=1) > 0).sum())} | "
          f"eligible for VAL/TEST (original and outside the source TRAIN): "
          f"{int(eligible.sum()):,} rows")

    bucket = choose(rows, eligible, family_of, names, families,
                    args.frac, args.cap, args.min_train, args.min_rows,
                    args.seed)
    held_val = [names[a] for a in np.where(bucket == VAL)[0]]
    held_test = [names[a] for a in np.where(bucket == TEST)[0]]
    if not held_val or not held_test:
        print("ABORTED: no allele was held out; loosen --min-filas or --frac",
              file=sys.stderr)
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    print(f"\nwriting {args.out / 'split.npy'}")
    counts = write_split(args.table, args.out, bucket, args.step)

    # Everything else is symlinked: the two tables must differ in the
    # partition and in nothing else, and a copy of 15 GB could drift from it.
    linked = []
    for f in sorted(args.table.iterdir()):
        if f.name in ("split.npy", "manifest.json") or not f.is_file():
            continue
        dst = args.out / f.name
        if dst.is_symlink() or dst.exists():
            dst.unlink()
        os.symlink(os.path.relpath(f.resolve(), args.out.resolve()), dst)
        linked.append(f.name)

    man = dict(man_src)
    man.update({
        "generado_por": "data_pipeline/scripts/splits/build_allele_holdout.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "tabla_origen": str(args.table),
        "sha256_split_origen": man_src.get("sha256_salida", {}).get("split.npy"),
        "particion": f"{args.table} with whole alleles held out",
        "unidad_de_particion": "alelo",
        "alelos_fuera_de_train": {"val": held_val, "test": held_test},
        "n_alelos_fuera_de_train": {"val": len(held_val),
                                    "test": len(held_test)},
        "argumentos_particion": {k: (str(v) if isinstance(v, Path) else v)
                                 for k, v in vars(args).items()},
        "por_split": {s: int(counts[i]) for i, s in enumerate(SPLITS)},
        "filas_excluidas": int(counts[EXCLUDED]),
        "ficheros_enlazados": linked,
        "nota_particion": (
            "TRAIN = allele not held out AND source split train (augmentation "
            "included). VAL/TEST = allele held out to that split AND source "
            "split val or test AND es_original. So a VAL row is an allele "
            "TRAIN never saw AND a protein component TRAIN never saw: the "
            "peptide does not leak either. The rest of the rows are excluded "
            "with split 3, which no split name matches. Figures from this "
            "partition are NOT comparable with the component partition's; "
            "what is read here is the GAP between the arms, because only "
            "*_pseudo can place an allele absent from TRAIN."),
    })
    man.setdefault("sha256_salida", {})
    man["sha256_salida"] = dict(man_src.get("sha256_salida", {}))
    man["sha256_salida"]["split.npy"] = _sha256(args.out / "split.npy")
    (args.out / "manifest.json").write_text(
        json.dumps(man, indent=2, ensure_ascii=False))

    print(f"\nalleles held out: {len(held_val)} to VAL, {len(held_test)} to "
          f"TEST, of {int((rows.sum(axis=1) > 0).sum())} with rows")
    for s, i in zip(SPLITS, range(len(SPLITS))):
        print(f"  {s:<6s} {int(counts[i]):>14,d} rows")
    print(f"  {'(out)':<6s} {int(counts[EXCLUDED]):>14,d} rows")
    print(f"\n{args.out} is ready; train on it with --table {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

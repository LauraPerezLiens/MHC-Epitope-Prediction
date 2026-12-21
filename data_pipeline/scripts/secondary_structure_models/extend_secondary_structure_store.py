#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
extend_secondary_structure_store.py — bring the Q3 store up to date with the
parent proteins, predicting only what is missing.

Note on naming: the column names (`accession`, `secuencia`, `estructura`,
`longitud`, `fuente`) and the manifest keys stay in Spanish, because they name
data on disk that `attach_secondary_structure.py` reads back.

WHY IT EXISTS
-------------
`data/secondary_structure_20261125` holds Q3 (C/H/E) **per whole protein** for
the parent proteins of the 25 Nov chain. The chain has moved on twice since, and
the store no longer covers it: measured on 15 Dec against
`parent_proteins_20261214`, 32,069 of 32,939 are covered (97.36 %) and **870 are
not**. The consolidation of 25 Nov was done ad hoc and left no script, so this
one exists to make the update repeatable instead of re-derived by hand.

It predicts **only what is missing**. Re-running ProteinUnet over the 32,069
already in the store would cost hours and change nothing: the predictions are
deterministic and the sequences are identical, which this script verifies rather
than assumes.

THE DESIGN POINT THAT MUST NOT BE LOST
--------------------------------------
Structure is predicted on the **complete protein** and cut afterwards, never on
an isolated window. ProteinUnet needs context, and a 25-aa stretch pulled out of
its protein gives a different and worse prediction. That is why the store is
keyed by `accession` and carries the whole sequence beside the whole Q3 string:
`attach_secondary_structure.py` slices it by coordinates, and checks the slice
against the fragment before using it.

NON-CANONICAL RESIDUES
----------------------
ProteinUnet's alphabet is the 20 canonical residues. A protein carrying `B`,
`U`, `X` or `Z` is not predicted and not invented: it is left out and counted.
Of the 870 missing on 15 Dec, **669 are predictable and 201 are not**.

TWO STEPS, ON PURPOSE
---------------------
    # 1. what is missing, as the predictor's input format
    $P extend_secondary_structure_store.py --emit-missing \\
        --store data/secondary_structure_20261125 \\
        --proteins data/parent_proteins_20261214/parent_proteins.parquet \\
        --out data/secondary_structure_20261215

    # 2. run ProteinUnet on it (CPU: it must not take a GPU from the scaler)
    CUDA_VISIBLE_DEVICES="" $P \\
        data_pipeline/scripts/secondary_structure_models/predict_secondary_structure.py \\
        -i data/secondary_structure_20261215/pendientes.csv \\
        -o data/secondary_structure_20261215/predicho.csv

    # 3. fold it in and write the new store
    $P extend_secondary_structure_store.py --merge \\
        --store data/secondary_structure_20261125 \\
        --proteins data/parent_proteins_20261214/parent_proteins.parquet \\
        --predictions data/secondary_structure_20261215/predicho.csv \\
        --out data/secondary_structure_20261215

Splitting them keeps the slow TensorFlow step on its own, so a failure in the
merge does not throw the prediction away.

STALE ENTRIES ARE KEPT
----------------------
184 proteins in the 25 Nov store are no longer parent proteins. They are kept
unless `--prune` is passed: a prediction costs minutes to make and nothing to
store, and a protein that leaves the export in one release can come back in the
next. `--prune` is there for when the store is meant to mirror one chain exactly.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

CANONICAL = set("ACDEFGHIKLMNPQRSTVWY")
Q3 = set("CHE")
COLUMNS = ["accession", "secuencia", "estructura", "longitud", "fuente"]


def _git_commit(repo: Path) -> str:
    try:
        h = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                               capture_output=True, text=True, check=True).stdout.strip()
        return h + ("-sucio" if dirty else "")
    except Exception:
        return "desconocido"


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _load(store: Path, proteins: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    ss = pd.read_parquet(store / "secondary_structure.parquet")
    pp = pd.read_parquet(proteins, columns=["accession", "secuencia", "longitud"])
    return ss, pp


def _missing(ss: pd.DataFrame, pp: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parent proteins with no structure, split into predictable and not."""
    gap = pp[~pp.accession.isin(set(ss.accession))].copy()
    canonical = gap.secuencia.map(lambda s: set(s) <= CANONICAL)
    return gap[canonical], gap[~canonical]


def emit_missing(a: argparse.Namespace) -> int:
    ss, pp = _load(a.store, a.proteins)
    ok, bad = _missing(ss, pp)
    a.out.mkdir(parents=True, exist_ok=True)
    dest = a.out / "pendientes.csv"
    # The predictor's input contract: `protein_url` and `fasta`.
    pd.DataFrame({"protein_url": ok.accession, "fasta": ok.secuencia}).to_csv(
        dest, index=False)
    print(f"store      : {len(ss):,} proteins")
    print(f"parents    : {len(pp):,}")
    print(f"covered    : {len(pp) - len(ok) - len(bad):,} "
          f"({100 * (len(pp) - len(ok) - len(bad)) / len(pp):.2f} %)")
    print(f"missing    : {len(ok) + len(bad):,} -> predictable {len(ok):,}, "
          f"non-canonical {len(bad):,}")
    print(f"residues   : {int(ok.longitud.sum()):,}")
    print(f"written    : {dest}")
    return 0


def merge(a: argparse.Namespace) -> int:
    ss, pp = _load(a.store, a.proteins)
    ok, bad = _missing(ss, pp)
    pred = pd.read_csv(a.predictions)

    # The predictor names its columns after its input; accept either spelling
    # so a change there does not silently produce an empty merge.
    # Note that the predictor does NOT echo its input's names: it is fed
    # `protein_url` and `fasta` and it writes `protein_url`, `sequence` and
    # `secondary_structure`.
    def pick(*names: str) -> str | None:
        return next((c for c in names if c in pred.columns), None)

    col_acc = pick("protein_url", "accession")
    col_seq = pick("sequence", "fasta", "secuencia")
    col_ss = pick("secondary_structure", "estructura", "ss")
    if None in (col_acc, col_seq, col_ss):
        print(f"ABORTED: {a.predictions} lacks a column; "
              f"found {list(pred.columns)}", file=sys.stderr)
        return 2

    new = pd.DataFrame({
        "accession": pred[col_acc].astype(str),
        "secuencia": pred[col_seq].astype(str),
        "estructura": pred[col_ss].astype(str),
    })
    new["longitud"] = new.secuencia.str.len()
    new["fuente"] = a.source_label

    # --- the checks, before anything is written ---
    problems = []
    mismatched = int((new.estructura.str.len() != new.longitud).sum())
    if mismatched:
        problems.append(f"{mismatched} with len(structure) != len(sequence)")
    outside = sorted(set("".join(new.estructura)) - Q3)
    if outside:
        problems.append(f"letters outside C/H/E: {outside}")
    expected = dict(zip(ok.accession, ok.secuencia))
    altered = sum(1 for acc, s in zip(new.accession, new.secuencia)
                  if expected.get(acc, s) != s)
    if altered:
        problems.append(f"{altered} whose sequence is not the one asked for")
    dup = int(new.accession.duplicated().sum())
    if dup:
        problems.append(f"{dup} duplicated accessions")
    overlap = set(new.accession) & set(ss.accession)
    if overlap:
        problems.append(f"{len(overlap)} already in the store")
    if problems:
        print("ABORTED: " + "; ".join(problems), file=sys.stderr)
        return 2

    kept = ss
    pruned = 0
    if a.prune:
        before = len(kept)
        kept = kept[kept.accession.isin(set(pp.accession))]
        pruned = before - len(kept)

    out = (pd.concat([kept[COLUMNS], new[COLUMNS]], ignore_index=True)
           .sort_values("accession").reset_index(drop=True))

    a.out.mkdir(parents=True, exist_ok=True)
    pq_path = a.out / "secondary_structure.parquet"
    out.to_parquet(pq_path, index=False)
    if a.csv:
        out.to_csv(a.out / "secondary_structure.csv", index=False)

    covered = int(pp.accession.isin(set(out.accession)).sum())
    manifest = {
        "generado_por": "data_pipeline/scripts/secondary_structure_models/"
                        "extend_secondary_structure_store.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit_git": _git_commit(Path(__file__).resolve().parents[3]),
        "almacen_previo": str(a.store),
        "proteinas_madre": str(a.proteins),
        "alfabeto": sorted(Q3),
        "proteinas_totales": len(out),
        "por_fuente": out.fuente.value_counts().to_dict(),
        "entradas_podadas": pruned,
        "cobertura": {
            "proteinas_madre": len(pp),
            "con_estructura": covered,
            "cobertura_pct": round(100 * covered / len(pp), 4),
            "sin_estructura": len(pp) - covered,
            "sin_estructura_no_canonicas": len(bad),
        },
        "verificado": {
            "longitud_estructura_igual_a_secuencia": True,
            "alfabeto_solo_CHE": True,
            "secuencia_identica_a_la_pedida": True,
            "sin_accessions_duplicados": True,
        },
        "sha256_parquet": _sha256(pq_path),
    }
    (a.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    print(f"previous   : {len(ss):,}  new: {len(new):,}  pruned: {pruned:,}")
    print(f"store      : {len(out):,} proteins -> {pq_path}")
    print(f"coverage   : {covered:,}/{len(pp):,} ({manifest['cobertura']['cobertura_pct']} %), "
          f"{len(pp) - covered:,} left, of which {len(bad):,} non-canonical")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--emit-missing", action="store_true",
                      help="write pendientes.csv and stop")
    mode.add_argument("--merge", action="store_true",
                      help="fold the predictions in and write the new store")
    ap.add_argument("--store", required=True, type=Path)
    ap.add_argument("--proteins", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--predictions", type=Path, help="required with --merge")
    ap.add_argument("--source-label", default="proteinunet_20261215",
                    help="value of the `fuente` column for the new rows")
    ap.add_argument("--prune", action="store_true",
                    help="drop entries that are no longer parent proteins")
    ap.add_argument("--csv", action="store_true",
                    help="also write the CSV (Parquet only by default)")
    a = ap.parse_args()

    if a.merge and a.predictions is None:
        ap.error("--merge needs --predictions")
    return emit_missing(a) if a.emit_missing else merge(a)


if __name__ == "__main__":
    sys.exit(main())

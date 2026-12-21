#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
mark_contradictions.py — Marks the rows with a contradictory label as a column.

Note on naming: the column names it adds, the manifest keys and the manifest
filename stay in Spanish, because they name data written to disk and read back
by the loader and by the training queue.

WHAT FOR
--------
The experimental "without contradictions" arm must be a **filter over a
column**, not a recomputation. This script adds that column to the fragment
files, in place, plus the counters that let each case be diagnosed.

WHAT A CONTRADICTION IS HERE
----------------------------
One and the same fragment sequence appearing as **positive in one family and as
a decoy in another**. Measured on w21: 63,900 sequences, 2.891 % of the unique
ones, involving 221,546 rows (6.647 %). Within one family there are none,
because `build_fragments.py` resolves the collision in favour of the positive.

> **This is not label noise, it is the positive-unlabeled character of the
> data.** That a stretch is an epitope of HLA-B and is not annotated for HLA-A
> does not mean HLA-A does not present it: it means nobody has measured it.
> Training without the allele in the input, the model receives the same vector
> with opposite labels. With the allele's pseudosequence in the input those rows
> stop being contradictory and become exactly what the model must learn.

COLUMNS IT ADDS
---------------
  `contradictorio`        the sequence appears with both labels in the set
  `contradictorio_ss`     the same, but the key is (sequence, Q3 structure).
                          Resolves 4.3 % of the cases, because the same
                          fragment in different proteins can have a different
                          structure.
  `n_familias_positivo`   in how many families it is positive
  `n_familias_senuelo`    in how many it is a decoy
  `n_alelos_positivo`     in how many alleles it is positive. This is not a
                          contradiction: it is promiscuity, and 33.76 % of the
                          positives have it, one of them over 97 alleles. A
                          model without the allele in the input cannot
                          represent it.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/fragments/mark_contradictions.py \\
        --fragments data/fragments_w21_ss
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


def _git_commit(repo: Path) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        h = r.stdout.strip()
        if not h:
            return None
        # §19 asks for the commit AND the state of the repository: returning the
        # bare hash with a modified tree points at code that is not the code
        # that ran, and whoever reproduces from that commit will not see the
        # changes.
        s = subprocess.run(["git", "-C", str(repo), "status", "--porcelain",
                            "--untracked-files=no"],
                           capture_output=True, text=True, timeout=10)
        return h + ("-sucio" if s.stdout.strip() else "")
    except Exception:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fragments", required=True, type=Path)
    ap.add_argument("--format", choices=("parquet", "csv", "both"), default="parquet",
                    help=("output format. Only Parquet by default, Laura's decision\n"
                          "of 27 Nov: the CSV is asked for explicitly when the columns\n"
                          "have to be inspected by eye. The tables run to millions of\n"
                          "rows and their CSV can be two orders of magnitude larger."))
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]
    files = sorted(args.fragments.rglob("fragments_ss.parquet"))
    if not files:
        print(f"ERROR: no fragments_ss.parquet under {args.fragments}",
              file=sys.stderr)
        return 2

    # --- first pass: global aggregates per sequence ---
    parts = []
    for f in files:
        parts.append(pd.read_parquet(
            f, columns=["fragmento", "secondary_structure", "label",
                        "familia", "alelo"]))
    D = pd.concat(parts, ignore_index=True)
    del parts
    print(f"rows {len(D):,} | unique sequences {D.fragmento.nunique():,}")

    labels = D.groupby("fragmento").label.nunique()
    contradictory = set(labels[labels > 1].index)

    D["par"] = D.fragmento + "|" + D.secondary_structure.fillna("")
    has_ss = D.secondary_structure.notna()
    labels_ss = D[has_ss].groupby("par").label.nunique()
    contradictory_ss = set(labels_ss[labels_ss > 1].index)

    pos = D[D.label == 1]
    neg = D[D.label == 0]
    nfp = pos.groupby("fragmento").familia.nunique()
    nfn = neg.groupby("fragmento").familia.nunique()
    nap = pos.groupby("fragmento").alelo.nunique()
    print(f"  contradictory by sequence            : {len(contradictory):,}")
    print(f"  contradictory by sequence+Q3         : {len(contradictory_ss):,}")
    print(f"  resolved by adding the structure     : "
          f"{len(contradictory)-len(contradictory_ss):,}")
    del D, pos, neg

    # --- second pass: write the columns ---
    tot = marked = marked_ss = 0
    per_family: dict[str, dict] = {}
    for f in files:
        d = pd.read_parquet(f)
        d["contradictorio"] = d.fragmento.isin(contradictory)
        pair = d.fragmento + "|" + d.secondary_structure.fillna("")
        d["contradictorio_ss"] = pair.isin(contradictory_ss)
        d["n_familias_positivo"] = d.fragmento.map(nfp).fillna(0).astype("int32")
        d["n_familias_senuelo"] = d.fragmento.map(nfn).fillna(0).astype("int32")
        d["n_alelos_positivo"] = d.fragmento.map(nap).fillna(0).astype("int32")
        if args.format in ("parquet", "both"):
            d.to_parquet(f, index=False, compression="zstd")
        if args.format in ("csv", "both"):
            d.to_csv(f.with_suffix(".csv"), index=False)
        fam = str(f.relative_to(args.fragments).parent)
        per_family[fam] = {
            "filas": len(d),
            "contradictorias": int(d.contradictorio.sum()),
            "contradictorias_ss": int(d.contradictorio_ss.sum()),
        }
        tot += len(d)
        marked += int(d.contradictorio.sum())
        marked_ss += int(d.contradictorio_ss.sum())
        print(f"[{fam:22s}] {len(d):9,} rows | contradictory "
              f"{int(d.contradictorio.sum()):8,} "
              f"({100*d.contradictorio.mean():5.2f} %)")

    man = {
        "generado_por": "data_pipeline/scripts/fragments/mark_contradictions.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit_git": _git_commit(repo),
        "fragmentos": str(args.fragments),
        "definicion": ("una secuencia de fragmento que aparece como positiva en una "
                       "familia y como senuelo en otra; dentro de una misma familia no "
                       "hay ninguna, porque build_fragments.py da preferencia al "
                       "positivo"),
        "filas": tot,
        "secuencias_contradictorias": len(contradictory),
        "secuencias_contradictorias_ss": len(contradictory_ss),
        "filas_contradictorias": marked,
        "filas_contradictorias_pct": round(100.0 * marked / tot, 4) if tot else 0,
        "filas_contradictorias_ss": marked_ss,
        "filas_contradictorias_ss_pct": (round(100.0 * marked_ss / tot, 4)
                                         if tot else 0),
        "por_familia": per_family,
    }
    p = args.fragments / "manifest_contradicciones.json"
    p.write_text(json.dumps(man, indent=2, ensure_ascii=False))
    print(f"\nTOTAL {marked:,} of {tot:,} contradictory rows "
          f"({100*marked/tot:.3f} %) | with Q3 {marked_ss:,} "
          f"({100*marked_ss/tot:.3f} %)")
    print(f"Manifest: {p}\nDONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

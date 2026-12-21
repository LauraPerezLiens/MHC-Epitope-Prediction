#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
apply_allele_rescue.py — Applies the typing-resolved allele to the clean export.

Note on naming: the added column names and the manifest keys stay in Spanish,
because they name data written to disk and read by the stages downstream.

WHAT IT DOES
------------
Takes the table from `rescue_allele_from_typing.py` and writes a copy of the
clean export in which the rescued rows carry **their allele** instead of the
label that did not name a molecule. It records this row by row:

  `mhc_restriction__name`  becomes the resolved allele (e.g. `HLA-A*29:02`)
  `etiqueta_iedb`          IEDB's original label (`HLA-A29`)
  `alelo_origen`           `iedb` or `tipaje_donante`
  `alelo_candidatos`       the candidates when >= 2 remained (not resolved)

**Nothing is modified in place**: the output is a new tree, so the 26 Nov export
remains exactly the one that backs the figures already published in the
document.

WHY THIS DOES NOT FORCE THE PARTITION TO BE REDONE
--------------------------------------------------
Because **the rescue does not change which windows exist, nor their labels.** A
`HLA-A29` row already counted as an epitope of the HLA-A family: the only thing
that changes is the allele's name in the annotation. The
`(familia, accession, fragmento)` keys and the `label` column are identical
before and after, so the 27 Nov partition is still valid.

That matters far more than saving time: **recomputing the split would put at
risk the BLOSUM62 augmentation already generated and the 11 TB of embeddings in
flight**, which were built over that partition's TRAIN. A new split could send
to VALIDATION or TEST the variant of a fragment whose original stayed in TRAIN,
which is direct leakage (§0.21.2).

The script **checks** that invariance rather than trusting it: it aborts unless
every rescue in the table was applied and the row count is conserved, and it
prints the before/after census of every allele label, so a label gaining or
losing rows cannot pass unnoticed.

THE AMBIGUOUS ONES ARE NOT RESOLVED
-----------------------------------
Rows with two or more candidates keep their original label and get
`alelo_candidatos` filled in. That way a later arm can use them with a set
label — the peptide binds *one of* the candidates — without anyone having had to
pick one by frequency.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/alleles/apply_allele_rescue.py \\
        --clean data/data_raw_full_20261126_clean \\
        --rescue reference/alleles/allele_rescue_20261201/allele_rescue.parquet \\
        --out data/data_raw_full_20261201_clean_rescatado
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


def _git_commit(repo: Path) -> str | None:
    try:
        h = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10).stdout.strip()
        if not h:
            return None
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True, type=Path)
    ap.add_argument("--rescue", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--format", choices=("parquet", "csv", "both"), default="parquet")
    ap.add_argument("--exclude-inferred-evidence", action="store_true",
                    help=("drop the rescues whose evidence code includes "
                          "`Statistically inferred by motif`, which comes in part "
                          "from a predictor (circularity, §0.6). 232 rows."))
    args = ap.parse_args()
    repo = Path(__file__).resolve().parents[3]

    R = pd.read_parquet(args.rescue)
    R["assay_id"] = R.assay_id.astype(str)
    res = R[R.alelo_rescatado.notna()].copy()
    if args.exclude_inferred_evidence:
        bad = res.evidencia.fillna("").str.contains("Statistically inferred")
        print(f"excluded for motif-inferred evidence: {int(bad.sum()):,}")
        res = res[~bad]
    RESCUED = dict(zip(res.assay_id, res.alelo_rescatado))
    amb = R[R.n_candidatos >= 2]
    CANDIDATES = dict(zip(amb.assay_id.astype(str), amb.candidatos))
    print(f"rescues to apply: {len(RESCUED):,} | ambiguous annotated: "
          f"{len(CANDIDATES):,}")

    files = sorted(args.clean.rglob("mhc_export_full_slim.parquet"))
    if not files:
        print(f"ERROR: nothing under {args.clean}", file=sys.stderr)
        return 2

    cnt = {"filas": 0, "rescatadas": 0, "ambiguas_anotadas": 0}
    per_family: dict[str, dict] = {}
    census_before: dict[str, int] = {}
    census_after: dict[str, int] = {}
    written = []
    for f in files:
        rel = f.relative_to(args.clean)
        dst = args.out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        family = rel.parts[-2]
        d = pd.read_parquet(f)
        d["assay_id"] = d.assay_id.astype(str)
        cnt["filas"] += len(d)
        for k, v in d.mhc_restriction__name.value_counts().items():
            census_before[k] = census_before.get(k, 0) + int(v)

        new = d.assay_id.map(RESCUED)
        d["etiqueta_iedb"] = d.mhc_restriction__name
        d["alelo_origen"] = new.notna().map({True: "tipaje_donante", False: "iedb"})
        d["mhc_restriction__name"] = new.fillna(d.mhc_restriction__name)
        d["alelo_candidatos"] = d.assay_id.map(CANDIDATES)
        n = int(new.notna().sum())
        na = int(d.alelo_candidatos.notna().sum())
        cnt["rescatadas"] += n
        cnt["ambiguas_anotadas"] += na
        per_family[family] = {"filas": len(d), "rescatadas": n,
                              "ambiguas_anotadas": na}
        for k, v in d.mhc_restriction__name.value_counts().items():
            census_after[k] = census_after.get(k, 0) + int(v)

        if args.format in ("parquet", "both"):
            d.to_parquet(dst, index=False); written.append(dst)
        if args.format in ("csv", "both"):
            c = dst.with_suffix(".csv"); d.to_csv(c, index=False); written.append(c)
        print(f"  {rel}: {len(d):>9,d} rows, {n:>7,d} rescued, "
              f"{na:>7,d} ambiguous annotated")

    # The tcell_export files are copied as they are: the rescue was measured over
    # mhc_export.
    for f in sorted(args.clean.rglob("tcell_export_full_slim.parquet")):
        dst = args.out / f.relative_to(args.clean)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst)

    # --- verification ---
    if cnt["rescatadas"] != len(RESCUED):
        print(f"\nERROR: applied {cnt['rescatadas']:,} of {len(RESCUED):,} rescues; "
              f"there are assay_id in the rescue table that are not in the export",
              file=sys.stderr)
        return 3
    if sum(census_before.values()) != sum(census_after.values()):
        print("\nERROR: the row count is not conserved", file=sys.stderr)
        return 3

    gained = {k: census_after[k] - census_before.get(k, 0) for k in census_after
              if census_after[k] > census_before.get(k, 0)}
    lost = {k: census_before[k] - census_after.get(k, 0) for k in census_before
            if census_before[k] > census_after.get(k, 0)}
    print(f"\nrows {cnt['filas']:,} | rescued {cnt['rescatadas']:,} | "
          f"ambiguous annotated {cnt['ambiguas_anotadas']:,}")
    print(f"\nlabels that GAIN rows ({len(gained)}):")
    for k, v in sorted(gained.items(), key=lambda x: -x[1])[:12]:
        print(f"  {k:<24s} +{v:,}   (had {census_before.get(k,0):,})")
    print(f"\nlabels that LOSE rows ({len(lost)}):")
    for k, v in sorted(lost.items(), key=lambda x: -x[1])[:12]:
        print(f"  {k:<24s} -{v:,}   (had {census_before[k]:,}"
              f", {census_after.get(k,0):,} left)")
    gone = [k for k in lost if census_after.get(k, 0) == 0]
    print(f"\nlabels that DISAPPEAR entirely: {len(gone)} -> "
          f"{', '.join(sorted(gone)[:12])}")

    man = {
        "generado_por": "data_pipeline/scripts/alleles/apply_allele_rescue.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "clean_origen": str(args.clean),
        "rescate": str(args.rescue),
        "excluir_evidencia_inferida": bool(args.exclude_inferred_evidence),
        "columnas_anadidas": {
            "etiqueta_iedb": "la etiqueta original de IEDB",
            "alelo_origen": "iedb | tipaje_donante",
            "alelo_candidatos": "candidatos cuando quedaron >= 2; la fila NO se resuelve",
        },
        "conteos": cnt,
        "por_familia": per_family,
        "etiquetas_que_ganan": gained,
        "etiquetas_que_pierden": lost,
        "etiquetas_que_desaparecen": sorted(gone),
        "invariancia": ("el rescate no altera que ventanas existen ni su label: solo "
                        "el nombre del alelo. La particion del 27 nov sigue siendo "
                        "valida y NO debe recalcularse, para no invalidar el aumento "
                        "BLOSUM62 ni los embeddings"),
        "verificacion": "se aplicaron todos los rescates y el numero de filas se conserva",
        "sha256": {str(p.relative_to(args.out)): _sha256(p) for p in written},
    }
    (args.out / "manifest_rescate.json").write_text(
        json.dumps(man, indent=2, ensure_ascii=False))
    print(f"\nOutput: {args.out}\nManifest: {args.out/'manifest_rescate.json'}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

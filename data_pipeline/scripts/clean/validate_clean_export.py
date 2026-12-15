#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
validate_clean_export.py — Review of the clean export before generating fragments.

Note on naming: the report's JSON keys stay in Spanish, because they name the
audit already written to `reports/audits/`.

Checks, family by family and for both endpoints, that the clean dataset meets
what its manifest declares. It is the review Laura asked for on 27 Nov before
accepting the filtering and moving on to generating fragments.

WHAT IT CHECKS, AND WHY EACH THING
----------------------------------
 1. Parquet and CSV exist and have the SAME rows and columns. If they diverge,
    the CSV reviewed by eye is not the data the scripts consume.
 2. `epitope__object_type` is absent (dropped as a constant) and no row survived
    with another value: the filter's assertion held at source.
 3. `assay__qualitative_measurement` starts with "Positive" in EVERY row.
 4. `epitope__species` is the one proper to the tree's branch in EVERY row.
 5. `epitope__starting_position` and `__ending_position` are NOT empty in any
    row, and are positive integers with start <= end.
 6. THE CHECK THAT REALLY MATTERS: the peptide can be LOCATED in its parent
    protein. Three cases are distinguished, and only the third is a failure:

      a) `protein[start-1:end] == peptide`: IEDB's coordinates are exact. That
         is 84.2 % of `mhc`.
      b) The peptide IS in the protein but at another position (6.8 %). It is
         NOT a defect of the dataset: IEDB's coordinates sometimes refer to
         another isoform, or the UniProt entry changed version since it was
         annotated. `build_fragments.py` is already designed not to trust them
         —it verifies and, if they fail, locates the peptide as an exact
         substring (0.10.4)—, so these rows are perfectly usable.
      c) The peptide is NOT in the protein at all (0.3 %). This one IS a
         failure: there is no way to place it and it cannot produce a centred
         window. It is what decides the verdict.

    An earlier version of this script counted (b) as a failure and gave a NOT
    FIT verdict over 333,619 "failures" most of which were not.
 7. Peptide length == end - start + 1. Informative: almost every case is a
    peptide with chemical notation in `epitope__name`, which the generators
    filter out by the canonical-alphabet criterion.
 8. `assay_id` unique within each file.
 9. In `tcell`: `peptido_origen` coherent, and the corrected rows have a peptide
    that really is in its protein at the recomputed coordinates (covered by
    check 6, which is applied to all of them).

No check is taken for granted without measuring it: the report gives the exact
failure count of each one, not a global OK.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/clean/validate_clean_export.py \\
        --clean data/data_raw_full_20261201_clean_final \\
        --proteins data/parent_proteins_20261214/parent_proteins.parquet
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

CANONICAL_AA = set("ACDEFGHIKLMNPQRSTVWY")
OWN_SPECIES = {"human": "Homo sapiens", "mouse": "Mus musculus"}


def accession_from_iri(iri: object) -> str:
    if not isinstance(iri, str) or not iri.strip():
        return ""
    return iri.rsplit("/", 1)[-1]


def validate_file(pq: Path, species: str, seqs: dict[str, str],
                  require_csv: bool = False) -> dict:
    kind = "tcell" if "tcell" in pq.name else "mhc"
    csv = pq.with_suffix(".csv")
    r: dict = {"fichero": str(pq), "kind": kind, "fallos": {}}

    d = pd.read_parquet(pq)
    r["filas"] = len(d)
    r["columnas"] = list(d.columns)

    # 1. Parquet and CSV agree -- WHEN THERE IS A CSV. Since Laura's decision of
    #    27 Nov 2026 the scripts write parquet only and the CSV is asked for when
    #    somebody needs to read the columns by eye, so its absence is the normal
    #    case and not a failure. Counting it as one made this script give a NOT
    #    FIT verdict over 22 "structural failures" that were all `csv_ausente`,
    #    with every substantive check passing -- the same kind of false alarm
    #    that CLAUDE.md 0.20.10 records against an earlier version of it. With
    #    --require-csv the old behaviour comes back, for a tree where the CSV is
    #    meant to be there.
    if not csv.exists():
        r["csv_ausente"] = True
        if require_csv:
            r["fallos"]["csv_ausente"] = 1
    else:
        c = pd.read_csv(csv, dtype=str, low_memory=False)
        if len(c) != len(d):
            r["fallos"]["csv_filas_distintas"] = abs(len(c) - len(d))
        if list(c.columns) != list(d.columns):
            r["fallos"]["csv_columnas_distintas"] = 1

    # 2. Peptide object: the column is dropped as a constant.
    if "epitope__object_type" in d.columns:
        bad = int((d["epitope__object_type"] != "Linear peptide").sum())
        if bad:
            r["fallos"]["object_type_no_linear"] = bad

    # 3. A positive label in every row.
    col = "assay__qualitative_measurement"
    if col in d.columns:
        bad = int((~d[col].fillna("").str.startswith("Positive")).sum())
        if bad:
            r["fallos"]["cualitativo_no_positive"] = bad
    else:
        r["fallos"]["falta_columna_cualitativo"] = 1

    # 4. The species of the branch itself.
    if "epitope__species" in d.columns:
        sp = OWN_SPECIES[species]
        bad = int((~d["epitope__species"].fillna("").str.contains(
            sp, case=False, regex=False)).sum())
        if bad:
            r["fallos"]["especie_ajena"] = bad

    # 5. Coordinates present and sane.
    ini_c, fin_c = "epitope__starting_position", "epitope__ending_position"
    if ini_c not in d.columns or fin_c not in d.columns:
        r["fallos"]["faltan_columnas_de_coordenadas"] = 1
        return r
    empty = int(d[[ini_c, fin_c]].isna().any(axis=1).sum())
    if empty:
        r["fallos"]["coordenadas_vacias"] = empty
    ini = pd.to_numeric(d[ini_c], errors="coerce")
    fin = pd.to_numeric(d[fin_c], errors="coerce")
    non_num = int((ini.isna() | fin.isna()).sum()) - empty
    if non_num > 0:
        r["fallos"]["coordenadas_no_numericas"] = non_num
    valid = ini.notna() & fin.notna()
    if int((valid & (ini < 1)).sum()):
        r["fallos"]["start_menor_que_1"] = int((valid & (ini < 1)).sum())
    if int((valid & (fin < ini)).sum()):
        r["fallos"]["end_menor_que_start"] = int((valid & (fin < ini)).sum())

    # 6 and 7. The peptide is in the protein at the declared coordinates.
    pep = d["epitope__name"].astype(str).str.strip().str.upper()
    acc = d["epitope__molecule_parent_iri"].map(accession_from_iri)
    no_acc = int((acc == "").sum())
    if no_acc:
        r["sin_accession"] = no_acc
    exact = other_position = not_locatable = 0
    no_protein = bad_length = non_canonical = 0
    examples: list[dict] = []
    for i in d.index:
        a, p = acc.at[i], pep.at[i]
        if not p or set(p) - CANONICAL_AA:
            non_canonical += 1
            continue
        if not a:
            continue
        seq = seqs.get(a)
        if seq is None:
            no_protein += 1
            continue
        si, fi = ini.at[i], fin.at[i]
        coords_ok = (
            pd.notna(si) and pd.notna(fi)
            and len(p) == int(fi) - int(si) + 1
            and int(fi) <= len(seq)
            and seq[int(si) - 1:int(fi)] == p
        )
        if pd.notna(si) and pd.notna(fi) and len(p) != int(fi) - int(si) + 1:
            bad_length += 1
        if coords_ok:
            exact += 1
        elif p in seq:
            other_position += 1
        else:
            not_locatable += 1
            if len(examples) < 5:
                examples.append({"accession": a, "peptido": p,
                                 "start": None if pd.isna(si) else int(si),
                                 "end": None if pd.isna(fi) else int(fi),
                                 "longitud_proteina": len(seq)})
    r["localizacion"] = {
        "coordenadas_exactas": exact,
        "localizable_en_otra_posicion": other_position,
        "no_localizable": not_locatable,
        "peptido_no_canonico": non_canonical,
        "accession_no_esta_en_el_almacen": no_protein,
        "longitud_distinta_de_end_menos_start": bad_length,
    }
    # ONLY what is not locatable is a failure. The pipeline resolves the rest:
    # (b) by substring search, and the non-canonical ones by the generators'
    # alphabet filter.
    if not_locatable:
        r["fallos"]["peptido_NO_localizable_en_su_proteina"] = not_locatable
        r["ejemplos_no_localizables"] = examples
    r["peptidos_no_canonicos"] = non_canonical

    # 8. assay_id unique.
    if "assay_id" in d.columns:
        dup = int(d["assay_id"].duplicated().sum())
        if dup:
            r["fallos"]["assay_id_duplicado"] = dup

    # 9. tcell: peptido_origen coherent.
    if kind == "tcell":
        if "peptido_origen" not in d.columns:
            r["fallos"]["falta_peptido_origen"] = 1
        else:
            vc = d["peptido_origen"].value_counts().to_dict()
            r["peptido_origen"] = {str(k): int(v) for k, v in vc.items()}
            bad = int((d["peptido_origen"] == "descartada").sum())
            if bad:
                r["fallos"]["filas_marcadas_descartada_que_sobrevivieron"] = bad

    return r


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True, type=Path)
    ap.add_argument("--proteins", required=True, type=Path)
    ap.add_argument("--require-csv", action="store_true",
                    help="demand a CSV beside each parquet; without it, a "
                         "missing CSV is recorded and not counted as a failure")
    ap.add_argument("--out", type=Path, default=None,
                    help="JSON with the full report")
    args = ap.parse_args()

    p = pd.read_parquet(args.proteins, columns=["accession", "secuencia"])
    seqs = dict(zip(p["accession"], p["secuencia"].astype(str).str.upper()))
    print(f"protein store: {len(seqs):,} sequences\n")

    files = sorted(args.clean.rglob("*_export_full_slim.parquet"))
    if not files:
        print(f"ERROR: no *_export_full_slim.parquet under {args.clean}",
              file=sys.stderr)
        return 2

    reports = []
    total_failures = 0
    print(f"{'file':40} {'rows':>9} {'exact':>9} {'other pos':>9} "
          f"{'no loc':>8}  result")
    for pq in files:
        species = pq.relative_to(args.clean).parts[0]
        r = validate_file(pq, species, seqs, require_csv=args.require_csv)
        reports.append(r)
        n = sum(r["fallos"].values())
        total_failures += n
        label = "/".join(pq.relative_to(args.clean).parts[:-1]) + (
            "/tcell" if r["kind"] == "tcell" else "/mhc")
        loc = r.get("localizacion", {})
        state = "OK" if not n else ", ".join(f"{k}={v}" for k, v in r["fallos"].items())
        print(f"{label:40} {r['filas']:>9,} {loc.get('coordenadas_exactas',0):>9,} "
              f"{loc.get('localizable_en_otra_posicion',0):>9,} "
              f"{loc.get('no_localizable',0):>8,}  {state}")

    agg: dict[str, int] = {}
    for i in reports:
        for k, v in i.get("localizacion", {}).items():
            agg[k] = agg.get(k, 0) + v
    rows = sum(i["filas"] for i in reports)
    print()
    print(f"total rows                                 : {rows:,}")
    print(f"  exact coordinates                        : "
          f"{agg.get('coordenadas_exactas',0):,}")
    print(f"  locatable at another position (recoverable): "
          f"{agg.get('localizable_en_otra_posicion',0):,}")
    print(f"  USABLE (the sum of the two above)        : "
          f"{agg.get('coordenadas_exactas',0)+agg.get('localizable_en_otra_posicion',0):,}")
    print(f"  non-canonical peptide (the generator filters it): "
          f"{agg.get('peptido_no_canonico',0):,}")
    print(f"  accession not in the store               : "
          f"{agg.get('accession_no_esta_en_el_almacen',0):,}")
    print(f"  without accession                        : "
          f"{sum(i.get('sin_accession',0) for i in reports):,}")
    print(f"  NOT LOCATABLE (a real failure)           : "
          f"{agg.get('no_localizable',0):,}")
    print(f"\nTOTAL failures                              : {total_failures:,}")
    # 0.5 % of rows not locatable is normal UniProt turnover, not a defect of
    # the filtering: the generator discards them and records it. The verdict
    # only turns negative if there are structural failures (label, species,
    # empty coordinates, a CSV that does not match) or if what is not locatable
    # stops being marginal.
    structural = total_failures - agg.get("no_localizable", 0)
    frac = agg.get("no_localizable", 0) / rows if rows else 0
    fit = structural == 0 and frac < 0.02
    print("VERDICT:", "FIT to generate fragments" if fit else
          "NOT FIT: there are structural failures to correct")
    print(f"  structural failures: {structural:,} | "
          f"not locatable: {100*frac:.2f} % (threshold 2 %)")

    if args.out:
        args.out.write_text(json.dumps(
            {"total_fallos": total_failures, "ficheros": reports},
            indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"report: {args.out}")
    # The exit code follows the VERDICT, not the raw failure count: with the
    # old `total_failures == 0` the script printed FIT and exited 1 anyway,
    # because the rows that are not locatable count as failures and are never 0.
    return 0 if fit else 1


if __name__ == "__main__":
    sys.exit(main())

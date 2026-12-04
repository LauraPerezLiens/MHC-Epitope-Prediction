#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
rows_lost_per_allele.py — How many rows are lost PER HAPLOTYPE, and why.

Note on naming: the output table's column names and the manifest keys stay in
Spanish, because they name data written to disk and quoted in the document.

WHAT FOR
--------
The window generator reports its discards **per family**, so nobody knew how
much each allele loses. And the losses are not spread evenly: in HLA-A, 50,869
rows fall for a non-canonical peptide and 2,387 for having no parent protein,
which is 9.4 % of the family, but concentrated in a few studies and therefore in
a few alleles.

This table is the focus: **per allele, how many rows come in, how many survive
each criterion, and whether it ends up with a pseudosequence or not.** Without
it there is no deciding which haplotypes can sustain a model and which cannot.

THE FIVE DISCARDS, REPLICATED FROM THE GENERATOR
------------------------------------------------
Read from `epitope_classification.py`, in the same order and with the same
precedence, because a different order splits the same rows between different
causes and the figures would stop being comparable:

  1. `sin_accession`   no parent protein: the window cannot be placed
  2. `sin_peptido`     no sequence
  3. `sin_coordenadas` no declared position (already filtered in the clean export)
  4. `no_canonico`     the peptide has letters outside the 20 amino acids
  5. `modificado`      chemical modification. **The only one that is a decision
                       and not a technical necessity** (§0.20.3): an oxidised
                       peptide can be placed, but its window would come out
                       identical to the unmodified one's and would enter as if
                       it were a different molecule.

And then the loss that belongs to the representation rather than the generator:

  6. `sin_pseudosecuencia`  a serotype, or class II pending the 15+19 derivation

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/alleles/rows_lost_per_allele.py \\
        --clean data/data_raw_full_20261201_clean_rescatado \\
        --pseudo reference/alleles/pseudosec_20261201/allele_pseudosequences.parquet \\
        --out reports/audits/rows_lost_per_allele_20261201
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

# The criterion is IMPORTED from the generator, not reimplemented: if the two
# copies diverged, this table would attribute the losses to the wrong causes with
# nothing giving it away.
_GEN = (Path(__file__).resolve().parents[1]
        / "fragments" / "epitope_classification.py")
_spec = importlib.util.spec_from_file_location("_epiclass", _GEN)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
CANONICAL_AA = _mod.CANONICAL_AA
accession_from_iri = _mod.accession_from_iri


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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True, type=Path)
    ap.add_argument("--pseudo", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--keep-modified", action="store_true",
                    help="do not count chemical modification as a loss")
    args = ap.parse_args()
    repo = Path(__file__).resolve().parents[3]

    PS = pd.read_parquet(args.pseudo)
    STATE = dict(zip(PS.alelo, PS.estado))

    rows = []
    for f in sorted(args.clean.rglob("mhc_export_full_slim.parquet")):
        species, cls, family = f.parts[-4], f.parts[-3], f.parts[-2]
        d = pd.read_parquet(f)
        d["alelo"] = d.mhc_restriction__name.astype(str).str.strip()
        pep = d.epitope__name.astype(str).str.strip().str.upper()
        acc = d.epitope__molecule_parent_iri.map(accession_from_iri)
        start = pd.to_numeric(d.epitope__starting_position, errors="coerce")
        end = pd.to_numeric(d.epitope__ending_position, errors="coerce")

        # Same order and precedence as the generator: each row counts under a
        # single cause, the first one that discards it.
        no_acc = acc == ""
        no_pep = ~pep.str.len().gt(0)
        no_coord = start.isna() | end.isna()
        non_canonical = ~pep.map(lambda p: bool(p) and set(p) <= CANONICAL_AA)
        modified = (d.epitope__modifications.notna()
                    if not args.keep_modified
                    and "epitope__modifications" in d.columns
                    else pd.Series(False, index=d.index))

        # 🔵 The order is changed ON PURPOSE with respect to the generator: the
        # chemical modification is checked BEFORE the canonical alphabet.
        # Reason: IEDB writes the modification inside the peptide string itself
        # (`RVASPTSGV + PHOS(S4)`), so the alphabet filter takes 177,875 rows
        # that are really modified peptides with a canonical base. With the
        # generator's order the manifest declares
        # `con_modificacion_quimica = 2` when there are 177,875, and a loss that
        # is a reviewable DECISION shows up as a defect of the data.
        # The usable total does not change: only which cause it is charged to.
        c1 = no_acc
        c2 = ~c1 & no_pep
        c3 = ~c1 & ~c2 & no_coord
        c5 = ~c1 & ~c2 & ~c3 & modified
        c4 = ~c1 & ~c2 & ~c3 & ~c5 & non_canonical
        ok = ~(c1 | c2 | c3 | c4 | c5)

        g = pd.DataFrame({
            "especie": species, "clase": cls, "familia": family,
            "alelo": d.alelo, "origen": d.get("alelo_origen", "iedb"),
            "sin_accession": c1.astype(int), "sin_peptido": c2.astype(int),
            "sin_coordenadas": c3.astype(int), "no_canonico": c4.astype(int),
            "modificado": c5.astype(int), "utilizable": ok.astype(int),
        }).groupby(["especie", "clase", "familia", "alelo"], as_index=False).agg(
            filas=("utilizable", "size"), sin_accession=("sin_accession", "sum"),
            sin_peptido=("sin_peptido", "sum"),
            sin_coordenadas=("sin_coordenadas", "sum"),
            no_canonico=("no_canonico", "sum"), modificado=("modificado", "sum"),
            utilizables=("utilizable", "sum"))
        rows.append(g)
        print(f"  {family}: {len(g)} alleles, {int(g.filas.sum()):,} rows, "
              f"{int(g.utilizables.sum()):,} usable")

    T = pd.concat(rows, ignore_index=True)
    T["estado_pseudosec"] = T.alelo.map(STATE).fillna("desconocido")
    T["tiene_pseudosec"] = T.estado_pseudosec.isin(
        ["tabla_clase_I", "mutante_desde_salvaje"])
    T["perdidas_generador"] = T.filas - T.utilizables
    # What actually reaches training today
    T["entrenables"] = T.utilizables.where(T.tiene_pseudosec, 0)
    T["perdidas_total"] = T.filas - T.entrenables
    T["pct_perdido"] = (T.perdidas_total / T.filas * 100).round(2)
    T = T.sort_values(["clase", "familia", "filas"], ascending=[True, True, False])

    # --- verification: the cause columns add up to the rows ---
    s = (T.sin_accession + T.sin_peptido + T.sin_coordenadas + T.no_canonico
         + T.modificado + T.utilizables)
    if not s.equals(T.filas):
        print("\nERROR: the discard causes do not add up to the row total",
              file=sys.stderr)
        return 3

    args.out.mkdir(parents=True, exist_ok=True)
    T.to_parquet(args.out / "rows_lost_per_allele.parquet", index=False)
    T.to_csv(args.out / "rows_lost_per_allele.csv", index=False)

    tot = int(T.filas.sum())
    print(f"\n{'':-<96}")
    print(f"rows in the export          : {tot:,}")
    print(f"lost by the generator       : {int(T.perdidas_generador.sum()):,}"
          f"  ({T.perdidas_generador.sum()/tot*100:.2f} %)")
    for c in ["sin_accession", "sin_peptido", "sin_coordenadas", "no_canonico",
              "modificado"]:
        print(f"   {c:<22s} : {int(T[c].sum()):,}")
    print(f"usable by the generator     : {int(T.utilizables.sum()):,}")
    print(f"of those WITHOUT pseudoseq  : "
          f"{int(T.utilizables.sum()-T.entrenables.sum()):,}")
    print(f"TRAINABLE TODAY             : {int(T.entrenables.sum()):,}"
          f"  ({T.entrenables.sum()/tot*100:.2f} %)")

    print("\n=== PER FAMILY ===")
    F = T.groupby(["clase", "familia"], as_index=False).agg(
        alelos=("alelo", "size"), filas=("filas", "sum"),
        gen=("perdidas_generador", "sum"), util=("utilizables", "sum"),
        entren=("entrenables", "sum"))
    F["pct_gen"] = (F.gen / F.filas * 100).round(2)
    F["pct_entren"] = (F.entren / F.filas * 100).round(2)
    print(F.to_string(index=False))

    man = {
        "generado_por": "data_pipeline/scripts/alleles/rows_lost_per_allele.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "clean": str(args.clean), "pseudosec": str(args.pseudo),
        "totales": {
            "filas": tot,
            "perdidas_generador": int(T.perdidas_generador.sum()),
            "por_causa": {c: int(T[c].sum()) for c in
                          ["sin_accession", "sin_peptido", "sin_coordenadas",
                           "no_canonico", "modificado"]},
            "utilizables": int(T.utilizables.sum()),
            "sin_pseudosecuencia": int(T.utilizables.sum() - T.entrenables.sum()),
            "entrenables": int(T.entrenables.sum()),
        },
        "por_familia": F.to_dict(orient="records"),
        "verificacion": "las causas de descarte suman exactamente el total de filas",
    }
    (args.out / "manifest.json").write_text(json.dumps(man, indent=2,
                                                       ensure_ascii=False))
    print(f"\nOutput: {args.out}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

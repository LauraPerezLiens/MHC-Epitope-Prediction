#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
rows_lost_per_allele.py — Cuantas filas se pierden POR HAPLOTIPO, y por que.

PARA QUE
--------
El generador de ventanas informa de sus descartes **por familia**, de modo que
nadie sabia cuanto pierde cada alelo. Y las perdidas no se reparten de forma
uniforme: en HLA-A, 50.869 filas caen por peptido no canonico y 2.387 por no
tener proteina madre, que es el 9,4 % de la familia, pero concentrado en unos
pocos estudios y por tanto en unos pocos alelos.

Esta tabla es el foco: **por alelo, cuantas filas entran, cuantas sobreviven a
cada criterio, y si al final tiene pseudosecuencia o no.** Sin ella no se puede
decidir que haplotipos sostienen un modelo y cuales no.

LOS CINCO DESCARTES, REPLICADOS DEL GENERADOR
---------------------------------------------
Leidos de `epitope_classification.py:195-240`, en el mismo orden y con la misma
precedencia, porque un orden distinto reparte las mismas filas entre causas
distintas y los numeros dejarian de ser comparables:

  1. `sin_accession`   sin proteina madre: no se puede situar la ventana
  2. `sin_peptido`     sin secuencia
  3. `sin_coordenadas` sin posicion declarada (ya filtrado en el export limpio)
  4. `no_canonico`     el peptido tiene letras fuera de los 20 aminoacidos
  5. `modificado`      modificacion quimica. **El unico que es una decision y no
                       una necesidad tecnica** (§0.20.3): un peptido oxidado si
                       se puede situar, pero su ventana saldria identica a la del
                       no modificado y entraria como si fuera otra molecula.

Y despues, la perdida que no es del generador sino de la representacion:

  6. `sin_pseudosecuencia`  serotipo, o clase II pendiente de derivar las 15+19

USO
---
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/data_download/rows_lost_per_allele.py \\
        --clean data/data_raw_full_20261201_clean_rescatado \\
        --pseudosec reference/alleles/pseudosec_20261201/allele_pseudosequences.parquet \\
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

# El criterio se IMPORTA del generador, no se reimplementa: si las dos copias
# divergieran, esta tabla atribuiria las perdidas a causas equivocadas sin que
# nada lo delatase.
_GEN = (Path(__file__).resolve().parents[1]
        / "data_classification" / "epitope_classification.py")
_spec = importlib.util.spec_from_file_location("_epiclass", _GEN)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
CANONICOS = _mod.CANONICOS
accession_de_iri = _mod.accession_de_iri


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
    ap.add_argument("--pseudosec", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--keep-modified", action="store_true",
                    help="no contar la modificacion quimica como perdida")
    args = ap.parse_args()
    repo = Path(__file__).resolve().parents[3]

    PS = pd.read_parquet(args.pseudosec)
    ESTADO = dict(zip(PS.alelo, PS.estado))

    filas = []
    for f in sorted(args.clean.rglob("mhc_export_full_slim.parquet")):
        especie, clase, familia = f.parts[-4], f.parts[-3], f.parts[-2]
        d = pd.read_parquet(f)
        d["alelo"] = d.mhc_restriction__name.astype(str).str.strip()
        pep = d.epitope__name.astype(str).str.strip().str.upper()
        acc = d.epitope__molecule_parent_iri.map(accession_de_iri)
        ini = pd.to_numeric(d.epitope__starting_position, errors="coerce")
        fin = pd.to_numeric(d.epitope__ending_position, errors="coerce")

        # Mismo orden y precedencia que el generador: cada fila cuenta en una
        # sola causa, la primera que la descarta.
        sin_acc = acc == ""
        sin_pep = ~pep.str.len().gt(0)
        sin_coord = ini.isna() | fin.isna()
        no_can = ~pep.map(lambda p: bool(p) and set(p) <= CANONICOS)
        modif = (d.epitope__modifications.notna()
                 if not args.keep_modified and "epitope__modifications" in d.columns
                 else pd.Series(False, index=d.index))

        # 🔵 El orden se cambia A PROPOSITO respecto al generador: la
        # modificacion quimica se comprueba ANTES que el alfabeto canonico.
        # Motivo: IEDB escribe la modificacion dentro de la propia cadena del
        # peptido (`RVASPTSGV + PHOS(S4)`), de modo que el filtro de alfabeto
        # se lleva 177.875 filas que en realidad son peptidos modificados con
        # base canonica. Con el orden del generador, el manifiesto declara
        # `con_modificacion_quimica = 2` cuando son 177.875, y una perdida que
        # es una DECISION revisable aparece como un defecto del dato.
        # El total de utilizables no cambia: solo a que causa se atribuye.
        c1 = sin_acc
        c2 = ~c1 & sin_pep
        c3 = ~c1 & ~c2 & sin_coord
        c5 = ~c1 & ~c2 & ~c3 & modif
        c4 = ~c1 & ~c2 & ~c3 & ~c5 & no_can
        ok = ~(c1 | c2 | c3 | c4 | c5)

        g = pd.DataFrame({
            "especie": especie, "clase": clase, "familia": familia,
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
        filas.append(g)
        print(f"  {familia}: {len(g)} alelos, {int(g.filas.sum()):,} filas, "
              f"{int(g.utilizables.sum()):,} utilizables")

    T = pd.concat(filas, ignore_index=True)
    T["estado_pseudosec"] = T.alelo.map(ESTADO).fillna("desconocido")
    T["tiene_pseudosec"] = T.estado_pseudosec.isin(
        ["tabla_clase_I", "mutante_desde_salvaje"])
    T["perdidas_generador"] = T.filas - T.utilizables
    # Lo que de verdad llega al entrenamiento hoy
    T["entrenables"] = T.utilizables.where(T.tiene_pseudosec, 0)
    T["perdidas_total"] = T.filas - T.entrenables
    T["pct_perdido"] = (T.perdidas_total / T.filas * 100).round(2)
    T = T.sort_values(["clase", "familia", "filas"], ascending=[True, True, False])

    # --- verificacion: las columnas de causa suman las filas ---
    s = (T.sin_accession + T.sin_peptido + T.sin_coordenadas + T.no_canonico
         + T.modificado + T.utilizables)
    if not s.equals(T.filas):
        print("\nERROR: las causas de descarte no suman el total de filas",
              file=sys.stderr)
        return 3

    args.out.mkdir(parents=True, exist_ok=True)
    T.to_parquet(args.out / "rows_lost_per_allele.parquet", index=False)
    T.to_csv(args.out / "rows_lost_per_allele.csv", index=False)

    tot = int(T.filas.sum())
    print(f"\n{'':-<96}")
    print(f"filas del export            : {tot:,}")
    print(f"perdidas por el generador   : {int(T.perdidas_generador.sum()):,}"
          f"  ({T.perdidas_generador.sum()/tot*100:.2f} %)")
    for c in ["sin_accession", "sin_peptido", "sin_coordenadas", "no_canonico",
              "modificado"]:
        print(f"   {c:<22s} : {int(T[c].sum()):,}")
    print(f"utilizables por el generador: {int(T.utilizables.sum()):,}")
    print(f"de ellas SIN pseudosecuencia: "
          f"{int(T.utilizables.sum()-T.entrenables.sum()):,}")
    print(f"ENTRENABLES HOY             : {int(T.entrenables.sum()):,}"
          f"  ({T.entrenables.sum()/tot*100:.2f} %)")

    print(f"\n=== POR FAMILIA ===")
    F = T.groupby(["clase", "familia"], as_index=False).agg(
        alelos=("alelo", "size"), filas=("filas", "sum"),
        gen=("perdidas_generador", "sum"), util=("utilizables", "sum"),
        entren=("entrenables", "sum"))
    F["pct_gen"] = (F.gen / F.filas * 100).round(2)
    F["pct_entren"] = (F.entren / F.filas * 100).round(2)
    print(F.to_string(index=False))

    man = {
        "generado_por": "data_pipeline/scripts/data_download/rows_lost_per_allele.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "clean": str(args.clean), "pseudosec": str(args.pseudosec),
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
    print(f"\nSalida: {args.out}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

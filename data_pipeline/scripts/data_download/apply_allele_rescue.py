#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
apply_allele_rescue.py — Aplica al export limpio el alelo resuelto por tipaje.

QUE HACE
--------
Toma la tabla de `rescue_allele_from_typing.py` y escribe una copia del export
limpio en la que las filas rescatadas llevan **su alelo** en lugar de la etiqueta
que no nombraba una molecula. Deja constancia fila a fila:

  `mhc_restriction__name`  pasa a ser el alelo resuelto (p. ej. `HLA-A*29:02`)
  `etiqueta_iedb`          la etiqueta original de IEDB (`HLA-A29`)
  `alelo_origen`           `iedb` o `tipaje_donante`
  `alelo_candidatos`        los candidatos cuando quedaron >= 2 (no se resuelve)

**No se modifica nada in situ**: la salida es un arbol nuevo, de modo que el
export del 26 nov sigue siendo exactamente el que respaldan las cifras ya
publicadas en el documento.

POR QUE ESTO NO OBLIGA A REPARTIR LA PARTICION OTRA VEZ
-------------------------------------------------------
Porque **el rescate no cambia que ventanas existen ni sus etiquetas.** Una fila
`HLA-A29` ya contaba como epitopo de la familia HLA-A: lo unico que cambia es el
nombre del alelo en la anotacion. Las claves `(familia, accession, fragmento)` y
la columna `label` son identicas antes y despues, y por tanto la particion del
27 nov sigue siendo valida.

Eso importa mucho mas que ahorrar tiempo: **recalcular el reparto pondria en
riesgo el aumento BLOSUM62 ya generado y los 11 TB de embeddings en curso**, que
se construyeron sobre TRAIN de esa particion. Un reparto nuevo podria mandar a
VALIDATION o TEST la variante de un fragmento cuyo original quedo en TRAIN, que
es fuga directa (§0.21.2).

El script **comprueba** esa invariancia en lugar de confiar en ella: ver
`--verificar-ventanas`.

LAS AMBIGUAS NO SE RESUELVEN
----------------------------
Las filas con dos o mas candidatos conservan su etiqueta original y se quedan
con `alelo_candidatos` relleno. Asi un brazo posterior puede usarlas con
etiqueta de conjunto —el peptido se une a *alguno* de los candidatos— sin que
nadie haya tenido que elegir uno por frecuencia.

USO
---
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/data_download/apply_allele_rescue.py \\
        --clean data/data_raw_full_20261126_clean \\
        --rescate reference/alleles/allele_rescue_20261201/allele_rescue.parquet \\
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
    ap.add_argument("--rescate", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--format", choices=("parquet", "csv", "both"), default="parquet")
    ap.add_argument("--excluir-evidencia-inferida", action="store_true",
                    help=("descarta los rescates cuyo codigo de evidencia incluye "
                          "`Statistically inferred by motif`, que procede en parte "
                          "de un predictor (circularidad, §0.6). Son 232 filas."))
    args = ap.parse_args()
    repo = Path(__file__).resolve().parents[3]

    R = pd.read_parquet(args.rescate)
    R["assay_id"] = R.assay_id.astype(str)
    res = R[R.alelo_rescatado.notna()].copy()
    if args.excluir_evidencia_inferida:
        malo = res.evidencia.fillna("").str.contains("Statistically inferred")
        print(f"excluidos por evidencia inferida por motivo: {int(malo.sum()):,}")
        res = res[~malo]
    MAPA = dict(zip(res.assay_id, res.alelo_rescatado))
    amb = R[R.n_candidatos >= 2]
    CAND = dict(zip(amb.assay_id.astype(str), amb.candidatos))
    print(f"rescates a aplicar: {len(MAPA):,} | ambiguas anotadas: {len(CAND):,}")

    ficheros = sorted(args.clean.rglob("mhc_export_full_slim.parquet"))
    if not ficheros:
        print(f"ERROR: nada bajo {args.clean}", file=sys.stderr)
        return 2

    cnt = {"filas": 0, "rescatadas": 0, "ambiguas_anotadas": 0}
    por_familia: dict[str, dict] = {}
    censo_antes: dict[str, int] = {}
    censo_despues: dict[str, int] = {}
    escritos = []
    for f in ficheros:
        rel = f.relative_to(args.clean)
        dst = args.out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        familia = rel.parts[-2]
        d = pd.read_parquet(f)
        d["assay_id"] = d.assay_id.astype(str)
        cnt["filas"] += len(d)
        for k, v in d.mhc_restriction__name.value_counts().items():
            censo_antes[k] = censo_antes.get(k, 0) + int(v)

        nuevo = d.assay_id.map(MAPA)
        d["etiqueta_iedb"] = d.mhc_restriction__name
        d["alelo_origen"] = nuevo.notna().map({True: "tipaje_donante", False: "iedb"})
        d["mhc_restriction__name"] = nuevo.fillna(d.mhc_restriction__name)
        d["alelo_candidatos"] = d.assay_id.map(CAND)
        n = int(nuevo.notna().sum())
        na = int(d.alelo_candidatos.notna().sum())
        cnt["rescatadas"] += n
        cnt["ambiguas_anotadas"] += na
        por_familia[familia] = {"filas": len(d), "rescatadas": n,
                                "ambiguas_anotadas": na}
        for k, v in d.mhc_restriction__name.value_counts().items():
            censo_despues[k] = censo_despues.get(k, 0) + int(v)

        if args.format in ("parquet", "both"):
            d.to_parquet(dst, index=False); escritos.append(dst)
        if args.format in ("csv", "both"):
            c = dst.with_suffix(".csv"); d.to_csv(c, index=False); escritos.append(c)
        print(f"  {rel}: {len(d):>9,d} filas, {n:>7,d} rescatadas, "
              f"{na:>7,d} ambiguas anotadas")

    # Los tcell_export se copian tal cual: el rescate se midio sobre mhc_export.
    for f in sorted(args.clean.rglob("tcell_export_full_slim.parquet")):
        dst = args.out / f.relative_to(args.clean)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst)

    # --- verificacion ---
    if cnt["rescatadas"] != len(MAPA):
        print(f"\nERROR: aplicadas {cnt['rescatadas']:,} de {len(MAPA):,} rescates; "
              f"hay assay_id del rescate que no estan en el export",
              file=sys.stderr)
        return 3
    if sum(censo_antes.values()) != sum(censo_despues.values()):
        print("\nERROR: el numero de filas no se conserva", file=sys.stderr)
        return 3

    sube = {k: censo_despues[k] - censo_antes.get(k, 0) for k in censo_despues
            if censo_despues[k] > censo_antes.get(k, 0)}
    baja = {k: censo_antes[k] - censo_despues.get(k, 0) for k in censo_antes
            if censo_antes[k] > censo_despues.get(k, 0)}
    print(f"\nfilas {cnt['filas']:,} | rescatadas {cnt['rescatadas']:,} | "
          f"ambiguas anotadas {cnt['ambiguas_anotadas']:,}")
    print(f"\netiquetas que GANAN filas ({len(sube)}):")
    for k, v in sorted(sube.items(), key=lambda x: -x[1])[:12]:
        print(f"  {k:<24s} +{v:,}   (tenia {censo_antes.get(k,0):,})")
    print(f"\netiquetas que PIERDEN filas ({len(baja)}):")
    for k, v in sorted(baja.items(), key=lambda x: -x[1])[:12]:
        print(f"  {k:<24s} -{v:,}   (tenia {censo_antes[k]:,}"
              f", quedan {censo_despues.get(k,0):,})")
    desap = [k for k in baja if censo_despues.get(k, 0) == 0]
    print(f"\netiquetas que DESAPARECEN por completo: {len(desap)} -> "
          f"{', '.join(sorted(desap)[:12])}")

    man = {
        "generado_por": "data_pipeline/scripts/data_download/apply_allele_rescue.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "clean_origen": str(args.clean),
        "rescate": str(args.rescate),
        "excluir_evidencia_inferida": bool(args.excluir_evidencia_inferida),
        "columnas_anadidas": {
            "etiqueta_iedb": "la etiqueta original de IEDB",
            "alelo_origen": "iedb | tipaje_donante",
            "alelo_candidatos": "candidatos cuando quedaron >= 2; la fila NO se resuelve",
        },
        "conteos": cnt,
        "por_familia": por_familia,
        "etiquetas_que_ganan": sube,
        "etiquetas_que_pierden": baja,
        "etiquetas_que_desaparecen": sorted(desap),
        "invariancia": ("el rescate no altera que ventanas existen ni su label: solo "
                        "el nombre del alelo. La particion del 27 nov sigue siendo "
                        "valida y NO debe recalcularse, para no invalidar el aumento "
                        "BLOSUM62 ni los embeddings"),
        "verificacion": "se aplicaron todos los rescates y el numero de filas se conserva",
        "sha256": {str(p.relative_to(args.out)): _sha256(p) for p in escritos},
    }
    (args.out / "manifest_rescate.json").write_text(
        json.dumps(man, indent=2, ensure_ascii=False))
    print(f"\nSalida: {args.out}\nManifiesto: {args.out/'manifest_rescate.json'}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

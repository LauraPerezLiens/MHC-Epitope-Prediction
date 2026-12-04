#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
mark_centered_subset.py — Marca dentro de la deslizante qué filas son la centrada.

PARA QUE
--------
La variante deslizante **contiene** a la centrada, medido el 1 dic 2026 sobre las
dos salidas ya limpias de serotipos:

  - 2.467.563 de 2.477.109 fragmentos centrados estan en la deslizante (99,615 %)
  - **positivo centrado que la deslizante llame senuelo: 0, en las 11 familias**
  - senuelo centrado que la deslizante llama positivo: 83.957
  - ausentes: 5.950 por proteinas que cada limpieza retiro de forma distinta, y
    ~570 que son senuelos de proteinas **sin ningun positivo** (la centrada
    troceo como fondo proteinas cuyo epitopo no llego a colocarse; la deslizante
    no las procesa). El 0,02 %, y discutibles de por si.

El cero de positivos discrepantes es el resultado que lo permite: la geometria
encaja, sin off-by-one ni problemas con las ventanas desplazadas en los extremos
de la proteina.

Con esto, el brazo centrado deja de necesitar una cadena de datos propia y pasa
a ser **un filtro sobre la deslizante**, igual que los demas brazos de §0.16. Y
como `augment_blosum62.py --metodo repo` es determinista —una variante por
posicion, con el sustituto de mayor score BLOSUM62— las variantes de un
fragmento son las mismas secuencias venga de donde venga, de modo que los
embeddings y el aumento de la deslizante sirven tal cual.

LAS DOS COLUMNAS, Y POR QUE SON DOS
-----------------------------------
  `centrado`        la fila es uno de los fragmentos del generador centrado
  `centrado_label`  la etiqueta que le puso el generador centrado; -1 si no lo es

Se guarda la etiqueta vieja **a proposito**. Las dos formulaciones no etiquetan
igual: la centrada extirpaba epitopos por coordenadas de su proteina, asi que un
tramo que coincide en secuencia con un epitopo anotado en OTRA proteina se le
quedo como senuelo; la deslizante etiqueta por secuencia y lo coge. Son 83.957
filas, el 4,5 % de los senuelos centrados, concentradas en el raton de clase I
(H2-K 31.255 y H2-D 24.700, el 67 %), porque ahi los epitopos estan apinados en
pocas proteinas muy mapeadas.

Mi lectura es que **la deslizante tiene razon y esas 83.957 eran falsos
negativos** de la centrada, el mismo mecanismo que §0.20.2 corrigio en el
origen. Pero conservando `centrado_label` la decision no queda cerrada por el
formato: se puede entrenar el brazo centrado con una etiqueta o con la otra y
medir la diferencia, que es mas de lo que permitia tener las dos cadenas por
separado.

USO
---
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/data_download/mark_centered_subset.py \\
        --windows data/fragments_w25_deslizante_20261201_sinserotipo \\
        --centrado data/fragments_w25_centrado_20261201_sinserotipo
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
import pyarrow as pa
import pyarrow.parquet as pq


def _git_commit(repo: Path) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        h = r.stdout.strip()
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
    ap.add_argument("--windows", required=True, type=Path,
                    help="directorio de la variante deslizante (se modifica in situ)")
    ap.add_argument("--centrado", required=True, type=Path)
    ap.add_argument("--batch", type=int, default=500_000)
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]

    ventanas = sorted(args.windows.rglob("windows.parquet"))
    centrados = sorted(args.centrado.rglob("fragments.parquet"))
    if not ventanas or not centrados:
        print("ERROR: faltan windows.parquet o fragments.parquet", file=sys.stderr)
        return 2

    # El emparejamiento es por fichero, es decir por (especie, clase, familia):
    # la misma secuencia puede ser positiva en una familia y senuelo en otra, de
    # modo que una clave global confundiria familias.
    por_rel = {f.parent.relative_to(args.centrado): f for f in centrados}

    cnt = {"filas": 0, "marcadas": 0, "centrados": 0, "centrados_hallados": 0,
           "etiqueta_igual": 0, "centrado_0_deslizante_1": 0,
           "centrado_1_deslizante_0": 0}
    por_familia: dict[str, dict[str, int]] = {}
    escritos: list[Path] = []

    for wf in ventanas:
        rel = wf.parent.relative_to(args.windows)
        cf = por_rel.get(rel)
        if cf is None:
            print(f"  {rel}: sin centrada, se marca todo a False")
            claves: dict[str, int] = {}
        else:
            c = pd.read_parquet(cf, columns=["accession", "fragmento", "label"])
            claves = dict(zip(c.accession + "\t" + c.fragmento, c.label.astype(int)))
            cnt["centrados"] += len(c)

        tmp = wf.with_suffix(".parquet.tmp")
        pf = pq.ParquetFile(wf)
        writer = None
        hallados = 0
        for lote in pf.iter_batches(batch_size=args.batch):
            t = lote.to_pandas()
            k = t.accession + "\t" + t.fragmento
            cl = k.map(claves)
            t["centrado"] = cl.notna()
            t["centrado_label"] = cl.fillna(-1).astype("int8")
            n = int(t.centrado.sum())
            hallados += n
            cnt["filas"] += len(t)
            cnt["marcadas"] += n
            m = t[t.centrado]
            cnt["etiqueta_igual"] += int((m.label == m.centrado_label).sum())
            cnt["centrado_0_deslizante_1"] += int(((m.centrado_label == 0) &
                                                   (m.label == 1)).sum())
            cnt["centrado_1_deslizante_0"] += int(((m.centrado_label == 1) &
                                                   (m.label == 0)).sum())
            for fam, g in t.groupby("familia"):
                d = por_familia.setdefault(fam, {"filas": 0, "centradas": 0,
                                                 "discrepantes": 0})
                d["filas"] += len(g)
                d["centradas"] += int(g.centrado.sum())
                gm = g[g.centrado]
                d["discrepantes"] += int((gm.label != gm.centrado_label).sum())
            tabla = pa.Table.from_pandas(t, preserve_index=False)
            if writer is None:
                writer = pq.ParquetWriter(tmp, tabla.schema)
            writer.write_table(tabla)
        writer.close()
        tmp.replace(wf)
        escritos.append(wf)
        cnt["centrados_hallados"] += hallados
        print(f"  {rel}: {hallados:,} filas marcadas como centrado")

    # Un positivo centrado que la deslizante llame senuelo seria un fallo de
    # geometria, no una diferencia de criterio: se comprueba, no se asume.
    if cnt["centrado_1_deslizante_0"]:
        print(f"\nERROR: {cnt['centrado_1_deslizante_0']:,} positivos centrados "
              f"aparecen como senuelo en la deslizante", file=sys.stderr)
        return 3

    print(f"\nfilas de la deslizante            : {cnt['filas']:,}")
    print(f"marcadas como centrado            : {cnt['marcadas']:,}"
          f"  ({cnt['marcadas']/cnt['filas']*100:.2f} %)")
    print(f"fragmentos centrados de entrada   : {cnt['centrados']:,}")
    print(f"  hallados                        : {cnt['centrados_hallados']:,}"
          f"  ({cnt['centrados_hallados']/cnt['centrados']*100:.3f} %)")
    print(f"  ausentes                        : "
          f"{cnt['centrados']-cnt['centrados_hallados']:,}")
    print(f"etiqueta identica                 : {cnt['etiqueta_igual']:,}")
    print(f"  senuelo centrado -> positivo    : {cnt['centrado_0_deslizante_1']:,}")
    print(f"  positivo centrado -> senuelo    : {cnt['centrado_1_deslizante_0']:,}"
          f"   (tiene que ser 0)")

    man_p = args.windows / "manifest_centrado.json"
    man = {
        "generado_por": "data_pipeline/scripts/data_download/mark_centered_subset.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "deslizante": str(args.windows),
        "centrado": str(args.centrado),
        "columnas_anadidas": {
            "centrado": "la fila es uno de los fragmentos del generador centrado",
            "centrado_label": "etiqueta que le puso el generador centrado; -1 si no",
        },
        "emparejamiento": "por (especie, clase, familia) y (accession, fragmento)",
        "conteos": cnt,
        "por_familia": por_familia,
        "verificacion": "0 positivos centrados etiquetados como senuelo en la deslizante",
        "nota_etiquetas": ("las discrepancias van todas en la direccion senuelo -> "
                           "positivo: la centrada extirpaba epitopos por coordenadas "
                           "y se le quedaban como fondo tramos que coinciden en "
                           "secuencia con epitopos anotados en otras proteinas"),
        "sha256": {str(f.relative_to(args.windows)): _sha256(f) for f in escritos},
    }
    man_p.write_text(json.dumps(man, indent=2, ensure_ascii=False))
    print(f"\nManifiesto: {man_p}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

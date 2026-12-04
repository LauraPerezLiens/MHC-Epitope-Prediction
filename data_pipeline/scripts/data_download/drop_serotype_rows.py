#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
drop_serotype_rows.py — Saca de los fragmentos lo que no tiene alelo asignable.

PARA QUE
--------
Decision de Laura del 1 dic 2026: los serotipos quedan descartados (46 alelos,
24.781 filas, el 1,15 % del dataset), porque `HLA-A2` o `HLA-B15` no nombran una
molecula sino el grupo entero — 208 alelos y 208 pseudosecuencias distintas en
B15, con un peor par de 0,500 de identidad sobre las 34 posiciones. El motivo
completo esta en `reference/alleles/README.md`.

Descartarlos del censo de alelos no basta: hay que **quitar las filas que solo
existen por ellos**, o el entrenamiento recibira fragmentos positivos a los que
no se les puede poner pseudosecuencia.

LAS TRES REGLAS
---------------
1. **Positivo sin ningun alelo asignable -> se BORRA la fila.**
   No se reetiqueta como senuelo. Reetiquetar seria afirmar que ese peptido no
   se presenta, y lo que sabemos es lo contrario: se eluyo, solo que con el MHC
   tipado por serologia. Convertirlo en negativo fabricaria un falso negativo
   justo donde hay evidencia experimental positiva.

2. **Positivo con alelos mezclados -> se CONSERVA, limpiando la anotacion.**
   Los alelos sin pseudosecuencia salen de `alelo`/`alelos`, `n_alelos` se
   recalcula y `n_alelos_sin_pseudosec` deja constancia de cuantos se quitaron.

3. **Proteina cuyos positivos desaparecen TODOS -> se borra la proteina
   entera, senuelos incluidos.**
   Es la peticion explicita de Laura y tiene fundamento: esa proteina esta en el
   dataset unicamente porque aportaba un epitopo de serotipo. Sus senuelos son
   "el resto de la proteina", y su condicion de negativo descansa en una
   anotacion de epitopo que acabamos de retirar. Dejarlos seria quedarse con el
   fondo de una proteina cuya senal se ha borrado.
   La regla es **por (familia, accession)**: la misma proteina puede ser
   solo-serotipo en HLA-B y perfectamente valida en HLA-A.

LO QUE NO SE TOCA, Y ES DELIBERADO
----------------------------------
**Los epitopos de serotipo siguen extirpados del fondo.** `build_fragments.py`
construyo los senuelos quitando de la proteina TODOS los epitopos conocidos de
la familia, incluidos los de serotipo, y `epitope_classification.py` etiqueto
como positiva toda ventana que contuviera uno. Ese recorte **no se revierte**:
un epitopo de serotipo sigue siendo un epitopo: lo que no sabemos es de que
alelo. Devolver esas regiones al fondo las convertiria en falsos negativos, que
es el error contrario y mas caro en un problema positive-unlabeled.

Consecuencia que conviene declarar: tras esta limpieza el fondo sigue teniendo
huecos donde habia epitopos de serotipo. Es el precio de no inventar negativos.

LA PARTICION SE FILTRA, NO SE RECALCULA
---------------------------------------
Con `--splits` se escribe una copia de `splits.parquet` restringida a las claves
supervivientes, **sin volver a repartir**. Dos razones:

  - Quitar filas no puede crear fuga: si ninguna proteina ni ninguna secuencia
    cruzaba particiones antes, tampoco lo hace un subconjunto.
  - Recalcular SI seria peligroso ahora mismo: el aumento BLOSUM62 ya generado
    y los embeddings en curso se construyeron sobre TRAIN de la particion
    vigente. Un reparto nuevo podria mandar a VALIDATION o TEST la variante de
    un fragmento cuyo original quedo en TRAIN, que es fuga directa (§0.21.2).

Los ratios 80/10/10 se mueven unas centesimas y el manifiesto los registra.

LOS EMBEDDINGS NO SE INVALIDAN
------------------------------
Estan indexados por secuencia (`index.parquet`), no por posicion de fila, de
modo que quitar filas solo deja vectores sin usar. No hay que recalcular nada ni
parar la ejecucion en curso.

USO
---
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/data_download/drop_serotype_rows.py \\
        --fragments data/fragments_w25_centrado_20261127 \\
        --pseudosec reference/alleles/pseudosec_20261201/allele_pseudosequences.parquet \\
        --splits data/splits_w25_centrado_20261127/splits.parquet \\
        --out data/fragments_w25_centrado_20261201_sinserotipo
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

# Los dos generadores nombran su salida y su columna de alelos distinto.
ESQUEMAS = {"fragments.parquet": "alelo", "windows.parquet": "alelos"}

ESTADOS_SIN_PSEUDOSEC = ("no_nombra_una_molecula", "sin_entrada_en_tabla",
                         "alelo_nulo", "conflicto_en_tabla")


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
    ap.add_argument("--fragments", required=True, type=Path)
    ap.add_argument("--pseudosec", required=True, type=Path,
                    help="allele_pseudosequences.parquet de build_allele_pseudosequences.py")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--splits", type=Path, default=None,
                    help="splits.parquet a filtrar (no se recalcula el reparto)")
    ap.add_argument("--format", choices=("parquet", "csv", "both"), default="parquet")
    ap.add_argument("--batch", type=int, default=500_000)
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]

    # ---------------- alelos sin pseudosecuencia ----------------
    PS = pd.read_parquet(args.pseudosec)
    sin = PS[PS.estado.isin(ESTADOS_SIN_PSEUDOSEC)]
    NO = set(sin.alelo)
    # Clase II entera queda pendiente, no descartada: sus filas NO se tocan aqui.
    print(f"alelos sin pseudosecuencia asignable: {len(NO)}")
    print("  por estado: " + ", ".join(
        f"{k}={v}" for k, v in sin.estado.value_counts().items()))

    ficheros = []
    for nombre in ESQUEMAS:
        ficheros += sorted(args.fragments.rglob(nombre))
    if not ficheros:
        print(f"ERROR: ni fragments.parquet ni windows.parquet bajo {args.fragments}",
              file=sys.stderr)
        return 2
    nombres = {f.name for f in ficheros}
    if len(nombres) > 1:
        print(f"ERROR: la carpeta mezcla generadores: {nombres}", file=sys.stderr)
        return 2
    col = ESQUEMAS[ficheros[0].name]
    print(f"{len(ficheros)} ficheros de tipo {ficheros[0].name}, columna de alelos "
          f"`{col}`")

    def asignables(serie: pd.Series) -> tuple[pd.Series, pd.Series]:
        """Devuelve (alelos asignables unidos por ';', cuantos se quitaron)."""
        partes = serie.fillna("").str.split(";")
        ok = partes.apply(lambda xs: [x for x in xs if x and x not in NO])
        fuera = partes.apply(lambda xs: sum(1 for x in xs if x and x in NO))
        return ok.str.join(";"), fuera

    # ---------------- pasada 1: que proteinas se quedan sin positivos ----------
    con_pos: set[tuple[str, str]] = set()
    con_pos_vivo: set[tuple[str, str]] = set()
    for f in ficheros:
        t = pd.read_parquet(f, columns=["familia", "accession", "label", col])
        p = t[t.label == 1]
        if not len(p):
            continue
        ok, _ = asignables(p[col])
        claves = list(zip(p.familia, p.accession))
        con_pos.update(claves)
        con_pos_vivo.update(k for k, s in zip(claves, ok) if s)
    fuera_prot = con_pos - con_pos_vivo
    print(f"\nproteinas (familia, accession) con positivos: {len(con_pos):,}")
    print(f"  se quedan sin ningun positivo asignable    : {len(fuera_prot):,}"
          f"  -> se borran enteras, senuelos incluidos")

    # ---------------- pasada 2: filtrar y escribir ----------------
    args.out.mkdir(parents=True, exist_ok=True)
    cnt = {"filas_entrada": 0, "filas_salida": 0,
           "pos_entrada": 0, "pos_salida": 0, "neg_entrada": 0, "neg_salida": 0,
           "pos_borradas_sin_alelo": 0, "pos_con_anotacion_limpiada": 0,
           "filas_borradas_por_proteina": 0,
           "pos_borradas_por_proteina": 0, "neg_borradas_por_proteina": 0}
    por_familia: dict[str, dict[str, int]] = {}
    escritos: list[Path] = []
    # Se acumulan las claves BORRADAS, no las vivas, y la particion se filtra
    # por anti-join. Con 54,4 M de filas en la variante deslizante, guardar las
    # vivas serian varios GB de RAM; las borradas son cuatro ordenes menos.
    claves_muertas: list[pd.DataFrame] = []

    for f in ficheros:
        rel = f.relative_to(args.fragments)
        destino = args.out / rel
        destino.parent.mkdir(parents=True, exist_ok=True)
        pf = pq.ParquetFile(f)
        writer = None
        trozos_csv = []
        for lote in pf.iter_batches(batch_size=args.batch):
            t = lote.to_pandas()
            cnt["filas_entrada"] += len(t)
            cnt["pos_entrada"] += int((t.label == 1).sum())
            cnt["neg_entrada"] += int((t.label == 0).sum())

            # regla 3: proteina solo-serotipo, fuera completa
            de_prot = pd.Series(list(zip(t.familia, t.accession)),
                                index=t.index).isin(fuera_prot)
            cnt["filas_borradas_por_proteina"] += int(de_prot.sum())
            cnt["pos_borradas_por_proteina"] += int((de_prot & (t.label == 1)).sum())
            cnt["neg_borradas_por_proteina"] += int((de_prot & (t.label == 0)).sum())
            claves_muertas.append(t.loc[de_prot, ["familia", "accession",
                                                  "fragmento"]])
            t = t[~de_prot]

            # reglas 1 y 2: positivos sin alelo asignable fuera; el resto, limpio
            ok, fuera = asignables(t[col])
            es_pos = t.label == 1
            borrar = es_pos & (ok == "")
            cnt["pos_borradas_sin_alelo"] += int(borrar.sum())
            claves_muertas.append(t.loc[borrar, ["familia", "accession",
                                                 "fragmento"]])
            t = t[~borrar]
            ok, fuera = ok[t.index], fuera[t.index]
            cnt["pos_con_anotacion_limpiada"] += int(((t.label == 1) & (fuera > 0)).sum())
            t[col] = ok.where(t.label == 1, t[col])
            t["n_alelos_sin_pseudosec"] = fuera.where(t.label == 1, 0).astype("int32")
            if "n_alelos" in t.columns:
                recuento = ok.str.count(";").add(1).where(ok != "", 0)
                t["n_alelos"] = recuento.where(t.label == 1,
                                               t.n_alelos).astype("float64")

            cnt["filas_salida"] += len(t)
            cnt["pos_salida"] += int((t.label == 1).sum())
            cnt["neg_salida"] += int((t.label == 0).sum())
            for fam, g in t.groupby("familia"):
                d = por_familia.setdefault(fam, {"filas": 0, "positivas": 0})
                d["filas"] += len(g)
                d["positivas"] += int((g.label == 1).sum())

            if args.format in ("parquet", "both"):
                tabla = pa.Table.from_pandas(t, preserve_index=False)
                if writer is None:
                    writer = pq.ParquetWriter(destino, tabla.schema)
                writer.write_table(tabla)
            if args.format in ("csv", "both"):
                trozos_csv.append(t)
        if writer is not None:
            writer.close()
            escritos.append(destino)
        if args.format in ("csv", "both"):
            c = destino.with_suffix(".csv")
            pd.concat(trozos_csv, ignore_index=True).to_csv(c, index=False)
            escritos.append(c)
        print(f"  {rel}")

    pv_in = cnt["pos_entrada"] / cnt["filas_entrada"] * 100
    pv_out = cnt["pos_salida"] / cnt["filas_salida"] * 100
    print(f"\nfilas      {cnt['filas_entrada']:,} -> {cnt['filas_salida']:,}"
          f"  ({cnt['filas_entrada']-cnt['filas_salida']:,} fuera)")
    print(f"positivas  {cnt['pos_entrada']:,} -> {cnt['pos_salida']:,}")
    print(f"senuelos   {cnt['neg_entrada']:,} -> {cnt['neg_salida']:,}")
    print(f"prevalencia {pv_in:.2f} % -> {pv_out:.2f} %")
    print(f"  positivas borradas por no tener alelo asignable: "
          f"{cnt['pos_borradas_sin_alelo']:,}")
    print(f"  positivas conservadas limpiando la anotacion   : "
          f"{cnt['pos_con_anotacion_limpiada']:,}")
    print(f"  filas borradas por proteina solo-serotipo      : "
          f"{cnt['filas_borradas_por_proteina']:,}"
          f" ({cnt['pos_borradas_por_proteina']:,} pos, "
          f"{cnt['neg_borradas_por_proteina']:,} senuelos)")

    # ---------------- verificacion ----------------
    # Ninguna fila positiva puede quedar sin alelo asignable: es la razon de ser
    # del script, de modo que se comprueba sobre la SALIDA y no se da por hecho.
    malas = 0
    for f in sorted(args.out.rglob(ficheros[0].name)):
        t = pd.read_parquet(f, columns=["label", col])
        p = t[t.label == 1]
        ok, _ = asignables(p[col])
        malas += int((ok == "").sum())
    if malas:
        print(f"\nERROR: {malas:,} positivas en la salida siguen sin alelo asignable",
              file=sys.stderr)
        return 3
    print("verificado: 0 positivas sin alelo asignable en la salida")

    # ---------------- particion filtrada ----------------
    info_splits = None
    if args.splits:
        SP = pd.read_parquet(args.splits)
        muertas = pd.concat(claves_muertas, ignore_index=True).drop_duplicates()
        antes = SP.split.value_counts().to_dict()
        # Anti-join. `(familia, accession, fragmento)` es unica en los dos
        # generadores (0 duplicados, §0.20.9 ter), de modo que una clave borrada
        # no puede sobrevivir por otra fila. Si dejara de serlo, la comprobacion
        # de abajo contra `filas_salida` lo delataria.
        SP2 = SP.merge(muertas.assign(_muerta=1),
                       on=["familia", "accession", "fragmento"], how="left")
        SP2 = SP2[SP2._muerta.isna()].drop(columns="_muerta")
        p = args.out / "splits.parquet"
        SP2.to_parquet(p, index=False)
        escritos.append(p)
        despues = SP2.split.value_counts().to_dict()
        tot = len(SP2)
        if tot != cnt["filas_salida"]:
            print(f"\nERROR: la particion filtrada tiene {tot:,} claves y la salida "
                  f"{cnt['filas_salida']:,} filas; la clave no es unica",
                  file=sys.stderr)
            return 3
        print(f"\nparticion filtrada: {len(SP):,} -> {tot:,} claves")
        for k in sorted(despues):
            print(f"  {k:<5s} {despues[k]:>12,d}  {despues[k]/tot*100:6.2f} %"
                  f"   (antes {antes.get(k,0):,})")
        info_splits = {"origen": str(args.splits), "claves_antes": int(len(SP)),
                       "claves_despues": tot,
                       "reparto_antes": {k: int(v) for k, v in antes.items()},
                       "reparto_despues": {k: int(v) for k, v in despues.items()},
                       "nota": ("filtrada, NO recalculada: quitar filas no puede "
                                "crear fuga, y recalcular pondria en riesgo el "
                                "aumento BLOSUM62 ya generado sobre TRAIN")}

    man = {
        "generado_por": "data_pipeline/scripts/data_download/drop_serotype_rows.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "entrada": str(args.fragments),
        "pseudosecuencias": str(args.pseudosec),
        "alelos_sin_pseudosecuencia": sorted(NO),
        "estados_descartados": list(ESTADOS_SIN_PSEUDOSEC),
        "reglas": {
            "1": "positivo sin alelo asignable -> fila borrada, NUNCA reetiquetada a 0",
            "2": "positivo con alelos mezclados -> conservado, anotacion limpiada",
            "3": "proteina (familia, accession) sin ningun positivo asignable -> "
                 "borrada entera, senuelos incluidos",
            "no_revertido": "los epitopos de serotipo siguen extirpados del fondo; "
                            "devolverlos crearia falsos negativos",
        },
        "conteos": cnt,
        "prevalencia_entrada_pct": round(pv_in, 4),
        "prevalencia_salida_pct": round(pv_out, 4),
        "por_familia": por_familia,
        "proteinas_con_positivos": len(con_pos),
        "proteinas_solo_serotipo": len(fuera_prot),
        "verificacion": "0 positivas sin alelo asignable en la salida",
        "splits": info_splits,
        "nota_embeddings": ("los embeddings se indexan por secuencia, no por fila: "
                            "quitar filas solo deja vectores sin usar"),
        "sha256_salida": {str(f.relative_to(args.out)): _sha256(f) for f in escritos},
    }
    (args.out / "manifest.json").write_text(json.dumps(man, indent=2,
                                                       ensure_ascii=False))
    print(f"\nSalida: {args.out}\nManifiesto: {args.out/'manifest.json'}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
attach_allele_pseudosequence.py — El alelo en la entrada: una fila por (ventana, alelo).

PARA QUE
--------
Segundo paso de la prioridad §0.5.3 de CLAUDE.md. `build_allele_pseudosequences.py`
produce la tabla `alelo -> pseudosecuencia de 34 aa`; este script la **pega a las
ventanas** y, de paso, resuelve el problema de forma que hacia falta decidir: la
pseudosecuencia es por alelo, pero las filas del dataset son por ventana, y una
ventana positiva puede ser epitopo de varios alelos a la vez.

LA FORMA DE LA TABLA (decision de Laura, 1 dic 2026)
----------------------------------------------------
El modelo recibe **(fragmento, UN alelo) -> etiqueta**, de modo que:

  - **Positivos**: una fila por cada alelo al que la ventana esta anotada. El
    67,56 % tiene un solo alelo, el 16,78 % dos, y el maximo medido es 43.
  - **Senuelos**: **un** alelo, muestreado de su familia en proporcion a los
    positivos de ese alelo, con semilla fija (decision 1 del 30 nov). Es lo que
    hace NNAlign_MA/NetMHCpan con sus negativos aleatorios.

Lo que esto compra es justo el experimento: que `AIKLADFGLARAFGVPVRTYT` con la
pseudosecuencia de HLA-B sea positivo y con la de HLA-DP sea negativo **deja de
ser una contradiccion** (§0.13.2 midio 63.900) y pasa a ser especificidad
aprendible. No expandir obligaria a agregar las pseudosecuencias de los varios
alelos de una ventana, que es el promediado que el hallazgo Z desaconseja.

DOS COSAS QUE CONVIENE SABER ANTES DE REPORTAR TAMANOS
------------------------------------------------------
1. **Los embeddings NO se multiplican.** El fragmento es el mismo y solo cambia
   el canal del alelo, de modo que los ~805 GB de ProtT5 no crecen con la
   expansion. El cargador une por secuencia, como ya hace (§0.11.2).
2. **El peso en la perdida SI cambia**: un peptido presentado por 43 alelos pasa
   a ser 43 ejemplos. Es el mismo efecto que el hallazgo AB midio con los
   positivos duplicados, aqui asumido a proposito porque la promiscuidad es
   informacion, no ruido.

Y la prevalencia sube, porque se expanden los positivos y no los senuelos: del
15,63 % al 24,11 %. Se declara; no se corrige.

EL MUESTREO DE ALELO PARA LOS SENUELOS
--------------------------------------
Tres decisiones, las tres deliberadas:

  a) **Solo se muestrean alelos QUE TIENEN pseudosecuencia.** Asignar a un
     senuelo un alelo irresoluble obligaria a tirar el senuelo por un motivo que
     no tiene nada que ver con el senuelo.
  b) **El peso es el numero de ejemplos positivos de ese alelo YA EXPANDIDOS**, no
     el de ventanas ni el del export. Es la distribucion que el modelo ve.
  c) **La semilla se deriva por familia** con `zlib.crc32` del nombre, no con
     `hash()`, que en Python esta aleatorizado por proceso y daria una
     asignacion distinta en cada ejecucion. Asi el resultado es reproducible y
     no depende del orden en que se recorran las familias.

QUE SE FILTRA, Y QUE NO SE PIERDE
---------------------------------
Una fila positiva cuyo alelo no tiene pseudosecuencia **se cae, pero las demas
filas de esa misma ventana sobreviven**: la ventana entera solo se pierde si
ninguno de sus alelos es resoluble. Medido el 1 dic: 73 filas del export en 6
alelos, el 0,004 %.

La particion se **filtra, no se recalcula** (§0.14.4 y la decision del 1 dic):
recalcularla cambiaria las componentes conexas y romperia la correspondencia con
los embeddings y con la aumentacion ya generados. El script escribe una copia de
`splits.parquet` restringida a las claves que sobreviven, y **aborta si alguna
clave de la salida no esta en la particion**, que seria el fallo silencioso
grave: entrenar con filas sin particion asignada.

USO
---
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/data_download/attach_allele_pseudosequence.py \\
        --fragments data/fragments_w25_deslizante_20261201_final2 \\
        --pseudosec reference/alleles/pseudosec_20261201_ii/allele_pseudosequences.parquet \\
        --splits data/splits_w25_deslizante_20261201_final2/splits.parquet \\
        --out data/fragments_w25_deslizante_20261201_alelo \\
        --out-splits data/splits_w25_deslizante_20261201_alelo
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

# Lo que se arrastra de la ventana. `pos_score`, `n_epitopos`, `epitopo_offset` y
# `epitopo_long` se dejan fuera a proposito: describen UN epitopo y dejan de
# tener sentido unico cuando la fila se expande por alelo.
COLS_ENTRADA = ("especie", "clase", "familia", "accession", "fragmento",
                "frag_inicio", "frag_fin", "label", "alelos", "n_alelos",
                "epitopos", "pmids", "centrado", "centrado_label")

CLAVE = ["familia", "accession", "fragmento"]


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


def expande_familia(d: pd.DataFrame, ps: dict[str, str], nx: dict[str, int],
                    semilla: int, familia: str) -> tuple[pd.DataFrame, dict]:
    """Una fila por (ventana, alelo). Devuelve (tabla, informe)."""
    inf: dict = {"familia": familia, "ventanas": int(len(d))}

    pos = d[d.label == 1]
    neg = d[d.label == 0]
    inf["ventanas_positivas"] = int(len(pos))
    inf["ventanas_senuelo"] = int(len(neg))

    # ---------------- positivos: una fila por alelo anotado ----------------
    listas = pos.alelos.fillna("").str.split(";")
    veces = listas.map(len).to_numpy()
    P = pos.loc[pos.index.repeat(veces)].copy()
    P["alelo"] = [a for lst in listas for a in lst]
    inf["positivos_expandidos"] = int(len(P))

    tiene = P.alelo.isin(ps)
    perdidas = P.loc[~tiene]
    inf["positivos_sin_pseudosecuencia"] = int(len(perdidas))
    inf["alelos_sin_pseudosecuencia"] = (
        perdidas.alelo.value_counts().to_dict() if len(perdidas) else {})
    P = P.loc[tiene]
    # Una ventana se pierde entera solo si NINGUNO de sus alelos es resoluble.
    if len(perdidas):
        vivas = set(map(tuple, P[CLAVE].to_numpy()))
        muertas = {t for t in map(tuple, perdidas[CLAVE].to_numpy())
                   if t not in vivas}
        inf["ventanas_positivas_perdidas"] = len(muertas)
    else:
        inf["ventanas_positivas_perdidas"] = 0
    inf["positivos_finales"] = int(len(P))

    # ---------------- senuelos: un alelo muestreado ----------------
    peso = P.alelo.value_counts()
    if len(neg) and peso.empty:
        # Sin un solo positivo resoluble en la familia no hay distribucion de la
        # que muestrear, y poner un alelo arbitrario seria inventarse el dato.
        inf["error"] = ("familia sin ningun positivo con pseudosecuencia: no se "
                        "puede muestrear alelo para los senuelos")
        N = neg.iloc[0:0].copy()
        N["alelo"] = pd.Series(dtype="object")
    else:
        # crc32 del nombre de la familia: estable entre procesos, al contrario
        # que hash(), que Python aleatoriza por ejecucion.
        rng = np.random.default_rng([semilla, zlib.crc32(familia.encode())])
        alelos = peso.index.to_numpy()
        prob = (peso.to_numpy() / peso.sum()) if len(alelos) else None
        N = neg.copy()
        N["alelo"] = (rng.choice(alelos, size=len(N), p=prob)
                      if len(N) else pd.Series(dtype="object"))
        inf["senuelos_finales"] = int(len(N))
        inf["muestreo_top"] = {str(k): int(v) for k, v in
                               peso.head(5).items()}

    P["alelo_muestreado"] = False
    N["alelo_muestreado"] = True

    out = pd.concat([P, N], ignore_index=True)
    out["pseudosecuencia"] = out.alelo.map(ps)
    out["n_x"] = out.alelo.map(nx).astype("int8")
    # Orden estable y util: agrupa por proteina y recorre la secuencia.
    out = out.sort_values(["accession", "frag_inicio", "alelo"],
                          kind="stable").reset_index(drop=True)

    inf["filas"] = int(len(out))
    inf["positivas"] = int((out.label == 1).sum())
    inf["prevalencia"] = (round(float((out.label == 1).mean()) * 100, 4)
                          if len(out) else 0.0)
    return out, inf


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fragments", required=True, type=Path,
                    help="directorio de ventanas (windows.parquet por familia)")
    ap.add_argument("--pseudosec", required=True, type=Path,
                    help="allele_pseudosequences.parquet")
    ap.add_argument("--splits", type=Path,
                    help="splits.parquet a filtrar (no se recalcula)")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--out-splits", type=Path,
                    help="donde escribir la particion filtrada")
    ap.add_argument("--semilla", type=int, default=20261201)
    ap.add_argument("--format", choices=("parquet", "csv", "both"),
                    default="parquet",
                    help=("solo Parquet por omision (decision del 27 nov); el CSV "
                          "de 59 M de filas pesa dos ordenes de magnitud mas"))
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]

    # ---------------- tabla de pseudosecuencias ----------------
    T = pd.read_parquet(args.pseudosec)
    con = T[T.pseudosecuencia.notna()]
    PS = dict(zip(con.alelo, con.pseudosecuencia))
    NX = dict(zip(con.alelo, con.n_x.astype(int)))
    if any(len(v) != 34 for v in PS.values()):
        print("ERROR: hay pseudosecuencias que no miden 34 aa", file=sys.stderr)
        return 2
    print(f"pseudosecuencias: {len(PS)} alelos resueltos de {len(T)} "
          f"| sin resolver {len(T) - len(con)}")

    ficheros = sorted(args.fragments.rglob("windows.parquet"))
    if not ficheros:
        print(f"ERROR: ningun windows.parquet bajo {args.fragments}",
              file=sys.stderr)
        return 2

    informes, escritos = [], []
    claves_vivas: list[pd.DataFrame] = []
    args.out.mkdir(parents=True, exist_ok=True)

    for f in ficheros:
        especie, clase, familia = f.parts[-4], f.parts[-3], f.parts[-2]
        d = pq.read_table(f, columns=list(COLS_ENTRADA)).to_pandas()
        out, inf = expande_familia(d, PS, NX, args.semilla, familia)
        if "error" in inf:
            print(f"ERROR en {familia}: {inf['error']}", file=sys.stderr)
            return 3

        destino = args.out / especie / clase / familia
        destino.mkdir(parents=True, exist_ok=True)
        if args.format in ("parquet", "both"):
            p = destino / "windows_alelo.parquet"
            out.to_parquet(p, index=False)
            escritos.append(p)
        if args.format in ("csv", "both"):
            c = destino / "windows_alelo.csv"
            out.to_csv(c, index=False)
            escritos.append(c)

        claves_vivas.append(out[CLAVE].drop_duplicates())
        informes.append(inf)
        print(f"  {familia:8} {inf['ventanas']:>11,} ventanas -> "
              f"{inf['filas']:>11,} filas | prev {inf['prevalencia']:>6.2f} % | "
              f"perdidas {inf['positivos_sin_pseudosecuencia']}")

    tot_v = sum(i["ventanas"] for i in informes)
    tot_f = sum(i["filas"] for i in informes)
    tot_p = sum(i["positivas"] for i in informes)
    tot_x = sum(i["positivos_sin_pseudosecuencia"] for i in informes)
    print(f"\nTOTAL {tot_v:,} ventanas -> {tot_f:,} filas "
          f"({tot_f/tot_v:.3f}x) | positivas {tot_p:,} "
          f"| prevalencia {tot_p/tot_f*100:.2f} % | filas perdidas {tot_x}")

    # ---------------- la particion, filtrada y comprobada ----------------
    man_splits = None
    if args.splits:
        S = pd.read_parquet(args.splits)
        vivas = pd.concat(claves_vivas, ignore_index=True).drop_duplicates()
        antes = len(S)
        S2 = S.merge(vivas, on=CLAVE, how="inner")
        # La comprobacion que importa: ninguna clave de la salida puede quedarse
        # sin particion. Entrenar con filas sin split seria un fallo silencioso.
        if len(S2) != len(vivas):
            faltan = vivas.merge(S[CLAVE].drop_duplicates(), on=CLAVE,
                                 how="left", indicator=True)
            faltan = faltan[faltan._merge == "left_only"]
            print(f"\nERROR: {len(faltan):,} claves de la salida no estan en la "
                  f"particion {args.splits}", file=sys.stderr)
            print(faltan.head(10).to_string(), file=sys.stderr)
            return 3
        if args.out_splits:
            args.out_splits.mkdir(parents=True, exist_ok=True)
            ps_out = args.out_splits / "splits.parquet"
            S2.to_parquet(ps_out, index=False)
            escritos.append(ps_out)
        rep = S2.split.value_counts().to_dict()
        man_splits = {
            "entrada": str(args.splits),
            "sha256_entrada": _sha256(args.splits),
            "claves_antes": int(antes),
            "claves_despues": int(len(S2)),
            "claves_retiradas": int(antes - len(S2)),
            "por_split": {str(k): int(v) for k, v in rep.items()},
            "nota": ("se FILTRA, no se recalcula: recalcular cambiaria las "
                     "componentes conexas y rompería la correspondencia con los "
                     "embeddings y la aumentacion ya generados"),
        }
        print(f"\nparticion: {antes:,} -> {len(S2):,} claves "
              f"({antes - len(S2):,} retiradas) | {rep}")

    man = {
        "generado_por": "data_pipeline/scripts/data_download/attach_allele_pseudosequence.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "fragmentos": str(args.fragments),
        "pseudosecuencias": str(args.pseudosec),
        "sha256_pseudosecuencias": _sha256(args.pseudosec),
        "alelos_resueltos": len(PS),
        "semilla": args.semilla,
        "forma": {
            "positivos": "una fila por (ventana, alelo) anotado",
            "senuelos": ("un alelo muestreado de la familia, con probabilidad "
                         "proporcional a los ejemplos positivos YA EXPANDIDOS de "
                         "ese alelo, y solo entre alelos con pseudosecuencia"),
            "semilla_por_familia": "zlib.crc32(familia) junto a --semilla",
        },
        "totales": {
            "ventanas": tot_v,
            "filas": tot_f,
            "factor": round(tot_f / tot_v, 4),
            "positivas": tot_p,
            "prevalencia_pct": round(tot_p / tot_f * 100, 4),
            "filas_sin_pseudosecuencia": tot_x,
        },
        "por_familia": informes,
        "particion": man_splits,
        "sha256_salida": {str(f.relative_to(args.out if args.out in f.parents
                                            else f.parent)): _sha256(f)
                          for f in escritos},
    }
    (args.out / "manifest.json").write_text(
        json.dumps(man, indent=2, ensure_ascii=False))
    print(f"\nSalida: {args.out}\nManifiesto: {args.out/'manifest.json'}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

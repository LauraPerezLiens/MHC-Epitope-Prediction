#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
rescue_allele_from_typing.py — Resuelve el alelo con el tipaje HLA del donante.

EL HALLAZGO
-----------
El export limpio guarda 12 columnas de las 113 que da IEDB, y tres de las que se
quedaron fuera resuelven buena parte de las etiquetas que no nombran una
molecula:

  `host__mhc_types_present`         el tipaje HLA del donante o de la linea celular
  `antigen_presenting_cell__name`   la linea celular, que confirma el tipaje
  `mhc_restriction__evidence_code`  como se atribuyo el alelo; explica el problema

La etiqueta se queda en `HLA-DR` porque la eluicion se hizo con **anticuerpo
pan-DR** —LB3.1 en 117.209 filas, L243 en 43.295—, que reconoce la molecula DR
pero no el alelo. Es el hallazgo L de §0.6 en su forma extrema. **Pero el
donante SI esta tipado en el 54,7 % de esas filas**, y cuando el tipaje tiene un
solo alelo DR, el alelo del peptido eluido queda determinado.

LA REGLA, Y POR QUE NO ES UN PROXY
----------------------------------
Candidatos = alelos del tipaje del donante **compatibles con la etiqueta**. Si
queda **exactamente uno**, se asigna. No es elegir el alelo mas frecuente —eso
quedo descartado en `reference/alleles/README.md`—: es que **no hay otra
molecula que pudiera haber presentado ese peptido en esa celula.**

La interseccion es mas potente que cualquiera de las dos fuentes por separado:
una fila `HLA-A29` de un donante tipado `HLA-A*29:02;HLA-A*02:01` queda resuelta
aunque ni el serotipo ni el tipaje bastaran por si solos.

Confirmacion independiente: las dos lineas celulares dominantes de las filas
`HLA-DR` son **JESTHOM** (22.725 filas, DR1 homocigota) y **SCHU** (24.666,
DR15/DRB5), y sus recuentos coinciden casi fila a fila con los tipajes
`DRB1*01:01` (22.997) y `DRB1*15:01;DRB5*01:01` (24.711). Dos columnas distintas
del mismo fichero dicen lo mismo.

QUE PREGUNTA SE HACE EN CADA TIPO DE ETIQUETA
---------------------------------------------
  serotipo clase I   `HLA-A29`      un unico alelo del locus con ese primer campo
  familia clase II   `HLA-DR`       DR: un unico DRB (DRA*01:01 es invariante)
                     `HLA-DQ`/`DP`  un unico alfa Y un unico beta
  locus clase II     `HLA-DRB1`     un unico alelo de ese locus
  serotipo clase II  `HLA-DR1`      interseccion por primer campo
  cadena suelta      `DPB1*11:01`   la pareja alfa en el tipaje, unica

NO se tocan: las etiquetas que ya nombran una molecula (alelo de clase I, DRB
suelto, par alfa/beta completo) ni los haplotipos murinos. Los serotipos amplios
—`HLA-A9`, `B12`, `B62`, `DR2`, `DR5`, `DQ2`, `DQ8`, `DPw2`— **no se mapean por
primer campo**, porque su equivalente moderno esta en otro grupo (B62 es un
split de B15, B60 y B61 de B40, B12 se dividio en B44 y B45): salen como
`serotipo_sin_mapeo` y no se resuelven.

LO QUE NO SE HACE, Y ES LA FRONTERA
-----------------------------------
Las filas con **dos** candidatos NO se resuelven. Se emiten aparte, con los dos
candidatos, para un brazo declarado. Son 52.159, y casi todas tienen una
estructura muy concreta: `DRB1*15:01;DRB5*01:01`, `DRB1*04:01;DRB4*01:03`… es
decir **un DRB1 y un DRB3/4/5**, que se expresan entre 3 y 10 veces menos. Dar
por hecho el DRB1 seria el proxy por frecuencia que ya descartamos, y ademas lo
aprenderia el modelo como sesgo de laboratorio: esas filas vienen de 45 `pmid`.

USO
---
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/data_download/rescue_allele_from_typing.py \\
        --raw data/data_raw_full_20261126 \\
        --clean data/data_raw_full_20261126_clean \\
        --out reference/alleles/allele_rescue_20261201
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

COLS = ["assay_id", "mhc_restriction__name", "mhc_restriction__evidence_code",
        "epitope__object_type", "epitope__species",
        "assay__qualitative_measurement",
        "epitope__starting_position", "epitope__ending_position",
        "host__mhc_types_present", "antigen_presenting_cell__name"]

RX_AL = re.compile(r"^(HLA-[A-Z]+\d?)\*(\d+):(\d+)[NLSCAQ]?$")
# El par va con el segundo locus abreviado: `HLA-DPA1*01:03/DPB1*04:01`.
RX_PAR = re.compile(r"^HLA-D[QPR]A1?\*\d+:\d+(?:\s+\S+\s+mutant)?/D[QPR]B1?\*\d+:\d+")
# Serotipos cuyo equivalente moderno NO es su primer campo.
SIN_MAPEO = {"HLA-A9", "HLA-A19", "HLA-B12", "HLA-B60", "HLA-B61", "HLA-B62",
             "HLA-B63", "HLA-B70", "HLA-B75", "HLA-B76", "HLA-B77"}
DR_AMPLIO = {2, 5, 6, 9, 10, 14, 17, 18}
DRB_SUPL = {51: "HLA-DRB5", 52: "HLA-DRB3", 53: "HLA-DRB4"}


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


def clasifica(etiqueta: str):
    """-> (tipo, locus, campo1) para una etiqueta que NO nombra una molecula.

    Devuelve None cuando la etiqueta ya vale y no hay nada que rescatar.
    """
    e = (etiqueta or "").strip()
    if not e or "mutant" in e.lower():
        return None
    if RX_PAR.match(e):
        return None                                   # par alfa/beta completo
    m = RX_AL.fullmatch(e)
    if m:
        loc, c1, _ = m.groups()
        if loc in ("HLA-A", "HLA-B", "HLA-C", "HLA-E", "HLA-F", "HLA-G"):
            return None                               # alelo de clase I
        if loc.startswith("HLA-DR"):
            return None                               # DRB suelto: DRA invariante
        return ("cadena_suelta", loc, None)           # DQ/DP: falta la pareja
    if e in SIN_MAPEO:
        return ("serotipo_sin_mapeo", None, None)
    m = re.fullmatch(r"HLA-([ABC])(\d+)", e)
    if m:
        return ("serotipo_I", f"HLA-{m.group(1)}", m.group(2).zfill(2))
    m = re.fullmatch(r"HLA-Cw(\d+)", e)
    if m:
        return ("serotipo_I", "HLA-C", m.group(1).zfill(2))
    if e in ("HLA-DR", "HLA-DQ", "HLA-DP"):
        return ("familia_II", e, None)
    m = re.fullmatch(r"HLA-(D[RQP][AB]\d?)", e)
    if m:
        return ("locus_II", f"HLA-{m.group(1)}", None)
    m = re.fullmatch(r"HLA-DR(\d+)", e)
    if m:
        n = int(m.group(1))
        if n in DRB_SUPL:
            return ("locus_II", DRB_SUPL[n], None)
        if n in DR_AMPLIO:
            return ("serotipo_sin_mapeo", None, None)
        return ("serotipo_II", "HLA-DRB1", f"{n:02d}")
    if re.fullmatch(r"HLA-DQ\d+", e) or re.fullmatch(r"HLA-DPw\d+", e):
        return ("serotipo_sin_mapeo", None, None)
    if re.fullmatch(r"H2-[A-Za-z0-9]+", e):
        return None                                   # haplotipo murino
    return ("otro", None, None)


def tipados(s) -> list[str]:
    if not isinstance(s, str):
        return []
    return sorted({x.strip() for x in s.split(";") if RX_AL.fullmatch(x.strip())})


def candidatos(tipo, locus, c1, xs) -> list[str]:
    """Alelos del tipaje compatibles con la etiqueta. Lista vacia = sin tipaje util."""
    if tipo in ("serotipo_sin_mapeo", "otro") or locus is None:
        return []
    if tipo == "familia_II" and locus in ("HLA-DQ", "HLA-DP"):
        sub = locus[4:6]
        a = [x for x in xs if x.startswith(f"HLA-{sub}A1*")]
        b = [x for x in xs if x.startswith(f"HLA-{sub}B1*")]
        if len(a) == 1 and len(b) == 1:
            return [f"{a[0]}/{b[0].replace('HLA-', '')}"]
        # Varias combinaciones posibles: se devuelven todas para contarlas ambiguas.
        return [f"{x}/{y.replace('HLA-', '')}" for x in a for y in b] or []
    if tipo == "cadena_suelta":
        sub = locus[4:6]
        otro = "B1" if "A1" in locus else "A1"
        return [x for x in xs if x.startswith(f"HLA-{sub}{otro}*")]
    out = []
    for x in xs:
        m = RX_AL.fullmatch(x)
        loc, cc, _ = m.groups()
        if locus == "HLA-DR":
            ok = loc.startswith("HLA-DRB")
        elif locus in ("HLA-DQ", "HLA-DP"):
            ok = loc.startswith(locus)
        else:
            ok = loc == locus
        if ok and (c1 is None or cc == c1):
            out.append(x)
    return sorted(set(out))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True, type=Path)
    ap.add_argument("--clean", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--format", choices=("parquet", "csv", "both"), default="both",
                    help="aqui `both` por omision: son decenas de miles de filas y "
                         "la tabla esta para revisarla a ojo")
    args = ap.parse_args()
    repo = Path(__file__).resolve().parents[3]

    # Universo vigente: el export limpio manda. Solo se rescatan filas que
    # sobrevivieron a sus tres filtros y al de coordenadas.
    vivos = pd.concat([pd.read_parquet(p, columns=["assay_id"])
                       for p in sorted(args.clean.rglob("mhc_export_full_slim.parquet"))],
                      ignore_index=True)
    # El Parquet limpio guarda `assay_id` como cadena y el CSV crudo como entero:
    # sin normalizar, el `isin` no empareja ni una fila y el rescate sale vacio.
    VIVOS = set(vivos.assay_id.astype(str))
    print(f"export limpio: {len(VIVOS):,} assay_id")

    ficheros = sorted(args.raw.rglob("mhc_export_full.csv"))
    if not ficheros:
        print(f"ERROR: ningun mhc_export_full.csv bajo {args.raw}", file=sys.stderr)
        return 2

    partes, informe = [], []
    for f in ficheros:
        especie, clase, familia = f.parts[-4], f.parts[-3], f.parts[-2]
        d = pd.read_csv(f, usecols=COLS, low_memory=False)
        d["assay_id"] = d.assay_id.astype(str)
        d = d[d.assay_id.isin(VIVOS)]
        tot = len(d)
        cl = d.mhc_restriction__name.map(clasifica)
        mal = d[cl.notna()].copy()
        if not len(mal):
            print(f"{familia:8s} {tot:9,d} filas | nada que rescatar")
            informe.append(dict(familia=familia, filas=tot, etiqueta_mala=0,
                                resueltas=0, ambiguas=0, sin_tipaje=0,
                                sin_mapeo=0))
            continue
        cc = [c for c in cl if c is not None]
        mal["tipo"] = [c[0] for c in cc]
        mal["locus"] = [c[1] for c in cc]
        mal["campo1"] = [c[2] for c in cc]
        cand = [candidatos(t, l, c, tipados(s)) for t, l, c, s
                in zip(mal.tipo, mal.locus, mal.campo1, mal.host__mhc_types_present)]
        mal["candidatos"] = [";".join(c) for c in cand]
        mal["n_candidatos"] = [len(c) for c in cand]
        mal["alelo_rescatado"] = [c[0] if len(c) == 1 else None for c in cand]
        mal["especie"] = especie
        mal["clase"] = clase
        mal["familia"] = familia
        r = int(mal.alelo_rescatado.notna().sum())
        amb = int((mal.n_candidatos >= 2).sum())
        sm = int((mal.tipo == "serotipo_sin_mapeo").sum())
        st = int((mal.n_candidatos == 0).sum()) - sm
        print(f"{familia:8s} {tot:9,d} filas | etiqueta mala {len(mal):8,d} "
              f"({len(mal)/tot*100:5.2f} %) -> RESCATADAS {r:7,d} | ambiguas {amb:7,d} "
              f"| sin tipaje util {st:7,d} | serotipo sin mapeo {sm:6,d}")
        if r:
            v = mal.alelo_rescatado.value_counts()
            print("          " + ", ".join(f"{k} [{n:,}]" for k, n in v.head(8).items()))
        partes.append(mal[["assay_id", "especie", "clase", "familia",
                           "mhc_restriction__name", "tipo", "n_candidatos",
                           "candidatos", "alelo_rescatado",
                           "mhc_restriction__evidence_code",
                           "antigen_presenting_cell__name",
                           "host__mhc_types_present"]])
        informe.append(dict(familia=familia, filas=tot, etiqueta_mala=len(mal),
                            resueltas=r, ambiguas=amb, sin_tipaje=st, sin_mapeo=sm))
        del d, mal

    if not partes:
        print("\nNada que rescatar en ninguna familia.", file=sys.stderr)
        return 0
    T = pd.concat(partes, ignore_index=True)
    T = T.rename(columns={"mhc_restriction__name": "etiqueta_iedb",
                          "mhc_restriction__evidence_code": "evidencia",
                          "antigen_presenting_cell__name": "linea_celular",
                          "host__mhc_types_present": "tipaje_donante"})
    T["alelo_origen"] = T.alelo_rescatado.where(T.alelo_rescatado.isna(), "tipaje_donante")

    # --- verificaciones ---
    fallos = []
    if T.assay_id.duplicated().any():
        fallos.append("assay_id duplicado en la tabla de rescate")
    r = T[T.alelo_rescatado.notna()]
    if (r.n_candidatos != 1).any():
        fallos.append("hay un rescate con un numero de candidatos distinto de 1")
    if not r.candidatos.eq(r.alelo_rescatado).all():
        fallos.append("el alelo rescatado no coincide con el unico candidato")
    if fallos:
        print("\nERROR de verificacion:", file=sys.stderr)
        for x in fallos:
            print(f"  {x}", file=sys.stderr)
        return 3

    R = pd.DataFrame(informe)
    tot_vivos = len(VIVOS)
    print("\n=== TOTALES ===")
    print(R.to_string(index=False))
    print(f"\netiquetas que no nombran una molecula: {int(R.etiqueta_mala.sum()):,}")
    print(f"RESCATADAS sin ambiguedad            : {int(R.resueltas.sum()):,}"
          f"  ({R.resueltas.sum()/tot_vivos*100:.2f} % del dataset)")
    print(f"ambiguas (>=2 candidatos)            : {int(R.ambiguas.sum()):,}")
    print(f"sin tipaje utilizable                : {int(R.sin_tipaje.sum()):,}")
    print(f"serotipos sin mapeo por primer campo : {int(R.sin_mapeo.sum()):,}")

    args.out.mkdir(parents=True, exist_ok=True)
    escritos = []
    if args.format in ("parquet", "both"):
        p = args.out / "allele_rescue.parquet"
        T.to_parquet(p, index=False); escritos.append(p)
    if args.format in ("csv", "both"):
        p = args.out / "allele_rescue.csv"
        T.to_csv(p, index=False); escritos.append(p)

    man = {
        "generado_por": "data_pipeline/scripts/data_download/rescue_allele_from_typing.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "raw": str(args.raw), "clean": str(args.clean),
        "columnas_recuperadas": ["host__mhc_types_present",
                                 "antigen_presenting_cell__name",
                                 "mhc_restriction__evidence_code"],
        "regla": ("candidatos = alelos del tipaje del donante compatibles con la "
                  "etiqueta; se asigna solo si queda EXACTAMENTE uno"),
        "no_se_hace": ("las filas con dos candidatos no se resuelven; se emiten con "
                       "sus candidatos para un brazo declarado"),
        "por_familia": R.to_dict(orient="records"),
        "totales": {
            "dataset": tot_vivos,
            "etiqueta_mala": int(R.etiqueta_mala.sum()),
            "rescatadas": int(R.resueltas.sum()),
            "ambiguas": int(R.ambiguas.sum()),
            "sin_tipaje": int(R.sin_tipaje.sum()),
            "serotipo_sin_mapeo": int(R.sin_mapeo.sum()),
        },
        "evidencia_de_las_rescatadas": r.evidencia.value_counts().to_dict(),
        "lineas_celulares_de_las_rescatadas": r.linea_celular.value_counts().head(10).to_dict(),
        "verificacion": "assay_id unico; todo rescate tiene exactamente un candidato",
        "sha256": {p.name: _sha256(p) for p in escritos},
    }
    (args.out / "manifest.json").write_text(json.dumps(man, indent=2, ensure_ascii=False,
                                                       default=str))
    print("\nSalida: " + ", ".join(str(p) for p in escritos))
    print(f"Manifiesto: {args.out/'manifest.json'}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

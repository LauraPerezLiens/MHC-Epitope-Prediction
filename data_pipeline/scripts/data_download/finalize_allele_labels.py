#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
finalize_allele_labels.py — Asignacion MAXIMA de alelo, y eliminacion de lo que
no se puede usar.

PARA QUE
--------
Tras el rescate por tipaje del donante (`rescue_allele_from_typing.py` +
`apply_allele_rescue.py`) quedaban 158.121 filas de HLA-DR, 21.812 de serotipos
de clase I y un surtido de cadenas sueltas y familias desnudas cuya etiqueta
**no nombra una molecula**, y a las que por tanto no se les puede poner
pseudosecuencia. Este script agota las vias de asignacion que tienen fundamento
y **borra el resto**, de modo que a partir de aqui todas las filas del export
nombran una molecula concreta.

El orden importa: cada fila la resuelve la PRIMERA regla que puede, y la columna
`alelo_origen` deja constancia de cual fue, para poder rehacer cualquier analisis
excluyendo las reglas que a uno no le convenzan.

LAS SIETE REGLAS, EN ORDEN DE PRECEDENCIA
-----------------------------------------
R0 `normalizacion_dra`  — EXACTA.
    `HLA-DRA*01:01/DRB1*01:01` y `HLA-DRB1*01:01` son **la misma molecula**: la
    cadena alfa de DR es practicamente monomorfica (todo el mundo expresa
    DRA*01:01 y sus variantes no cambian el surco), de modo que la molecula DR
    queda determinada solo por la cadena beta. Se normaliza al nombre de la
    beta, lo que **fusiona etiquetas** que hasta ahora se contaban aparte.
    Corolario que conviene tener presente: `HLA-DRB1*xx:yy` a secas ya es una
    molecula completa, al contrario que `HLA-DPB1*xx:yy`, donde la alfa SI es
    polimorfica y falta de verdad.

R1 `iedb` — la etiqueta ya nombra una molecula. No se toca.

R2 `tipaje_donante` — ya aplicada aguas arriba: el tipaje del donante dejaba un
    unico candidato compatible con la etiqueta.

R3 `dominancia_drb1` — el conjunto de candidatos es 1 x DRB1 + 1 x DRB3/4/5.
    Se asigna el DRB1, porque DRB1 se expresa sustancialmente mas que los loci
    secundarios DRB3/DRB4/DRB5, que ademas solo estan presentes en algunos
    haplotipos.
    🔴 **Excepcion deliberada: el par `DRB1*15:01` + `DRB5*01:01` NO se
    resuelve.** Es el haplotipo DR15, el unico en el que DRB5*01:01 se expresa
    a nivel comparable al DRB1, de modo que la regla no se sostiene justo donde
    hay mas datos (24.711 filas). Asignarlas al DRB1 contaminaria a la vez
    `DRB1*15:01` y `DRB5*01:01`, que ya tiene 7.315 peptidos propios.

R4 `estudio_curado` — tabla `reference/alleles/study_resolution.csv`, con la
    fuente externa citada fila a fila (IPD-IMGT/HLA, Cellosaurus, o el titulo
    del propio articulo). Es la unica regla que depende de curacion manual, y
    por eso vive en un fichero versionado y no en el codigo.

R5 `ld_cadena_suelta` — la etiqueta nombra UNA cadena de DP o DQ. Se completa
    la que falta con el emparejamiento observado **en nuestros propios pares
    completos**, y solo si ese emparejamiento domina por encima del umbral.
    ⚠️ Es desequilibrio de ligamiento a nivel de poblacion y puede fallar en un
    donante concreto: medido, C1R tiene DPA1*02:01 con DPB1*04:01, mientras que
    en la poblacion DPB1*04:01 va con DPA1*01:03 el 99,7 % de las veces. Por eso
    esta regla se aplica solo cuando NO hay tipaje del donante.

R6 `serotipo` — un serotipo (`HLA-A2`, `HLA-DR1`, `HLA-Cw4`) nombra un grupo de
    alelos, no una molecula. Se asigna solo si, entre los alelos de ese primer
    campo **observados en nuestro dataset**, hay uno solo (asignacion exacta) o
    uno domina por encima del umbral.
    Medido: contra la tabla completa de pseudosecuencias los serotipos son
    inservibles (HLA-A2 cubre 760 alelos con 199 pseudosecuencias distintas);
    restringido a lo observado, 8 serotipos de clase I quedan EXACTOS y otros 9
    pasan del 95 %.

R7 — lo que ninguna regla resuelve **se borra**. Son conjuntos de >=3 candidatos
    (estudios multidonante agrupados), heterocigotos 2 x DRB1, familias desnudas
    sin tipaje, y los serotipos ambiguos.

POR QUE BORRAR Y NO DEJARLAS CON ETIQUETA DE FAMILIA
----------------------------------------------------
Porque el objetivo es meter el alelo en la entrada (§0.5.3), y una fila sin
molecula no tiene pseudosecuencia que poner. Dejarla dentro obliga a inventar un
vector o a entrenar con la etiqueta de familia, que es exactamente el colapso
familia->alelo que §0.6 identifico como la causa del 93,53 % de positivos que
aparecen tambien como negativos. Y hay una razon mas, menos obvia: en el
generador de ventanas la etiqueta es **por secuencia** (§0.20.2), de modo que un
peptido que figure como epitopo de la familia marca como positivas todas las
ventanas que lo contengan, en todas las proteinas. Un positivo sin alelo no es
una fila que se pueda ignorar al entrenar: contamina la etiqueta de las ventanas.

Las filas borradas **no se pierden**: siguen en la descarga cruda y en el export
rescatado, y el informe de este script dice cuantas y por que, de modo que la
decision es reversible.

USO
---
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/data_download/finalize_allele_labels.py \\
        --clean data/data_raw_full_20261201_clean_rescatado \\
        --curado reference/alleles/study_resolution.csv \\
        --out data/data_raw_full_20261201_clean_final \\
        --informe reports/audits/final_allele_assignment_20261201 \\
        --umbral-dominante 0.95
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

RX_DRA_PAR = re.compile(r"^HLA-DRA\*[\d:]+/(DRB[1345]\*[\d:]+[A-Z]?)$")
RX_DRB_SOLO = re.compile(r"^HLA-DRB[1345]\*\d+:\d+[A-Z]?$")
RX_PAR_DPDQ = re.compile(r"^HLA-(D[QP])A1\*([\d:]+)/(D[QP])B1\*([\d:]+)$")
RX_CADENA_DPDQ = re.compile(r"^HLA-(D[QP])([AB])1\*(\d+:\d+)$")
RX_ALELO_CI = re.compile(r"^HLA-([ABC])\*(\d{2}):(\d{2,3})[A-Z]?$")
RX_SEROT_CI = re.compile(r"^HLA-(Cw|[ABC])(\d+)$")
RX_SEROT_CII = re.compile(r"^HLA-(D[RQP])(\d+)$")
RX_H2 = re.compile(r"^H2-[A-Z]{1,2}[a-z0-9]+$")
# Serotipos de clase II que son un split y por tanto NO tienen primer campo
# unico: DR2 se reparte entre DRB1*15 y *16, DR5 entre *11 y *12, DR52/DR53 son
# los loci DRB3 y DRB4 enteros, DQ2 abarca DQB1*02:01 y *02:02.
SEROT_CII_SPLIT = {"HLA-DR2", "HLA-DR5", "HLA-DR6", "HLA-DR52", "HLA-DR53",
                   "HLA-DQ1", "HLA-DQ2", "HLA-DQ3", "HLA-DQ4"}
# Serotipos de clase II cuyo primer campo si es unico, con el locus al que van.
SEROT_CII_CAMPO = {"HLA-DR1": ("DRB1", "01"), "HLA-DR3": ("DRB1", "03"),
                   "HLA-DR4": ("DRB1", "04"), "HLA-DR7": ("DRB1", "07"),
                   "HLA-DR8": ("DRB1", "08"), "HLA-DR9": ("DRB1", "09"),
                   "HLA-DR10": ("DRB1", "10"), "HLA-DR11": ("DRB1", "11"),
                   "HLA-DR12": ("DRB1", "12"), "HLA-DR13": ("DRB1", "13"),
                   "HLA-DR14": ("DRB1", "14"), "HLA-DR15": ("DRB1", "15"),
                   "HLA-DR16": ("DRB1", "16"),
                   # DR17 y DR18 son los splits de DR3, los dos DRB1*03
                   "HLA-DR17": ("DRB1", "03"), "HLA-DR18": ("DRB1", "03"),
                   "HLA-DQ7": ("DQB1", "03"), "HLA-DQ8": ("DQB1", "03"),
                   "HLA-DQ9": ("DQB1", "03")}
# El par DR15: DRB5*01:01 se expresa a nivel comparable al DRB1 y la regla de
# dominancia no se sostiene. Ver el docstring, R3.
PAR_DR15 = "HLA-DRB1*15:01;HLA-DRB5*01:01"


def git_commit(repo: Path) -> str | None:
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


def normaliza_dra(a: str) -> str:
    """R0: la alfa de DR es monomorfica, luego la beta nombra la molecula."""
    m = RX_DRA_PAR.match(a)
    return "HLA-" + m.group(1) if m else a


def nombra_molecula(a: str) -> bool:
    """Una etiqueta que identifica una sola molecula de MHC.

    Para DR basta la beta (R0). Para DP y DQ hacen falta las dos cadenas,
    porque ahi la alfa tambien es polimorfica. En raton el haplotipo (H2-Kb,
    H2-IAb) ya es la molecula.
    """
    if RX_DRB_SOLO.match(a) or RX_PAR_DPDQ.match(a) or RX_ALELO_CI.match(a):
        return True
    if RX_H2.match(a):
        return True
    if "mutant" in a:
        return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True, type=Path)
    ap.add_argument("--curado", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--informe", required=True, type=Path)
    ap.add_argument("--umbral-dominante", type=float, default=0.95)
    ap.add_argument("--format", choices=["parquet", "csv", "both"], default="parquet")
    args = ap.parse_args()
    repo = Path(__file__).resolve().parents[3]
    U = args.umbral_dominante

    ficheros = sorted(args.clean.rglob("mhc_export_full_slim.parquet"))
    if not ficheros:
        print(f"ERROR: no hay mhc_export_full_slim.parquet bajo {args.clean}",
              file=sys.stderr)
        return 2

    # ---------- pasada 1: inventario para las reglas que dependen de los datos
    # R5 necesita el emparejamiento alfa/beta observado; R6 necesita saber que
    # alelos de cada primer campo existen de verdad y con cuantos peptidos.
    print("=== pasada 1: inventario")
    pept_por_alelo: Counter = Counter()
    pares: dict[tuple[str, str, str], Counter] = defaultdict(Counter)
    tablas = {}
    for f in ficheros:
        fam = f.parts[-2]
        d = pd.read_parquet(f)
        d["al0"] = d.mhc_restriction__name.astype(str).str.strip().map(normaliza_dra)
        tablas[f] = d
        for a, n in d.groupby("al0").epitope__name.nunique().items():
            pept_por_alelo[a] += int(n)
        for a in d.al0.unique():
            m = RX_PAR_DPDQ.match(a)
            if m:
                loc, alfa, _, beta = m.groups()
                n = int((d.al0 == a).sum())
                pares[(loc, "B", beta)][alfa] += n
                pares[(loc, "A", alfa)][beta] += n

    # --- R5: beta suelta -> alfa (y viceversa), si domina
    completa_cadena = {}
    for (loc, lado, val), c in pares.items():
        tot = sum(c.values())
        otro, n = c.most_common(1)[0]
        if tot >= 30 and n / tot >= U:
            completa_cadena[(loc, lado, val)] = (otro, n / tot, tot)

    # --- R6: serotipo -> alelo, si es unico o domina
    grupos_ci: dict[tuple[str, str], Counter] = defaultdict(Counter)
    grupos_cii: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for a, n in pept_por_alelo.items():
        if n <= 0:
            continue
        m = RX_ALELO_CI.match(a)
        if m:
            grupos_ci[(m.group(1), m.group(2))][a] += n
        m = RX_DRB_SOLO.match(a)
        if m:
            loc, campo = a[4:].split("*")[0], a.split("*")[1].split(":")[0]
            grupos_cii[(loc, campo)][a] += n
        m = RX_PAR_DPDQ.match(a)
        if m:
            loc, _, _, beta = m.groups()
            grupos_cii[(loc + "B1", beta.split(":")[0])][a] += n

    def resuelve_serotipo(a: str):
        m = RX_SEROT_CI.match(a)
        if m:
            loc = "C" if m.group(1) == "Cw" else m.group(1)
            c = grupos_ci.get((loc, m.group(2).zfill(2)), Counter())
        elif a in SEROT_CII_SPLIT:
            return None
        elif a in SEROT_CII_CAMPO:
            loc, campo = SEROT_CII_CAMPO[a]
            c = grupos_cii.get((loc, campo.zfill(2)), Counter())
        else:
            return None
        if not c:
            return None
        tot = sum(c.values())
        al, n = c.most_common(1)[0]
        if len(c) == 1:
            return al, "exacto", 1.0
        if n / tot >= U:
            return al, "dominante", n / tot
        return None

    # --- R4: tabla curada
    CUR = pd.read_csv(args.curado, dtype=str)
    curado = {(str(r.pmid).split(".")[0], r.familia, r.etiqueta_entrada): r.alelo_salida
              for r in CUR.itertuples()}
    print(f"  reglas listas: R4 {len(curado)} entradas curadas, "
          f"R5 {len(completa_cadena)} cadenas completables, "
          f"umbral dominancia {U:.0%}")

    # ---------- pasada 2: asignar y filtrar
    print("\n=== pasada 2: asignacion")
    motivos: Counter = Counter()
    borrados: Counter = Counter()
    detalle = []
    args.out.mkdir(parents=True, exist_ok=True)
    tot_in = tot_out = 0

    # La resolucion depende solo de (pmid, etiqueta, candidatos, origen previo),
    # y de esas combinaciones hay unos pocos miles para 2,15 M de filas. Se
    # resuelve una vez por combinacion y se reparte con un merge.
    # (La primera version decidia fila a fila en un bucle de Python: ademas de
    #  lento era CUADRATICO, porque reconstruia la Serie de etiquetas completa en
    #  cada iteracion para comparar con la normalizada. 43 min sin acabar.)
    def resuelve(fam: str, pmid: str, cruda: str, a: str, c: str, o: str):
        if nombra_molecula(a):
            if a != cruda:
                return a, "normalizacion_dra"
            return a, ("tipaje_donante" if o == "tipaje_donante" else "iedb")
        if (pmid, fam, a) in curado:
            return curado[(pmid, fam, a)], "estudio_curado"
        if c and c != PAR_DR15:
            partes = c.split(";")
            b1 = [x for x in partes if x.startswith("HLA-DRB1*")]
            sec = [x for x in partes if re.match(r"^HLA-DRB[345]\*", x)]
            if len(partes) == 2 and len(b1) == 1 and len(sec) == 1:
                return b1[0], "dominancia_drb1"
        m = RX_CADENA_DPDQ.match(a)
        if m and not c:
            r = completa_cadena.get((m.group(1), m.group(2), m.group(3)))
            if r:
                loc, lado, val = m.group(1), m.group(2), m.group(3)
                nom = (f"HLA-{loc}A1*{r[0]}/{loc}B1*{val}" if lado == "B"
                       else f"HLA-{loc}A1*{val}/{loc}B1*{r[0]}")
                return nom, "ld_cadena_suelta"
        r = resuelve_serotipo(a)
        if r:
            return r[0], f"serotipo_{r[1]}"
        return None, "sin_asignar"

    for f, d in tablas.items():
        esp, cl, fam = f.parts[-4], f.parts[-3], f.parts[-2]
        K = pd.DataFrame({
            "pmid": d.reference__pmid.astype(str).str.split(".").str[0],
            "cruda": d.mhc_restriction__name.astype(str).str.strip(),
            "al0": d.al0,
            "cand": (d.alelo_candidatos.fillna("") if "alelo_candidatos" in d.columns
                     else pd.Series("", index=d.index)),
            "orig": (d.alelo_origen.astype(str) if "alelo_origen" in d.columns
                     else pd.Series("iedb", index=d.index)),
        })
        U_ = K.drop_duplicates().reset_index(drop=True)
        res = [resuelve(fam, r.pmid, r.cruda, r.al0, r.cand, r.orig)
               for r in U_.itertuples()]
        U_["alelo_final"] = [x[0] for x in res]
        U_["alelo_origen_final"] = [x[1] for x in res]
        print(f"  {fam:<8} combinaciones unicas: {len(U_):,} para {len(d):,} filas")
        M = K.merge(U_, on=["pmid", "cruda", "al0", "cand", "orig"], how="left")
        assert len(M) == len(d), "el merge de resolucion ha cambiado el numero de filas"
        d = d.assign(alelo_final=M.alelo_final.values,
                     alelo_origen_final=M.alelo_origen_final.values)
        ok = d.alelo_final.notna()
        for o, n in Counter(d.alelo_origen_final[ok]).items():
            motivos[o] += n
        for a, n in Counter(d.al0[~ok]).items():
            borrados[f"{fam}:{a}"] += n
            detalle.append({"familia": fam, "etiqueta": a, "filas": int(n)})

        S = d[ok].copy()
        S["mhc_restriction__name"] = S.alelo_final
        S = S.drop(columns=["al0", "alelo_final"]).rename(
            columns={"alelo_origen_final": "alelo_origen"})
        if "alelo_origen" in S.columns and S.columns.tolist().count("alelo_origen") > 1:
            S = S.loc[:, ~S.columns.duplicated(keep="last")]
        od = args.out / esp / cl / fam
        od.mkdir(parents=True, exist_ok=True)
        if args.format in ("parquet", "both"):
            S.to_parquet(od / "mhc_export_full_slim.parquet", index=False)
        if args.format in ("csv", "both"):
            S.to_csv(od / "mhc_export_full_slim.csv", index=False)
        # tcell se copia tal cual: no entra en las ventanas (hallazgo Q)
        tc = f.parent / "tcell_export_full_slim.parquet"
        if tc.exists():
            pd.read_parquet(tc).to_parquet(od / tc.name, index=False)
        tot_in += len(d); tot_out += len(S)
        print(f"  {fam:<8} {len(d):>8,} -> {len(S):>8,}  "
              f"({(len(d)-len(S))/max(len(d),1)*100:5.2f} % fuera)  "
              f"alelos {S.mhc_restriction__name.nunique()}")

    # ---------- informe
    print(f"\n{'':-<70}")
    print(f"filas de entrada : {tot_in:,}")
    print(f"filas conservadas: {tot_out:,}  ({tot_out/tot_in*100:.2f} %)")
    print(f"filas borradas   : {tot_in-tot_out:,}  ({(tot_in-tot_out)/tot_in*100:.2f} %)")
    print("\n=== asignaciones por regla")
    for o, n in motivos.most_common():
        print(f"  {o:<22s} {n:>9,}")
    print("\n=== borradas, las 20 mayores")
    for k, n in borrados.most_common(20):
        print(f"  {k:<34s} {n:>8,}")

    args.informe.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(detalle).sort_values("filas", ascending=False).to_csv(
        args.informe / "dropped_by_label.csv", index=False)
    pd.DataFrame([{"locus": k[0], "lado": k[1], "cadena": k[2],
                   "completa_con": v[0], "dominancia": round(v[1], 4), "n": v[2]}
                  for k, v in sorted(completa_cadena.items())]).to_csv(
        args.informe / "chain_ld.csv", index=False)
    man = {
        "generado_por": "data_pipeline/scripts/data_download/finalize_allele_labels.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": git_commit(repo),
        "entrada": str(args.clean), "curado": str(args.curado),
        "umbral_dominante": U,
        "filas_entrada": tot_in, "filas_conservadas": tot_out,
        "filas_borradas": tot_in - tot_out,
        "asignaciones_por_regla": dict(motivos),
        "dropped_by_label": {k: int(v) for k, v in borrados.most_common()},
        "reglas": ["R0 normalizacion_dra (exacta)", "R1 iedb", "R2 tipaje_donante",
                   "R3 dominancia_drb1 (excluye el par DR15)", "R4 estudio_curado",
                   "R5 ld_cadena_suelta", "R6 serotipo (exacto o dominante)",
                   "R7 sin_asignar -> borrada"],
    }
    (args.out / "manifest_asignacion.json").write_text(
        json.dumps(man, indent=2, ensure_ascii=False))
    (args.informe / "manifest.json").write_text(
        json.dumps(man, indent=2, ensure_ascii=False))
    print(f"\nSalida: {args.out}\nInforme: {args.informe}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

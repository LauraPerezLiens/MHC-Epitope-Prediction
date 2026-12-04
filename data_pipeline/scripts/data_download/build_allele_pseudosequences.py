#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
build_allele_pseudosequences.py — La pseudosecuencia de 34 aa por alelo.

PARA QUE
--------
Primer paso ejecutable de la prioridad §0.5.3 de CLAUDE.md, el alelo en la
entrada. Produce la tabla `alelo -> pseudosecuencia de 34 aa` que el cargador
necesitara para concatenar la quimica del surco al fragmento.

Cubre las CUATRO vias que hoy son resolubles:

  a) **clase I por lookup** en `reference/pseudosequences/pseudosequences.netmhcpan.34aa.csv`
  b) **clase II por lookup** en la tabla oficial de NetMHCIIpan,
     `reference/pseudosequences/official_dtu_20261201/pseudosequence.2016.all.X.dat`
  c) **mutantes de laboratorio** de las dos clases, construidos desde el salvaje
  d) **derivaciones propias** de `reference/alleles/derivadas_clase_II.csv`, hoy
     solo `H2-IAg7` (el raton NOD), que la tabla oficial no trae

CLASE II: NO HUBO QUE DERIVARLA, ESTABA PUBLICADA
-------------------------------------------------
El 1 dic 2026 se encontro que el material suplementario del articulo de NAR es
de **acceso libre** y trae la tabla oficial de pseudosecuencias de clase II, de
modo que **no hace falta la licencia academica de DTU ni derivar nada con el
criterio de 4,0 A**, que era la decision de reserva del 30 nov. Son 5.639
moleculas. Procedencia, SHA-256 y lo que certifica, en
`reference/pseudosequences/official_dtu_20261201/README.md`.

Cobertura medida sobre los 158 alelos de clase II del dataset: **147 alelos y
550.641 filas por lookup (98,81 %)**, mas `H2-IAg7` (6.529 filas) y 3 mutantes.
Quedan 80 filas sin resolver, el 0,014 % de clase II.

> **Los `train_*`/`test_*` de peptidos que venian en el mismo tar NO se
> conservaron y no deben usarse**: entrenar con los datos de NetMHCpan o
> NetMHCIIpan contamina el benchmark contra esos mismos predictores (§0.7.3),
> que §0.5.7 exige para publicar. La tabla de pseudosecuencias es una
> codificacion de referencia del surco y su uso si es legitimo.

LOS MUTANTES NO NECESITAN LA SECUENCIA COMPLETA
-----------------------------------------------
Es el hallazgo que hace barato este paso. La pseudosecuencia son 34 posiciones
concretas de la proteina madura, de modo que una mutacion puntual solo puede
hacer dos cosas:

  - **cae dentro de las 34**: se sustituye ese caracter y nada mas. Antes de
    sustituir se comprueba que el residuo de la tabla es el salvaje que declara
    el nombre del mutante; si no coincide, el script ABORTA, porque o la
    numeracion no es la madura o el alelo base no es el que creemos.
  - **cae fuera de las 34**: la pseudosecuencia es **identica** a la del
    salvaje, y se registra como tal en `mutaciones_fuera_34`.

No hace falta descargar ni una secuencia de IPD-IMGT/HLA para esto. Medido el
1 dic 2026 sobre los 12 mutantes de clase I del dataset: 17 mutaciones, **13
dentro de las 34 con los 13 residuos salvajes correctos (cero discrepancias)** y
4 fuera. Los 12 cambian su pseudosecuencia, porque todos tienen al menos una
mutacion dentro del surco.

LAS 34 POSICIONES
-----------------
**Clase I**, en numeracion de proteina MADURA, sin el peptido senal de 24 aa.
Certificadas el 30 nov 2026 por contenido: extraerlas de la secuencia de UniProt
P04439 reproduce 34/34 caracteres de la entrada `HLA-A0301` de la tabla. Y el
1 dic la tabla entera quedo certificada contra `MHC_pseudo.dat` oficial: 11.339
entradas identicas y **cero discrepancias**, con lo que la deuda de §0.7.1 esta
cerrada.

**Clase II**, tambien en numeracion madura, certificadas el 1 dic 2026 contra la
tabla oficial por el mismo metodo:

  - **15 de la cadena alfa**, peptido senal de DRA = **25** aa. Extraerlas de
    UniProt **P01903** da `QEFFIASGAAVDAIM`, que son los 15 primeros caracteres
    de **todas** las entradas DRB de la tabla oficial, porque la DRA es
    practicamente monomorfica: **15/15**.
  - **19 de la cadena beta**, peptido senal de DRB = **29** aa. Extraerlas de
    UniProt **P01911** da la entrada `DRB1_1501` exacta: **19/19**. Igual que
    P04439 resulto ser `A*03:01` y no `A*01:01`, **P01911 es `DRB1*15:01`**.

El mapeo beta se corroboro ademas contra literatura independiente con el epitopo
compartido de la artritis reumatoide en beta70-71-74: `DRB1*04:01` da QKA
(el `QKRAA`), `*04:04` QRA, `*04:02` DEA (el `DERAA` protector) y `*15:01` QAA.
Los cuatro exactos.

En raton el peptido senal es otro: **27 aa** para la cadena beta de I-A,
validado reproduciendo el tramo beta de `H-2-IAd` desde P01921 (19/19).

DOS DEFECTOS DE LA TABLA DE REFERENCIA, ENCONTRADOS AL USARLA
-------------------------------------------------------------
1. **Conviven DOS convenios de nombre y ninguno cubre la tabla entera.**
   11.144 de las 13.008 entradas llevan dos puntos (`HLA-A24:87`) y 1.864 no
   (`HLA-A0201`); solo 1.628 estan en los dos. En HLA-A, 3.261 de 3.739 son con
   dos puntos. Por eso este script **prueba las dos formas**: buscar solo la
   forma sin separador deja fuera alelos que SI estan en el fichero, que es lo
   que le paso al inventario del 30 nov con `HLA-A*24:87`.

2. **`HLA-B51:12` aparece dos veces con pseudosecuencias DISTINTAS**
   (`...FTNTYENALYWTY...` y `...FTNTYENIADWTY...`). De las 11 claves repetidas
   del fichero, 10 son copias identicas e inofensivas; esa no. Un
   `set_index().to_dict()` se habria quedado con la ultima en silencio. Aqui las
   claves en conflicto **se retiran del lookup** y, si un alelo del dataset
   necesitara una, sale con `estado = conflicto_en_tabla` en lugar de con una
   pseudosecuencia elegida al azar. Hoy B*51:12 no esta en el dataset.

Las dos cosas refuerzan el aviso de §0.7.1: ese fichero llego al repositorio sin
manifiesto ni version, y **tiene al menos una entrada contradictoria**.

UNA TRAMPA DE NOMENCLATURA
--------------------------
Los sufijos de expresion de IPD-IMGT/HLA (`L`, `S`, `C`, `A`, `Q`, `N`) van tras
el cuarto campo y **no son otra proteina**: `HLA-A*30:14L` es el alelo A*30:14
con expresion baja en superficie, y su pseudosecuencia es `HLA-A3014`, que esta
en la tabla. Se normalizan, y con eso se recuperan 20 filas que el inventario
del 30 nov habia clasificado por error como serotipo de baja resolucion.

**La excepcion es `N`: un alelo nulo no se expresa, de modo que no hay molecula
en la superficie y no procede darle pseudosecuencia.** Se marca
`estado = alelo_nulo`. Hoy el dataset no tiene ninguno; el caso esta cubierto
para que, si aparece, no entre por la puerta de atras.

EN CLASE II HAY QUE SABER DE QUE CADENA ES LA MUTACION, Y SE DEDUCE
-------------------------------------------------------------------
`H2-IEk alpha E11Q, D66N mutant` lo dice; `HLA-DRA*01:01/DRB1*03:01 Q74R mutant`
no. Y la posicion sola no basta: la **11 esta en las dos listas**. En lugar de
adivinar por el orden de los tokens, la cadena se deduce de forma verificable:

  se prueban las dos cadenas y se queda la que (a) contiene esa posicion y
  (b) tiene en ella **el residuo salvaje que declara el nombre**.

Si la posicion no esta en ninguna lista, la mutacion cae fuera de las 34 y la
pseudosecuencia es la del salvaje. Si encaja en las dos, decide la palabra
`alpha`/`beta` del nombre, y sin ella se aborta. Medido sobre los 5 mutantes de
clase II del dataset, el criterio los resuelve todos sin ambiguedad: `S57D` y
`Q74R` solo existen en beta, `D66N` solo en alfa, `E11Q` esta en las dos pero
solo alfa tiene la `E`, y `H56P` y `F54C` caen fuera de las 34.

UN MUTANTE CUYO SALVAJE NO CUADRA NO SE RESUELVE, PERO NO TUMBA LA EJECUCION
----------------------------------------------------------------------------
Si el residuo salvaje declarado no coincide, el script ABORTA (clase I) o marca
`mutante_incoherente` (clase II), y debe seguir haciendolo: significa que la
numeracion no es la madura o que el alelo base no es el que creemos.

Hay UNA excepcion, reconocida el 2 dic 2026 y resuelta por la propia secuencia:
**la notacion invertida**, con el residuo mutante escrito primero.
`HLA-DRA*01:01/DRB1*03:01 Q74R mutant` declara `Q` en beta74, pero beta74 es
**`R`**. Verificado contra la fuente primaria (IPD-IMGT/HLA `DRB_prot.fasta`,
`DRB1*03:01:01:01`, senal de 29 aa): beta74 = `R`, y las 19 posiciones beta
reproducen EXACTO el tramo de la tabla oficial, de modo que el offset y la tabla
son correctos y lo que esta del reves es el nombre.

El argumento no necesita la literatura y es autocontenido: el nombre nombra dos
residuos y una posicion; el salvaje tiene uno de los dos (`R`); por tanto el
mutante es el otro (`Q`). Se aplica `beta74 R->Q`. (Y encaja con el origen de
esas filas: tiroglobulina y receptor de TSH, PMID 19776016 y 26703475, que es la
literatura del residuo beta74 de DR3 en la enfermedad de Graves, donde el
control es justo el mutante con Gln en 74.)

La deteccion es estrecha a proposito: se exige que **exactamente una** cadena
tenga el residuo mutante declarado en esa posicion. Si no, sigue siendo
incoherente. Se cuenta en la columna `notacion_invertida` y en el manifiesto, de
modo que nunca es un silencio; `--abortar-mutante-incoherente` recupera el
comportamiento estricto para lo que quede sin resolver.

USO
---
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/data_download/build_allele_pseudosequences.py \\
        --clean data/data_raw_full_20261201_clean_final \\
        --out reference/alleles/pseudosec_20261201_ii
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

# Las 34 posiciones polimorficas a menos de 4,0 A del peptido, en numeracion de
# proteina madura. 118 y 158 contactan a traves de moleculas de agua.
POSICIONES_34 = (
    7, 9, 24, 45, 59, 62, 63, 66, 67, 69, 70, 73, 74, 76, 77, 80, 81, 84,
    95, 97, 99, 114, 116, 118, 143, 147, 150, 152, 156, 158, 159, 163, 167, 171,
)
INDICE_34 = {p: i for i, p in enumerate(POSICIONES_34)}

# Clase II: 15 de la cadena alfa + 19 de la beta, mismo criterio de 4,0 A
# (Karosiene et al., NetMHCIIpan-3.0), tambien en numeracion madura. La
# pseudosecuencia concatena alfa y luego beta, de modo que el indice de una
# posicion beta va desplazado por las 15 de alfa.
POSICIONES_II_ALFA = (9, 11, 22, 24, 31, 52, 53, 58, 59, 61, 65, 66, 68, 72, 73)
POSICIONES_II_BETA = (9, 11, 13, 26, 28, 30, 47, 57, 67, 70, 71, 74, 77, 78,
                      81, 85, 86, 89, 90)
INDICE_II = {
    "alfa": {p: i for i, p in enumerate(POSICIONES_II_ALFA)},
    "beta": {p: i + len(POSICIONES_II_ALFA) for i, p in enumerate(POSICIONES_II_BETA)},
}

AA_CANONICOS = set("ACDEFGHIKLMNPQRSTVWY")
# `X` = residuo NO determinado, y es la fuente oficial la que lo escribe: 1.682
# de las 5.639 entradas de clase II lo llevan. Es sistematico, no ruido: en todas
# las DQ es la misma posicion (alfa53) y en H2-IAq/H2-IAu son alfa9 y alfa11.
# Se acepta (decision de Laura, 1 dic 2026) porque ProtT5 tiene X en su
# vocabulario y porque descartarlo quitaria 32.100 filas, el 1,571 % del dataset
# y casi todas de HLA-DQ, que es justo la familia con peor ROC-AUC (0,6418) y la
# que este experimento pretende arreglar. Queda contado en la columna `n_x`.
AA_PERMITIDOS = AA_CANONICOS | {"X"}

# Una mutacion puntual: residuo salvaje, posicion, residuo nuevo.
RX_MUTACION = re.compile(r"\b([ACDEFGHIKLMNPQRSTVWY])(\d{1,3})([ACDEFGHIKLMNPQRSTVWY])\b")

# Clase I humana de cuatro campos, con sufijo de expresion opcional.
RX_HLA_I = re.compile(r"HLA-([ABCEFG])\*(\d+):(\d+)([NLSCAQ]?)$")
RX_RATON_I = re.compile(r"H2-([KDL][a-z0-9]+)$")

FAMILIAS_CLASE_I = {"HLA-A", "HLA-B", "HLA-C", "H2-K", "H2-D", "H2-L"}

# --- clase II, los convenios de nombre tal y como los escribe IEDB ---
# Tras la barra el locus beta NO lleva el prefijo `HLA-`:
#   HLA-DRB1*12:01 | HLA-DRA*01:01/DRB1*03:01 | HLA-DQA1*05:05/DQB1*03:01
# Solo se usa la cadena beta en DR: la alfa es monomorfica y la tabla oficial
# usa una sola para las 5.625 entradas humanas.
RX_DRB = re.compile(r"(?:HLA-DRA\*\d+:\d+/|HLA-)(DRB[1-9])\*(\d+):(\d+)[NLSCAQ]?$")
# Par alfa/beta explicito de DP y DQ.
RX_DPQ = re.compile(r"HLA-(D[PQ])A1\*(\d+):(\d+)[NLSCAQ]?/"
                    r"(?:HLA-)?(D[PQ])B1\*(\d+):(\d+)[NLSCAQ]?$")
# Raton: el haplotipo YA es la molecula.
RX_RATON_II = re.compile(r"H2-(I[AE][A-Za-z0-9]+)$")


def _git_commit(repo: Path) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        h = r.stdout.strip()
        if not h:
            return None
        # §19 pide el commit Y el estado del arbol: un manifiesto que apunta a
        # un commit limpio cuando no lo estaba hace irreproducible lo que corrio.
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


def claves_tabla(nombre: str) -> tuple[list[str], str | None]:
    """Nombre de IEDB -> claves candidatas de la tabla de NetMHCpan.

    Devuelve (claves, motivo_si_no_hay_ninguna). Se devuelven las DOS formas que
    el fichero usa, sin separador y con dos puntos, porque ninguna lo cubre
    entero: `HLA-A0201` esta solo sin dos puntos y `HLA-A24:87` solo con ellos.
    """
    if not isinstance(nombre, str) or not nombre.strip():
        return [], "nombre_vacio"
    v = nombre.strip()

    m = RX_HLA_I.fullmatch(v)
    if m:
        locus, campo1, campo2, sufijo = m.groups()
        if sufijo == "N":
            # Alelo nulo: no se expresa en superficie. No hay molecula que
            # presente peptidos, de modo que una pseudosecuencia seria ficticia.
            return [], "alelo_nulo"
        return [f"HLA-{locus}{campo1}{campo2}", f"HLA-{locus}{campo1}:{campo2}"], None

    m = RX_RATON_I.fullmatch(v)
    if m:
        # El raton no tiene resolucion de cuatro campos: Kb YA es el alelo.
        return [f"H-2-{m.group(1)}"], None

    return [], "no_nombra_una_molecula"


def claves_tabla_ii(nombre: str) -> tuple[list[str], str | None]:
    """Nombre de IEDB -> claves candidatas de la tabla de NetMHCIIpan.

    Cuatro convenios, todos presentes en `pseudosequence.2016.all.X.dat`:

        HLA-DRB1*12:01              -> DRB1_1201
        HLA-DRA*01:01/DRB1*03:01    -> DRB1_0301   (la DRA es monomorfica)
        HLA-DPA1*01:03/DPB1*04:01   -> HLA-DPA10103-DPB10401
        HLA-DQA1*05:05/DQB1*03:01   -> HLA-DQA10505-DQB10301
        H2-IAb                      -> H-2-IAb

    En DR la tabla usa **una sola cadena alfa** para las 5.625 entradas humanas,
    de modo que el prefijo `HLA-DRA*01:0x/` se descarta a proposito: no es que se
    ignore informacion, es que la DRA no la aporta. Lo mismo vale para `DRA*01:02`
    frente a `*01:01`.
    """
    if not isinstance(nombre, str) or not nombre.strip():
        return [], "nombre_vacio"
    v = nombre.strip()

    m = RX_DRB.fullmatch(v)
    if m:
        locus, campo1, campo2 = m.groups()
        return [f"{locus}_{campo1}{campo2}"], None

    m = RX_DPQ.fullmatch(v)
    if m:
        iso_a, a1, a2, iso_b, b1, b2 = m.groups()
        return [f"HLA-{iso_a}A1{a1}{a2}-{iso_b}B1{b1}{b2}"], None

    m = RX_RATON_II.fullmatch(v)
    if m:
        return [f"H-2-{m.group(1)}"], None

    return [], "no_nombra_una_molecula"


def cadena_de_la_mutacion(pos: int, wt: str, mu: str, ps: str,
                          pista: str | None) -> tuple[str | None, str]:
    """Decide si una mutacion de clase II es de la cadena alfa o de la beta.

    La posicion sola no basta: la 11 esta en las dos listas. Se prueban las dos
    y se queda la que contenga esa posicion Y tenga en ella el residuo salvaje
    que declara el nombre. Devuelve (cadena, motivo).

    Si ninguna cadena tiene el salvaje declarado pero una de ellas tiene el
    residuo MUTANTE declarado, la notacion del nombre va al reves (mutante
    primero). Es un caso real y resoluble, no una incoherencia: ver el
    encabezado sobre `Q74R`. Devuelve `notacion_invertida`, y entonces el
    salvaje real es `mu` y el mutante real es `wt`.
    """
    encajan = [c for c in ("alfa", "beta")
               if pos in INDICE_II[c] and ps[INDICE_II[c][pos]] == wt]
    if len(encajan) == 1:
        return encajan[0], "residuo_salvaje_unico"
    if not encajan:
        if pos not in INDICE_II["alfa"] and pos not in INDICE_II["beta"]:
            return None, "fuera_de_las_34"
        invertidas = [c for c in ("alfa", "beta")
                      if pos in INDICE_II[c] and ps[INDICE_II[c][pos]] == mu]
        if len(invertidas) == 1:
            return invertidas[0], "notacion_invertida"
        return None, "salvaje_no_coincide"
    # Encaja en las dos: solo la palabra del nombre puede deshacer el empate.
    if pista in ("alfa", "beta"):
        return pista, "empate_resuelto_por_el_nombre"
    return None, "empate_sin_pista"


def pista_de_cadena(nombre: str) -> str | None:
    """`H2-IEk alpha E11Q` -> 'alfa'. Solo se usa para deshacer empates."""
    v = nombre.lower()
    if "alpha" in v or "alfa" in v:
        return "alfa"
    if "beta" in v:
        return "beta"
    return None


def parsea_mutante(nombre: str) -> tuple[str, list[tuple[str, int, str]]]:
    """`HLA-B*27:05 D74Y D77N mutant` -> ('HLA-B*27:05', [(D,74,Y), (D,77,N)]).

    Las mutaciones se leen SIEMPRE del nombre, nunca de la columna `mutaciones`
    del inventario del 30 nov, que perdia la segunda de este mismo alelo: tenia
    solo `D77N` y se dejaba `D74Y`, que tambien cae dentro de las 34.
    """
    # `mutant` puede ir en medio y no solo al final: en
    # `HLA-DRA*01:01 F54C mutant/DRB1*01:01` quedaba pegado a la barra y la base
    # no casaba con ningun convenio de nombre.
    v = re.sub(r"\bmutant\b", "", nombre.strip(), flags=re.IGNORECASE)
    muts = [(wt, int(pos), mu) for wt, pos, mu in RX_MUTACION.findall(v)]
    base = v
    for wt, pos, mu in muts:
        base = base.replace(f"{wt}{pos}{mu}", "")
    # La palabra de cadena ya se leyo aparte con `pista_de_cadena`; en la base
    # estorba, porque `H2-IEk alpha` no casa con ningun convenio.
    base = re.sub(r"\b(alpha|alfa|beta)\b", "", base, flags=re.IGNORECASE)
    base = base.replace(",", " ")
    # `DRA*01:01 F54C mutant/DRB1*01:01` deja la barra pegada al hueco.
    base = re.sub(r"\s+", " ", base).replace(" /", "/").replace("/ ", "/").strip()
    return base, muts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True, type=Path,
                    help="directorio del export limpio (censo de alelos y filas)")
    ap.add_argument("--tabla", type=Path,
                    default=Path("reference/pseudosequences/pseudosequences.netmhcpan.34aa.csv"))
    ap.add_argument("--tabla-ii", type=Path,
                    default=Path("reference/pseudosequences/official_dtu_20261201/"
                                 "pseudosequence.2016.all.X.dat"),
                    help="tabla oficial de clase II de NetMHCIIpan (15 alfa + 19 beta)")
    ap.add_argument("--derivadas", type=Path,
                    default=Path("reference/alleles/own_derivations.csv"),
                    help=("pseudosecuencias derivadas por nosotros para alelos que "
                          "ninguna tabla oficial trae, con su procedencia"))
    ap.add_argument("--abortar-mutante-incoherente", action="store_true",
                    help=("aborta si el residuo salvaje de un mutante de clase II "
                          "no coincide, en lugar de dejarlo sin resolver"))
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--format", choices=("parquet", "csv", "both"), default="parquet",
                    help=("formato de salida. Por omision solo Parquet (decision de\n"
                          "Laura del 27 nov); aqui la tabla son cientos de filas, asi\n"
                          "que `both` no cuesta nada si se quiere mirar a ojo."))
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]

    # ---------------- censo de alelos, del export limpio ----------------
    ficheros = sorted(args.clean.rglob("mhc_export_full_slim.parquet"))
    if not ficheros:
        print(f"ERROR: ningun mhc_export_full_slim.parquet bajo {args.clean}",
              file=sys.stderr)
        return 2

    filas = []
    for f in ficheros:
        especie, clase, familia = f.parts[-4], f.parts[-3], f.parts[-2]
        d = pd.read_parquet(f, columns=["mhc_restriction__name"])
        g = d.mhc_restriction__name.fillna("").value_counts()
        for alelo, n in g.items():
            filas.append({"especie": especie, "clase": clase, "familia": familia,
                          "alelo": alelo, "filas": int(n)})
    cen = pd.DataFrame(filas).sort_values(["clase", "familia", "filas"],
                                          ascending=[True, True, False])
    print(f"alelos en el export: {len(cen)} | filas {cen.filas.sum():,}")

    # ---------------- tabla de clase I ----------------
    tab = pd.read_csv(args.tabla)
    if set(tab.columns) != {"allele", "pseudosequence"}:
        print(f"ERROR: columnas inesperadas en {args.tabla}: {tab.columns.tolist()}",
              file=sys.stderr)
        return 2
    malas = tab[tab.pseudosequence.str.len() != 34]
    if len(malas):
        print(f"ERROR: {len(malas)} entradas de la tabla no miden 34 aa",
              file=sys.stderr)
        return 2
    # Claves repetidas: inofensivas si las copias son identicas, veneno si no.
    # `HLA-B51:12` tiene dos pseudosecuencias distintas en el fichero, y un
    # `to_dict()` se habria quedado con la ultima sin decir nada.
    nunicas = tab.groupby("allele").pseudosequence.nunique()
    conflictivas = set(nunicas[nunicas > 1].index)
    repetidas = int(tab.allele.duplicated().sum())
    PS = {k: v for k, v in tab.set_index("allele").pseudosequence.to_dict().items()
          if k not in conflictivas}
    print(f"tabla de clase I: {len(PS):,} claves utilizables, todas de 34 aa "
          f"| {repetidas} entradas repetidas, {len(conflictivas)} en conflicto: "
          f"{sorted(conflictivas) or 'ninguna'}")

    # ---------------- tabla de clase II ----------------
    # Formato `clave<TAB>34 aa` de la tabla oficial de NetMHCIIpan. Mismo
    # tratamiento de claves repetidas que en clase I: si dos copias discrepan, la
    # clave se retira en lugar de quedarse con la ultima en silencio.
    vistas: dict[str, set[str]] = {}
    for linea in args.tabla_ii.read_text().splitlines():
        if not linea.strip():
            continue
        partes = linea.split()
        if len(partes) < 2:
            continue
        vistas.setdefault(partes[0], set()).add(partes[1])
    malas_ii = {k: v for k, v in vistas.items()
                if any(len(s) != 34 for s in v)}
    if malas_ii:
        print(f"ERROR: {len(malas_ii)} entradas de {args.tabla_ii} no miden 34 aa",
              file=sys.stderr)
        return 2
    conflictivas_ii = {k for k, v in vistas.items() if len(v) > 1}
    PS_II = {k: next(iter(v)) for k, v in vistas.items() if k not in conflictivas_ii}
    print(f"tabla de clase II: {len(PS_II):,} claves utilizables, todas de 34 aa "
          f"| {len(conflictivas_ii)} en conflicto: "
          f"{sorted(conflictivas_ii) or 'ninguna'}")

    # ---------------- derivaciones propias ----------------
    DERIV: dict[str, str] = {}
    if args.derivadas.exists():
        dv = pd.read_csv(args.derivadas)
        for t in dv.itertuples(index=False):
            if len(str(t.pseudosecuencia)) != 34:
                print(f"ERROR: la derivacion de {t.alelo} no mide 34 aa",
                      file=sys.stderr)
                return 2
            DERIV[str(t.alelo)] = str(t.pseudosecuencia)
        print(f"derivaciones propias: {len(DERIV)} ({', '.join(sorted(DERIV))})")
    else:
        print(f"AVISO: no existe {args.derivadas}; sin derivaciones propias")

    # ---------------- resolucion, alelo a alelo ----------------
    salida = []
    abortar: list[str] = []
    incoherentes: list[str] = []
    for r in cen.itertuples(index=False):
        fila = {"especie": r.especie, "clase": r.clase, "familia": r.familia,
                "alelo": r.alelo, "filas": r.filas, "alelo_base": None,
                "clave_tabla": None, "fuente": None, "mutaciones": None,
                "cadenas_mutadas": None, "n_x": 0,
                "mutaciones_en_34": 0, "mutaciones_fuera_34": 0,
                "notacion_invertida": 0,
                "pseudosecuencia": None, "igual_al_salvaje": None,
                "estado": None}

        es_mutante = "mutant" in r.alelo.lower()
        if es_mutante:
            base, muts = parsea_mutante(r.alelo)
            fila["alelo_base"] = base
            fila["mutaciones"] = ";".join(f"{w}{p}{m}" for w, p, m in muts) or None
        else:
            base, muts = r.alelo, []

        es_clase_i = r.familia in FAMILIAS_CLASE_I
        TAB = PS if es_clase_i else PS_II
        conf = conflictivas if es_clase_i else conflictivas_ii

        candidatas, motivo = (claves_tabla(base) if es_clase_i
                              else claves_tabla_ii(base))
        if not candidatas:
            fila["estado"] = motivo
            salida.append(fila)
            continue

        clave = next((k for k in candidatas if k in TAB), None)
        fila["clave_tabla"] = clave or candidatas[0]
        if clave is not None:
            salvaje, fila["fuente"] = TAB[clave], "tabla_oficial"
        elif base in DERIV:
            # Derivaciones propias, con su procedencia y su verificacion en
            # reference/alleles/own_derivations.csv. Se consultan DESPUES de la
            # tabla oficial, nunca en lugar de ella.
            salvaje, fila["fuente"] = DERIV[base], "derivada_propia"
            fila["clave_tabla"] = base
        elif any(k in conf for k in candidatas):
            fila["estado"] = "conflicto_en_tabla"
            salida.append(fila)
            continue
        else:
            # Alelo bien formado pero ausente de la tabla y sin derivacion. Es
            # derivable de su secuencia con las 34 posiciones; no se inventa.
            fila["estado"] = "sin_entrada_en_tabla"
            salida.append(fila)
            continue

        seq = list(salvaje)
        pista = pista_de_cadena(r.alelo) if es_mutante else None
        detalle: list[str] = []
        incoherente = False
        for wt, pos, mu in muts:
            if es_clase_i:
                i = INDICE_34.get(pos)
                if i is None:
                    fila["mutaciones_fuera_34"] += 1
                    detalle.append(f"fuera:{wt}{pos}{mu}")
                    continue
                if seq[i] != wt:
                    if seq[i] == mu:
                        # Notacion invertida (mutante primero): el salvaje real
                        # es mu, que es lo que la tabla tiene, y el mutante real
                        # es wt. Mismo criterio que en clase II.
                        seq[i] = wt
                        fila["mutaciones_en_34"] += 1
                        fila["notacion_invertida"] += 1
                        detalle.append(f"en34:invertida:{mu}{pos}{wt}")
                        continue
                    abortar.append(
                        f"{r.alelo}: la mutacion {wt}{pos}{mu} declara {wt} pero "
                        f"la tabla tiene {seq[i]} en la posicion {pos} de {clave}")
                    continue
                seq[i] = mu
                fila["mutaciones_en_34"] += 1
                detalle.append(f"en34:{wt}{pos}{mu}")
                continue

            cadena, por_que = cadena_de_la_mutacion(pos, wt, mu, "".join(seq), pista)
            if cadena is None:
                if por_que == "fuera_de_las_34":
                    fila["mutaciones_fuera_34"] += 1
                    detalle.append(f"fuera:{wt}{pos}{mu}")
                    continue
                # El salvaje no cuadra, o encaja en las dos cadenas sin pista:
                # en los dos casos NO sabemos cual es la molecula.
                incoherente = True
                detalle.append(f"{por_que}:{wt}{pos}{mu}")
                continue
            i2 = INDICE_II[cadena][pos]
            if por_que == "notacion_invertida":
                seq[i2] = wt
                fila["mutaciones_en_34"] += 1
                fila["notacion_invertida"] += 1
                detalle.append(f"{cadena}:invertida:{mu}{pos}{wt}")
            else:
                seq[i2] = mu
                fila["mutaciones_en_34"] += 1
                detalle.append(f"{cadena}:{wt}{pos}{mu}")

        fila["cadenas_mutadas"] = ";".join(detalle) or None
        if incoherente:
            # Las dos lecturas posibles dan pseudosecuencias distintas, de modo
            # que emitir una seria inventarse la molecula. Se deja sin resolver.
            fila["estado"] = "mutante_incoherente"
            incoherentes.append(f"{r.alelo} [{r.filas} filas]: {fila['cadenas_mutadas']}")
            salida.append(fila)
            continue

        nueva = "".join(seq)
        fila["pseudosecuencia"] = nueva
        fila["n_x"] = nueva.count("X")
        fila["igual_al_salvaje"] = bool(nueva == salvaje)
        if es_mutante:
            fila["estado"] = "mutante_desde_salvaje"
        elif fila["fuente"] == "derivada_propia":
            fila["estado"] = "derivada_propia"
        else:
            fila["estado"] = "tabla_clase_I" if es_clase_i else "tabla_clase_II"
        salida.append(fila)

    if abortar:
        # No es un aviso: un residuo salvaje que no cuadra significa que la
        # numeracion no es la madura o que el alelo base no es el que creemos,
        # y en los dos casos la pseudosecuencia resultante seria falsa.
        print("\nERROR: residuo salvaje incoherente con la tabla:", file=sys.stderr)
        for m in abortar:
            print(f"  {m}", file=sys.stderr)
        return 3

    if incoherentes:
        # No es un silencio: se avisa, se cuenta y queda en el manifiesto. Pero
        # tampoco tumba la ejecucion por un pufiado de filas cuyo problema es la
        # etiqueta de IEDB y no nuestros datos.
        print(f"\nAVISO: {len(incoherentes)} mutante(s) de clase II sin resolver, "
              f"porque el residuo salvaje declarado no coincide con la tabla:",
              file=sys.stderr)
        for m in incoherentes:
            print(f"  {m}", file=sys.stderr)
        if args.abortar_mutante_incoherente:
            print("  (--abortar-mutante-incoherente)", file=sys.stderr)
            return 3

    S = pd.DataFrame(salida)

    # ---------------- verificacion ----------------
    con = S[S.pseudosecuencia.notna()]
    fallos = []
    if (con.pseudosecuencia.str.len() != 34).any():
        fallos.append("hay pseudosecuencias que no miden 34 aa")
    if not con.pseudosecuencia.apply(lambda s: set(s) <= AA_PERMITIDOS).all():
        malas = con[~con.pseudosecuencia.apply(lambda s: set(s) <= AA_PERMITIDOS)]
        fallos.append("hay pseudosecuencias con letras fuera de los 20 canonicos "
                      f"y la X: {sorted(set(''.join(malas.pseudosecuencia)) - AA_PERMITIDOS)}")
    mut = con[con.estado == "mutante_desde_salvaje"]
    if len(mut) and not (mut.mutaciones_en_34 + mut.mutaciones_fuera_34 > 0).all():
        fallos.append("hay un mutante sin ninguna mutacion parseada del nombre")
    if fallos:
        print("\nERROR de verificacion:", file=sys.stderr)
        for f in fallos:
            print(f"  {f}", file=sys.stderr)
        return 3

    # ---------------- informe ----------------
    tot = int(S.filas.sum())
    print("\nestado                 alelos        filas      %")
    g = S.groupby("estado").agg(alelos=("alelo", "size"), filas=("filas", "sum"))
    for est, row in g.sort_values("filas", ascending=False).iterrows():
        print(f"  {est:<22s} {row.alelos:>5d} {row.filas:>12,d} {row.filas/tot*100:>6.2f}")
    print(f"\n  RESUELTO               {len(con):>5d} {con.filas.sum():>12,d} "
          f"{con.filas.sum()/tot*100:>6.2f}")
    if len(mut):
        print(f"\nmutantes: {len(mut)} alelos, {int(mut.mutaciones_en_34.sum())} mutaciones "
              f"dentro de las 34 y {int(mut.mutaciones_fuera_34.sum())} fuera; "
              f"{int((~mut.igual_al_salvaje.astype(bool)).sum())} cambian su "
              f"pseudosecuencia")

    # ---------------- salida ----------------
    args.out.mkdir(parents=True, exist_ok=True)
    p = args.out / "allele_pseudosequences.parquet"
    escritos = []
    if args.format in ("parquet", "both"):
        S.to_parquet(p, index=False)
        escritos.append(p)
    if args.format in ("csv", "both"):
        c = args.out / "allele_pseudosequences.csv"
        S.to_csv(c, index=False)
        escritos.append(c)

    man = {
        "generado_por": "data_pipeline/scripts/data_download/build_allele_pseudosequences.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "fuente_censo": str(args.clean),
        "fuente_tabla_clase_I": str(args.tabla),
        "sha256_tabla_clase_I": _sha256(args.tabla),
        "alelos_tabla_clase_I": len(PS),
        "defectos_tabla_clase_I": {
            "entradas": int(len(tab)),
            "claves_distintas": int(tab.allele.nunique()),
            "entradas_repetidas": repetidas,
            "claves_en_conflicto": sorted(conflictivas),
            "nota_conflicto": ("claves con MAS DE UNA pseudosecuencia distinta; se "
                               "retiran del lookup en lugar de quedarse con la "
                               "ultima en silencio"),
            "convenios_de_nombre": {
                "con_dos_puntos": int(tab.allele.str.contains(":").sum()),
                "sin_separador": int((~tab.allele.str.contains(":")).sum()),
                "nota": ("ninguno cubre el fichero entero, asi que se prueban los "
                         "dos para cada alelo"),
            },
        },
        "fuente_tabla_clase_II": str(args.tabla_ii),
        "sha256_tabla_clase_II": _sha256(args.tabla_ii),
        "alelos_tabla_clase_II": len(PS_II),
        "claves_en_conflicto_clase_II": sorted(conflictivas_ii),
        "fuente_derivadas": str(args.derivadas) if args.derivadas.exists() else None,
        "sha256_derivadas": (_sha256(args.derivadas)
                             if args.derivadas.exists() else None),
        "derivadas": sorted(DERIV),
        "posiciones_34_numeracion": "proteina madura, sin el peptido senal de 24 aa",
        "posiciones_34": list(POSICIONES_34),
        "posiciones_clase_II": {
            "alfa": list(POSICIONES_II_ALFA),
            "beta": list(POSICIONES_II_BETA),
            "senal_alfa_DRA": 25,
            "senal_beta_DRB": 29,
            "senal_beta_raton_IA": 27,
            "senal_clase_I_raton": 24,
            "certificacion": ("alfa 15/15 desde UniProt P01903 contra los 15 "
                              "primeros caracteres de toda entrada DRB de la tabla "
                              "oficial; beta 19/19 desde P01911, que resulta ser "
                              "DRB1*15:01; corroborado ademas contra el epitopo "
                              "compartido de la artritis en beta70-71-74"),
        },
        "mutantes_incoherentes": incoherentes,
        "residuos_X": {
            "alelos": int((con.n_x > 0).sum()),
            "filas": int(con.loc[con.n_x > 0, "filas"].sum()),
            "nota": ("X = residuo no determinado EN LA FUENTE OFICIAL, no un "
                     "defecto nuestro. Se acepta (decision de Laura, 1 dic 2026); "
                     "la columna n_x lo cuenta por alelo"),
        },
        "alelos": len(S),
        "filas_dataset": tot,
        "por_estado": {k: {"alelos": int(v.alelos), "filas": int(v.filas)}
                       for k, v in g.iterrows()},
        "resueltos_alelos": int(len(con)),
        "resueltos_filas": int(con.filas.sum()),
        "mutantes": {
            "alelos": int(len(mut)),
            "mutaciones_en_34": int(mut.mutaciones_en_34.sum()) if len(mut) else 0,
            "mutaciones_fuera_34": int(mut.mutaciones_fuera_34.sum()) if len(mut) else 0,
            "notacion_invertida": int(mut.notacion_invertida.sum()) if len(mut) else 0,
            "notacion_invertida_alelos": (
                sorted(mut.loc[mut.notacion_invertida > 0, "alelo"].tolist())
                if len(mut) else []),
            "verificacion": ("el residuo salvaje de cada mutacion dentro de las 34 "
                             "coincide con la tabla; el script aborta si no, salvo "
                             "la notacion invertida (mutante escrito primero), que "
                             "se reconoce porque la tabla tiene el residuo MUTANTE "
                             "en esa posicion y se cuenta aparte"),
        },
        "sin_resolver": {
            est: {"alelos": int(v.alelos), "filas": int(v.filas)}
            for est, v in g.iterrows()
            if est not in ("tabla_clase_I", "tabla_clase_II",
                           "mutante_desde_salvaje", "derivada_propia")
        },
        "sha256_salida": {f.name: _sha256(f) for f in escritos},
    }
    (args.out / "manifest.json").write_text(json.dumps(man, indent=2,
                                                       ensure_ascii=False))
    print("\nSalida: " + ", ".join(str(f) for f in escritos))
    print(f"Manifiesto: {args.out/'manifest.json'}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

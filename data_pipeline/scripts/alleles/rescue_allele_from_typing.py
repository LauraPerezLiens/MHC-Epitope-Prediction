#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
rescue_allele_from_typing.py — Resolves the allele with the donor's HLA typing.

Note on naming: the output table's column names (`etiqueta_iedb`, `evidencia`,
`linea_celular`, `tipaje_donante`, `alelo_rescatado`, `candidatos`,
`n_candidatos`, `alelo_origen`), the label-type strings and the manifest keys
stay in Spanish, because they name data written to disk and read by
`apply_allele_rescue.py`.

THE FINDING
-----------
The clean export keeps 12 of the 113 columns IEDB gives, and three of the ones
left out resolve a good part of the labels that do not name a molecule:

  `host__mhc_types_present`         the HLA typing of the donor or cell line
  `antigen_presenting_cell__name`   the cell line, which confirms the typing
  `mhc_restriction__evidence_code`  how the allele was attributed; explains the problem

The label stays as `HLA-DR` because the elution was done with a **pan-DR
antibody** — LB3.1 in 117,209 rows, L243 in 43,295 — which recognises the DR
molecule but not the allele. It is finding L of §0.6 in its extreme form. **But
the donor IS typed in 54.7 % of those rows**, and when the typing has a single
DR allele, the eluted peptide's allele is determined.

THE RULE, AND WHY IT IS NOT A PROXY
-----------------------------------
Candidates = alleles of the donor's typing **compatible with the label**. If
**exactly one** remains, it is assigned. This is not picking the most frequent
allele — that was ruled out in `reference/alleles/README.md` — it is that
**there is no other molecule that could have presented that peptide in that
cell.**

The intersection is more powerful than either source on its own: an `HLA-A29`
row from a donor typed `HLA-A*29:02;HLA-A*02:01` is resolved even though neither
the serotype nor the typing would suffice alone.

Independent confirmation: the two dominant cell lines of the `HLA-DR` rows are
**JESTHOM** (22,725 rows, DR1 homozygous) and **SCHU** (24,666, DR15/DRB5), and
their counts match almost row for row the typings `DRB1*01:01` (22,997) and
`DRB1*15:01;DRB5*01:01` (24,711). Two different columns of the same file say the
same thing.

WHAT QUESTION IS ASKED FOR EACH KIND OF LABEL
---------------------------------------------
  class I serotype   `HLA-A29`      a single allele of the locus with that first field
  class II family    `HLA-DR`       DR: a single DRB (DRA*01:01 is invariant)
                     `HLA-DQ`/`DP`  a single alpha AND a single beta
  class II locus     `HLA-DRB1`     a single allele of that locus
  class II serotype  `HLA-DR1`      intersection by first field
  lone chain         `DPB1*11:01`   the alpha partner in the typing, unique

NOT touched: labels that already name a molecule (a class I allele, a lone DRB,
a complete alpha/beta pair) nor the murine haplotypes. The broad serotypes —
`HLA-A9`, `B12`, `B62`, `DR2`, `DR5`, `DQ2`, `DQ8`, `DPw2` — **are not mapped by
first field**, because their modern equivalent sits in a different group (B62 is
a split of B15, B60 and B61 of B40, B12 was divided into B44 and B45): they come
out as `serotipo_sin_mapeo` and are not resolved.

WHAT IS NOT DONE, AND THAT IS THE BOUNDARY
------------------------------------------
Rows with **two** candidates are NOT resolved. They are emitted separately, with
both candidates, for a declared arm. There are 52,159, and nearly all have a
very specific structure: `DRB1*15:01;DRB5*01:01`, `DRB1*04:01;DRB4*01:03`… that
is, **one DRB1 and one DRB3/4/5**, which are expressed between 3 and 10 times
less. Assuming the DRB1 would be the frequency proxy already ruled out, and the
model would moreover learn it as a laboratory bias: those rows come from
45 `pmid`.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/alleles/rescue_allele_from_typing.py \\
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
# The pair comes with the second locus abbreviated: `HLA-DPA1*01:03/DPB1*04:01`.
RX_PAIR = re.compile(r"^HLA-D[QPR]A1?\*\d+:\d+(?:\s+\S+\s+mutant)?/D[QPR]B1?\*\d+:\d+")
# Serotypes whose modern equivalent is NOT their first field.
NO_MAPPING = {"HLA-A9", "HLA-A19", "HLA-B12", "HLA-B60", "HLA-B61", "HLA-B62",
              "HLA-B63", "HLA-B70", "HLA-B75", "HLA-B76", "HLA-B77"}
DR_BROAD = {2, 5, 6, 9, 10, 14, 17, 18}
DRB_SUPPL = {51: "HLA-DRB5", 52: "HLA-DRB3", 53: "HLA-DRB4"}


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


def classify(label: str):
    """-> (type, locus, field1) for a label that does NOT name a molecule.

    Returns None when the label is already good and there is nothing to rescue.
    """
    e = (label or "").strip()
    if not e or "mutant" in e.lower():
        return None
    if RX_PAIR.match(e):
        return None                                   # complete alpha/beta pair
    m = RX_AL.fullmatch(e)
    if m:
        loc, c1, _ = m.groups()
        if loc in ("HLA-A", "HLA-B", "HLA-C", "HLA-E", "HLA-F", "HLA-G"):
            return None                               # class I allele
        if loc.startswith("HLA-DR"):
            return None                               # lone DRB: DRA invariant
        return ("cadena_suelta", loc, None)           # DQ/DP: partner missing
    if e in NO_MAPPING:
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
        if n in DRB_SUPPL:
            return ("locus_II", DRB_SUPPL[n], None)
        if n in DR_BROAD:
            return ("serotipo_sin_mapeo", None, None)
        return ("serotipo_II", "HLA-DRB1", f"{n:02d}")
    if re.fullmatch(r"HLA-DQ\d+", e) or re.fullmatch(r"HLA-DPw\d+", e):
        return ("serotipo_sin_mapeo", None, None)
    if re.fullmatch(r"H2-[A-Za-z0-9]+", e):
        return None                                   # murine haplotype
    return ("otro", None, None)


def typed(s) -> list[str]:
    if not isinstance(s, str):
        return []
    return sorted({x.strip() for x in s.split(";") if RX_AL.fullmatch(x.strip())})


def candidates(kind, locus, c1, xs) -> list[str]:
    """Typing alleles compatible with the label. Empty list = no useful typing."""
    if kind in ("serotipo_sin_mapeo", "otro") or locus is None:
        return []
    if kind == "familia_II" and locus in ("HLA-DQ", "HLA-DP"):
        sub = locus[4:6]
        a = [x for x in xs if x.startswith(f"HLA-{sub}A1*")]
        b = [x for x in xs if x.startswith(f"HLA-{sub}B1*")]
        if len(a) == 1 and len(b) == 1:
            return [f"{a[0]}/{b[0].replace('HLA-', '')}"]
        # Several possible combinations: all are returned so they count as
        # ambiguous.
        return [f"{x}/{y.replace('HLA-', '')}" for x in a for y in b] or []
    if kind == "cadena_suelta":
        sub = locus[4:6]
        other = "B1" if "A1" in locus else "A1"
        return [x for x in xs if x.startswith(f"HLA-{sub}{other}*")]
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
                    help="`both` by default here: it is tens of thousands of rows "
                         "and the table exists to be reviewed by eye")
    args = ap.parse_args()
    repo = Path(__file__).resolve().parents[3]

    # Current universe: the clean export rules. Only rows that survived its three
    # filters and the coordinate one are rescued.
    alive = pd.concat([pd.read_parquet(p, columns=["assay_id"])
                       for p in sorted(args.clean.rglob("mhc_export_full_slim.parquet"))],
                      ignore_index=True)
    # The clean Parquet stores `assay_id` as a string and the raw CSV as an
    # integer: without normalising, the `isin` matches not a single row and the
    # rescue comes out empty.
    ALIVE = set(alive.assay_id.astype(str))
    print(f"clean export: {len(ALIVE):,} assay_id")

    files = sorted(args.raw.rglob("mhc_export_full.csv"))
    if not files:
        print(f"ERROR: no mhc_export_full.csv under {args.raw}", file=sys.stderr)
        return 2

    parts, report = [], []
    for f in files:
        species, cls, family = f.parts[-4], f.parts[-3], f.parts[-2]
        d = pd.read_csv(f, usecols=COLS, low_memory=False)
        d["assay_id"] = d.assay_id.astype(str)
        d = d[d.assay_id.isin(ALIVE)]
        tot = len(d)
        cl = d.mhc_restriction__name.map(classify)
        bad = d[cl.notna()].copy()
        if not len(bad):
            print(f"{family:8s} {tot:9,d} rows | nothing to rescue")
            report.append(dict(familia=family, filas=tot, etiqueta_mala=0,
                               resueltas=0, ambiguas=0, sin_tipaje=0,
                               sin_mapeo=0))
            continue
        cc = [c for c in cl if c is not None]
        bad["tipo"] = [c[0] for c in cc]
        bad["locus"] = [c[1] for c in cc]
        bad["campo1"] = [c[2] for c in cc]
        cand = [candidates(t, l, c, typed(s)) for t, l, c, s
                in zip(bad.tipo, bad.locus, bad.campo1, bad.host__mhc_types_present)]
        bad["candidatos"] = [";".join(c) for c in cand]
        bad["n_candidatos"] = [len(c) for c in cand]
        bad["alelo_rescatado"] = [c[0] if len(c) == 1 else None for c in cand]
        bad["especie"] = species
        bad["clase"] = cls
        bad["familia"] = family
        r = int(bad.alelo_rescatado.notna().sum())
        amb = int((bad.n_candidatos >= 2).sum())
        sm = int((bad.tipo == "serotipo_sin_mapeo").sum())
        st = int((bad.n_candidatos == 0).sum()) - sm
        print(f"{family:8s} {tot:9,d} rows | bad label {len(bad):8,d} "
              f"({len(bad)/tot*100:5.2f} %) -> RESCUED {r:7,d} | ambiguous {amb:7,d} "
              f"| no useful typing {st:7,d} | unmapped serotype {sm:6,d}")
        if r:
            v = bad.alelo_rescatado.value_counts()
            print("          " + ", ".join(f"{k} [{n:,}]" for k, n in v.head(8).items()))
        parts.append(bad[["assay_id", "especie", "clase", "familia",
                          "mhc_restriction__name", "tipo", "n_candidatos",
                          "candidatos", "alelo_rescatado",
                          "mhc_restriction__evidence_code",
                          "antigen_presenting_cell__name",
                          "host__mhc_types_present"]])
        report.append(dict(familia=family, filas=tot, etiqueta_mala=len(bad),
                           resueltas=r, ambiguas=amb, sin_tipaje=st, sin_mapeo=sm))
        del d, bad

    if not parts:
        print("\nNothing to rescue in any family.", file=sys.stderr)
        return 0
    T = pd.concat(parts, ignore_index=True)
    T = T.rename(columns={"mhc_restriction__name": "etiqueta_iedb",
                          "mhc_restriction__evidence_code": "evidencia",
                          "antigen_presenting_cell__name": "linea_celular",
                          "host__mhc_types_present": "tipaje_donante"})
    T["alelo_origen"] = T.alelo_rescatado.where(T.alelo_rescatado.isna(), "tipaje_donante")

    # --- verifications ---
    failures = []
    if T.assay_id.duplicated().any():
        failures.append("duplicate assay_id in the rescue table")
    r = T[T.alelo_rescatado.notna()]
    if (r.n_candidatos != 1).any():
        failures.append("there is a rescue with a candidate count other than 1")
    if not r.candidatos.eq(r.alelo_rescatado).all():
        failures.append("the rescued allele does not match the single candidate")
    if failures:
        print("\nVERIFICATION ERROR:", file=sys.stderr)
        for x in failures:
            print(f"  {x}", file=sys.stderr)
        return 3

    R = pd.DataFrame(report)
    tot_alive = len(ALIVE)
    print("\n=== TOTALS ===")
    print(R.to_string(index=False))
    print(f"\nlabels that do not name a molecule   : {int(R.etiqueta_mala.sum()):,}")
    print(f"RESCUED without ambiguity            : {int(R.resueltas.sum()):,}"
          f"  ({R.resueltas.sum()/tot_alive*100:.2f} % of the dataset)")
    print(f"ambiguous (>=2 candidates)           : {int(R.ambiguas.sum()):,}")
    print(f"no usable typing                     : {int(R.sin_tipaje.sum()):,}")
    print(f"serotypes unmapped by first field    : {int(R.sin_mapeo.sum()):,}")

    args.out.mkdir(parents=True, exist_ok=True)
    written = []
    if args.format in ("parquet", "both"):
        p = args.out / "allele_rescue.parquet"
        T.to_parquet(p, index=False); written.append(p)
    if args.format in ("csv", "both"):
        p = args.out / "allele_rescue.csv"
        T.to_csv(p, index=False); written.append(p)

    man = {
        "generado_por": "data_pipeline/scripts/alleles/rescue_allele_from_typing.py",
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
            "dataset": tot_alive,
            "etiqueta_mala": int(R.etiqueta_mala.sum()),
            "rescatadas": int(R.resueltas.sum()),
            "ambiguas": int(R.ambiguas.sum()),
            "sin_tipaje": int(R.sin_tipaje.sum()),
            "serotipo_sin_mapeo": int(R.sin_mapeo.sum()),
        },
        "evidencia_de_las_rescatadas": r.evidencia.value_counts().to_dict(),
        "lineas_celulares_de_las_rescatadas": r.linea_celular.value_counts().head(10).to_dict(),
        "verificacion": "assay_id unico; todo rescate tiene exactamente un candidato",
        "sha256": {p.name: _sha256(p) for p in written},
    }
    (args.out / "manifest.json").write_text(json.dumps(man, indent=2, ensure_ascii=False,
                                                       default=str))
    print("\nOutput: " + ", ".join(str(p) for p in written))
    print(f"Manifest: {args.out/'manifest.json'}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

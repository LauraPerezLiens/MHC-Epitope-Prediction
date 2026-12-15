#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
finalize_allele_labels.py — MAXIMUM allele assignment, and removal of what cannot
be used.

Note on naming: the rule names that land in the `alelo_origen` column, the
column names of the curated reference CSV, the output CSV names and the manifest
keys stay in Spanish, because they name data written to disk or a versioned
reference file.

WHAT FOR
--------
After the donor-typing rescue (`rescue_allele_from_typing.py` +
`apply_allele_rescue.py`) there were still 158,121 HLA-DR rows, 21,812 class I
serotype rows and an assortment of lone chains and bare families whose label
**does not name a molecule**, and which therefore cannot be given a
pseudosequence. This script exhausts the assignment routes that have a basis and
**deletes the rest**, so that from here on every row of the export names a
specific molecule.

The order matters: each row is resolved by the FIRST rule that can, and the
`alelo_origen` column records which one it was, so any analysis can be redone
excluding the rules one is not convinced by.

THE SEVEN RULES, IN ORDER OF PRECEDENCE
---------------------------------------
R0 `normalizacion_dra`  — EXACT.
    `HLA-DRA*01:01/DRB1*01:01` and `HLA-DRB1*01:01` are **the same molecule**:
    DR's alpha chain is practically monomorphic (everybody expresses DRA*01:01
    and its variants do not change the groove), so the DR molecule is determined
    by the beta chain alone. It is normalised to the beta's name, which
    **merges labels** that until now were counted separately.
    A corollary worth bearing in mind: bare `HLA-DRB1*xx:yy` is already a
    complete molecule, unlike `HLA-DPB1*xx:yy`, where the alpha IS polymorphic
    and is genuinely missing.

R1 `iedb` — the label already names a molecule. Left alone.

R2 `tipaje_donante` — already applied upstream: the donor's typing left a single
    candidate compatible with the label.

R3 `dominancia_drb1` — the candidate set is 1 x DRB1 + 1 x DRB3/4/5. The DRB1 is
    assigned, because DRB1 is expressed substantially more than the secondary
    loci DRB3/DRB4/DRB5, which are moreover present only in some haplotypes.
    🔴 **Deliberate exception: the pair `DRB1*15:01` + `DRB5*01:01` is NOT
    resolved.** That is the DR15 haplotype, the only one in which DRB5*01:01 is
    expressed at a level comparable to DRB1, so the rule does not hold precisely
    where there is most data (24,711 rows). Assigning them to the DRB1 would
    contaminate both `DRB1*15:01` and `DRB5*01:01`, which already has 7,315
    peptides of its own.

R4 `estudio_curado` — the `reference/alleles/study_resolution.csv` table, with
    the external source cited row by row (IPD-IMGT/HLA, Cellosaurus, or the
    article's own title). It is the only rule that depends on manual curation,
    and that is why it lives in a versioned file and not in the code.

R5 `ld_cadena_suelta` — the label names ONE chain of DP or DQ. The missing one is
    filled in from the pairing observed **in our own complete pairs**, and only
    if that pairing dominates above the threshold.
    ⚠️ This is population-level linkage disequilibrium and it can fail in a
    specific donor: measured, C1R has DPA1*02:01 with DPB1*04:01, whereas in the
    population DPB1*04:01 goes with DPA1*01:03 99.7 % of the time. That is why
    this rule applies only when there is NO donor typing.

R6 `serotipo` — a serotype (`HLA-A2`, `HLA-DR1`, `HLA-Cw4`) names a group of
    alleles, not a molecule. It is assigned only if, among the alleles of that
    first field **observed in our dataset**, there is only one (exact
    assignment) or one dominates above the threshold.
    Measured: against the full pseudosequence table the serotypes are useless
    (HLA-A2 covers 760 alleles with 199 distinct pseudosequences); restricted to
    what is observed, 8 class I serotypes come out EXACT and another 9 pass 95 %.

R7 — whatever no rule resolves **is deleted**. These are sets of >=3 candidates
    (pooled multi-donor studies), 2 x DRB1 heterozygotes, bare families with no
    typing, and the ambiguous serotypes.

WHY DELETE RATHER THAN LEAVE THEM WITH A FAMILY LABEL
-----------------------------------------------------
Because the aim is to put the allele in the input (§0.5.3), and a row with no
molecule has no pseudosequence to put there. Keeping it forces either inventing
a vector or training on the family label, which is exactly the family->allele
collapse that §0.6 identified as the cause of the 93.53 % of positives that also
appear as negatives. And there is a further, less obvious reason, which held with even more force
when this script was written: under the label **by sequence** in force between
26 Nov and 14 Dec, a peptide listed as an epitope of the family marked as
positive every window containing it, in every protein, so a positive with no
allele was not a row that could be ignored at training time -- it contaminated
the windows' label. Since Laura's decision of 14 Dec the label is **by the
annotated coordinate**, which confines the damage to the annotated position; the
row still cannot be given a pseudosequence, so it still goes.

The deleted rows **are not lost**: they remain in the raw download and in the
rescued export, and this script's report says how many and why, so the decision
is reversible.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/alleles/finalize_allele_labels.py \\
        --clean data/data_raw_full_20261201_clean_rescatado \\
        --curated reference/alleles/study_resolution.csv \\
        --out data/data_raw_full_20261201_clean_final \\
        --report reports/audits/final_allele_assignment_20261201 \\
        --dominance-threshold 0.95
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

RX_DRA_PAIR = re.compile(r"^HLA-DRA\*[\d:]+/(DRB[1345]\*[\d:]+[A-Z]?)$")
RX_DRB_ALONE = re.compile(r"^HLA-DRB[1345]\*\d+:\d+[A-Z]?$")
RX_PAIR_DPDQ = re.compile(r"^HLA-(D[QP])A1\*([\d:]+)/(D[QP])B1\*([\d:]+)$")
RX_CHAIN_DPDQ = re.compile(r"^HLA-(D[QP])([AB])1\*(\d+:\d+)$")
RX_ALLELE_CI = re.compile(r"^HLA-([ABC])\*(\d{2}):(\d{2,3})[A-Z]?$")
RX_SEROT_CI = re.compile(r"^HLA-(Cw|[ABC])(\d+)$")
RX_SEROT_CII = re.compile(r"^HLA-(D[RQP])(\d+)$")
RX_H2 = re.compile(r"^H2-[A-Z]{1,2}[a-z0-9]+$")
# Class II serotypes that are a split and therefore have NO unique first field:
# DR2 is shared between DRB1*15 and *16, DR5 between *11 and *12, DR52/DR53 are
# the whole DRB3 and DRB4 loci, DQ2 covers DQB1*02:01 and *02:02.
SEROT_CII_SPLIT = {"HLA-DR2", "HLA-DR5", "HLA-DR6", "HLA-DR52", "HLA-DR53",
                   "HLA-DQ1", "HLA-DQ2", "HLA-DQ3", "HLA-DQ4"}
# Class II serotypes whose first field IS unique, with the locus they map to.
SEROT_CII_FIELD = {"HLA-DR1": ("DRB1", "01"), "HLA-DR3": ("DRB1", "03"),
                   "HLA-DR4": ("DRB1", "04"), "HLA-DR7": ("DRB1", "07"),
                   "HLA-DR8": ("DRB1", "08"), "HLA-DR9": ("DRB1", "09"),
                   "HLA-DR10": ("DRB1", "10"), "HLA-DR11": ("DRB1", "11"),
                   "HLA-DR12": ("DRB1", "12"), "HLA-DR13": ("DRB1", "13"),
                   "HLA-DR14": ("DRB1", "14"), "HLA-DR15": ("DRB1", "15"),
                   "HLA-DR16": ("DRB1", "16"),
                   # DR17 and DR18 are the splits of DR3, both DRB1*03
                   "HLA-DR17": ("DRB1", "03"), "HLA-DR18": ("DRB1", "03"),
                   "HLA-DQ7": ("DQB1", "03"), "HLA-DQ8": ("DQB1", "03"),
                   "HLA-DQ9": ("DQB1", "03")}
# The DR15 pair: DRB5*01:01 is expressed at a level comparable to DRB1 and the
# dominance rule does not hold. See the docstring, R3.
PAIR_DR15 = "HLA-DRB1*15:01;HLA-DRB5*01:01"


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


def normalize_dra(a: str) -> str:
    """R0: DR's alpha is monomorphic, so the beta names the molecule."""
    m = RX_DRA_PAIR.match(a)
    return "HLA-" + m.group(1) if m else a


def names_a_molecule(a: str) -> bool:
    """A label that identifies a single MHC molecule.

    For DR the beta is enough (R0). For DP and DQ both chains are needed,
    because there the alpha is polymorphic too. In mouse the haplotype (H2-Kb,
    H2-IAb) is already the molecule.
    """
    if RX_DRB_ALONE.match(a) or RX_PAIR_DPDQ.match(a) or RX_ALLELE_CI.match(a):
        return True
    if RX_H2.match(a):
        return True
    if "mutant" in a:
        return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True, type=Path)
    ap.add_argument("--curated", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--report", required=True, type=Path)
    ap.add_argument("--dominance-threshold", type=float, default=0.95)
    ap.add_argument("--format", choices=["parquet", "csv", "both"], default="parquet")
    args = ap.parse_args()
    repo = Path(__file__).resolve().parents[3]
    U = args.dominance_threshold

    files = sorted(args.clean.rglob("mhc_export_full_slim.parquet"))
    if not files:
        print(f"ERROR: no mhc_export_full_slim.parquet under {args.clean}",
              file=sys.stderr)
        return 2

    # ---------- pass 1: inventory for the rules that depend on the data
    # R5 needs the observed alpha/beta pairing; R6 needs to know which alleles
    # of each first field really exist and with how many peptides.
    print("=== pass 1: inventory")
    peptides_per_allele: Counter = Counter()
    pairs: dict[tuple[str, str, str], Counter] = defaultdict(Counter)
    tables = {}
    for f in files:
        d = pd.read_parquet(f)
        d["al0"] = d.mhc_restriction__name.astype(str).str.strip().map(normalize_dra)
        tables[f] = d
        for a, n in d.groupby("al0").epitope__name.nunique().items():
            peptides_per_allele[a] += int(n)
        for a in d.al0.unique():
            m = RX_PAIR_DPDQ.match(a)
            if m:
                loc, alpha, _, beta = m.groups()
                n = int((d.al0 == a).sum())
                pairs[(loc, "B", beta)][alpha] += n
                pairs[(loc, "A", alpha)][beta] += n

    # --- R5: lone beta -> alpha (and the other way round), if it dominates
    complete_chain = {}
    for (loc, side, val), c in pairs.items():
        tot = sum(c.values())
        other, n = c.most_common(1)[0]
        if tot >= 30 and n / tot >= U:
            complete_chain[(loc, side, val)] = (other, n / tot, tot)

    # --- R6: serotype -> allele, if unique or dominant
    groups_ci: dict[tuple[str, str], Counter] = defaultdict(Counter)
    groups_cii: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for a, n in peptides_per_allele.items():
        if n <= 0:
            continue
        m = RX_ALLELE_CI.match(a)
        if m:
            groups_ci[(m.group(1), m.group(2))][a] += n
        m = RX_DRB_ALONE.match(a)
        if m:
            loc, field = a[4:].split("*")[0], a.split("*")[1].split(":")[0]
            groups_cii[(loc, field)][a] += n
        m = RX_PAIR_DPDQ.match(a)
        if m:
            loc, _, _, beta = m.groups()
            groups_cii[(loc + "B1", beta.split(":")[0])][a] += n

    def resolve_serotype(a: str):
        m = RX_SEROT_CI.match(a)
        if m:
            loc = "C" if m.group(1) == "Cw" else m.group(1)
            c = groups_ci.get((loc, m.group(2).zfill(2)), Counter())
        elif a in SEROT_CII_SPLIT:
            return None
        elif a in SEROT_CII_FIELD:
            loc, field = SEROT_CII_FIELD[a]
            c = groups_cii.get((loc, field.zfill(2)), Counter())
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

    # --- R4: curated table
    CUR = pd.read_csv(args.curated, dtype=str)
    curated = {(str(r.pmid).split(".")[0], r.familia, r.etiqueta_entrada): r.alelo_salida
               for r in CUR.itertuples()}
    print(f"  rules ready: R4 {len(curated)} curated entries, "
          f"R5 {len(complete_chain)} completable chains, "
          f"dominance threshold {U:.0%}")

    # ---------- pass 2: assign and filter
    print("\n=== pass 2: assignment")
    reasons: Counter = Counter()
    dropped: Counter = Counter()
    detail = []
    args.out.mkdir(parents=True, exist_ok=True)
    tot_in = tot_out = 0

    # The resolution depends only on (pmid, label, candidates, previous origin),
    # and there are a few thousand such combinations for 2.15 M rows. It is
    # resolved once per combination and spread with a merge.
    # (The first version decided row by row in a Python loop: besides being slow
    #  it was QUADRATIC, because it rebuilt the whole label Series on every
    #  iteration to compare against the normalised one. 43 min without
    #  finishing.)
    def resolve(fam: str, pmid: str, raw: str, a: str, c: str, o: str):
        if names_a_molecule(a):
            if a != raw:
                return a, "normalizacion_dra"
            return a, ("tipaje_donante" if o == "tipaje_donante" else "iedb")
        if (pmid, fam, a) in curated:
            return curated[(pmid, fam, a)], "estudio_curado"
        if c and c != PAIR_DR15:
            parts = c.split(";")
            b1 = [x for x in parts if x.startswith("HLA-DRB1*")]
            sec = [x for x in parts if re.match(r"^HLA-DRB[345]\*", x)]
            if len(parts) == 2 and len(b1) == 1 and len(sec) == 1:
                return b1[0], "dominancia_drb1"
        m = RX_CHAIN_DPDQ.match(a)
        if m and not c:
            r = complete_chain.get((m.group(1), m.group(2), m.group(3)))
            if r:
                loc, side, val = m.group(1), m.group(2), m.group(3)
                name = (f"HLA-{loc}A1*{r[0]}/{loc}B1*{val}" if side == "B"
                        else f"HLA-{loc}A1*{val}/{loc}B1*{r[0]}")
                return name, "ld_cadena_suelta"
        r = resolve_serotype(a)
        if r:
            return r[0], f"serotipo_{r[1]}"
        return None, "sin_asignar"

    for f, d in tables.items():
        species, cls, fam = f.parts[-4], f.parts[-3], f.parts[-2]
        K = pd.DataFrame({
            "pmid": d.reference__pmid.astype(str).str.split(".").str[0],
            "cruda": d.mhc_restriction__name.astype(str).str.strip(),
            "al0": d.al0,
            "cand": (d.alelo_candidatos.fillna("") if "alelo_candidatos" in d.columns
                     else pd.Series("", index=d.index)),
            "orig": (d.alelo_origen.astype(str) if "alelo_origen" in d.columns
                     else pd.Series("iedb", index=d.index)),
        })
        uniq = K.drop_duplicates().reset_index(drop=True)
        res = [resolve(fam, r.pmid, r.cruda, r.al0, r.cand, r.orig)
               for r in uniq.itertuples()]
        uniq["alelo_final"] = [x[0] for x in res]
        uniq["alelo_origen_final"] = [x[1] for x in res]
        print(f"  {fam:<8} unique combinations: {len(uniq):,} for {len(d):,} rows")
        M = K.merge(uniq, on=["pmid", "cruda", "al0", "cand", "orig"], how="left")
        assert len(M) == len(d), "the resolution merge changed the row count"
        d = d.assign(alelo_final=M.alelo_final.values,
                     alelo_origen_final=M.alelo_origen_final.values)
        ok = d.alelo_final.notna()
        for o, n in Counter(d.alelo_origen_final[ok]).items():
            reasons[o] += n
        for a, n in Counter(d.al0[~ok]).items():
            dropped[f"{fam}:{a}"] += n
            detail.append({"familia": fam, "etiqueta": a, "filas": int(n)})

        S = d[ok].copy()
        S["mhc_restriction__name"] = S.alelo_final
        S = S.drop(columns=["al0", "alelo_final"]).rename(
            columns={"alelo_origen_final": "alelo_origen"})
        if "alelo_origen" in S.columns and S.columns.tolist().count("alelo_origen") > 1:
            S = S.loc[:, ~S.columns.duplicated(keep="last")]
        od = args.out / species / cls / fam
        od.mkdir(parents=True, exist_ok=True)
        if args.format in ("parquet", "both"):
            S.to_parquet(od / "mhc_export_full_slim.parquet", index=False)
        if args.format in ("csv", "both"):
            S.to_csv(od / "mhc_export_full_slim.csv", index=False)
        # tcell is copied as it is: it does not enter the windows (finding Q)
        tc = f.parent / "tcell_export_full_slim.parquet"
        if tc.exists():
            pd.read_parquet(tc).to_parquet(od / tc.name, index=False)
        tot_in += len(d); tot_out += len(S)
        print(f"  {fam:<8} {len(d):>8,} -> {len(S):>8,}  "
              f"({(len(d)-len(S))/max(len(d),1)*100:5.2f} % out)  "
              f"alleles {S.mhc_restriction__name.nunique()}")

    # ---------- report
    print(f"\n{'':-<70}")
    print(f"input rows    : {tot_in:,}")
    print(f"rows kept     : {tot_out:,}  ({tot_out/tot_in*100:.2f} %)")
    print(f"rows deleted  : {tot_in-tot_out:,}  "
          f"({(tot_in-tot_out)/tot_in*100:.2f} %)")
    print("\n=== assignments per rule")
    for o, n in reasons.most_common():
        print(f"  {o:<22s} {n:>9,}")
    print("\n=== deleted, the 20 largest")
    for k, n in dropped.most_common(20):
        print(f"  {k:<34s} {n:>8,}")

    args.report.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(detail).sort_values("filas", ascending=False).to_csv(
        args.report / "dropped_by_label.csv", index=False)
    pd.DataFrame([{"locus": k[0], "lado": k[1], "cadena": k[2],
                   "completa_con": v[0], "dominancia": round(v[1], 4), "n": v[2]}
                  for k, v in sorted(complete_chain.items())]).to_csv(
        args.report / "chain_ld.csv", index=False)
    man = {
        "generado_por": "data_pipeline/scripts/alleles/finalize_allele_labels.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": git_commit(repo),
        "entrada": str(args.clean), "curado": str(args.curated),
        "umbral_dominante": U,
        "filas_entrada": tot_in, "filas_conservadas": tot_out,
        "filas_borradas": tot_in - tot_out,
        "asignaciones_por_regla": dict(reasons),
        "dropped_by_label": {k: int(v) for k, v in dropped.most_common()},
        "reglas": ["R0 normalizacion_dra (exacta)", "R1 iedb", "R2 tipaje_donante",
                   "R3 dominancia_drb1 (excluye el par DR15)", "R4 estudio_curado",
                   "R5 ld_cadena_suelta", "R6 serotipo (exacto o dominante)",
                   "R7 sin_asignar -> borrada"],
    }
    (args.out / "manifest_asignacion.json").write_text(
        json.dumps(man, indent=2, ensure_ascii=False))
    (args.report / "manifest.json").write_text(
        json.dumps(man, indent=2, ensure_ascii=False))
    print(f"\nOutput: {args.out}\nReport: {args.report}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

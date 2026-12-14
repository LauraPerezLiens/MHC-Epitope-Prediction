#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
build_allele_pseudosequences.py — The 34-aa pseudosequence per allele.

Note on naming: the `estado` column's values (`tabla_clase_I`,
`mutante_desde_salvaje`, `derivada_propia`, ...), the other column names, the
reference CSV's column names and the manifest keys stay in Spanish, because they
name data written to disk and read by `attach_allele_pseudosequence.py` and
`rows_lost_per_allele.py`.

WHAT FOR
--------
First executable step of priority §0.5.3 of CLAUDE.md, the allele in the input.
Produces the `allele -> 34-aa pseudosequence` table the loader will need in order
to concatenate the groove's chemistry to the fragment.

It covers the FOUR routes that are resolvable today:

  a) **class I by lookup** in `reference/pseudosequences/pseudosequences.netmhcpan.34aa.csv`
  b) **class II by lookup** in NetMHCIIpan's official table,
     `reference/pseudosequences/official_dtu_20261201/pseudosequence.2016.all.X.dat`
  c) **lab mutants** of both classes, built from the wild type
  d) **our own derivations** from `reference/alleles/own_derivations.csv`, today
     only `H2-IAg7` (the NOD mouse), which the official table does not carry

CLASS II: IT DID NOT HAVE TO BE DERIVED, IT WAS PUBLISHED
---------------------------------------------------------
On 1 Dec 2026 it was found that the supplementary material of the NAR article is
**freely accessible** and carries the official class II pseudosequence table, so
**DTU's academic licence is not needed, nor is deriving anything with the 4.0 Å
criterion**, which was the fallback decision of 30 Nov. It is 5,639 molecules.
Provenance, SHA-256 and what it certifies are in
`reference/pseudosequences/official_dtu_20261201/README.md`.

Coverage measured over the dataset's 158 class II alleles: **147 alleles and
550,641 rows by lookup (98.81 %)**, plus `H2-IAg7` (6,529 rows) and 3 mutants.
80 rows are left unresolved, 0.014 % of class II.

> **The peptide `train_*`/`test_*` files that came in the same tar were NOT kept
> and must not be used**: training on NetMHCpan's or NetMHCIIpan's data
> contaminates the benchmark against those same predictors (§0.7.3), which
> §0.5.7 requires for publishing. The pseudosequence table is a reference
> encoding of the groove and using it IS legitimate.

THE MUTANTS DO NOT NEED THE FULL SEQUENCE
-----------------------------------------
This is the finding that makes this step cheap. The pseudosequence is 34 specific
positions of the mature protein, so a point mutation can only do two things:

  - **it falls inside the 34**: that character is substituted and nothing else.
    Before substituting, it is checked that the table's residue is the wild type
    the mutant's name declares; if it does not match, the script ABORTS, because
    either the numbering is not the mature one or the base allele is not the one
    we think.
  - **it falls outside the 34**: the pseudosequence is **identical** to the wild
    type's, and it is recorded as such in `mutaciones_fuera_34`.

Not one sequence has to be downloaded from IPD-IMGT/HLA for this. Measured on
1 Dec 2026 over the dataset's 12 class I mutants: 17 mutations, **13 inside the
34 with all 13 wild-type residues correct (zero discrepancies)** and 4 outside.
All 12 change their pseudosequence, because every one has at least one mutation
inside the groove.

THE 34 POSITIONS
----------------
**Class I**, in MATURE protein numbering, without the 24-aa signal peptide.
Certified on 30 Nov 2026 by content: extracting them from UniProt sequence P04439
reproduces 34/34 characters of the table's `HLA-A0301` entry. And on 1 Dec the
whole table was certified against the official `MHC_pseudo.dat`: 11,339 identical
entries and **zero discrepancies**, which closes the debt of §0.7.1.

**Class II**, also in mature numbering, certified on 1 Dec 2026 against the
official table by the same method:

  - **15 from the alpha chain**, DRA signal peptide = **25** aa. Extracting them
    from UniProt **P01903** gives `QEFFIASGAAVDAIM`, which are the first 15
    characters of **every** DRB entry of the official table, because DRA is
    practically monomorphic: **15/15**.
  - **19 from the beta chain**, DRB signal peptide = **29** aa. Extracting them
    from UniProt **P01911** gives the `DRB1_1501` entry exactly: **19/19**. Just
    as P04439 turned out to be `A*03:01` and not `A*01:01`, **P01911 is
    `DRB1*15:01`**.

The beta mapping was corroborated further against independent literature with
rheumatoid arthritis's shared epitope at beta70-71-74: `DRB1*04:01` gives QKA
(the `QKRAA`), `*04:04` QRA, `*04:02` DEA (the protective `DERAA`) and `*15:01`
QAA. All four exact.

In mouse the signal peptide is different: **27 aa** for the I-A beta chain,
validated by reproducing the beta stretch of `H-2-IAd` from P01921 (19/19).

TWO DEFECTS OF THE REFERENCE TABLE, FOUND WHILE USING IT
--------------------------------------------------------
1. **TWO naming conventions coexist and neither covers the whole table.**
   11,144 of the 13,008 entries carry a colon (`HLA-A24:87`) and 1,864 do not
   (`HLA-A0201`); only 1,628 are in both. In HLA-A, 3,261 of 3,739 have a colon.
   That is why this script **tries both forms**: looking only for the
   separatorless form leaves out alleles that ARE in the file, which is what
   happened to the 30 Nov inventory with `HLA-A*24:87`.

2. **`HLA-B51:12` appears twice with DIFFERENT pseudosequences**
   (`...FTNTYENALYWTY...` and `...FTNTYENIADWTY...`). Of the file's 11 repeated
   keys, 10 are identical and harmless copies; that one is not. A
   `set_index().to_dict()` would have silently kept the last. Here the
   conflicting keys **are removed from the lookup** and, if a dataset allele
   needed one, it comes out with `estado = conflicto_en_tabla` instead of with a
   pseudosequence picked at random. Today B*51:12 is not in the dataset.

Both things reinforce the warning of §0.7.1: that file arrived in the repository
with no manifest and no version, and **it has at least one contradictory entry**.

A NOMENCLATURE TRAP
-------------------
IPD-IMGT/HLA's expression suffixes (`L`, `S`, `C`, `A`, `Q`, `N`) come after the
fourth field and **are not a different protein**: `HLA-A*30:14L` is allele
A*30:14 with low surface expression, and its pseudosequence is `HLA-A3014`,
which is in the table. They are normalised, and that recovers 20 rows the 30 Nov
inventory had wrongly classified as a low-resolution serotype.

**The exception is `N`: a null allele is not expressed, so there is no molecule
on the surface and giving it a pseudosequence is not appropriate.** It is marked
`estado = alelo_nulo`. Today the dataset has none; the case is covered so that,
if one appears, it does not get in through the back door.

IN CLASS II ONE MUST KNOW WHICH CHAIN THE MUTATION IS IN, AND IT IS DEDUCED
---------------------------------------------------------------------------
`H2-IEk alpha E11Q, D66N mutant` says so; `HLA-DRA*01:01/DRB1*03:01 Q74R mutant`
does not. And the position alone is not enough: **11 is in both lists**. Instead
of guessing from the token order, the chain is deduced verifiably:

  both chains are tried and the one that (a) contains that position and
  (b) has in it **the wild-type residue the name declares** is kept.

If the position is in neither list, the mutation falls outside the 34 and the
pseudosequence is the wild type's. If it fits both, the word `alpha`/`beta` in
the name decides, and without it the run aborts. Measured over the dataset's 5
class II mutants, the criterion resolves them all unambiguously: `S57D` and
`Q74R` exist only in beta, `D66N` only in alpha, `E11Q` is in both but only
alpha has the `E`, and `H56P` and `F54C` fall outside the 34.

A MUTANT WHOSE WILD TYPE DOES NOT MATCH IS NOT RESOLVED, BUT DOES NOT BRING DOWN THE RUN
----------------------------------------------------------------------------------------
If the declared wild-type residue does not match, the script ABORTS (class I) or
marks `mutante_incoherente` (class II), and it must go on doing so: it means the
numbering is not the mature one or the base allele is not the one we think.

There is ONE exception, recognised on 2 Dec 2026 and settled by the sequence
itself: **the inverted notation**, with the mutant residue written first.
`HLA-DRA*01:01/DRB1*03:01 Q74R mutant` declares `Q` at beta74, but beta74 is
**`R`**. Verified against the primary source (IPD-IMGT/HLA `DRB_prot.fasta`,
`DRB1*03:01:01:01`, 29-aa signal): beta74 = `R`, and the 19 beta positions
reproduce the official table's stretch EXACTLY, so the offset and the table are
right and what is back to front is the name.

The argument needs no literature and is self-contained: the name names two
residues and one position; the wild type has one of the two (`R`); therefore the
mutant is the other (`Q`). `beta74 R->Q` is applied. (And it fits where those
rows come from: thyroglobulin and the TSH receptor, PMID 19776016 and 26703475,
which is the literature on DR3's beta74 residue in Graves' disease, where the
control is precisely the mutant with Gln at 74.)

The detection is deliberately narrow: **exactly one** chain is required to have
the declared mutant residue at that position. Otherwise it stays incoherent. It
is counted in the `notacion_invertida` column and in the manifest, so it is
never a silence; `--abort-on-incoherent-mutant` restores the strict behaviour
for whatever is left unresolved.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/alleles/build_allele_pseudosequences.py \\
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

# The 34 polymorphic positions within 4.0 A of the peptide, in mature-protein
# numbering. 118 and 158 make contact through water molecules.
POSITIONS_34 = (
    7, 9, 24, 45, 59, 62, 63, 66, 67, 69, 70, 73, 74, 76, 77, 80, 81, 84,
    95, 97, 99, 114, 116, 118, 143, 147, 150, 152, 156, 158, 159, 163, 167, 171,
)
INDEX_34 = {p: i for i, p in enumerate(POSITIONS_34)}

# Class II: 15 from the alpha chain + 19 from the beta, same 4.0 A criterion
# (Karosiene et al., NetMHCIIpan-3.0), also in mature numbering. The
# pseudosequence concatenates alpha and then beta, so a beta position's index is
# offset by alpha's 15.
POSITIONS_II_ALPHA = (9, 11, 22, 24, 31, 52, 53, 58, 59, 61, 65, 66, 68, 72, 73)
POSITIONS_II_BETA = (9, 11, 13, 26, 28, 30, 47, 57, 67, 70, 71, 74, 77, 78,
                      81, 85, 86, 89, 90)
INDEX_II = {
    "alfa": {p: i for i, p in enumerate(POSITIONS_II_ALPHA)},
    "beta": {p: i + len(POSITIONS_II_ALPHA) for i, p in enumerate(POSITIONS_II_BETA)},
}

AA_CANONICAL = set("ACDEFGHIKLMNPQRSTVWY")
# `X` = an UNDETERMINED residue, and it is the official source that writes it:
# 1,682 of the 5,639 class II entries carry one. It is systematic, not noise: in
# every DQ it is the same position (alpha53) and in H2-IAq/H2-IAu it is alpha9
# and alpha11. It is accepted (Laura's decision, 1 Dec 2026) because ProtT5 has X
# in its vocabulary and because dropping it would remove 32,100 rows, 1.571 % of
# the dataset and nearly all of them HLA-DQ, which is precisely the family with
# the worst ROC-AUC (0.6418) and the one this experiment is meant to fix. It is
# counted in the `n_x` column.
AA_ALLOWED = AA_CANONICAL | {"X"}

# A point mutation: wild-type residue, position, new residue.
RX_MUTATION = re.compile(r"\b([ACDEFGHIKLMNPQRSTVWY])(\d{1,3})([ACDEFGHIKLMNPQRSTVWY])\b")

# Four-field human class I, with an optional expression suffix.
RX_HLA_I = re.compile(r"HLA-([ABCEFG])\*(\d+):(\d+)([NLSCAQ]?)$")
RX_MOUSE_I = re.compile(r"H2-([KDL][a-z0-9]+)$")

CLASS_I_FAMILIES = {"HLA-A", "HLA-B", "HLA-C", "H2-K", "H2-D", "H2-L"}

# --- class II, the naming conventions exactly as IEDB writes them ---
# After the slash the beta locus does NOT carry the `HLA-` prefix:
#   HLA-DRB1*12:01 | HLA-DRA*01:01/DRB1*03:01 | HLA-DQA1*05:05/DQB1*03:01
# Only the beta chain is used in DR: the alpha is monomorphic and the official
# table uses a single one for all 5,625 human entries.
RX_DRB = re.compile(r"(?:HLA-DRA\*\d+:\d+/|HLA-)(DRB[1-9])\*(\d+):(\d+)[NLSCAQ]?$")
# Explicit alpha/beta pair of DP and DQ.
RX_DPQ = re.compile(r"HLA-(D[PQ])A1\*(\d+):(\d+)[NLSCAQ]?/"
                    r"(?:HLA-)?(D[PQ])B1\*(\d+):(\d+)[NLSCAQ]?$")
# Mouse: the haplotype IS already the molecule.
RX_MOUSE_II = re.compile(r"H2-(I[AE][A-Za-z0-9]+)$")


def _git_commit(repo: Path) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        h = r.stdout.strip()
        if not h:
            return None
        # §19 asks for the commit AND the state of the tree: a manifest pointing
        # at a clean commit when it was not makes what ran irreproducible.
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


def table_keys(name: str) -> tuple[list[str], str | None]:
    """An IEDB name -> candidate keys of the NetMHCpan table.

    Returns (keys, reason_if_there_are_none). BOTH forms the file uses are
    returned, separatorless and with a colon, because neither covers it whole:
    `HLA-A0201` is only there without a colon and `HLA-A24:87` only with one.
    """
    if not isinstance(name, str) or not name.strip():
        return [], "nombre_vacio"
    v = name.strip()

    m = RX_HLA_I.fullmatch(v)
    if m:
        locus, field1, field2, suffix = m.groups()
        if suffix == "N":
            # A null allele: not expressed on the surface. There is no molecule
            # presenting peptides, so a pseudosequence would be fictional.
            return [], "alelo_nulo"
        return [f"HLA-{locus}{field1}{field2}", f"HLA-{locus}{field1}:{field2}"], None

    m = RX_MOUSE_I.fullmatch(v)
    if m:
        # The mouse has no four-field resolution: Kb IS already the allele.
        return [f"H-2-{m.group(1)}"], None

    return [], "no_nombra_una_molecula"


def table_keys_ii(name: str) -> tuple[list[str], str | None]:
    """An IEDB name -> candidate keys of the NetMHCIIpan table.

    Four conventions, all present in `pseudosequence.2016.all.X.dat`:

        HLA-DRB1*12:01              -> DRB1_1201
        HLA-DRA*01:01/DRB1*03:01    -> DRB1_0301   (DRA is monomorphic)
        HLA-DPA1*01:03/DPB1*04:01   -> HLA-DPA10103-DPB10401
        HLA-DQA1*05:05/DQB1*03:01   -> HLA-DQA10505-DQB10301
        H2-IAb                      -> H-2-IAb

    In DR the table uses **a single alpha chain** for all 5,625 human entries, so
    the `HLA-DRA*01:0x/` prefix is discarded on purpose: it is not that
    information is ignored, it is that DRA contributes none. The same holds for
    `DRA*01:02` against `*01:01`.
    """
    if not isinstance(name, str) or not name.strip():
        return [], "nombre_vacio"
    v = name.strip()

    m = RX_DRB.fullmatch(v)
    if m:
        locus, field1, field2 = m.groups()
        return [f"{locus}_{field1}{field2}"], None

    m = RX_DPQ.fullmatch(v)
    if m:
        iso_a, a1, a2, iso_b, b1, b2 = m.groups()
        return [f"HLA-{iso_a}A1{a1}{a2}-{iso_b}B1{b1}{b2}"], None

    m = RX_MOUSE_II.fullmatch(v)
    if m:
        return [f"H-2-{m.group(1)}"], None

    return [], "no_nombra_una_molecula"


def mutation_chain(pos: int, wt: str, mu: str, ps: str,
                   hint: str | None) -> tuple[str | None, str]:
    """Decide whether a class II mutation is in the alpha or the beta chain.

    The position alone is not enough: 11 is in both lists. Both are tried and the
    one that contains that position AND has in it the wild-type residue the name
    declares is kept. Returns (chain, reason).

    If no chain has the declared wild type but one of them has the declared
    MUTANT residue, the name's notation is the other way round (mutant first).
    That is a real and resolvable case, not an incoherence: see the header on
    `Q74R`. It returns `notacion_invertida`, and then the real wild type is `mu`
    and the real mutant is `wt`.
    """
    fit = [c for c in ("alfa", "beta")
           if pos in INDEX_II[c] and ps[INDEX_II[c][pos]] == wt]
    if len(fit) == 1:
        return fit[0], "residuo_salvaje_unico"
    if not fit:
        if pos not in INDEX_II["alfa"] and pos not in INDEX_II["beta"]:
            return None, "fuera_de_las_34"
        inverted = [c for c in ("alfa", "beta")
                    if pos in INDEX_II[c] and ps[INDEX_II[c][pos]] == mu]
        if len(inverted) == 1:
            return inverted[0], "notacion_invertida"
        return None, "salvaje_no_coincide"
    # It fits both: only the word in the name can break the tie.
    if hint in ("alfa", "beta"):
        return hint, "empate_resuelto_por_el_nombre"
    return None, "empate_sin_pista"


def chain_hint(name: str) -> str | None:
    """`H2-IEk alpha E11Q` -> 'alfa'. Used only to break ties."""
    v = name.lower()
    if "alpha" in v or "alfa" in v:
        return "alfa"
    if "beta" in v:
        return "beta"
    return None


def parse_mutant(name: str) -> tuple[str, list[tuple[str, int, str]]]:
    """`HLA-B*27:05 D74Y D77N mutant` -> ('HLA-B*27:05', [(D,74,Y), (D,77,N)]).

    The mutations are ALWAYS read from the name, never from the `mutaciones`
    column of the 30 Nov inventory, which lost the second one of this very
    allele: it had only `D77N` and left out `D74Y`, which also falls inside
    the 34.
    """
    # `mutant` can sit in the middle and not only at the end: in
    # `HLA-DRA*01:01 F54C mutant/DRB1*01:01` it ended up stuck to the slash and
    # the base matched no naming convention.
    v = re.sub(r"\bmutant\b", "", name.strip(), flags=re.IGNORECASE)
    muts = [(wt, int(pos), mu) for wt, pos, mu in RX_MUTATION.findall(v)]
    base = v
    for wt, pos, mu in muts:
        base = base.replace(f"{wt}{pos}{mu}", "")
    # The chain word was already read separately with `chain_hint`; in the base
    # it gets in the way, because `H2-IEk alpha` matches no convention.
    base = re.sub(r"\b(alpha|alfa|beta)\b", "", base, flags=re.IGNORECASE)
    base = base.replace(",", " ")
    # `DRA*01:01 F54C mutant/DRB1*01:01` leaves the slash stuck to the gap.
    base = re.sub(r"\s+", " ", base).replace(" /", "/").replace("/ ", "/").strip()
    return base, muts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True, type=Path,
                    help="clean export directory (census of alleles and rows)")
    ap.add_argument("--table", type=Path,
                    default=Path("reference/pseudosequences/pseudosequences.netmhcpan.34aa.csv"))
    ap.add_argument("--table-ii", type=Path,
                    default=Path("reference/pseudosequences/official_dtu_20261201/"
                                 "pseudosequence.2016.all.X.dat"),
                    help="NetMHCIIpan's official class II table (15 alpha + 19 beta)")
    ap.add_argument("--derived", type=Path,
                    default=Path("reference/alleles/own_derivations.csv"),
                    help=("pseudosequences we derived ourselves for alleles no "
                          "official table carries, with their provenance"))
    ap.add_argument("--abort-on-incoherent-mutant", action="store_true",
                    help=("abort if a class II mutant's wild-type residue does not "
                          "match, instead of leaving it unresolved"))
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--format", choices=("parquet", "csv", "both"), default="parquet",
                    help=("output format. Only Parquet by default (Laura's decision\n"
                          "of 27 Nov); here the table is a few hundred rows, so\n"
                          "`both` costs nothing if you want to look at it by eye."))
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]

    # ---------------- allele census, from the clean export ----------------
    # 14 Dec 2026: BOTH exports. Until today only `mhc` was censused, because
    # `tcell` did not enter the windows, and the consequence was measured when
    # it did: the eleven families' windows carry 450 distinct alleles and the
    # table resolved 355, with ALL 103 missing ones coming exclusively from
    # `tcell` (4,333 of its rows). `mhc` on its own was resolved 100 %.
    files = sorted(args.clean.rglob("mhc_export_full_slim.parquet"))
    files += sorted(args.clean.rglob("tcell_export_full_slim.parquet"))
    if not files:
        print(f"ERROR: no *_export_full_slim.parquet under {args.clean}",
              file=sys.stderr)
        return 2

    rows = []
    for f in files:
        species, cls, family = f.parts[-4], f.parts[-3], f.parts[-2]
        d = pd.read_parquet(f, columns=["mhc_restriction__name"])
        g = d.mhc_restriction__name.fillna("").value_counts()
        for allele, n in g.items():
            rows.append({"especie": species, "clase": cls, "familia": family,
                         "alelo": allele, "filas": int(n)})
    # The same allele appears once per export for the same family, so the rows
    # are added up: otherwise the census would carry the key twice and the
    # output table would have duplicate entries for it.
    census = (pd.DataFrame(rows)
              .groupby(["especie", "clase", "familia", "alelo"], as_index=False)
              .filas.sum()
              .sort_values(["clase", "familia", "filas"],
                           ascending=[True, True, False]))
    print(f"alleles in the export: {len(census)} | rows {census.filas.sum():,}")

    # ---------------- class I table ----------------
    tab = pd.read_csv(args.table)
    if set(tab.columns) != {"allele", "pseudosequence"}:
        print(f"ERROR: unexpected columns in {args.table}: {tab.columns.tolist()}",
              file=sys.stderr)
        return 2
    bad = tab[tab.pseudosequence.str.len() != 34]
    if len(bad):
        print(f"ERROR: {len(bad)} table entries are not 34 aa long",
              file=sys.stderr)
        return 2
    # Repeated keys: harmless if the copies are identical, poison if not.
    # `HLA-B51:12` has two different pseudosequences in the file, and a
    # `to_dict()` would have kept the last one without saying a word.
    n_unique = tab.groupby("allele").pseudosequence.nunique()
    conflicting = set(n_unique[n_unique > 1].index)
    duplicated_keys = int(tab.allele.duplicated().sum())
    PS = {k: v for k, v in tab.set_index("allele").pseudosequence.to_dict().items()
          if k not in conflicting}
    print(f"class I table: {len(PS):,} usable keys, all 34 aa "
          f"| {duplicated_keys} repeated entries, {len(conflicting)} in conflict: "
          f"{sorted(conflicting) or 'none'}")

    # ---------------- class II table ----------------
    # `key<TAB>34 aa` format of NetMHCIIpan's official table. Same treatment of
    # repeated keys as in class I: if two copies disagree, the key is removed
    # instead of silently keeping the last one.
    seen: dict[str, set[str]] = {}
    for line in args.table_ii.read_text().splitlines():
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        seen.setdefault(parts[0], set()).add(parts[1])
    bad_ii = {k: v for k, v in seen.items()
              if any(len(s) != 34 for s in v)}
    if bad_ii:
        print(f"ERROR: {len(bad_ii)} entries of {args.table_ii} are not 34 aa long",
              file=sys.stderr)
        return 2
    conflicting_ii = {k for k, v in seen.items() if len(v) > 1}
    PS_II = {k: next(iter(v)) for k, v in seen.items() if k not in conflicting_ii}
    print(f"class II table: {len(PS_II):,} usable keys, all 34 aa "
          f"| {len(conflicting_ii)} in conflict: "
          f"{sorted(conflicting_ii) or 'none'}")

    # ---------------- our own derivations ----------------
    DERIV: dict[str, str] = {}
    if args.derived.exists():
        dv = pd.read_csv(args.derived)
        for t in dv.itertuples(index=False):
            if len(str(t.pseudosecuencia)) != 34:
                print(f"ERROR: the derivation of {t.alelo} is not 34 aa long",
                      file=sys.stderr)
                return 2
            DERIV[str(t.alelo)] = str(t.pseudosecuencia)
        print(f"own derivations: {len(DERIV)} ({', '.join(sorted(DERIV))})")
    else:
        print(f"WARNING: {args.derived} does not exist; no own derivations")

    # ---------------- resolution, allele by allele ----------------
    out_rows = []
    abort: list[str] = []
    incoherent_list: list[str] = []
    for r in census.itertuples(index=False):
        row = {"especie": r.especie, "clase": r.clase, "familia": r.familia,
               "alelo": r.alelo, "filas": r.filas, "alelo_base": None,
               "clave_tabla": None, "fuente": None, "mutaciones": None,
               "cadenas_mutadas": None, "n_x": 0,
               "mutaciones_en_34": 0, "mutaciones_fuera_34": 0,
               "notacion_invertida": 0,
               "pseudosecuencia": None, "igual_al_salvaje": None,
               "estado": None}

        is_mutant = "mutant" in r.alelo.lower()
        if is_mutant:
            base, muts = parse_mutant(r.alelo)
            row["alelo_base"] = base
            row["mutaciones"] = ";".join(f"{w}{p}{m}" for w, p, m in muts) or None
        else:
            base, muts = r.alelo, []

        is_class_i = r.familia in CLASS_I_FAMILIES
        TAB = PS if is_class_i else PS_II
        conf = conflicting if is_class_i else conflicting_ii

        candidate_keys, reason = (table_keys(base) if is_class_i
                              else table_keys_ii(base))
        if not candidate_keys:
            row["estado"] = reason
            out_rows.append(row)
            continue

        key = next((k for k in candidate_keys if k in TAB), None)
        row["clave_tabla"] = key or candidate_keys[0]
        if key is not None:
            wild, row["fuente"] = TAB[key], "tabla_oficial"
        elif base in DERIV:
            # Our own derivations, with their provenance and verification in
            # reference/alleles/own_derivations.csv. They are consulted AFTER the
            # official table, never instead of it.
            wild, row["fuente"] = DERIV[base], "derivada_propia"
            row["clave_tabla"] = base
        elif any(k in conf for k in candidate_keys):
            row["estado"] = "conflicto_en_tabla"
            out_rows.append(row)
            continue
        else:
            # A well-formed allele, but absent from the table and with no
            # derivation. It is derivable from its sequence with the 34
            # positions; it is not made up.
            row["estado"] = "sin_entrada_en_tabla"
            out_rows.append(row)
            continue

        seq = list(wild)
        hint = chain_hint(r.alelo) if is_mutant else None
        detail: list[str] = []
        incoherent = False
        for wt, pos, mu in muts:
            if is_class_i:
                i = INDEX_34.get(pos)
                if i is None:
                    row["mutaciones_fuera_34"] += 1
                    detail.append(f"fuera:{wt}{pos}{mu}")
                    continue
                if seq[i] != wt:
                    if seq[i] == mu:
                        # Inverted notation (mutant first): the real wild-type
                        # is mu, which is what the table carries, and the real
                        # mutant is wt. Same criterion as in class II.
                        seq[i] = wt
                        row["mutaciones_en_34"] += 1
                        row["notacion_invertida"] += 1
                        detail.append(f"en34:invertida:{mu}{pos}{wt}")
                        continue
                    abort.append(
                        f"{r.alelo}: la mutacion {wt}{pos}{mu} declara {wt} pero "
                        f"la tabla tiene {seq[i]} en la posicion {pos} de {key}")
                    continue
                seq[i] = mu
                row["mutaciones_en_34"] += 1
                detail.append(f"en34:{wt}{pos}{mu}")
                continue

            chain, why = mutation_chain(pos, wt, mu, "".join(seq), hint)
            if chain is None:
                if why == "fuera_de_las_34":
                    row["mutaciones_fuera_34"] += 1
                    detail.append(f"fuera:{wt}{pos}{mu}")
                    continue
                # The wild-type does not match, or it fits both chains with no
                # hint: in both cases we do NOT know which molecule it is.
                incoherent = True
                detail.append(f"{why}:{wt}{pos}{mu}")
                continue
            i2 = INDEX_II[chain][pos]
            if why == "notacion_invertida":
                seq[i2] = wt
                row["mutaciones_en_34"] += 1
                row["notacion_invertida"] += 1
                detail.append(f"{chain}:invertida:{mu}{pos}{wt}")
            else:
                seq[i2] = mu
                row["mutaciones_en_34"] += 1
                detail.append(f"{chain}:{wt}{pos}{mu}")

        row["cadenas_mutadas"] = ";".join(detail) or None
        if incoherent:
            # The two possible readings give different pseudosequences, so
            # emitting one would be making the molecule up. Left unresolved.
            row["estado"] = "mutante_incoherente"
            incoherent_list.append(f"{r.alelo} [{r.filas} rows]: {row['cadenas_mutadas']}")
            out_rows.append(row)
            continue

        new_ps = "".join(seq)
        row["pseudosecuencia"] = new_ps
        row["n_x"] = new_ps.count("X")
        row["igual_al_salvaje"] = bool(new_ps == wild)
        if is_mutant:
            row["estado"] = "mutante_desde_salvaje"
        elif row["fuente"] == "derivada_propia":
            row["estado"] = "derivada_propia"
        else:
            row["estado"] = "tabla_clase_I" if is_class_i else "tabla_clase_II"
        out_rows.append(row)

    if abort:
        # This is not a warning: a wild-type residue that does not match means
        # the numbering is not the mature one or the base allele is not the one
        # we think, and in both cases the resulting pseudosequence would be false.
        print("\nERROR: wild-type residue incoherent with the table:",
              file=sys.stderr)
        for m in abort:
            print(f"  {m}", file=sys.stderr)
        return 3

    if incoherent_list:
        # This is not a silence: it warns, it counts and it goes into the
        # manifest. But neither does it bring the run down over a handful of rows
        # whose problem is IEDB's label and not our data.
        print(f"\nWARNING: {len(incoherent_list)} class II mutant(s) unresolved, "
              f"because the declared wild-type residue does not match the table:",
              file=sys.stderr)
        for m in incoherent_list:
            print(f"  {m}", file=sys.stderr)
        if args.abort_on_incoherent_mutant:
            print("  (--abort-on-incoherent-mutant)", file=sys.stderr)
            return 3

    S = pd.DataFrame(out_rows)

    # ---------------- verification ----------------
    resolved = S[S.pseudosecuencia.notna()]
    failures = []
    if (resolved.pseudosecuencia.str.len() != 34).any():
        failures.append("there are pseudosequences that are not 34 aa long")
    if not resolved.pseudosecuencia.apply(lambda s: set(s) <= AA_ALLOWED).all():
        bad = resolved[~resolved.pseudosecuencia.apply(lambda s: set(s) <= AA_ALLOWED)]
        failures.append(
            "there are pseudosequences with letters outside the 20 canonical ones "
            f"and X: {sorted(set(''.join(bad.pseudosecuencia)) - AA_ALLOWED)}")
    mut = resolved[resolved.estado == "mutante_desde_salvaje"]
    if len(mut) and not (mut.mutaciones_en_34 + mut.mutaciones_fuera_34 > 0).all():
        failures.append("there is a mutant with no mutation parsed from the name")
    if failures:
        print("\nVERIFICATION ERROR:", file=sys.stderr)
        for f in failures:
            print(f"  {f}", file=sys.stderr)
        return 3

    # ---------------- report ----------------
    tot = int(S.filas.sum())
    print("\nstate                  alleles       rows      %")
    g = S.groupby("estado").agg(alleles=("alelo", "size"), rows=("filas", "sum"))
    for state, row in g.sort_values("rows", ascending=False).iterrows():
        print(f"  {state:<22s} {row.alleles:>5d} {row.rows:>12,d} "
              f"{row.rows/tot*100:>6.2f}")
    print(f"\n  RESOLVED               {len(resolved):>5d} "
          f"{resolved.filas.sum():>12,d} {resolved.filas.sum()/tot*100:>6.2f}")
    if len(mut):
        print(f"\nmutants: {len(mut)} alleles, {int(mut.mutaciones_en_34.sum())} "
              f"mutations inside the 34 and {int(mut.mutaciones_fuera_34.sum())} "
              f"outside; {int((~mut.igual_al_salvaje.astype(bool)).sum())} change "
              f"their pseudosequence")

    # ---------------- output ----------------
    args.out.mkdir(parents=True, exist_ok=True)
    p = args.out / "allele_pseudosequences.parquet"
    written = []
    if args.format in ("parquet", "both"):
        S.to_parquet(p, index=False)
        written.append(p)
    if args.format in ("csv", "both"):
        c = args.out / "allele_pseudosequences.csv"
        S.to_csv(c, index=False)
        written.append(c)

    man = {
        "generado_por": "data_pipeline/scripts/alleles/build_allele_pseudosequences.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "fuente_censo": str(args.clean),
        "fuente_tabla_clase_I": str(args.table),
        "sha256_tabla_clase_I": _sha256(args.table),
        "alelos_tabla_clase_I": len(PS),
        "defectos_tabla_clase_I": {
            "entradas": int(len(tab)),
            "claves_distintas": int(tab.allele.nunique()),
            "entradas_repetidas": duplicated_keys,
            "claves_en_conflicto": sorted(conflicting),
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
        "fuente_tabla_clase_II": str(args.table_ii),
        "sha256_tabla_clase_II": _sha256(args.table_ii),
        "alelos_tabla_clase_II": len(PS_II),
        "claves_en_conflicto_clase_II": sorted(conflicting_ii),
        "fuente_derivadas": str(args.derived) if args.derived.exists() else None,
        "sha256_derivadas": (_sha256(args.derived)
                             if args.derived.exists() else None),
        "derivadas": sorted(DERIV),
        "posiciones_34_numeracion": "proteina madura, sin el peptido senal de 24 aa",
        "posiciones_34": list(POSITIONS_34),
        "posiciones_clase_II": {
            "alfa": list(POSITIONS_II_ALPHA),
            "beta": list(POSITIONS_II_BETA),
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
        "mutantes_incoherentes": incoherent_list,
        "residuos_X": {
            "alelos": int((resolved.n_x > 0).sum()),
            "filas": int(resolved.loc[resolved.n_x > 0, "filas"].sum()),
            "nota": ("X = residuo no determinado EN LA FUENTE OFICIAL, no un "
                     "defecto nuestro. Se acepta (decision de Laura, 1 dic 2026); "
                     "la columna n_x lo cuenta por alelo"),
        },
        "alelos": len(S),
        "filas_dataset": tot,
        "por_estado": {k: {"alelos": int(v.alleles), "filas": int(v.rows)}
                       for k, v in g.iterrows()},
        "resueltos_alelos": int(len(resolved)),
        "resueltos_filas": int(resolved.filas.sum()),
        "mutantes": {
            "alelos": int(len(mut)),
            "mutaciones_en_34": int(mut.mutaciones_en_34.sum()) if len(mut) else 0,
            "mutaciones_fuera_34": int(mut.mutaciones_fuera_34.sum()) if len(mut) else 0,
            "notacion_invertida": int(mut.notacion_invertida.sum()) if len(mut) else 0,
            "notacion_invertida_alelos": (
                sorted(mut.loc[mut.notacion_invertida > 0, "alelo"].tolist())
                if len(mut) else []),
            "verificacion": ("el residuo wild de cada mutacion dentro de las 34 "
                             "coincide con la tabla; el script aborta si no, salvo "
                             "la notacion invertida (mutante escrito primero), que "
                             "se reconoce porque la tabla tiene el residuo MUTANTE "
                             "en esa posicion y se cuenta aparte"),
        },
        "sin_resolver": {
            est: {"alelos": int(v.alleles), "filas": int(v.rows)}
            for est, v in g.iterrows()
            if est not in ("tabla_clase_I", "tabla_clase_II",
                           "mutante_desde_salvaje", "derivada_propia")
        },
        "sha256_salida": {f.name: _sha256(f) for f in written},
    }
    (args.out / "manifest.json").write_text(json.dumps(man, indent=2,
                                                       ensure_ascii=False))
    print("\nSalida: " + ", ".join(str(f) for f in written))
    print(f"Manifiesto: {args.out/'manifest.json'}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

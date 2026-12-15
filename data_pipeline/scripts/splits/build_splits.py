#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
build_splits.py — TRAIN / VALIDATION / TEST partition with no leakage.

Note on naming: the output columns (`familia`, `accession`, `fragmento`,
`grupo`, `split`), the manifest keys and the `--unit componente` value stay in
Spanish, because they name data written to disk and recorded in the manifests
already produced.

WHY PARTITIONING BY PROTEIN IS NOT ENOUGH
-----------------------------------------
Partitioning by `accession` stops a protein from appearing in two partitions,
but it does **not** stop the same fragment SEQUENCE from doing so: there are
18,219 fragments that come out of several different proteins. If one of those
proteins falls in TRAIN and another in TEST, the model sees in TEST a vector it
has already memorised.

The correct unit of independence is therefore the **connected component** of the
protein–fragment bipartite graph: two proteins are joined if they share any
fragment sequence, and the whole component goes to a single partition. That
guarantees both things at once:

  * no protein appears in two partitions;
  * **no fragment sequence appears in two partitions**.

It is the policy §0.2 calls "partition by protein components", and the one that
replaces the per-row partition of §10.1, responsible for the contaminated
0.7955.

WHAT IS ALSO MEASURED, AND NOT CORRECTED
----------------------------------------
Leakage by publication (finding O) is **not** covered by this partition. A
single immunopeptidomics study contributes tens of thousands of fragments with
the same cell type, the same antibody and the same preparation bias:
`HLA-B*15:02` has 20,643 positives from 9 publications. The script measures how
many `pmid` end up spread between partitions and leaves it in the manifest, so
the overlap is a declared number and not a surprise.

With `--unit pmid` the partition is done by publication instead of by component,
which gives the complementary control: if the metric falls a lot going from one
to the other, the technical leakage was the problem.

STRATIFICATION
--------------
The components are distributed with a greedy that assigns each component to the
partition furthest below its target, largest first. There is deliberately no
stratification by family: a component can span several families, so forcing
stratification would break the independence. The resulting per-family split is
measured and reported.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/splits/build_splits.py \\
        --fragments data/fragments_w21_ss --out data/splits_w21 --seed 42
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq


def _git_commit(repo: Path) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        h = r.stdout.strip()
        if not h:
            return None
        # §19 asks for the commit AND the repository's state: returning the
        # bare hash with a modified tree points at code that is not the one that
        # ran, and whoever reproduces from that commit will not see the changes.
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


class UnionFind:
    def __init__(self) -> None:
        self.p: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.p.setdefault(x, x)
        r = x
        while self.p[r] != r:
            r = self.p[r]
        while self.p[x] != r:          # path compression
            self.p[x], x = r, self.p[x]
        return r

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def components(df: pd.DataFrame) -> pd.Series:
    """Connected component of each row of the protein–fragment graph.

    Each protein is joined with the others that share some fragment sequence.
    The joining node is the sequence itself, so two proteins that share a
    fragment end up in the same component.
    """
    uf = UnionFind()
    for acc, frag in zip(df.accession.values, df.fragmento.values):
        uf.union("p:" + acc, "f:" + frag)
    return pd.Series([uf.find("p:" + a) for a in df.accession.values],
                     index=df.index)


def distribute(mat: pd.DataFrame, targets: dict[str, float],
               rng: np.random.Generator) -> dict[str, str]:
    """A family-aware greedy: it minimises the relative deviation in ALL of them.

    `mat` has one row per component and one column per family, with the number
    of rows the component contributes to each. The components are walked largest
    first and each goes to the partition where its incorporation leaves the
    lowest aggregate relative deviation.

    A greedy that only looks at the global total unbalances the small families:
    with an 80/10/10 split, HLA-DQ came out at 47.08 % prevalence in VALIDATION
    against TRAIN's 27.68 %, because a single large component of that family fell
    whole into VALIDATION. Looking at the per-family deviation, that does not
    happen.
    """
    fams = list(mat.columns)
    tot = mat.sum(axis=0)                      # rows per family
    quota = {k: {f: targets[k] * tot[f] for f in fams} for k in targets}
    current = {k: {f: 0.0 for f in fams} for k in targets}

    order = mat.assign(_n=mat.sum(axis=1), _r=rng.random(len(mat)))
    order = order.sort_values(["_n", "_r"], ascending=[False, True])

    def cost(k: str, row) -> float:
        """Relative degree of FILLING after assigning, weighted by contribution.

        The partition chosen is the relatively emptiest one in the families this
        component feeds. Using the filling and not the absolute distance to the
        target is what keeps the 80/10/10: the absolute distance rewards the
        small bucket, because at the start it is much further from its target in
        relative terms, and sends everything to VALIDATION and TEST.
        """
        num = den = 0.0
        for f in fams:
            v = float(row[f])
            if v <= 0:
                continue
            target = quota[k][f]
            if target <= 0:
                continue
            num += v * (current[k][f] + v) / target
            den += v
        if den == 0:                 # a component of a family with no quota
            return sum(current[k][f] / max(quota[k][f], 1) for f in fams)
        return num / den

    assigned: dict[str, str] = {}
    for comp, row in order.iterrows():
        k = min(targets, key=lambda s: cost(s, row))
        assigned[comp] = k
        for f in fams:
            current[k][f] += row[f]
    return assigned


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fragments", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--unit", choices=("componente", "pmid"), default="componente",
                    help="protein-fragment component (the default) or publication")
    ap.add_argument("--train", type=float, default=0.80)
    ap.add_argument("--val", type=float, default=0.10)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]
    args.out.mkdir(parents=True, exist_ok=True)
    targets = {"train": args.train, "val": args.val,
               "test": round(1.0 - args.train - args.val, 10)}
    if min(targets.values()) <= 0:
        print(f"ERROR: invalid targets {targets}", file=sys.stderr)
        return 2

    cols = ["familia", "especie", "clase", "fragmento", "label", "alelo",
            "accession", "pmid", "ss_status"]
    # Four input formats, in order of preference. `windows.parquet` is the
    # output of the SLIDING generator (epitope_classification.py), which has no
    # `alelo` column —in a sliding window the alleles of the epitopes contained
    # go in `alelos`, plural and joined by ';'— nor `pmid` in the singular. The
    # names are normalised here so the rest of the script does not have to know
    # which generator it came from.
    parts = []
    # `windows_alelo.parquet` goes FIRST on purpose: when it exists, it is the
    # table that really enters the model, with one row per (window, allele) and
    # without the rows that were left with no pseudosequence. Since the
    # balancing counts rows of the input table, handing it the expanded one is
    # what makes the 80/10/10 and the prevalence come out right **on what is
    # trained** and not on the unexpanded windows, where a window presented by
    # 43 alleles weighs the same as one presented by a single allele.
    # `windows_una_por_ventana.parquet` is the collapse of the former, one row
    # per window: it is accepted here because a directory holds one or the
    # other, never both, so the order between the two is immaterial.
    for name, absent in (("windows_alelo.parquet", ("ss_status",)),
                         ("windows_una_por_ventana.parquet", ("ss_status",)),
                         ("fragments_ss.parquet", ()),
                         ("fragments.parquet", ("ss_status",)),
                         ("windows.parquet", ("ss_status",))):
        for f in sorted(args.fragments.rglob(name)):
            available = set(pq.ParquetFile(f).schema.names)
            asked = [c for c in cols if c not in absent and c in available]
            d = pd.read_parquet(f, columns=asked)
            if "alelo" not in d.columns:
                d["alelo"] = (pd.read_parquet(f, columns=["alelos"])["alelos"]
                              if "alelos" in available else None)
            if "pmid" not in d.columns:
                d["pmid"] = (pd.read_parquet(f, columns=["pmids"])["pmids"]
                             if "pmids" in available else None)
            parts.append(d)
        if parts:
            break
    if not parts:
        print(f"ERROR: no fragments_ss/fragments/windows.parquet under "
              f"{args.fragments}", file=sys.stderr)
        return 2
    D = pd.concat(parts, ignore_index=True)
    print(f"rows: {len(D):,} | proteins {D.accession.nunique():,} | "
          f"unique fragments {D.fragmento.nunique():,}")

    if args.unit == "componente":
        D["grupo"] = components(D)
    else:
        # The rows with no pmid (direct submissions to IEDB) form their own group
        # per accession, so as not to pile them all into one partition.
        D["grupo"] = np.where(D.pmid.notna(), "m:" + D.pmid.astype(str),
                              "a:" + D.accession.astype(str))
    size = D.groupby("grupo").size()
    print(f"groups ({args.unit}): {len(size):,} | largest {int(size.max()):,} rows "
          f"({100*size.max()/len(D):.2f} %) | median {int(size.median())}")

    # Rows per (component, family, label). Positives must be separated from
    # decoys: balancing only rows per family leaves the PREVALENCE skewed
    # —HLA-B came out at 45.54 % in TRAIN and 57.01 % in TEST—, because a
    # component can be almost all positive or almost all decoy.
    mat = (D.groupby(["grupo", "familia", "label"]).size()
           .unstack(level=[1, 2], fill_value=0).astype(float))
    mat.columns = [f"{f}|{int(l)}" for f, l in mat.columns]
    rng = np.random.default_rng(args.seed)
    assigned = distribute(mat, targets, rng)
    D["split"] = D.grupo.map(assigned)

    # --- certification that there is no leakage ---
    cert: dict = {}
    for key in ("fragmento", "accession"):
        n = D.groupby(key).split.nunique()
        crossing = int((n > 1).sum())
        cert[key] = {"claves": int(len(n)), "en_varias_particiones": crossing}
        print(f"  {key:12s}: {crossing:,} of {len(n):,} in several partitions")
    npm = D[D.pmid.notna()].groupby("pmid").split.nunique()
    cert["pmid"] = {"claves": int(len(npm)),
                    "en_varias_particiones": int((npm > 1).sum())}
    print(f"  {'pmid':12s}: {int((npm>1).sum()):,} of {len(npm):,} in several "
          f"partitions  <- this partition does NOT fix it, it declares it")
    if args.unit == "componente" and cert["fragmento"]["en_varias_particiones"]:
        print("ABORTED: with a partition by component no sequence may cross",
              file=sys.stderr)
        return 1

    # --- split tables ---
    print("\nglobal split:")
    g = D.groupby("split").agg(filas=("label", "size"),
                               pos=("label", "sum")).reindex(["train", "val", "test"])
    g["neg"] = g.filas - g.pos
    g["pct"] = (100 * g.filas / len(D)).round(2)
    g["prev"] = (100 * g.pos / g.filas).round(2)
    print(g.to_string())
    print("\nprevalence per family and partition (%):")
    pv = (100 * D.pivot_table(index="familia", columns="split", values="label",
                              aggfunc="mean")).round(2)
    print(pv.reindex(columns=["train", "val", "test"]).to_string())

    p = args.out / "splits.parquet"
    D[["familia", "accession", "fragmento", "grupo", "split"]].to_parquet(
        p, index=False, compression="zstd")
    man = {
        "generado_por": "data_pipeline/scripts/splits/build_splits.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit_git": _git_commit(repo),
        "fragmentos": str(args.fragments),
        "unidad": args.unit,
        "objetivos": targets,
        "seed": args.seed,
        "filas": int(len(D)),
        "grupos": int(len(size)),
        "grupo_mayor_filas": int(size.max()),
        "certificacion_fuga": cert,
        "reparto": g.fillna(0).astype(object).to_dict(),
        "prevalencia_por_familia": pv.fillna(0).to_dict(),
        "sha256_parquet": _sha256(p),
        "nota_pmid": ("la particion por componente NO controla la fuga por "
                      "publicacion; el solapamiento de pmid se declara arriba. "
                      "Usar --unit pmid para el control complementario."),
    }
    (args.out / "manifest.json").write_text(json.dumps(man, indent=2,
                                                       ensure_ascii=False))
    print(f"\nOutput: {p}\nManifest: {args.out/'manifest.json'}\nDONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
drop_serotype_rows.py — Takes out of the fragments whatever has no assignable allele.

Note on naming: the column names, the state strings and the manifest keys stay
in Spanish, because they name data written to disk and read by the stages
downstream.

WHAT FOR
--------
Laura's decision of 1 Dec 2026: serotypes are discarded (46 alleles, 24,781
rows, 1.15 % of the dataset), because `HLA-A2` or `HLA-B15` do not name a
molecule but the whole group — 208 alleles and 208 distinct pseudosequences in
B15, with a worst pair of 0.500 identity over the 34 positions. The full reason
is in `reference/alleles/README.md`.

Discarding them from the allele census is not enough: the **rows that only exist
because of them** must go too, or training will receive positive fragments that
cannot be given a pseudosequence.

THE THREE RULES
---------------
1. **A positive with no assignable allele -> the row is DELETED.**
   It is not relabelled as a decoy. Relabelling would assert that the peptide is
   not presented, and what we know is the opposite: it was eluted, only with the
   MHC typed serologically. Turning it into a negative would manufacture a false
   negative precisely where there is positive experimental evidence.

2. **A positive with mixed alleles -> KEPT, cleaning the annotation.**
   The alleles with no pseudosequence leave `alelo`/`alelos`, `n_alelos` is
   recomputed and `n_alelos_sin_pseudosec` records how many were removed.

3. **A protein whose positives ALL disappear -> the whole protein is deleted,
   decoys included.**
   This is Laura's explicit request and it has grounds: that protein is in the
   dataset solely because it contributed a serotype epitope. Its decoys are "the
   rest of the protein", and their negative status rests on an epitope
   annotation we have just withdrawn. Keeping them would mean keeping the
   background of a protein whose signal has been erased.
   The rule is **per (familia, accession)**: the same protein can be
   serotype-only in HLA-B and perfectly valid in HLA-A.

WHAT IS NOT TOUCHED, AND IT IS DELIBERATE
-----------------------------------------
**The serotype epitopes stay excised from the background.** `build_fragments.py`
built the decoys by removing from the protein ALL the family's known epitopes,
serotype ones included, and `epitope_classification.py` labelled as positive
every window that contained one. That excision is **not reverted**: a serotype
epitope is still an epitope; what we do not know is of which allele. Returning
those regions to the background would turn them into false negatives, which is
the opposite and more expensive error in a positive-unlabeled problem.

A consequence worth declaring: after this cleanup the background still has holes
where serotype epitopes were. That is the price of not inventing negatives.

THE PARTITION IS FILTERED, NOT RECOMPUTED
-----------------------------------------
With `--splits` a copy of `splits.parquet` is written restricted to the
surviving keys, **without redistributing**. Two reasons:

  - Removing rows cannot create leakage: if no protein and no sequence crossed
    partitions before, neither does a subset.
  - Recomputing WOULD be dangerous right now: the BLOSUM62 augmentation already
    generated and the embeddings in flight were built over the current
    partition's TRAIN. A new split could send to VALIDATION or TEST the variant
    of a fragment whose original stayed in TRAIN, which is direct leakage
    (§0.21.2).

The 80/10/10 ratios move by a few hundredths and the manifest records them.

THE EMBEDDINGS ARE NOT INVALIDATED
----------------------------------
They are indexed by sequence (`index.parquet`), not by row position, so removing
rows only leaves vectors unused. Nothing has to be recomputed and the run in
flight does not have to be stopped.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/clean/drop_serotype_rows.py \\
        --fragments data/fragments_w25_centrado_20261127 \\
        --pseudo reference/alleles/pseudosec_20261201/allele_pseudosequences.parquet \\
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

# The two generators name their output and their allele column differently.
SCHEMAS = {"fragments.parquet": "alelo", "windows.parquet": "alelos"}

STATES_WITHOUT_PSEUDO = ("no_nombra_una_molecula", "sin_entrada_en_tabla",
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
    ap.add_argument("--pseudo", required=True, type=Path,
                    help="allele_pseudosequences.parquet from "
                         "build_allele_pseudosequences.py")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--splits", type=Path, default=None,
                    help="splits.parquet to filter (the split is not recomputed)")
    ap.add_argument("--format", choices=("parquet", "csv", "both"), default="parquet")
    ap.add_argument("--batch", type=int, default=500_000)
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]

    # ---------------- alleles with no pseudosequence ----------------
    PS = pd.read_parquet(args.pseudo)
    without = PS[PS.estado.isin(STATES_WITHOUT_PSEUDO)]
    NO = set(without.alelo)
    # The whole of class II is pending, not discarded: its rows are NOT touched here.
    print(f"alleles with no assignable pseudosequence: {len(NO)}")
    print("  by state: " + ", ".join(
        f"{k}={v}" for k, v in without.estado.value_counts().items()))

    files = []
    for name in SCHEMAS:
        files += sorted(args.fragments.rglob(name))
    if not files:
        print(f"ERROR: neither fragments.parquet nor windows.parquet under "
              f"{args.fragments}", file=sys.stderr)
        return 2
    names = {f.name for f in files}
    if len(names) > 1:
        print(f"ERROR: the folder mixes generators: {names}", file=sys.stderr)
        return 2
    col = SCHEMAS[files[0].name]
    print(f"{len(files)} files of type {files[0].name}, allele column `{col}`")

    def assignable(s: pd.Series) -> tuple[pd.Series, pd.Series]:
        """Returns (assignable alleles joined by ';', how many were removed)."""
        parts = s.fillna("").str.split(";")
        ok = parts.apply(lambda xs: [x for x in xs if x and x not in NO])
        out = parts.apply(lambda xs: sum(1 for x in xs if x and x in NO))
        return ok.str.join(";"), out

    # ---------------- pass 1: which proteins are left with no positives -------
    with_pos: set[tuple[str, str]] = set()
    with_live_pos: set[tuple[str, str]] = set()
    for f in files:
        t = pd.read_parquet(f, columns=["familia", "accession", "label", col])
        p = t[t.label == 1]
        if not len(p):
            continue
        ok, _ = assignable(p[col])
        keys = list(zip(p.familia, p.accession))
        with_pos.update(keys)
        with_live_pos.update(k for k, s in zip(keys, ok) if s)
    dead_proteins = with_pos - with_live_pos
    print(f"\nproteins (familia, accession) with positives: {len(with_pos):,}")
    print(f"  left with no assignable positive at all    : {len(dead_proteins):,}"
          f"  -> deleted whole, decoys included")

    # ---------------- pass 2: filter and write ----------------
    args.out.mkdir(parents=True, exist_ok=True)
    cnt = {"filas_entrada": 0, "filas_salida": 0,
           "pos_entrada": 0, "pos_salida": 0, "neg_entrada": 0, "neg_salida": 0,
           "pos_borradas_sin_alelo": 0, "pos_con_anotacion_limpiada": 0,
           "filas_borradas_por_proteina": 0,
           "pos_borradas_por_proteina": 0, "neg_borradas_por_proteina": 0}
    per_family: dict[str, dict[str, int]] = {}
    written: list[Path] = []
    # The DELETED keys are accumulated, not the live ones, and the partition is
    # filtered by anti-join. With 54.4 M rows in the sliding variant, keeping the
    # live ones would be several GB of RAM; the deleted ones are four orders less.
    dead_keys: list[pd.DataFrame] = []

    for f in files:
        rel = f.relative_to(args.fragments)
        dst = args.out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        pf = pq.ParquetFile(f)
        writer = None
        csv_chunks = []
        for batch in pf.iter_batches(batch_size=args.batch):
            t = batch.to_pandas()
            cnt["filas_entrada"] += len(t)
            cnt["pos_entrada"] += int((t.label == 1).sum())
            cnt["neg_entrada"] += int((t.label == 0).sum())

            # rule 3: a serotype-only protein, out in full
            from_prot = pd.Series(list(zip(t.familia, t.accession)),
                                  index=t.index).isin(dead_proteins)
            cnt["filas_borradas_por_proteina"] += int(from_prot.sum())
            cnt["pos_borradas_por_proteina"] += int((from_prot & (t.label == 1)).sum())
            cnt["neg_borradas_por_proteina"] += int((from_prot & (t.label == 0)).sum())
            dead_keys.append(t.loc[from_prot, ["familia", "accession",
                                               "fragmento"]])
            t = t[~from_prot]

            # rules 1 and 2: positives with no assignable allele out; the rest, clean
            ok, removed = assignable(t[col])
            is_pos = t.label == 1
            drop = is_pos & (ok == "")
            cnt["pos_borradas_sin_alelo"] += int(drop.sum())
            dead_keys.append(t.loc[drop, ["familia", "accession", "fragmento"]])
            t = t[~drop]
            ok, removed = ok[t.index], removed[t.index]
            cnt["pos_con_anotacion_limpiada"] += int(
                ((t.label == 1) & (removed > 0)).sum())
            t[col] = ok.where(t.label == 1, t[col])
            t["n_alelos_sin_pseudosec"] = removed.where(t.label == 1, 0).astype("int32")
            if "n_alelos" in t.columns:
                count = ok.str.count(";").add(1).where(ok != "", 0)
                t["n_alelos"] = count.where(t.label == 1,
                                            t.n_alelos).astype("float64")

            cnt["filas_salida"] += len(t)
            cnt["pos_salida"] += int((t.label == 1).sum())
            cnt["neg_salida"] += int((t.label == 0).sum())
            for fam, g in t.groupby("familia"):
                d = per_family.setdefault(fam, {"filas": 0, "positivas": 0})
                d["filas"] += len(g)
                d["positivas"] += int((g.label == 1).sum())

            if args.format in ("parquet", "both"):
                table = pa.Table.from_pandas(t, preserve_index=False)
                if writer is None:
                    writer = pq.ParquetWriter(dst, table.schema)
                writer.write_table(table)
            if args.format in ("csv", "both"):
                csv_chunks.append(t)
        if writer is not None:
            writer.close()
            written.append(dst)
        if args.format in ("csv", "both"):
            c = dst.with_suffix(".csv")
            pd.concat(csv_chunks, ignore_index=True).to_csv(c, index=False)
            written.append(c)
        print(f"  {rel}")

    pv_in = cnt["pos_entrada"] / cnt["filas_entrada"] * 100
    pv_out = cnt["pos_salida"] / cnt["filas_salida"] * 100
    print(f"\nrows       {cnt['filas_entrada']:,} -> {cnt['filas_salida']:,}"
          f"  ({cnt['filas_entrada']-cnt['filas_salida']:,} out)")
    print(f"positives  {cnt['pos_entrada']:,} -> {cnt['pos_salida']:,}")
    print(f"decoys     {cnt['neg_entrada']:,} -> {cnt['neg_salida']:,}")
    print(f"prevalence {pv_in:.2f} % -> {pv_out:.2f} %")
    print(f"  positives deleted for having no assignable allele: "
          f"{cnt['pos_borradas_sin_alelo']:,}")
    print(f"  positives kept by cleaning the annotation        : "
          f"{cnt['pos_con_anotacion_limpiada']:,}")
    print(f"  rows deleted for a serotype-only protein         : "
          f"{cnt['filas_borradas_por_proteina']:,}"
          f" ({cnt['pos_borradas_por_proteina']:,} pos, "
          f"{cnt['neg_borradas_por_proteina']:,} decoys)")

    # ---------------- verification ----------------
    # No positive row may be left with no assignable allele: it is the script's
    # whole reason to exist, so it is checked on the OUTPUT and not assumed.
    bad = 0
    for f in sorted(args.out.rglob(files[0].name)):
        t = pd.read_parquet(f, columns=["label", col])
        p = t[t.label == 1]
        ok, _ = assignable(p[col])
        bad += int((ok == "").sum())
    if bad:
        print(f"\nERROR: {bad:,} positives in the output still have no assignable "
              f"allele", file=sys.stderr)
        return 3
    print("verified: 0 positives without an assignable allele in the output")

    # ---------------- filtered partition ----------------
    splits_info = None
    if args.splits:
        SP = pd.read_parquet(args.splits)
        dead = pd.concat(dead_keys, ignore_index=True).drop_duplicates()
        before = SP.split.value_counts().to_dict()
        # Anti-join. `(familia, accession, fragmento)` is unique in both
        # generators (0 duplicates, §0.20.9 ter), so a deleted key cannot survive
        # through another row. If it stopped being unique, the check below
        # against `filas_salida` would give it away.
        SP2 = SP.merge(dead.assign(_dead=1),
                       on=["familia", "accession", "fragmento"], how="left")
        SP2 = SP2[SP2._dead.isna()].drop(columns="_dead")
        p = args.out / "splits.parquet"
        SP2.to_parquet(p, index=False)
        written.append(p)
        after = SP2.split.value_counts().to_dict()
        tot = len(SP2)
        if tot != cnt["filas_salida"]:
            print(f"\nERROR: the filtered partition has {tot:,} keys and the output "
                  f"{cnt['filas_salida']:,} rows; the key is not unique",
                  file=sys.stderr)
            return 3
        print(f"\nfiltered partition: {len(SP):,} -> {tot:,} keys")
        for k in sorted(after):
            print(f"  {k:<5s} {after[k]:>12,d}  {after[k]/tot*100:6.2f} %"
                  f"   (before {before.get(k,0):,})")
        splits_info = {"origen": str(args.splits), "claves_antes": int(len(SP)),
                       "claves_despues": tot,
                       "reparto_antes": {k: int(v) for k, v in before.items()},
                       "reparto_despues": {k: int(v) for k, v in after.items()},
                       "nota": ("filtrada, NO recalculada: quitar filas no puede "
                                "crear fuga, y recalcular pondria en riesgo el "
                                "aumento BLOSUM62 ya generado sobre TRAIN")}

    man = {
        "generado_por": "data_pipeline/scripts/clean/drop_serotype_rows.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "entrada": str(args.fragments),
        "pseudosecuencias": str(args.pseudo),
        "alelos_sin_pseudosecuencia": sorted(NO),
        "estados_descartados": list(STATES_WITHOUT_PSEUDO),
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
        "por_familia": per_family,
        "proteinas_con_positivos": len(with_pos),
        "proteinas_solo_serotipo": len(dead_proteins),
        "verificacion": "0 positivas sin alelo asignable en la salida",
        "splits": splits_info,
        "nota_embeddings": ("los embeddings se indexan por secuencia, no por fila: "
                            "quitar filas solo deja vectores sin usar"),
        "sha256_salida": {str(f.relative_to(args.out)): _sha256(f) for f in written},
    }
    (args.out / "manifest.json").write_text(json.dumps(man, indent=2,
                                                       ensure_ascii=False))
    print(f"\nOutput: {args.out}\nManifest: {args.out/'manifest.json'}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
attach_allele_pseudosequence.py — The allele in the input: one row per (window, allele).

Note on naming: the column names (`alelo`, `pseudosecuencia`, `n_x`,
`alelo_muestreado`, ...), the output filenames and the manifest keys stay in
Spanish, because they name data written to disk and read by `allele_dataset.py`.

WHAT FOR
--------
Second step of priority §0.5.3 of CLAUDE.md. `build_allele_pseudosequences.py`
produces the `allele -> 34-aa pseudosequence` table; this script **attaches it to
the windows** and, along the way, settles the shape question that had to be
decided: the pseudosequence is per allele, but the dataset's rows are per
window, and one positive window can be an epitope of several alleles at once.

THE SHAPE OF THE TABLE (Laura's decision, 1 Dec 2026)
-----------------------------------------------------
The model receives **(fragment, ONE allele) -> label**, so:

  - **Positives**: one row per allele the window is annotated to. 67.56 % have a
    single allele, 16.78 % two, and the measured maximum is 43.
  - **Decoys**: **one** allele, sampled from its family in proportion to that
    allele's positives, with a fixed seed (decision 1 of 30 Nov). It is what
    NNAlign_MA/NetMHCpan do with their random negatives.

What this buys is precisely the experiment: that `AIKLADFGLARAFGVPVRTYT` with
HLA-B's pseudosequence is positive and with HLA-DP's is negative **stops being a
contradiction** (§0.13.2 measured 63,900) and becomes learnable specificity. Not
expanding would force the pseudosequences of a window's several alleles to be
aggregated, which is the averaging that finding Z argues against.

TWO THINGS WORTH KNOWING BEFORE REPORTING SIZES
-----------------------------------------------
1. **The embeddings do NOT multiply.** The fragment is the same and only the
   allele channel changes, so the ~805 GB of ProtT5 do not grow with the
   expansion. The loader joins by sequence, as it already does (§0.11.2).
2. **The weight in the loss DOES change**: a peptide presented by 43 alleles
   becomes 43 examples. It is the same effect finding AB measured with the
   duplicated positives, here taken on purpose because promiscuity is
   information, not noise.

And the prevalence rises, because the positives expand and the decoys do not.
On the live chain, labelled by the annotated coordinate, **from 11.34 % to
18.20 %** (53,513,390 windows -> 58,002,669 rows, factor 1.084); on the chain
labelled by sequence it was 15.63 % to 24.11 %. That is declared, not corrected,
and it is why `collapse_to_one_row_per_window.py` exists.

THE ALLELE SAMPLING FOR THE DECOYS
----------------------------------
Three decisions, all three deliberate:

  a) **Only alleles THAT HAVE a pseudosequence are sampled.** Giving a decoy an
     unresolvable allele would force the decoy to be thrown away for a reason
     that has nothing to do with the decoy.
  b) **The weight is the number of positive examples of that allele ALREADY
     EXPANDED**, not the number of windows nor of export rows. That is the
     distribution the model sees.
  c) **The seed is derived per family** with `zlib.crc32` of the name, not with
     `hash()`, which in Python is randomised per process and would give a
     different assignment on every run. This way the result is reproducible and
     does not depend on the order the families are walked in.

WHAT IS FILTERED, AND WHAT IS NOT LOST
--------------------------------------
A positive row whose allele has no pseudosequence **falls, but the other rows of
that same window survive**: the whole window is lost only if none of its alleles
is resolvable. Measured on 1 Dec: 73 export rows across 6 alleles, 0.004 %.

The partition is **filtered, not recomputed** (§0.14.4 and the decision of
1 Dec): recomputing it would change the connected components and break the
correspondence with the embeddings and the augmentation already generated. The
script writes a copy of `splits.parquet` restricted to the surviving keys, and
**aborts if any output key is not in the partition**, which would be the serious
silent failure: training with rows that have no split assigned.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/alleles/attach_allele_pseudosequence.py \\
        --fragments data/fragments_w25_deslizante_20261201_final2 \\
        --pseudo reference/alleles/pseudosequences_20261214/allele_pseudosequences.parquet \\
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

# What is carried over from the window. `pos_score`, `n_epitopos`,
# `epitopo_offset` and `epitopo_long` are deliberately left out: they describe
# ONE epitope and stop having a single meaning once the row is expanded per
# allele.
INPUT_COLS = ("especie", "clase", "familia", "accession", "fragmento",
              "frag_inicio", "frag_fin", "label", "alelos", "n_alelos",
              "epitopos", "pmids", "centrado", "centrado_label")

# The ones without which the expansion cannot be done at all. The rest are
# carried over when the generator wrote them: `centrado` and `centrado_label`
# came from the generator that folded the centred variant in as a column, and
# the sliding generator of 14 Dec does not write them. Asking for a column that
# is not there made this step abort after the embeddings had already run.
REQUIRED_COLS = ("especie", "clase", "familia", "accession", "fragmento",
                 "label", "alelos", "n_alelos")

KEY = ["familia", "accession", "fragmento"]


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


def expand_family(d: pd.DataFrame, ps: dict[str, str], nx: dict[str, int],
                  seed: int, family: str,
                  vocab: set[str] | None = None) -> tuple[pd.DataFrame, dict]:
    """One row per (window, allele). Returns (table, report)."""
    rep: dict = {"familia": family, "ventanas": int(len(d))}

    pos = d[d.label == 1]
    neg = d[d.label == 0]
    rep["ventanas_positivas"] = int(len(pos))
    rep["ventanas_senuelo"] = int(len(neg))

    # ---------------- positives: one row per annotated allele ----------------
    lists = pos.alelos.fillna("").str.split(";")
    times = lists.map(len).to_numpy()
    P = pos.loc[pos.index.repeat(times)].copy()
    P["alelo"] = [a for lst in lists for a in lst]
    rep["positivos_expandidos"] = int(len(P))

    has = P.alelo.isin(ps if vocab is None else vocab)
    dropped = P.loc[~has]
    rep["positivos_fuera_del_vocabulario"] = int(len(dropped))
    rep["positivos_sin_pseudosecuencia"] = int(
        (~P.alelo.isin(ps)).sum()) if len(P) else 0
    rep["alelos_sin_pseudosecuencia"] = (
        dropped.alelo.value_counts().to_dict() if len(dropped) else {})
    P = P.loc[has]
    # A window is lost whole only if NONE of its alleles is resolvable.
    if len(dropped):
        alive = set(map(tuple, P[KEY].to_numpy()))
        dead = {t for t in map(tuple, dropped[KEY].to_numpy()) if t not in alive}
        rep["ventanas_positivas_perdidas"] = len(dead)
    else:
        rep["ventanas_positivas_perdidas"] = 0
    rep["positivos_finales"] = int(len(P))

    # ---------------- decoys: one sampled allele ----------------
    weight = P.alelo.value_counts()
    if len(neg) and weight.empty:
        # Without a single resolvable positive in the family there is no
        # distribution to sample from, and putting an arbitrary allele would be
        # making the data up.
        rep["error"] = ("familia sin ningun positivo con pseudosecuencia: no se "
                        "puede muestrear alelo para los senuelos")
        N = neg.iloc[0:0].copy()
        N["alelo"] = pd.Series(dtype="object")
    else:
        # crc32 of the family name: stable between processes, unlike hash(),
        # which Python randomises per run.
        rng = np.random.default_rng([seed, zlib.crc32(family.encode())])
        alleles = weight.index.to_numpy()
        prob = (weight.to_numpy() / weight.sum()) if len(alleles) else None
        N = neg.copy()
        N["alelo"] = (rng.choice(alleles, size=len(N), p=prob)
                      if len(N) else pd.Series(dtype="object"))
        rep["senuelos_finales"] = int(len(N))
        rep["muestreo_top"] = {str(k): int(v) for k, v in weight.head(5).items()}

    P["alelo_muestreado"] = False
    N["alelo_muestreado"] = True

    out = pd.concat([P, N], ignore_index=True)
    out["pseudosecuencia"] = out.alelo.map(ps)
    out["tiene_pseudosecuencia"] = out.pseudosecuencia.notna()
    out["n_x"] = out.alelo.map(nx).fillna(-1).astype("int8")
    # Stable and useful order: groups by protein and walks the sequence.
    out = out.sort_values(["accession", "frag_inicio", "alelo"],
                          kind="stable").reset_index(drop=True)

    rep["filas"] = int(len(out))
    rep["positivas"] = int((out.label == 1).sum())
    rep["prevalencia"] = (round(float((out.label == 1).mean()) * 100, 4)
                          if len(out) else 0.0)
    return out, rep


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fragments", required=True, type=Path,
                    help="window directory (windows.parquet per family)")
    ap.add_argument("--pseudo", required=True, type=Path,
                    help="allele_pseudosequences.parquet")
    ap.add_argument("--splits", type=Path,
                    help="splits.parquet to filter (it is not recomputed)")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--out-splits", type=Path,
                    help="where to write the filtered partition")
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--keep-unresolved", action="store_true",
                    help=("keep the alleles with no pseudosequence: the\n"
                          "vocabulary becomes every label in the table, "
                          "which is what the one-hot arm needs. Their "
                          "`pseudosecuencia` comes out null and "
                          "`tiene_pseudosecuencia` False."))
    ap.add_argument("--format", choices=("parquet", "csv", "both"),
                    default="parquet",
                    help=("only Parquet by default (decision of 27 Nov); the CSV "
                          "of 59 M rows is two orders of magnitude larger"))
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]

    # ---------------- pseudosequence table ----------------
    T = pd.read_parquet(args.pseudo)
    resolved = T[T.pseudosecuencia.notna()]
    PS = dict(zip(resolved.alelo, resolved.pseudosecuencia))
    NX = dict(zip(resolved.alelo, resolved.n_x.astype(int)))
    # 14 Dec 2026, Laura's decision: the allele goes in as a ONE-HOT, so an
    # allele does NOT need a pseudosequence to be usable — `HLA-A2` is a
    # perfectly good category even though it cannot be placed in groove space.
    # With `--keep-unresolved` the vocabulary is every label in the table (450
    # with tcell in, against 364 with a pseudosequence) and the rows whose
    # allele has none are KEPT, with `pseudosecuencia` null and
    # `tiene_pseudosecuencia` False. That recovers 7,024 positive windows
    # (0.116 %) that dropping them would lose, and it leaves both arms available
    # from a single table: one-hot with 450 or restricted to 364, and
    # pseudosequence with those same 364.
    #
    # What it costs, stated: the 86 extra labels are mostly LOWER RESOLUTION
    # than the resolved ones —`HLA-A2` contains `HLA-A*02:01`, `*02:06` and the
    # rest— so as one-hot columns the model treats as unrelated two categories
    # where one contains the other. It is not a defect the serotypes introduce:
    # one-hot expresses no kinship between ANY pair of alleles, which is
    # precisely what the pseudosequence adds.
    VOCAB = set(T.alelo.astype(str)) if args.keep_unresolved else set(PS)
    if any(len(v) != 34 for v in PS.values()):
        print("ERROR: there are pseudosequences that are not 34 aa long",
              file=sys.stderr)
        return 2
    print(f"pseudosequences: {len(PS)} alleles resolved out of {len(T)} "
          f"| unresolved {len(T) - len(resolved)}")

    files = sorted(args.fragments.rglob("windows.parquet"))
    if not files:
        print(f"ERROR: no windows.parquet under {args.fragments}",
              file=sys.stderr)
        return 2

    reports, written = [], []
    live_keys: list[pd.DataFrame] = []
    args.out.mkdir(parents=True, exist_ok=True)

    for f in files:
        species, cls, family = f.parts[-4], f.parts[-3], f.parts[-2]
        have = set(pq.ParquetFile(f).schema_arrow.names)
        missing = [c for c in REQUIRED_COLS if c not in have]
        if missing:
            print(f"ABORTA: a {f} le faltan columnas imprescindibles "
                  f"{missing}", file=sys.stderr)
            return 3
        cols = [c for c in INPUT_COLS if c in have]
        d = pq.read_table(f, columns=cols).to_pandas()
        out, rep = expand_family(d, PS, NX, args.seed, family, VOCAB)
        if "error" in rep:
            print(f"ERROR in {family}: {rep['error']}", file=sys.stderr)
            return 3

        dest = args.out / species / cls / family
        dest.mkdir(parents=True, exist_ok=True)
        if args.format in ("parquet", "both"):
            p = dest / "windows_alelo.parquet"
            out.to_parquet(p, index=False)
            written.append(p)
        if args.format in ("csv", "both"):
            c = dest / "windows_alelo.csv"
            out.to_csv(c, index=False)
            written.append(c)

        live_keys.append(out[KEY].drop_duplicates())
        reports.append(rep)
        print(f"  {family:8} {rep['ventanas']:>11,} windows -> "
              f"{rep['filas']:>11,} rows | prev {rep['prevalencia']:>6.2f} % | "
              f"dropped {rep['positivos_sin_pseudosecuencia']}")

    tot_w = sum(i["ventanas"] for i in reports)
    tot_r = sum(i["filas"] for i in reports)
    tot_p = sum(i["positivas"] for i in reports)
    tot_x = sum(i["positivos_sin_pseudosecuencia"] for i in reports)
    print(f"\nTOTAL {tot_w:,} windows -> {tot_r:,} rows "
          f"({tot_r/tot_w:.3f}x) | positive {tot_p:,} "
          f"| prevalence {tot_p/tot_r*100:.2f} % | rows dropped {tot_x}")

    # ---------------- the partition, filtered and checked ----------------
    man_splits = None
    if args.splits:
        S = pd.read_parquet(args.splits)
        alive = pd.concat(live_keys, ignore_index=True).drop_duplicates()
        before = len(S)
        S2 = S.merge(alive, on=KEY, how="inner")
        # The check that matters: no output key may be left without a
        # partition. Training with rows that have no split would be a silent
        # failure.
        #
        # It compares KEY SETS and not row counts. Counting rows was wrong and
        # on 14 Dec it aborted a run that was fine, printing "0 output keys are
        # not in the partition": the partition legitimately holds 3,642 repeated
        # keys (7,284 rows), because labelling by COORDINATE leaves two rows for
        # the same 25-mer of the same protein when the protein has a tandem
        # repeat and the epitope falls inside only one of the two copies
        # (A7XUY5 of H2-D, positions 412 and 454). Both copies carry the same
        # split, so the inner merge returns more rows than `alive` has keys and
        # a count comparison fails on correct data.
        missing = alive.merge(S[KEY].drop_duplicates(), on=KEY,
                              how="left", indicator=True)
        missing = missing[missing._merge == "left_only"]
        if len(missing):
            print(f"\nERROR: {len(missing):,} output keys are not in the "
                  f"partition {args.splits}", file=sys.stderr)
            print(missing.head(10).to_string(), file=sys.stderr)
            return 3
        # The duplicates add nothing to a key -> split map and would travel on
        # into everything downstream, so the written partition is deduplicated;
        # how many there were stays on record.
        repeated = int(len(S2) - len(S2.drop_duplicates(KEY)))
        clashing = int(S2.groupby(KEY).split.nunique().gt(1).sum())
        if clashing:
            print(f"\nERROR: {clashing:,} keys with more than one split in "
                  f"{args.splits}", file=sys.stderr)
            return 3
        S2 = S2.drop_duplicates(KEY)
        if args.out_splits:
            args.out_splits.mkdir(parents=True, exist_ok=True)
            ps_out = args.out_splits / "splits.parquet"
            S2.to_parquet(ps_out, index=False)
            written.append(ps_out)
        share = S2.split.value_counts().to_dict()
        man_splits = {
            "entrada": str(args.splits),
            "sha256_entrada": _sha256(args.splits),
            "claves_antes": int(before),
            "claves_despues": int(len(S2)),
            "claves_retiradas": int(before - len(S2)),
            "claves_repetidas_deduplicadas": repeated,
            "nota_repetidas": "labelling by coordinate leaves two rows for the "
                              "same 25-mer of the same protein when the protein "
                              "has a tandem repeat and the epitope falls inside "
                              "only one copy; both carried the same split",
            "por_split": {str(k): int(v) for k, v in share.items()},
            "nota": ("se FILTRA, no se recalcula: recalcular cambiaria las "
                     "componentes conexas y romperia la correspondencia con los "
                     "embeddings y la aumentacion ya generados"),
        }
        print(f"\npartition: {before:,} -> {len(S2):,} keys "
              f"({before - len(S2):,} removed) | {share}")

    man = {
        "generado_por": "data_pipeline/scripts/alleles/attach_allele_pseudosequence.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "fragmentos": str(args.fragments),
        "pseudosecuencias": str(args.pseudo),
        "sha256_pseudosecuencias": _sha256(args.pseudo),
        "alelos_resueltos": len(PS),
        "semilla": args.seed,
        "forma": {
            "positivos": "una fila por (ventana, alelo) anotado",
            "senuelos": ("un alelo muestreado de la familia, con probabilidad "
                         "proporcional a los ejemplos positivos YA EXPANDIDOS de "
                         "ese alelo, y solo entre alelos con pseudosecuencia"),
            "semilla_por_familia": "zlib.crc32(familia) junto a --seed",
        },
        "totales": {
            "ventanas": tot_w,
            "filas": tot_r,
            "factor": round(tot_r / tot_w, 4),
            "positivas": tot_p,
            "prevalencia_pct": round(tot_p / tot_r * 100, 4),
            "filas_sin_pseudosecuencia": tot_x,
        },
        "por_familia": reports,
        "particion": man_splits,
        "sha256_salida": {str(f.relative_to(args.out if args.out in f.parents
                                            else f.parent)): _sha256(f)
                          for f in written},
    }
    (args.out / "manifest.json").write_text(
        json.dumps(man, indent=2, ensure_ascii=False))
    print(f"\nOutput: {args.out}\nManifest: {args.out/'manifest.json'}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

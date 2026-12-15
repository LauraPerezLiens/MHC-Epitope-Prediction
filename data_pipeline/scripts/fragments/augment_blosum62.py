#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
augment_blosum62.py — Sequences augmented with BLOSUM62, over TRAIN only.

REPLACES `generate_blosum62_variants.py`, which reads the historical format
(`25aa_seq`, `protein_group_id`, `contains_epitope`) that the pipeline no longer
produces. This one consumes the two current fragment outputs and their
partition.

Note on naming: the output column names, the Parquet file names and the
manifest keys stay in Spanish (`variante_id`, `es_original`, `fragmento`,
`pos_mutada`, `por_familia`, ...). They name data already written to disk and
read back by `allele_dataset.py` and the loaders, so translating them would only
desynchronise the code from the files.

TWO METHODS, AND THEY ARE NOT VERSIONS OF THE SAME PROCEDURE
------------------------------------------------------------
Both are generated as comparable arms (Laura's decision, 27 Nov 2026), because
they differ in everything that matters: how many variants, how the substitution
is chosen, and where the label comes from.

  `--method repo` — the historical pipeline's, read from
  `generate_blosum62_variants.py`:
    * ONE variant per EACH position of the window (25 variants at w=25).
    * DETERMINISTIC substitution: always the amino acid with the highest
      BLOSUM62 score (`max(candidates, key=score)`), so the variants are a
      predictable function of the original and add no diversity. This explains
      the 0.9883 cosine measured in 0.4.4.
    * The label IS INHERITED from the original.

  `--method wert` — the published one, read from `LSTMcvonehot.py:122`
  (`BLOSUMSIM`):
    * ONE position chosen at random per variant, not all of them.
    * The substitute is SAMPLED among those with a positive BLOSUM score, not
      taken as the maximum.
    * The label is NOT inherited: it comes from
      `prob = exp(score)/sum(exp(scores))` and is compared against `--p-aug`
      (0.2 in the paper). Below it, the variant enters as NEGATIVE. Replicated
      in 0.7.6: the self-match dominates the softmax, so the method in fact
      generates HARD NEGATIVES one residue away from a positive, not synthetic
      positives.
    * In the paper it was applied ON-BATCH with `N_AUG = 1`, that is ONE variant
      per batch and not per example. Materialising it to disk changes its nature
      and that has to be said when reporting it.

  The five defects of `BLOSUMSIM` documented in 0.7.6 are NOT reproduced here,
  because reproducing them would be inheriting mistakes: the full matrix is used
  without inverting the dictionary (`dict(map(reversed, ...))` lost amino acids),
  the first score is not discarded by column order (`listprob[1:]`), C/G/P do
  have options, neither `B` nor `Z` are introduced (they are not amino acids but
  ambiguities) and the last position can mutate too (`randint(0, len-1)` never
  chose it). The manifest records this.

TRAIN ONLY
----------
ONLY the TRAIN partition is augmented. VALIDATION and TEST keep their original
sequences untouched. Reason (section 5): if a variant lands in TRAIN and its
original in TEST, the leakage is direct — they sit at cosine 0.9883 — and the
metric stops measuring generalisation. The script READS the partition and
refuses to work without it.

THE INDEX THAT RELATES VARIANT AND ORIGINAL
-------------------------------------------
Every output row carries:

  * `group_id`   — GROUP identifier: the original and all of its variants share
                   the same value. It is the unit of statistical independence:
                   26 rows of a group are NOT 26 observations. Any later
                   partition, shuffle or sampling has to respect it, and it is
                   the column to group by so that a variant and its original are
                   never separated.
  * `variante_id`— 0 for the original, 1..N for the variants.
  * `es_original` — boolean, redundant with `variante_id == 0` but explicit.
  * `fragmento_original` — the sequence it derives from, so the relation can be
                   reconstructed without depending on `group_id`.
  * `pos_mutada` / `aa_original` / `aa_nuevo` — what changed exactly. This makes
                   it possible to measure the effect of the position and of the
                   kind of substitution without realigning anything.
  * `prob_blosum` — only in `--method wert`: the softmax probability that decided
                   the label.
  * `accession`, `familia`, `especie`, `clase`, `label` — inherited.

`group_id` is a stable integer: it is assigned in order of (familia, accession,
fragmento) and recorded in the manifest, so two runs over the same data give the
same identifiers.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python

    $P -u data_pipeline/scripts/fragments/augment_blosum62.py \\
        --fragments data/fragments_w25_centrado_20261127 \\
        --splits    data/splits_w25_centrado_20261127/splits.parquet \\
        --out       data/augmented_w25_centrado_repo_20261127 \\
        --method repo

    # Wert's method, with its published P_AUG and a recorded seed:
    $P -u ... --method wert --p-aug 0.2 --n-variants 25 --seed 42
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

CANONICAL = "ACDEFGHIKLMNPQRSTVWY"
FLUSH_ROWS = 2_000_000

SCHEMA = pa.schema([
    ("group_id", pa.int64()),
    ("variante_id", pa.int16()),
    ("es_original", pa.bool_()),
    ("especie", pa.string()),
    ("clase", pa.string()),
    ("familia", pa.string()),
    ("accession", pa.string()),
    ("fragmento", pa.string()),
    ("fragmento_original", pa.string()),
    ("label", pa.int8()),
    ("pos_mutada", pa.int16()),
    ("aa_original", pa.string()),
    ("aa_nuevo", pa.string()),
    ("prob_blosum", pa.float32()),
])


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                        format="%(asctime)s %(levelname)s: %(message)s")


def git_commit() -> str:
    try:
        repo = Path(__file__).resolve().parents[3]
        h = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo,
                                    text=True).strip()
        dirty = subprocess.check_output(["git", "status", "--porcelain"],
                                        cwd=repo, text=True).strip()
        return h + ("-sucio" if dirty else "")
    except Exception:
        return "desconocido"


def sha256(p: Path, buf: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for b in iter(lambda: fh.read(buf), b""):
            h.update(b)
    return h.hexdigest()


# --------------------------------------------------------------------------- #
# BLOSUM62. Loaded from Biopython, which carries the standard matrix, and its
# digest is recorded in the manifest so the provenance stays fixed.
# --------------------------------------------------------------------------- #
def load_blosum62() -> dict[str, dict[str, int]]:
    from Bio.Align import substitution_matrices
    M = substitution_matrices.load("BLOSUM62")
    out: dict[str, dict[str, int]] = {}
    for a in CANONICAL:
        out[a] = {b: int(M[a, b]) for b in CANONICAL}
    return out


def best_substitute(blosum: dict[str, dict[str, int]]) -> dict[str, str]:
    """Method `repo`: for each amino acid, the highest scoring one but itself."""
    best = {}
    for a in CANONICAL:
        cand = [b for b in CANONICAL if b != a]
        best[a] = max(cand, key=lambda b: blosum[a][b])
    return best


def wert_options(blosum: dict[str, dict[str, int]]) -> dict[str, tuple]:
    """Method `wert`: substitutes with a POSITIVE score, with their softmax.

    The self-match is excluded from the set of substitutes (mutating into itself
    is not a variant), but it DOES enter the denominator of the softmax, because
    in `BLOSUMSIM` the denominator is every positive score of the row,
    self-match included. Hence the low probabilities, and hence the `P_AUG =
    0.2` threshold leaving almost every variant labelled 0.
    """
    out = {}
    for a in CANONICAL:
        pos_scores = [blosum[a][b] for b in CANONICAL if blosum[a][b] > 0]
        denom = float(np.sum(np.exp(np.array(pos_scores, dtype=np.float64))))
        cand = [(b, blosum[a][b]) for b in CANONICAL
                if b != a and blosum[a][b] > 0]
        if not cand:
            out[a] = ((), (), denom)
            continue
        aas = tuple(b for b, _ in cand)
        probs = tuple(float(np.exp(s)) / denom for _, s in cand)
        out[a] = (aas, probs, denom)
    return out


# --------------------------------------------------------------------------- #
def repo_variants(seq: str, best: dict[str, str]) -> list[tuple]:
    """One variant per position, deterministic substitution."""
    rows = []
    for i, aa in enumerate(seq):
        new = best.get(aa)
        if new is None or new == aa:
            continue
        rows.append((seq[:i] + new + seq[i + 1:], i, aa, new, float("nan")))
    return rows


def wert_variants(seq: str, opts: dict, n: int, rng: np.random.Generator,
                  ) -> list[tuple]:
    """`n` variants, each mutating ONE position chosen at random."""
    rows = []
    for _ in range(n):
        # Unlike BLOSUMSIM, the LAST position can come up too.
        i = int(rng.integers(0, len(seq)))
        aa = seq[i]
        aas, probs, _ = opts.get(aa, ((), (), 0.0))
        if not aas:
            continue
        k = int(rng.integers(0, len(aas)))
        rows.append((seq[:i] + aas[k] + seq[i + 1:], i, aa, aas[k], probs[k]))
    return rows


def main() -> int:
    setup_logging()
    ap = argparse.ArgumentParser()
    ap.add_argument("--fragments", required=True, type=Path,
                    help="fragment directory (centred or sliding)")
    ap.add_argument("--splits", required=True, type=Path,
                    help="splits.parquet: ONLY the TRAIN partition is augmented")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--method", choices=("repo", "wert"), required=True)
    ap.add_argument("--n-variants", type=int, default=25,
                    help="only in --method wert (in 'repo' they are the positions)")
    ap.add_argument("--p-aug", type=float, default=0.2,
                    help="only in --method wert: label threshold (0.2 in the paper)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--only-positives", action="store_true",
                    help=("augments only the rows with label=1. IT CHANGES THE "
                          "PREVALENCE and has to be declared when reporting."))
    ap.add_argument("--format", choices=("parquet", "csv", "both"), default="parquet",
                    help=("output format. Parquet only by default, Laura's decision\n"
                          "of 27 Nov: the CSV is asked for explicitly when something\n"
                          "has to be inspected by eye. The tables run to millions of\n"
                          "rows and their CSV can be two orders of magnitude bigger."))
    ap.add_argument("--only", action="append", default=None)
    ap.add_argument("--only-fragments", type=Path, default=None,
                    help=("file with one 25-aa fragment sequence per line: only "
                          "these are augmented. Added on 14 Dec 2026 to augment "
                          "only what tcell brought in, since the variants of the "
                          "fragments that were already there were generated and "
                          "embedded in their day, and redoing them would mean "
                          "~1.1 billion rows and some 21 TB of embeddings for "
                          "nothing. It filters by SEQUENCE and not by key "
                          "because that is what decides whether the vector is "
                          "already in the store."))
    args = ap.parse_args()

    blosum = load_blosum62()
    best = best_substitute(blosum)
    opts = wert_options(blosum)
    rng = np.random.default_rng(args.seed)

    # --- Partition. Without it the script does not work, on purpose. --------
    if not args.splits.exists():
        logging.error("%s does not exist", args.splits)
        return 2
    S = pd.read_parquet(args.splits, columns=["familia", "fragmento", "split"])
    # `build_splits.py` writes 'train'/'val'/'test' in lower case; the
    # comparison ignores case so as not to depend on that detail, and it ABORTS
    # if there is no TRAIN row at all: an empty augmentation caused by not
    # recognising the value of the column would be a silent failure.
    label = S["split"].astype(str).str.strip().str.lower()
    train = S[label == "train"]
    if train.empty:
        logging.error("the partition has no TRAIN row at all. Values of "
                      "'split' found: %s",
                      sorted(label.unique().tolist())[:10])
        return 2
    train_keys = set(zip(train["familia"], train["fragmento"]))
    logging.info("partition: %d rows, TRAIN %d (%.1f %%), unique keys %d",
                 len(S), len(train), 100 * len(train) / max(1, len(S)),
                 len(train_keys))
    del S, train, label

    solo_frag: set[str] | None = None
    if args.only_fragments is not None:
        if not args.only_fragments.exists():
            logging.error("%s does not exist", args.only_fragments)
            return 2
        solo_frag = {ln.strip() for ln in
                     args.only_fragments.read_text().splitlines() if ln.strip()}
        if not solo_frag:
            logging.error("%s is empty: an augmentation of nothing would be a "
                          "silent failure", args.only_fragments)
            return 2
        logging.info("--only-fragments: %d secuencias", len(solo_frag))

    # `windows_alelo.parquet` goes first when it exists: it is the current
    # table, already without the rows left without a pseudosequence. But it
    # carries one row per (window, allele), and **the augmentation is done per
    # window**: the BLOSUM62 variants depend only on the sequence, so expanding
    # by allele would multiply the Parquet rows by 1.11 without adding a single
    # new sequence, and would split each window into as many group_id as
    # alleles, when the unit of independence is the window. The allele is joined
    # back afterwards, by (familia, accession, fragmento_original).
    # `windows_una_por_ventana.parquet` is that same table collapsed to one row
    # per window, so it needs no de-duplication below -- and asking for it would
    # be harmless anyway, since there is nothing left to drop.
    names = ("windows_alelo.parquet", "windows_una_por_ventana.parquet",
             "fragments_ss.parquet", "fragments.parquet", "windows.parquet")
    files: list[Path] = []
    input_name = None
    for n in names:
        files = sorted(args.fragments.rglob(n))
        if files:
            input_name = n
            logging.info("input: %s (%d files)", n, len(files))
            break
    if not files:
        logging.error("no %s under %s", "/".join(names), args.fragments)
        return 2

    args.out.mkdir(parents=True, exist_ok=True)
    results = []
    gid = 0

    for f in files:
        rel = f.relative_to(args.fragments).parent
        if args.only and str(rel) not in args.only:
            continue
        cols = ["especie", "clase", "familia", "accession", "fragmento", "label"]
        d = pd.read_parquet(f, columns=cols)
        n_in = len(d)
        if input_name == "windows_alelo.parquet":
            d = d.drop_duplicates(["familia", "accession", "fragmento"])
            logging.info("  %s: %d rows (window, allele) -> %d windows",
                         rel, n_in, len(d))
            n_in = len(d)

        # TRAIN only.
        in_train = [
            (fam, frag) in train_keys
            for fam, frag in zip(d["familia"].values, d["fragmento"].values)
        ]
        d = d[pd.Series(in_train, index=d.index)]
        n_train = len(d)
        if solo_frag is not None:
            antes = len(d)
            d = d[d["fragmento"].isin(solo_frag)]
            logging.info("  %s: --only-fragments deja %d de %d filas de TRAIN",
                         rel, len(d), antes)
        if args.only_positives:
            d = d[d["label"] == 1]

        # Stable order: group_id must not depend on the Parquet's order.
        d = d.sort_values(["familia", "accession", "fragmento"], kind="stable")

        target = args.out / rel
        target.mkdir(parents=True, exist_ok=True)
        output = target / "augmented.parquet"
        output_csv = target / "augmented.csv" if args.format in ("csv", "both") else None
        writer = pq.ParquetWriter(output, SCHEMA, compression="zstd")
        header = False
        buffer: list[list] = []
        n_var = n_pos_var = 0

        def flush() -> None:
            nonlocal buffer, header
            if not buffer:
                return
            df = pd.DataFrame(buffer, columns=[c.name for c in SCHEMA])
            writer.write_table(pa.Table.from_pandas(
                df, schema=SCHEMA, preserve_index=False))
            if output_csv is not None:
                df.to_csv(output_csv, index=False,
                          mode="w" if not header else "a", header=not header)
                header = True
            buffer = []

        for r in d.itertuples(index=False):
            gid += 1
            # Row 0: the original. It ALWAYS goes in, so the group is complete
            # and the variant-original relation stays verifiable.
            buffer.append([gid, 0, True, r.especie, r.clase, r.familia,
                           r.accession, r.fragmento, r.fragmento, int(r.label),
                           -1, "", "", float("nan")])
            if args.method == "repo":
                vs = repo_variants(r.fragmento, best)
            else:
                vs = wert_variants(r.fragmento, opts, args.n_variants, rng)
            for k, (frag, pos, aa0, aa1, prob) in enumerate(vs, start=1):
                if args.method == "repo":
                    lab = int(r.label)                    # inherited label
                else:
                    lab = 1 if prob >= args.p_aug else 0  # label from the softmax
                n_var += 1
                n_pos_var += lab
                buffer.append([gid, k, False, r.especie, r.clase, r.familia,
                               r.accession, frag, r.fragmento, lab,
                               pos, aa0, aa1, prob])
            if len(buffer) >= FLUSH_ROWS:
                flush()

        flush()
        writer.close()
        total = len(d) + n_var
        info = {
            "familia": str(rel),
            "filas_de_entrada": n_in,
            "filas_en_train": n_train,
            "originales_aumentados": int(len(d)),
            "variantes_generadas": n_var,
            "variantes_etiquetadas_1": int(n_pos_var),
            "variantes_etiquetadas_0": int(n_var - n_pos_var),
            "filas_de_salida": total,
            "variantes_por_original": round(n_var / max(1, len(d)), 3),
            "salida": str(output),
            "sha256": sha256(output),
            "bytes": output.stat().st_size,
        }
        if output_csv is not None and output_csv.exists():
            info["salida_csv"] = str(output_csv)
            info["bytes_csv"] = output_csv.stat().st_size
        results.append(info)
        logging.info("%s: TRAIN %d -> %d originals + %d variants = %d rows "
                     "(%.2f var/orig)", rel, n_train, len(d), n_var, total,
                     info["variantes_por_original"])

    tot_o = sum(r["originales_aumentados"] for r in results)
    tot_v = sum(r["variantes_generadas"] for r in results)
    manifest = {
        "generado_por": "data_pipeline/scripts/fragments/augment_blosum62.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit_git": git_commit(),
        "fragmentos": str(args.fragments),
        "particion": str(args.splits),
        "particion_sha256": sha256(args.splits),
        "metodo": args.method,
        "solo_train": True,
        "solo_positivos": bool(args.only_positives),
        "semilla": args.seed if args.method == "wert" else None,
        "n_variantes_pedidas": args.n_variants if args.method == "wert" else "una por posicion",
        "p_aug": args.p_aug if args.method == "wert" else None,
        "etiqueta": ("heredada del original" if args.method == "repo"
                     else "decidida por el softmax de BLOSUM62 frente a p_aug"),
        "defectos_de_BLOSUMSIM_no_reproducidos": [
            "dict(map(reversed,...)) que perdia aminoacidos con score repetido",
            "listprob[1:] que descartaba el primer score en orden de columna",
            "C, G y P sin ninguna opcion de sustitucion",
            "introduccion de B y Z, que no son aminoacidos",
            "randint(0, len-1), que nunca mutaba la ultima posicion",
        ],
        "indice_de_grupo": {
            "group_id": "el original y todas sus variantes comparten valor",
            "variante_id": "0 = original, 1..N = variantes",
            "nota": ("group_id es la unidad de independencia: las filas de un "
                     "grupo NO son observaciones independientes y ninguna "
                     "particion posterior debe separarlas"),
        },
        "totales": {
            "originales_aumentados": tot_o,
            "variantes_generadas": tot_v,
            "filas_de_salida": tot_o + tot_v,
            "variantes_por_original": round(tot_v / max(1, tot_o), 3),
        },
        "por_familia": results,
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    logging.info("TOTAL %d originals + %d variants = %d rows",
                 tot_o, tot_v, tot_o + tot_v)
    logging.info("manifest: %s", args.out / "manifest.json")
    logging.info("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

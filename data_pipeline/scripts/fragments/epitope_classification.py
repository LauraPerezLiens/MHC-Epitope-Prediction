#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
epitope_classification.py — Sliding windows of the parent protein.

Note on naming: the output table's column names, the statistics keys and the
manifest keys stay in Spanish, because they name data written to disk and read
by the stages downstream.

THE CRITERION (fixed by Laura on 26 Nov 2026)
---------------------------------------------
For each parent protein ALL the windows of `--window` amino acids are walked
with a step of `--stride` (1 by default), and each window produces A SINGLE ROW:

    label = 1  if the window contains WHOLE at least one epitope
    label = 0  if it contains none whole

It makes no difference whether it contains 1 or 3 epitopes: the label is 1 and
one row is written. The epitopes contained and their alleles stay as ANNOTATION
in columns; they do not multiply rows.

WHAT CHANGES WITH RESPECT TO THIS FILE'S EARLIER VERSION
--------------------------------------------------------
The windowing logic is the same (full containment, step 1) and its three
functions with real content are kept: the containment test,
`validate_exact_match` and `compute_epitope_position_score`. What is rewritten:

1. ONE ROW PER WINDOW. The earlier version did
   `for ep_name, pos_score in positive_hits: rows.append(...)`, that is one row
   per epitope contained, with the SAME sequence and the SAME label. That
   produced 9.86 M historical positives where the distinct positive windows are
   far fewer, and it skewed the loss towards the regions dense in epitopes.

2. A NEW INPUT. It used to read
   `data_raw/<sp>/<class>/<hap>/merged_unique_events.csv` and
   `{species}_parent_protein_fasta.csv`, which the pipeline no longer generates.
   It now reads the clean export (`slim_raw_export.py --columns core`) and the
   protein store (`fetch_parent_proteins.py`).

3. THE ALLELE IS KEPT. The earlier version did not store it, and without it the
   one-hot/pseudosequence step cannot be done.

4. COST. The earlier loop was O(windows x epitopes) per protein. Here it is
   inverted: an epitope of length L is contained exactly in the windows whose
   start falls in [end-w+1, start], which are at most w-L+1. That range is
   marked and walking every window for each epitope is avoided.

5. PROVENANCE. A Parquet per family and a `manifest.json` with SHA-256, counts,
   the git commit and the exact parameters, like the rest of the pipeline.

A WARNING ABOUT THE ALLELE, WHICH THIS SCRIPT DOES NOT RESOLVE
--------------------------------------------------------------
The positive windows carry the alleles of the epitopes they contain; the
negative ones carry none, because there is nothing to annotate. The `alelos`
column therefore CANNOT be used as a feature as it stands: it would be
perfectly correlated with the label (CLAUDE.md 0.10.6 and the 26 Nov
measurement: 100.00 % of positives with an allele against 0.00 % of decoys).
For the allele experiment a table of (window, allele) pairs has to be derived in
both classes. The ProtT5 embeddings do not depend on the allele and are indexed
by sequence, so that table is derived afterwards without recomputing anything.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/fragments/epitope_classification.py \
        --clean data/data_raw_full_20261126_clean \
        --proteins data/parent_proteins_20261126/parent_proteins.parquet \
        --out data/windows_w25_20261126 \
        --window 25

    # a single family
    $P -u ... --only mouse/mhc-I/H2-K
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

CANONICAL_AA = set("ACDEFGHIKLMNPQRSTVWY")
FLUSH_ROWS = 2_000_000

SCHEMA = pa.schema([
    ("especie", pa.string()),
    ("clase", pa.string()),
    ("familia", pa.string()),
    ("accession", pa.string()),
    ("fragmento", pa.string()),
    ("frag_inicio", pa.int32()),
    ("frag_fin", pa.int32()),
    ("label", pa.int8()),
    ("n_epitopos", pa.int16()),
    ("epitopos", pa.string()),
    ("alelos", pa.string()),
    ("n_alelos", pa.int16()),
    ("epitopo_offset", pa.int16()),
    ("epitopo_long", pa.int16()),
    ("pos_score", pa.float32()),
    ("pmids", pa.string()),
    ("origen_ensayo", pa.string()),
])


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s: %(message)s",
        stream=sys.stdout,
    )


def git_commit() -> str:
    """The commit AND the tree's state: §19 asks for both.

    Returning the bare hash with a modified tree points at code that is not the
    one that ran, and whoever reproduces from that commit will not see the
    changes.
    """
    try:
        h = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        return h + ("-sucio" if dirty else "")
    except Exception:
        return "desconocido"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# --------------------------------------------------------------------------- #
# Logic kept from this file's earlier version.
# --------------------------------------------------------------------------- #
def compute_epitope_position_score(
    window_start: int, window_end: int, ep_start: int, ep_end: int, window_size: int
) -> float:
    """The epitope's relative position inside the window, in [-1, 1].

    0.0  -> the epitope's centre coincides with the window's
    <0.0 -> shifted leftwards;  >0.0 rightwards
    """
    window_center = math.ceil(window_size / 2)
    max_center_dist = window_center - 1
    if max_center_dist == 0:
        return 0.0
    ep_center = (ep_start + ep_end) / 2.0
    ep_center_in_window = ep_center - window_start + 1
    signed_dist = ep_center_in_window - window_center
    score = min(1.0, abs(signed_dist) / max_center_dist)
    return round(math.copysign(score, signed_dist), 3)


def validate_exact_match(
    protein_seq: str, epitope_seq: str, ep_start: int, ep_end: int
) -> bool:
    """IEDB's coordinates must reproduce the peptide over the sequence."""
    if not protein_seq or not epitope_seq:
        return False
    if ep_start < 1 or ep_end < 1 or ep_start > ep_end or ep_end > len(protein_seq):
        return False
    return protein_seq[ep_start - 1:ep_end] == epitope_seq


# --------------------------------------------------------------------------- #
def accession_from_iri(iri: object) -> str:
    """`http://www.uniprot.org/uniprot/Q13296` -> `Q13296`."""
    if iri is None or (isinstance(iri, float) and np.isnan(iri)):
        return ""
    s = str(iri).strip().rstrip("/")
    if not s:
        return ""
    return s.rsplit("/", 1)[-1]


def family_epitopes(
    clean_dir: Path, species: str, cls: str, family: str,
    discards: dict | None = None, drop_modified: bool = True,
) -> pd.DataFrame:
    """Reads a family's clean export and deduplicates to unique epitopes.

    It discards the rows that cannot be placed in a protein and, if `discards`
    is passed in, records how many each condition removes. That matters since
    27 Nov 2026: `slim_raw_export.py` stopped filtering by accession, so those
    rows now DO REACH here and it is this script that removes them. Without the
    record the loss would be invisible (in the 24 Nov download they were 503,288
    rows, of them 445,756 from HLA-DR).
    """
    base = clean_dir / species / cls / family
    # 14 Dec 2026, Laura's decision: BOTH exports, `mhc` and `tcell`, as Guillen
    # 2021 and Sanchez 2024 did (their IEDB query was `T cell AND MHC analysis`).
    # `tcell` carries the 7 columns this function needs, so only the glob
    # changes; `assay__method`, `etiqueta_iedb`, `alelo_candidatos` and
    # `alelo_origen` are absent from it and are not used here. Which export a
    # row comes from is kept in `origen_ensayo`, so the two objectives can be
    # separated later without regenerating (finding Q).
    files = sorted(base.glob("mhc_export*.parquet"))
    files_t = sorted(base.glob("tcell_export*.parquet"))
    if not files and not files_t:
        return pd.DataFrame()

    parts = []
    for f in files:
        d = pd.read_parquet(f)
        d["origen_ensayo"] = "mhc"
        parts.append(d)
    for f in files_t:
        d = pd.read_parquet(f)
        d["origen_ensayo"] = "tcell"
        parts.append(d)
    df = pd.concat(parts, ignore_index=True)

    df["accession"] = df["epitope__molecule_parent_iri"].map(accession_from_iri)
    df["peptido"] = df["epitope__name"].astype(str).str.strip().str.upper()
    for col, target in (
        ("epitope__starting_position", "inicio"),
        ("epitope__ending_position", "fin"),
    ):
        df[target] = pd.to_numeric(df[col], errors="coerce")

    no_accession = (df["accession"] == "")
    no_peptide = ~df["peptido"].str.len().gt(0)
    no_coords = df["inicio"].isna() | df["fin"].isna()
    non_canonical = ~df["peptido"].map(
        lambda p: isinstance(p, str) and bool(p) and set(p) <= CANONICAL_AA
    )
    # The chemical modification is the ONLY one of these discards that is a
    # decision and not a technical necessity: an oxidised peptide CAN be placed
    # in its protein, but its window would come out identical to the
    # unmodified one's, so it would enter as if it were a different molecule.
    # Laura's decision of 25 Nov; `--keep-modified` reverts it.
    modified = (
        df["epitope__modifications"].notna()
        if drop_modified and "epitope__modifications" in df.columns
        else pd.Series(False, index=df.index)
    )
    if discards is not None:
        discards.update({
            "filas_de_entrada": int(len(df)),
            "sin_accession_de_proteina_madre": int(no_accession.sum()),
            "sin_secuencia_de_peptido": int(no_peptide.sum()),
            "sin_coordenadas": int((~no_accession & no_coords).sum()),
            "peptido_no_canonico": int(
                (~no_accession & ~no_coords & non_canonical).sum()),
            "con_modificacion_quimica": int(
                (~no_accession & ~no_coords & ~non_canonical & modified).sum()
            ),
        })
    df = df[
        ~no_accession & ~no_peptide & ~no_coords & ~non_canonical & ~modified
    ].copy()
    if discards is not None:
        discards["filas_conservadas"] = int(len(df))
    df["inicio"] = df["inicio"].astype(int)
    df["fin"] = df["fin"].astype(int)
    df["alelo"] = df["mhc_restriction__name"].astype(str).str.strip()
    df["pmid"] = df["reference__pmid"].astype(str).str.strip()

    # A unique epitope is (protein, peptide, coordinates). The different assays
    # of the same epitope contribute alleles and publications, not rows.
    grouped = (
        df.groupby(["accession", "peptido", "inicio", "fin"], sort=False)
        .agg(
            alelos=("alelo", lambda s: sorted({x for x in s if x})),
            pmids=("pmid", lambda s: sorted({x for x in s if x and x.lower() != "nan"})),
            origen=("origen_ensayo", lambda s: ";".join(sorted(set(s)))),
        )
        .reset_index()
    )
    return grouped


def non_canonical_positions(seq: str) -> np.ndarray:
    """Cumulative prefix of non-canonical residues, to discard windows."""
    bad = np.fromiter((c not in CANONICAL_AA for c in seq),
                      dtype=np.int8, count=len(seq))
    return np.concatenate(([0], np.cumsum(bad)))


def protein_windows(
    acc: str, seq: str, epitopes: list[dict], w: int, stride: int
) -> tuple[list[list], dict[str, int]]:
    """Generates one row per window of `seq`. Returns (rows, counters)."""
    cnt = {"ventanas": 0, "descartadas_no_canonico": 0, "positivas": 0,
           "duplicadas_misma_proteina": 0}
    n = len(seq)
    if n < w:
        return [], cnt

    starts = range(1, n - w + 2, stride)

    # Invert the loop: each epitope marks only the windows that contain it.
    per_window: dict[int, list[int]] = {}
    for k, ep in enumerate(epitopes):
        a, b = ep["inicio"], ep["fin"]
        lo = max(1, b - w + 1)
        hi = min(a, n - w + 1)
        if lo > hi:
            continue  # the epitope is longer than the window: it does not fit whole
        first = lo + ((stride - (lo - 1) % stride) % stride)
        for s in range(first, hi + 1, stride):
            per_window.setdefault(s, []).append(k)

    prefix = non_canonical_positions(seq)
    rows: list[list] = []

    for s in starts:
        cnt["ventanas"] += 1
        e = s + w - 1
        if prefix[e] - prefix[s - 1] > 0:
            cnt["descartadas_no_canonico"] += 1
            continue

        frag = seq[s - 1:e]
        idxs = per_window.get(s)

        if not idxs:
            rows.append([acc, frag, s, e, 0, 0, "", "", 0, -1, 0,
                         float("nan"), "", ""])
            continue

        cnt["positivas"] += 1
        contained = [epitopes[k] for k in idxs]
        # The representative: the epitope most centred in the window.
        scores = [
            (abs(compute_epitope_position_score(s, e, c["inicio"], c["fin"], w)), i)
            for i, c in enumerate(contained)
        ]
        _, best = min(scores)
        rep = contained[best]
        alleles = sorted({a for c in contained for a in c["alelos"]})
        pmids = sorted({p for c in contained for p in c["pmids"]})
        origins = sorted({o for c in contained for o in c["origen"]})

        rows.append([
            acc, frag, s, e, 1, len(contained),
            ";".join(c["peptido"] for c in contained),
            ";".join(alleles), len(alleles),
            rep["inicio"] - s,
            rep["fin"] - rep["inicio"] + 1,
            compute_epitope_position_score(s, e, rep["inicio"], rep["fin"], w),
            ";".join(pmids),
            ";".join(origins),
        ])

    # Deduplication inside the protein (Laura, 27 Nov): same protein, same
    # sequence and same label -> a single row. With step 1 almost every window
    # is distinct, but a protein with a repeated region (collagen, low-complexity
    # repeats) produces the same window several times, and they would be
    # identical examples with different weights in the loss. The FIRST
    # occurrence is kept, that is the one closest to the N terminus, so the
    # result does not depend on the iteration order.
    #
    # Note, corrected on 14 Dec 2026: under the label by sequence that was in
    # force until then, the same sequence could not carry two different labels
    # within the family, so deduplicating by (sequence, label) and by sequence
    # alone were the same thing. WITH THE LABEL BY COORDINATE THAT IS NO LONGER
    # TRUE: a 25-mer repeated inside a protein can be positive at the annotated
    # occurrence and negative at the other one. Keeping the label in the key is
    # therefore no longer a check of a property but the behaviour itself —both
    # rows survive, and that is deliberate: discarding one of them would be
    # choosing a label for a window whose two occurrences disagree.
    seen: set[tuple[str, int]] = set()
    unique: list[list] = []
    for f in rows:
        key = (f[1], f[4])          # (fragmento, label)
        if key in seen:
            cnt["duplicadas_misma_proteina"] += 1
            if f[4] == 1:
                cnt["positivas"] -= 1
            continue
        seen.add(key)
        unique.append(f)

    return unique, cnt


def process_family(
    clean_dir: Path, out_dir: Path, seqs: dict[str, str],
    species: str, cls: str, family: str, w: int, stride: int,
    drop_modified: bool = True, emit_csv: bool = False,
) -> dict:
    discards: dict = {}
    eps = family_epitopes(
        clean_dir, species, cls, family, discards, drop_modified
    )
    if discards:
        logging.info(
            "%s: %d rows in the export; discarded %d with no accession, %d with "
            "no coordinates, %d non-canonical, %d modified -> %d usable",
            family, discards["filas_de_entrada"],
            discards["sin_accession_de_proteina_madre"],
            discards["sin_coordenadas"], discards["peptido_no_canonico"],
            discards["con_modificacion_quimica"], discards["filas_conservadas"],
        )
    if eps.empty:
        logging.warning("%s/%s/%s: no epitopes in the clean export",
                        species, cls, family)
        return {"familia": family, "filas": 0, "descartes_del_export": discards}

    # --- Catalogue of the family's epitopes, by COORDINATE -------------------
    # Laura's decision of 14 Dec 2026: the label is decided by the ANNOTATED
    # COORDINATE, as Guillen 2021 did (her rule speaks of "epitope regions" of
    # the protein), and a window is positive only if it contains a whole
    # epitope. The 50 % rule of Guillen's condition (b) is NOT adopted.
    #
    # This REPLACES the label by sequence in force between 26 Nov and 14 Dec,
    # under which any occurrence of any of the family's peptides, in any of its
    # proteins, made a window positive. The cost of the change is measured and
    # must be declared: over the 11 families the prevalence falls from 15.60 %
    # to 10.73 %, that is 2.57 million windows —31 % of the positives— become
    # negative. They are occurrences of known epitopes at positions other than
    # the annotated one, and under this rule they count as unlabeled, which is
    # what positive-unlabeled means here.
    #
    # Coordinates that do not reproduce the peptide are RELOCATED, not
    # discarded (Laura, 14 Dec). Measured over the 11 families: 88,534 epitopes
    # have an IEDB coordinate that does not match our sequence, and in 99.79 %
    # of them the peptide occurs EXACTLY ONCE in the protein, so relocating by
    # exact substring search is unambiguous and not a guess. The declared
    # length always equals the peptide's, so it is not a parsing error: IEDB's
    # number refers to another version or isoform of the entry (20 % are
    # explained by a current isoform, 80 % by an entry version UniProt no
    # longer serves). Using the isoform as parent was tested and rejected: in
    # 100 % of the cases where one fits, the +-24 residue context around the
    # epitope is IDENTICAL to the relocated canonical, so it would produce the
    # very same windows at the cost of 12,973 extra sequences.
    no_sequence = invalid_coord = does_not_fit = coord_mismatch = 0
    coord_relocated = coord_ambiguous = 0
    per_protein: dict[str, dict[tuple[str, int, int], dict]] = {}

    for r in eps.itertuples(index=False):
        seq = seqs.get(r.accession)
        if seq is None:
            no_sequence += 1
            continue
        if len(r.peptido) > w:
            does_not_fit += 1
            continue
        if r.peptido not in seq:
            invalid_coord += 1
            continue
        ini, fin = int(r.inicio), int(r.fin)
        if not validate_exact_match(seq, r.peptido, ini, fin):
            coord_mismatch += 1
            locs = []
            i = seq.find(r.peptido)
            while i != -1:
                locs.append(i + 1)
                i = seq.find(r.peptido, i + 1)
            if len(locs) > 1:
                coord_ambiguous += 1
            # The nearest occurrence to what IEDB says: with a single
            # occurrence it is the only one, and with several it is the
            # reading that respects the annotation as far as it can.
            ini = min(locs, key=lambda x: abs(x - int(r.inicio)))
            fin = ini + len(r.peptido) - 1
            coord_relocated += 1
        d = per_protein.setdefault(r.accession, {})
        # Two export rows can collapse onto the same corrected position; they
        # are merged so `n_epitopos` does not count the same occurrence twice.
        k = (r.peptido, ini, fin)
        cur = d.setdefault(k, {"peptido": r.peptido, "inicio": ini, "fin": fin,
                               "alelos": set(), "pmids": set(), "origen": set()})
        cur["alelos"].update(r.alelos)
        cur["pmids"].update(r.pmids)
        cur["origen"].update(r.origen.split(";"))

    per_protein = {
        acc: [
            {"peptido": v["peptido"], "inicio": v["inicio"], "fin": v["fin"],
             "alelos": sorted(v["alelos"]), "pmids": sorted(v["pmids"]),
             "origen": sorted(v["origen"])}
            for v in sorted(d.values(), key=lambda x: (x["inicio"], x["fin"]))
        ]
        for acc, d in sorted(per_protein.items())
    }
    total_occurrences = sum(len(v) for v in per_protein.values())
    distinct_peptides = len({e["peptido"] for v in per_protein.values() for e in v})

    target = out_dir / species / cls / family
    target.mkdir(parents=True, exist_ok=True)
    out_path = target / "windows.parquet"

    writer = pq.ParquetWriter(out_path, SCHEMA, compression="zstd")
    # The CSV is written IN PARALLEL with the Parquet, not at the end: these
    # tables run to millions of rows and re-reading them to convert would cost
    # another full pass. The Parquet is what the scripts downstream consume; the
    # CSV is the eye-inspectable copy Laura asked for on 27 Nov 2026.
    csv_path = target / "windows.csv" if emit_csv else None
    csv_header_written = False
    buffer: list[list] = []
    tot = {"ventanas": 0, "descartadas_no_canonico": 0, "positivas": 0,
           "duplicadas_misma_proteina": 0}
    rows_written = 0

    def flush() -> None:
        nonlocal buffer, rows_written, csv_header_written
        if not buffer:
            return
        df = pd.DataFrame(buffer, columns=[
            "accession", "fragmento", "frag_inicio", "frag_fin", "label", "n_epitopos",
            "epitopos", "alelos", "n_alelos", "epitopo_offset", "epitopo_long",
            "pos_score", "pmids", "origen_ensayo",
        ])
        df.insert(0, "familia", family)
        df.insert(0, "clase", cls)
        df.insert(0, "especie", species)
        ordered = df[[f.name for f in SCHEMA]]
        writer.write_table(pa.Table.from_pandas(
            ordered, schema=SCHEMA, preserve_index=False))
        if csv_path is not None:
            ordered.to_csv(
                csv_path, index=False,
                mode="w" if not csv_header_written else "a",
                header=not csv_header_written,
            )
            csv_header_written = True
        rows_written += len(df)
        buffer = []

    for i, (acc, lst) in enumerate(per_protein.items(), start=1):
        rows, cnt = protein_windows(acc, seqs[acc], lst, w, stride)
        for k in tot:
            tot[k] += cnt[k]
        buffer.extend(rows)
        if len(buffer) >= FLUSH_ROWS:
            flush()
        if i % 2000 == 0:
            logging.info("  %s/%s/%s: %d/%d proteins, %d rows",
                         species, cls, family, i, len(per_protein),
                         rows_written + len(buffer))

    flush()
    writer.close()

    pos = 0
    for batch in pq.ParquetFile(out_path).iter_batches(columns=["label"]):
        pos += int(np.asarray(batch.column("label")).sum())

    res = {
        "familia": f"{species}/{cls}/{family}",
        "descartes_del_export": discards,
        "proteinas": len(per_protein),
        "epitopos_unicos": int(len(eps)),
        "epitopos_sin_secuencia": no_sequence,
        "epitopos_no_hallados_en_la_proteina": invalid_coord,
        "epitopos_mas_largos_que_ventana": does_not_fit,
        "epitopos_con_coordenada_iedb_que_no_cuadra": coord_mismatch,
        "epitopos_con_coordenada_reubicada": coord_relocated,
        "epitopos_con_reubicacion_ambigua": coord_ambiguous,
        "epitopos_distintos_usables": distinct_peptides,
        "ocurrencias_totales_en_las_proteinas": total_occurrences,
        "ventanas_generadas": tot["ventanas"],
        "ventanas_descartadas_no_canonico": tot["descartadas_no_canonico"],
        "filas": rows_written,
        "positivas": pos,
        "negativas": rows_written - pos,
        "prevalencia": round(pos / rows_written, 6) if rows_written else 0.0,
        "salida": str(out_path),
        "sha256": sha256_file(out_path),
        "bytes": out_path.stat().st_size,
    }
    logging.info("%s: %d rows, %d positive (%.2f %%)",
                 res["familia"], res["filas"], pos, 100 * res["prevalencia"])
    return res


def main() -> None:
    setup_logging()
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True, type=Path,
                    help="output of slim_raw_export.py --columns core")
    ap.add_argument("--proteins", required=True, type=Path,
                    help="parent_proteins.parquet from fetch_parent_proteins.py")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--window", type=int, default=25)
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--csv", action="store_true",
                    help=("also write the CSV beside the Parquet. By default ONLY "
                          "Parquet (Laura's decision of 27 Nov): the CSV is asked for "
                          "when the columns need looking at by eye, and in these "
                          "tables of tens of millions of rows it weighs two orders of "
                          "magnitude more."))
    ap.add_argument("--keep-modified", action="store_true",
                    help=("keep the epitopes with a chemical modification. By default "
                          "they are discarded: their window would come out identical "
                          "to the unmodified peptide's (Laura's decision of 25 Nov). "
                          "Since 27 Nov the filter lives here and not in "
                          "slim_raw_export.py."))
    ap.add_argument("--only", action="append", default=None,
                    help="species/class/family; repeatable")
    args = ap.parse_args()

    prot = pd.read_parquet(args.proteins, columns=["accession", "secuencia"])
    seqs = dict(zip(prot["accession"], prot["secuencia"].astype(str).str.upper()))
    logging.info("proteins in the store: %d", len(seqs))

    families = []
    for sp_dir in sorted(p for p in args.clean.iterdir() if p.is_dir()):
        for cls_dir in sorted(p for p in sp_dir.iterdir() if p.is_dir()):
            for fam_dir in sorted(p for p in cls_dir.iterdir() if p.is_dir()):
                key = f"{sp_dir.name}/{cls_dir.name}/{fam_dir.name}"
                if args.only and key not in args.only:
                    continue
                families.append((sp_dir.name, cls_dir.name, fam_dir.name))
    logging.info("families to process: %d", len(families))

    args.out.mkdir(parents=True, exist_ok=True)
    results = [
        process_family(args.clean, args.out, seqs, sp, cls, fam, args.window,
                       args.stride, drop_modified=not args.keep_modified,
                       emit_csv=args.csv)
        for sp, cls, fam in families
    ]

    rows = sum(r.get("filas", 0) for r in results)
    pos = sum(r.get("positivas", 0) for r in results)
    manifest = {
        "generado_por": "data_pipeline/scripts/fragments/epitope_classification.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit_git": git_commit(),
        "criterio": ("una fila por ventana; label=1 si la ventana contiene entero al "
                     "menos un epitopo EN SU COORDENADA ANOTADA, sin importar "
                     "cuantos; sin la regla del 50 % de Guillen 2021"),
        "etiqueta": "por coordenada (decision de Laura, 14 dic 2026)",
        "exports_leidos": ["mhc_export_full_slim", "tcell_export_full_slim"],
        "coordenadas_que_no_cuadran": ("reubicadas buscando el peptido como "
                                       "subcadena exacta; en empate, la "
                                       "ocurrencia mas cercana a la de IEDB"),
        "parametros": {"ventana": args.window, "stride": args.stride,
                       "clean": str(args.clean), "proteins": str(args.proteins)},
        "totales": {"filas": rows, "positivas": pos, "negativas": rows - pos,
                    "prevalencia": round(pos / rows, 6) if rows else 0.0},
        "por_familia": results,
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    logging.info("TOTAL: %d rows, %d positive (%.2f %%)",
                 rows, pos, 100 * manifest["totales"]["prevalencia"])
    logging.info("manifest: %s", args.out / "manifest.json")


if __name__ == "__main__":
    main()

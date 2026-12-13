#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
allele_dataset.py — Loader for the allele-expanded windows, without mean pooling.

WHAT PROBLEM THIS SOLVES, AND WHY IT IS NOT fragment_dataset.py
---------------------------------------------------------------
`fragment_dataset.py` serves the fragment chain with secondary structure: it
looks for `fragments_ss.parquet`, requires the `ss` / `ss_status` /
`contradictorio` columns and always drops rows without structure. The chain in
use is a different thing:

  fragments_w25_deslizante_20261202_alelo/.../windows_alelo.parquet
                                            59,325,426 (window, allele) rows
  embeddings_prott5_w25_deslizante_20261202/chunk_*_residues.npy
                                            15,703,251 vectors (25, 1024) fp16
  splits_w25_alelo_20261202_justo/splits.parquet
                                            the partition of every key

It carries no secondary structure — set aside on 30 Nov, with eight converging
lines of evidence against it (§0.19.3, §0.20.1) — and instead carries the
allele pseudosequence, which is what the experiment means to measure.

And there is a reason of scale that forces a different representation: the
table grows from 2.5 M rows to **59.3 M**, with a 25-character sequence and a
34-character pseudosequence per row. In pandas with object columns that is tens
of GB, twice over if two trainings run at once. Here **not one string lives in
the hot loop**: everything is integer indices, and the table takes 593 MB on
disk, read through memory mapping.

    pos      int32  position of the sequence in sequences.txt (= global order)
    alelo    int16  index into the table of 351 alleles
    label    uint8
    familia  int8
    split    int8   0 train, 1 val, 2 test
    centrado bool   the centred subset, for the arm of §0.20.9 bis

Column names and manifest keys stay in Spanish on purpose: they name data
already written to disk — 59.3 M rows of it — and the parquet columns the
generators produce. Renaming them would mean regenerating every artifact for a
cosmetic gain.

THE INDEX TRICK: THE POSITION *IS* THE ADDRESS
----------------------------------------------
`embed_fragments_prott5.py --sequence-list` walks the inventory in order and
writes row `p` into `chunk_{p // chunk}`, at position `p % chunk`. The
inventory is sorted and deduplicated, so **a sequence's position in
`sequences.txt` is already its address in the store**, found with a binary
search over a 393 MB `S25` array. No `index.parquet`, and no pandas merge over
15.7 M strings.

THE PSEUDOSEQUENCE DOES NOT TRAVEL AS TEXT
------------------------------------------
It is 34 positions over a 21-letter alphabet (the 20 canonical residues and
`X`, which is accepted: 1,360,217 rows, 2.29 %, almost all of them HLA-DQ and
always at alpha53). The batch carries the **allele index**, 2 bytes a row, and
the 34x21 = 714-dimensional one-hot is built on the GPU by indexing an
identity, exactly like the Q3 one-hot of the previous chain. For a batch of
2,048 that is 4 KB instead of 5.7 MB.

Worth declaring when reporting: the 351 allele labels give **316 distinct
pseudosequences**, so 32 groups of alleles are indistinguishable in the input.
That is not a defect: the pseudosequence encodes the groove, not the allele's
name, and that is precisely what makes the method pan-specific.

SHUFFLING
---------
As in the previous chain and for the same reason: the sequences were written in
alphabetical order, so a whole chunk shares a prefix and a batch drawn from one
chunk alone would be strongly correlated. `M` chunks are opened at a time, all
their rows are shuffled together, and **which chunks go together is reshuffled
every epoch**.

Here the window has a second effect it did not have before: each sequence
serves 3.78 rows on average (59.3 M rows over 15.7 M sequences, because the
same window appears with several alleles and in several families). Since all
those rows point at the same `pos`, they land in the same chunk and resolve
with **a single read**. One epoch reads the store once — 804 GB — not 2.44 TB.

USAGE
-----
    # once, after the embeddings finish:
    python allele_dataset.py --build \
        --fragments data/fragments_w25_deslizante_20261202_alelo \
        --embeddings data/embeddings_prott5_w25_deslizante_20261202 \
        --splits data/splits_w25_alelo_20261202_justo/splits.parquet \
        --pseudo reference/alleles/pseudosequences_20261202/allele_pseudosequences.parquet \
        --out data/training_table_w25_alelo_20261202_justo

    # and in training:
    from allele_dataset import AlleleDataset
    tr = AlleleDataset("data/training_table_w25_alelo_20261202_justo",
                       split="train")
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

AA = "ACDEFGHIKLMNPQRSTVWXY"          # the 20 canonical residues and X
AA_IDX = {c: i for i, c in enumerate(AA)}
PSEUDO_LEN = 34
SPLITS = ("train", "val", "test")
DIM_PROTT5 = 1024


def _git_commit(repo: Path) -> str | None:
    """The commit, plus a suffix saying so if the tree is modified.

    Without the suffix a manifest points at a clean commit that is not what
    ran, and what is recorded stops being reproducible (§0.19.6).
    """
    try:
        h = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=20)
        if h.returncode:
            return None
        commit = h.stdout.strip()
        s = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                           capture_output=True, text=True, timeout=60)
        return commit + ("-dirty" if s.stdout.strip() else "")
    except (OSError, subprocess.SubprocessError):
        return None


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read_inventory(emb_dir: Path) -> tuple[np.ndarray, int, int]:
    """The sequence inventory and the store's chunk size.

    Returns the sorted `S25` array, the window width and the chunk size. The
    chunk size is READ from the store itself (chunk 0's shape) instead of being
    assumed: if someone generated it with a different `--chunk`, every address
    would be shifted and training would learn from vectors that are not the
    ones its labels belong to, with nothing to give it away.
    """
    listing = emb_dir / "sequences.txt"
    size = listing.stat().st_size
    with listing.open("rb") as f:
        first = f.readline()
    w = len(first.rstrip(b"\n"))
    if size % (w + 1):
        raise SystemExit(f"ABORTED: {listing} has no fixed-width {w + 1} records")
    # Read as raw bytes and slice the newline off, which is a single 393 MB
    # copy; `np.char` would make one pass per element.
    raw = np.memmap(listing, mode="r", dtype=np.uint8).reshape(-1, w + 1)
    seqs = np.ascontiguousarray(raw[:, :w]).view(f"S{w}").ravel()
    if not np.all(seqs[:-1] < seqs[1:]):
        raise SystemExit(f"ABORTED: {listing} is not sorted and deduplicated; a "
                         f"position in the file would not be the store's address")
    c0 = emb_dir / "chunk_000000_residues.npy"
    if not c0.exists():
        raise SystemExit(f"ABORTED: {c0} does not exist; the store is not built")
    shape = np.load(c0, mmap_mode="r").shape
    if len(shape) != 3 or shape[1] != w or shape[2] != DIM_PROTT5:
        raise SystemExit(f"ABORTED: {c0} has shape {shape}, expected "
                         f"(chunk, {w}, {DIM_PROTT5})")
    return seqs, w, int(shape[0])


def _positions(seqs: np.ndarray,
               query: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Each sequence's position in the inventory, and which ones are missing."""
    pos = np.searchsorted(seqs, query)
    outside = pos >= len(seqs)
    pos[outside] = 0
    missing = outside | (seqs[pos] != query)
    return pos.astype(np.int32), missing


def _indistinguishable_rows(pos: np.ndarray, allele: np.ndarray,
                            label: np.ndarray) -> int:
    """Rows the model cannot tell apart: same (sequence, allele, label).

    They arise because 18,219 window sequences come from several different
    proteins (§0.13.2), and windows_alelo.parquet has one row per (family,
    accession, fragment, allele). Two such rows carry the same vector, the same
    groove and the same label, so they are one example counted twice and weigh
    double in the loss. They are not dropped — doing it here would separate
    this table from the control arm — but the number is on record.
    """
    key = (pos.astype(np.int64) << 17) | (allele.astype(np.int64) << 1) | label
    return int(len(key) - len(np.unique(key)))


def _addresses(seqs: np.ndarray, query: np.ndarray, where: str) -> np.ndarray:
    """Global position of each sequence, aborting if any is absent.

    Used for the rows that actually enter the table: one of them without a
    vector means the store does not belong to this data, and carrying on would
    train on vectors foreign to their labels.
    """
    pos, missing = _positions(seqs, query)
    if missing.any():
        examples = [s.decode() for s in query[missing][:3]]
        raise SystemExit(
            f"ABORTED: {int(missing.sum()):,} sequences of {where} are not in "
            f"the embedding inventory (e.g. {examples}). The store does not "
            f"belong to this data.")
    return pos


def _partition_map(seqs: np.ndarray, splits: Path, w: int,
                   verbose: bool) -> np.ndarray:
    """The split of every inventory position, checking it is per sequence.

    The partition covers the whole dataset, so it can bring sequences this
    store does not hold — when building the table of a single family, for
    instance. Those are ignored and counted: what cannot be tolerated is a row
    that DOES enter the table being left without a split, and that is checked
    while walking the rows, not here.

    And it aborts if one sequence appears with two splits: with a partition by
    components that cannot happen, so the property ends up checked instead of
    assumed.
    """
    import pyarrow.parquet as pq

    split_by_pos = np.full(len(seqs), -1, dtype=np.int8)
    ignored = rows_read = 0
    pf = pq.ParquetFile(splits)
    for b in pf.iter_batches(columns=["fragmento", "split"],
                             batch_size=2_000_000):
        frag = np.asarray(b.column(0).to_pylist(), dtype=f"S{w}")
        name = np.asarray(b.column(1).to_pylist())
        pos, missing = _positions(seqs, frag)
        rows_read += len(frag)
        ignored += int(missing.sum())
        for k, s in enumerate(SPLITS):
            m = (name == s) & ~missing
            if not m.any():
                continue
            p = pos[m]
            previous = split_by_pos[p]
            clash = (previous != -1) & (previous != k)
            if clash.any():
                raise SystemExit(
                    f"ABORTED: {int(clash.sum()):,} sequences in more than one "
                    f"split (e.g. {seqs[p[clash][0]].decode()}). The partition "
                    f"is not per sequence and the loader cannot resolve it "
                    f"without the protein.")
            split_by_pos[p] = k
    if verbose:
        counts = {s: int((split_by_pos == k).sum()) for k, s in enumerate(SPLITS)}
        print(f"partition: {rows_read:,} keys read, {ignored:,} outside this "
              f"store, sequences per split {counts}", flush=True)
    return split_by_pos


def _load_pseudosequences(pseudo: Path):
    """The allele -> amino-acid-index table, validated.

    Shared by both build modes so the two cannot drift apart: a table built
    with a different alphabet or length would make one arm's one-hot mean
    something else than the other's.
    """
    import pandas as pd

    ps = pd.read_parquet(pseudo, columns=["alelo", "pseudosecuencia"])
    ps = ps[ps.pseudosecuencia.notna() & (ps.pseudosecuencia != "")]
    ps = ps.drop_duplicates("alelo").sort_values("alelo").reset_index(drop=True)
    lengths = set(ps.pseudosecuencia.str.len())
    if lengths != {PSEUDO_LEN}:
        raise SystemExit(f"ABORTED: pseudosequences of length {lengths}, "
                         f"expected {PSEUDO_LEN}")
    letters = set("".join(ps.pseudosecuencia))
    if not letters <= set(AA):
        raise SystemExit(f"ABORTED: letters outside the alphabet: "
                         f"{sorted(letters - set(AA))}")
    alleles = ps.alelo.to_numpy()
    index = np.array([[AA_IDX[c] for c in s] for s in ps.pseudosecuencia],
                     dtype=np.uint8)
    return ps, alleles, {a: i for i, a in enumerate(alleles)}, index


def build_table(fragments: Path, embeddings: Path, splits: Path, pseudo: Path,
                out: Path, verbose: bool = True) -> dict:
    """Write the compact training table, verifying it along the way."""
    import pyarrow.parquet as pq

    repo = Path(__file__).resolve().parents[4]
    seqs, w, chunk_size = read_inventory(Path(embeddings))
    if verbose:
        print(f"inventory: {len(seqs):,} sequences, w={w}, chunk={chunk_size:,}",
              flush=True)

    ps, alleles, allele_to_idx, pseudo_idx = _load_pseudosequences(pseudo)
    if verbose:
        print(f"pseudosequences: {len(alleles)} alleles, "
              f"{ps.pseudosecuencia.nunique()} distinct grooves", flush=True)

    # --- the partition is built PER SEQUENCE, and checked to be able to ---
    # build_splits.py certifies that no fragment crosses splits, so the
    # sequence determines the split. That is not assumed here: it is checked,
    # and the build aborts if one sequence brings two.
    split_by_pos = _partition_map(seqs, splits, w, verbose)

    # --- the rows ---
    files = sorted(Path(fragments).rglob("windows_alelo.parquet"))
    if not files:
        raise SystemExit(f"ABORTED: no windows_alelo.parquet under {fragments}")
    columns = ["familia", "especie", "accession", "fragmento", "label",
               "alelo", "centrado"]
    families: list[str] = []
    species_of_family: dict[str, str] = {}
    pieces: dict[str, list[np.ndarray]] = {
        k: [] for k in ("pos", "alelo", "label", "familia", "split", "centrado")}
    total = 0
    for path in files:
        pf = pq.ParquetFile(path)
        for b in pf.iter_batches(columns=columns, batch_size=1_000_000):
            d = b.to_pydict()
            fam = d["familia"][0]
            if fam not in species_of_family:
                species_of_family[fam] = d["especie"][0]
                families.append(fam)
            fi = families.index(fam)
            frag = np.asarray(d["fragmento"], dtype=f"S{w}")
            pos = _addresses(seqs, frag, str(path))
            sp = split_by_pos[pos]
            if (sp < 0).any():
                raise SystemExit(
                    f"ABORTED: {int((sp < 0).sum()):,} rows of {path} with no "
                    f"split assigned")
            try:
                al = np.fromiter((allele_to_idx[a] for a in d["alelo"]),
                                 dtype=np.int16, count=len(frag))
            except KeyError as e:
                raise SystemExit(f"ABORTED: allele without pseudosequence in "
                                 f"{path}: {e}") from None
            pieces["pos"].append(pos)
            pieces["alelo"].append(al)
            pieces["label"].append(np.asarray(d["label"], dtype=np.uint8))
            pieces["familia"].append(np.full(len(frag), fi, dtype=np.int8))
            pieces["split"].append(sp)
            pieces["centrado"].append(np.asarray(d["centrado"], dtype=bool))
            total += len(frag)
        if verbose:
            print(f"  {path.parent.name:8s} {total:,} rows so far", flush=True)

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    arrays = {k: np.concatenate(v) for k, v in pieces.items()}
    del pieces
    for k, v in arrays.items():
        np.save(out / f"{k}.npy", v)
    np.save(out / "pseudo_idx.npy", pseudo_idx)
    (out / "alelos.json").write_text(json.dumps(
        {"alelos": alleles.tolist(), "alfabeto": AA, "largo": PSEUDO_LEN},
        ensure_ascii=False, indent=1), encoding="utf-8")

    summary = {}
    for k, s in enumerate(SPLITS):
        m = arrays["split"] == k
        n = int(m.sum())
        p = int(arrays["label"][m].sum())
        summary[s] = {"filas": n, "positivas": p,
                      "prevalencia_pct": round(100 * p / n, 4) if n else None}
    manifest = {
        "generado_por": "data_pipeline/scripts/embeddings/primary_structure/"
                        "allele_dataset.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "fragmentos": str(fragments),
        "embeddings": str(embeddings),
        "particion": str(splits),
        "sha256_particion": _sha256(Path(splits)),
        "pseudosecuencias": str(pseudo),
        "sha256_pseudosecuencias": _sha256(Path(pseudo)),
        "ventana": w,
        "tam_chunk": chunk_size,
        "secuencias_en_el_almacen": int(len(seqs)),
        "alelos": int(len(alleles)),
        "surcos_distintos": int(ps.pseudosecuencia.nunique()),
        "dim_pseudo_onehot": PSEUDO_LEN * len(AA),
        "familias": families,
        "especie_de_familia": species_of_family,
        "filas": total,
        "por_split": summary,
        "filas_centrado": int(arrays["centrado"].sum()),
        "filas_con_pseudosecuencia": total,
        "filas_indistinguibles": _indistinguishable_rows(
            np.asarray(arrays["pos"]), np.asarray(arrays["alelo"]),
            np.asarray(arrays["label"])),
        "sha256_salida": {f"{k}.npy": _sha256(out / f"{k}.npy")
                          for k in sorted(arrays)},
        "nota_particion": "the partition is resolved PER SEQUENCE and the "
                          "script aborts if any sequence appears in two "
                          "splits, so the property is checked, not assumed",
        "nota_direcciones": "pos is the position in sequences.txt; "
                            "chunk = pos // tam_chunk and row = pos %% tam_chunk",
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    if verbose:
        print(json.dumps(summary, indent=1), flush=True)
        print(f"table written to {out}", flush=True)
    return manifest


def _window_key(acc_id: np.ndarray, pos: np.ndarray) -> np.ndarray:
    """Integer key of a window: the protein in the high bits, then the position.

    `pos` alone does not identify a window within a family: 18,219 fragment
    sequences come from **several different proteins** (§0.13.2), and their
    alleles need not match. Using the sequence alone as the key would silently
    hand them the alleles of whichever protein came first. The protein goes in
    the high bits (31,968 accessions fit in 16; the positions, 333 M, in 29).
    """
    return (acc_id.astype(np.int64) << np.int64(32)) | pos.astype(np.int64)


def build_augmented_table(augmented: Path, fragments: Path, embeddings: Path,
                          splits: Path, pseudo: Path, out: Path,
                          verbose: bool = True) -> dict:
    """Compact table of the AUGMENTED chain, with VALIDATION and TEST untouched.

    WHY THE TABLE IS NOT JUST THE AUGMENTATION
    ------------------------------------------
    `augment_blosum62.py` writes **TRAIN only** (`solo_train: true`), because a
    variant sits at cosine 0.9883 from its original and spreading them across
    splits would be direct leakage (§0.21.2). So the augmentation brings not one
    VALIDATION or TEST row, and without those there is nothing to select the
    epoch on and nothing to score. This table joins the two:

        TRAIN       augmented rows (original + 25 variants), per allele
        VAL / TEST  the current dataset's windows, UNAUGMENTED, per allele

    WHY THE ALLELE IS JOINED BY INTEGER KEY AND NOT WITH A MERGE
    ------------------------------------------------------------
    The augmentation was generated **per window**, so its rows carry no allele;
    it has to come from `windows_alelo.parquet`, where a window appears once per
    allele. A pandas merge over 1,065 M rows with `accession` and `fragmento` as
    strings does not fit in memory, so the join uses `searchsorted` over the
    integer key from `_window_key`, and the expansion uses `np.repeat`.

    TWO PASSES, ON PURPOSE
    ----------------------
    The first counts how many output rows there will be — each augmented row
    expands to as many as its window has alleles — and the second writes
    straight into memmaps of the exact size. Accumulating in RAM would be 18 GB
    of temporary arrays; this way the peak is one batch.
    """
    import pyarrow.parquet as pq

    repo = Path(__file__).resolve().parents[4]
    seqs, w, chunk_size = read_inventory(Path(embeddings))
    if verbose:
        print(f"inventory: {len(seqs):,} sequences, w={w}, chunk={chunk_size:,}",
              flush=True)

    aug_man = json.loads((Path(augmented) / "manifest.json").read_text())
    if not aug_man.get("solo_train"):
        raise SystemExit(
            "ABORTED: the augmentation manifest does not say solo_train. If "
            "there are VALIDATION or TEST variants, training on them is "
            "leakage: a variant sits at cosine 0.9883 from its original.")
    if verbose:
        print(f"augmentation: method {aug_man['metodo']}, "
              f"{aug_man['totales']['filas_de_salida']:,} rows", flush=True)

    ps, alleles, allele_to_idx, pseudo_idx = _load_pseudosequences(pseudo)
    split_by_pos = _partition_map(seqs, splits, w, True)

    # --- the window -> alleles map, from windows_alelo.parquet -------------
    window_files = sorted(Path(fragments).rglob("windows_alelo.parquet"))
    if not window_files:
        raise SystemExit(f"ABORTED: no windows_alelo.parquet under {fragments}")
    families: list[str] = []
    species_of_family: dict[str, str] = {}
    acc_ids: dict[str, int] = {}
    # Per family: sorted window keys and each row's allele, plus the VAL and
    # TEST rows that will go into the table unaugmented.
    per_family: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
    val_test: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = {}
    for path in window_files:
        pfw = pq.ParquetFile(path)
        keys, als, labs = [], [], []
        current_family = None
        for b in pfw.iter_batches(columns=["familia", "especie", "accession",
                                           "fragmento", "label", "alelo"],
                                  batch_size=1_000_000):
            d = b.to_pydict()
            fam = d["familia"][0]
            if current_family is None:
                current_family = fam
            elif fam != current_family:
                raise SystemExit(f"ABORTED: {path} mixes families "
                                 f"{current_family} and {fam}")
            if fam not in species_of_family:
                species_of_family[fam] = d["especie"][0]
                families.append(fam)
            frag = np.asarray(d["fragmento"], dtype=f"S{w}")
            pos = _addresses(seqs, frag, str(path))
            acc = np.fromiter(
                (acc_ids.setdefault(a, len(acc_ids)) for a in d["accession"]),
                dtype=np.int64, count=len(frag))
            try:
                al = np.fromiter((allele_to_idx[a] for a in d["alelo"]),
                                 dtype=np.int16, count=len(frag))
            except KeyError as e:
                raise SystemExit(f"ABORTED: allele without pseudosequence in "
                                 f"{path}: {e}") from None
            keys.append(_window_key(acc, pos))
            als.append(al)
            labs.append(np.asarray(d["label"], dtype=np.uint8))
            sp = split_by_pos[pos]
            if (sp < 0).any():
                raise SystemExit(f"ABORTED: rows of {path} with no split")
            held_out = sp != SPLITS.index("train")
            if held_out.any():
                previous = val_test.get(fam)
                fresh = (pos[held_out], al[held_out],
                         np.asarray(d["label"], dtype=np.uint8)[held_out],
                         sp[held_out])
                val_test[fam] = fresh if previous is None else tuple(
                    np.concatenate([a, b_]) for a, b_ in zip(previous, fresh))
        if current_family in per_family:
            raise SystemExit(f"ABORTED: two windows_alelo.parquet of the same "
                             f"family {current_family}")
        k = np.concatenate(keys)
        order = np.argsort(k, kind="stable")
        per_family[current_family] = (k[order], np.concatenate(als)[order],
                                      np.concatenate(labs)[order])
        if verbose:
            print(f"  {current_family:8s}: {len(k):,} (window, allele) rows",
                  flush=True)

    # --- two passes over the augmentation ---------------------------------
    # The augmentation keeps each family under the relative path it had in the
    # fragments (`human/mhc-I/HLA-A/augmented.parquet`), so it is located by the
    # name of the directory holding it rather than by rebuilding the path.
    aug_path = {}
    for p in sorted(Path(augmented).rglob("augmented.parquet")):
        aug_path.setdefault(p.parent.name, p)
    unaugmented = [f for f in families if f not in aug_path]
    if unaugmented:
        raise SystemExit(f"ABORTED: no augmented.parquet for {unaugmented} "
                         f"under {augmented}")

    def walk(count_only: bool, target: dict | None = None) -> int:
        total = 0
        for fam in families:
            path = aug_path[fam]
            fam_keys, fam_alleles, _ = per_family[fam]
            fi = families.index(fam)
            pfa = pq.ParquetFile(path)
            for b in pfa.iter_batches(
                    columns=["accession", "fragmento", "fragmento_original",
                             "label", "es_original", "pos_mutada"],
                    batch_size=1_000_000):
                d = b.to_pydict()
                frag = np.asarray(d["fragmento"], dtype=f"S{w}")
                orig = np.asarray(d["fragmento_original"], dtype=f"S{w}")
                pos_variant = _addresses(seqs, frag, str(path))
                pos_original = _addresses(seqs, orig, str(path))
                acc = np.fromiter((acc_ids.get(a, -1) for a in d["accession"]),
                                  dtype=np.int64, count=len(frag))
                if (acc < 0).any():
                    raise SystemExit(
                        f"ABORTED: {int((acc < 0).sum()):,} rows of {path} "
                        f"whose protein is not in windows_alelo.parquet")
                key = _window_key(acc, pos_original)
                left = np.searchsorted(fam_keys, key, side="left")
                right = np.searchsorted(fam_keys, key, side="right")
                how_many = right - left
                if (how_many == 0).any():
                    raise SystemExit(
                        f"ABORTED: {int((how_many == 0).sum()):,} rows of "
                        f"{path} whose original window is absent from "
                        f"windows_alelo.parquet; the augmentation and the "
                        f"dataset do not belong together.")
                n = int(how_many.sum())
                if count_only:
                    total += n
                    continue
                # Expansion: each augmented row once per allele of its window.
                rep = np.repeat(np.arange(len(frag)), how_many)
                offset = np.arange(n) - np.repeat(
                    np.cumsum(how_many) - how_many, how_many)
                chosen = fam_alleles[np.repeat(left, how_many) + offset]
                i, j = target["i"], target["i"] + n
                target["pos"][i:j] = pos_variant[rep]
                target["pos_original"][i:j] = pos_original[rep]
                target["alelo"][i:j] = chosen
                target["label"][i:j] = np.asarray(d["label"],
                                                  dtype=np.uint8)[rep]
                target["familia"][i:j] = fi
                target["split"][i:j] = SPLITS.index("train")
                target["es_original"][i:j] = np.asarray(d["es_original"])[rep]
                target["pos_mutada"][i:j] = np.asarray(
                    d["pos_mutada"], dtype=np.int16)[rep].astype(np.int8)
                target["i"] = j
                total += n
            if verbose:
                print(f"  {fam:8s}: {'counted' if count_only else 'written'} "
                      f"{total:,} TRAIN rows", flush=True)
        return total

    n_train = walk(count_only=True)
    n_vt = sum(len(v[0]) for v in val_test.values())
    n_total = n_train + n_vt
    if verbose:
        print(f"output rows: {n_train:,} augmented TRAIN + {n_vt:,} "
              f"unaugmented VAL/TEST = {n_total:,}", flush=True)

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    dtypes = {"pos": np.int32, "pos_original": np.int32, "alelo": np.int16,
              "label": np.uint8, "familia": np.int8, "split": np.int8,
              "es_original": bool, "pos_mutada": np.int8}
    target: dict = {"i": 0}
    for k, t in dtypes.items():
        target[k] = np.lib.format.open_memmap(
            out / f"{k}.npy", mode="w+", dtype=t, shape=(n_total,))
    written = walk(count_only=False, target=target)
    if written != n_train:
        raise SystemExit(f"ABORTED: the second pass wrote {written:,} rows and "
                         f"the first counted {n_train:,}")
    i = target["i"]
    for fam, (pos, al, lab, sp) in val_test.items():
        j = i + len(pos)
        fi = families.index(fam)
        target["pos"][i:j] = pos
        target["pos_original"][i:j] = pos
        target["alelo"][i:j] = al
        target["label"][i:j] = lab
        target["familia"][i:j] = fi
        target["split"][i:j] = sp
        target["es_original"][i:j] = True
        target["pos_mutada"][i:j] = -1
        i = j
    if i != n_total:
        raise SystemExit(f"ABORTED: {i:,} of {n_total:,} rows were written")
    for k in dtypes:
        target[k].flush()

    np.save(out / "pseudo_idx.npy", pseudo_idx)
    (out / "alelos.json").write_text(json.dumps(
        {"alelos": alleles.tolist(), "alfabeto": AA, "largo": PSEUDO_LEN},
        ensure_ascii=False, indent=1), encoding="utf-8")

    summary = {}
    split_col = np.asarray(target["split"])
    label_col = np.asarray(target["label"])
    orig_col = np.asarray(target["es_original"])
    for k, s in enumerate(SPLITS):
        m = split_col == k
        n = int(m.sum())
        p = int(label_col[m].sum())
        summary[s] = {"filas": n, "positivas": p,
                      "prevalencia_pct": round(100 * p / n, 4) if n else None,
                      "originales": int(orig_col[m].sum())}
    manifest = {
        "generado_por": "data_pipeline/scripts/embeddings/primary_structure/"
                        "allele_dataset.py --build-augmented",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "aumento": str(augmented),
        "aumento_metodo": aug_man["metodo"],
        "aumento_manifest": str(Path(augmented) / "manifest.json"),
        "fragmentos": str(fragments),
        "embeddings": str(embeddings),
        "particion": str(splits),
        "sha256_particion": _sha256(Path(splits)),
        "pseudosecuencias": str(pseudo),
        "sha256_pseudosecuencias": _sha256(Path(pseudo)),
        "ventana": w,
        "tam_chunk": chunk_size,
        "secuencias_en_el_almacen": int(len(seqs)),
        "alelos": int(len(alleles)),
        "surcos_distintos": int(ps.pseudosecuencia.nunique()),
        "dim_pseudo_onehot": PSEUDO_LEN * len(AA),
        "familias": families,
        "especie_de_familia": species_of_family,
        "filas": int(n_total),
        "filas_train_aumentado": int(n_train),
        "filas_val_test_sin_aumentar": int(n_vt),
        # Originals only: a variant inherits its original's duplicate
        # deterministically, so counting all 1,100 M rows would cost a 9 GB
        # sort to multiply this number by 26.
        "filas_indistinguibles_entre_originales": _indistinguishable_rows(
            np.asarray(target["pos"])[orig_col],
            np.asarray(target["alelo"])[orig_col], label_col[orig_col]),
        "por_split": summary,
        "sha256_salida": {f"{k}.npy": _sha256(out / f"{k}.npy") for k in dtypes},
        "nota_aumento": "TRAIN alone carries variants; VALIDATION and TEST "
                        "enter with the original windows, because a variant "
                        "sits at cosine 0.9883 from its original and spreading "
                        "them across splits would be leakage (§0.21.2)",
        "nota_grupo": "pos_original is the implicit group_id: the original and "
                      "its variants share it, and they are NOT independent "
                      "observations",
        "nota_direcciones": "pos is the position in sequences.txt; "
                            "chunk = pos // tam_chunk and row = pos %% tam_chunk",
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    if verbose:
        print(json.dumps(summary, indent=1), flush=True)
        print(f"table written to {out}", flush=True)
    return manifest


class AlleleDataset:
    """The rows of one split, with their per-residue vector and their allele."""

    def __init__(self, table: str | Path, split: str = "train",
                 families: list[str] | None = None,
                 species: list[str] | None = None,
                 only_centered: bool = False,
                 only_originals: bool = False,
                 only_present_chunks: bool = False,
                 verbose: bool = True) -> None:
        self.dir = Path(table)
        self.man = json.loads((self.dir / "manifest.json").read_text())
        self.emb = Path(self.man["embeddings"])
        self.w = int(self.man["ventana"])
        self.chunk_size = int(self.man["tam_chunk"])
        self.dim = DIM_PROTT5
        self.dim_pseudo = int(self.man["dim_pseudo_onehot"])
        self.all_families = list(self.man["familias"])
        self.pseudo_idx = np.load(self.dir / "pseudo_idx.npy")
        self.alleles = json.loads(
            (self.dir / "alelos.json").read_text())["alelos"]
        # The width of the allele one-hot. It is the number of labels, not the
        # number of distinct grooves: two alleles with the same pseudosequence
        # are one column each here and a single vector there.
        self.n_alleles = len(self.alleles)
        if split not in SPLITS:
            raise ValueError(f"unknown split: {split!r}")
        self.split = split

        # Always required; the rest exist or not depending on how the table was
        # built: `centrado` only in the unaugmented chain, and `es_original` /
        # `pos_original` / `pos_mutada` only in the augmented one.
        col = {k: np.load(self.dir / f"{k}.npy", mmap_mode="r")
               for k in ("pos", "alelo", "label", "familia", "split")}
        for k in ("centrado", "es_original", "pos_original", "pos_mutada"):
            p = self.dir / f"{k}.npy"
            if p.exists():
                col[k] = np.load(p, mmap_mode="r")
        self.columns = col
        m = np.asarray(col["split"]) == SPLITS.index(split)
        steps = [(f"split {split}", m)]
        if families:
            idx = [self.all_families.index(f) for f in families]
            steps.append(("chosen families", np.isin(col["familia"], idx)))
        if species:
            idx = [i for i, f in enumerate(self.all_families)
                   if self.man["especie_de_familia"][f] in species]
            steps.append(("chosen species", np.isin(col["familia"], idx)))
        if only_centered:
            if "centrado" not in col:
                raise SystemExit(
                    f"ABORTED: {self.dir} has no 'centrado' column; it is the "
                    f"augmented chain's table, which does not carry it")
            steps.append(("centred subset", np.asarray(col["centrado"])))
        if only_originals:
            if "es_original" not in col:
                raise SystemExit(
                    f"ABORTED: {self.dir} has no 'es_original' column; it is "
                    f"the unaugmented table, where every row is one")
            steps.append(("originals only", np.asarray(col["es_original"])))
        sel = None
        for name, mask in steps:
            sel = mask if sel is None else (sel & mask)
            if verbose:
                print(f"  {name:28s} -> {int(sel.sum()):12,}", flush=True)
        self.sel = np.flatnonzero(sel)
        if not len(self.sel):
            raise SystemExit("ABORTED: no rows left after the filters")

        # Only what was selected, now in memory: 10 bytes a row.
        self.pos = np.asarray(col["pos"])[self.sel]
        self.allele = np.asarray(col["alelo"])[self.sel]
        self.y = np.asarray(col["label"])[self.sel].astype(np.float32)
        self.family = np.asarray(col["familia"])[self.sel]
        self.chunk = (self.pos // self.chunk_size).astype(np.int32)
        self.row = (self.pos % self.chunk_size).astype(np.int32)
        self.chunks = np.unique(self.chunk)
        self.return_indices = False

        if only_present_chunks:
            there = np.array([self._path(c).exists() for c in self.chunks])
            if not there.all():
                keep = np.isin(self.chunk, self.chunks[there])
                for a in ("pos", "allele", "y", "family", "chunk", "row"):
                    setattr(self, a, getattr(self, a)[keep])
                self.sel = self.sel[keep]
                self.chunks = np.unique(self.chunk)
                if verbose:
                    print(f"  (present chunks only: {len(self.chunks)} chunks, "
                          f"{len(self.y):,} rows)", flush=True)
        missing = [int(c) for c in self.chunks if not self._path(c).exists()]
        if missing:
            raise SystemExit(
                f"ABORTED: the embeddings of {len(missing)} of "
                f"{len(self.chunks)} chunks involved are missing (e.g. "
                f"{missing[:5]}). If generation is still running, wait for it.")
        if verbose:
            print(f"  -> {len(self.y):,} rows | prevalence "
                  f"{100 * self.y.mean():.4f} % | window {self.w} | "
                  f"chunks {len(self.chunks)}", flush=True)

    def _path(self, c: int) -> Path:
        return self.emb / f"chunk_{int(c):06d}_residues.npy"

    def column(self, name: str) -> np.ndarray:
        """An optional column, restricted to the selected rows.

        Resolved on demand rather than in the constructor: `pos_original`,
        `es_original` and `pos_mutada` are only needed to analyse the
        augmentation, and materialising them up front would cost 7 GB a process
        on the augmented table without the training loop ever using them.
        """
        if name not in self.columns:
            raise KeyError(f"{self.dir} has no column {name!r}; it has "
                           f"{sorted(self.columns)}")
        return np.asarray(self.columns[name])[self.sel]

    def __len__(self) -> int:
        return len(self.y)

    # ---- batches -----------------------------------------------------------

    def _gather(self, idx: np.ndarray, open_chunks: dict) -> np.ndarray:
        """Rows `idx` (local indices) from the chunks already open.

        Gathered per chunk and **with the rows sorted before reading**, so file
        access is near sequential, reordering the destination so the batch's
        shuffle is not disturbed.
        """
        X = np.empty((len(idx), self.w, self.dim), dtype=np.float16)
        ch = self.chunk[idx]
        for c in np.unique(ch):
            where = np.flatnonzero(ch == c)
            rows = self.row[idx[where]]
            order = np.argsort(rows, kind="stable")
            X[where[order]] = open_chunks[int(c)][rows[order]]
        return X

    def _batch(self, idx: np.ndarray, open_chunks: dict) -> dict:
        batch = {"prott5": self._gather(idx, open_chunks),
                 "pseudo": self.pseudo_idx[self.allele[idx]],
                 # The allele index itself, for the arm that encodes the allele
                 # as a one-hot over the 351 labels instead of as its groove.
                 # Two bytes a row, and the one-hot is built on the GPU.
                 "alelo": self.allele[idx],
                 "y": self.y[idx]}
        if self.return_indices:
            batch["idx"] = idx
        return batch

    def batches(self, batch_size: int = 2048, shuffle: bool = True,
                seed: int = 0, chunks_in_memory: int = 12,
                random_mmap: bool = False, frac_pos: float | None = None,
                indices: bool = False, whole_chunks: bool = True):
        """Batches of the split. `random_mmap` is the evaluation path."""
        self.return_indices = indices
        if frac_pos is not None and random_mmap:
            raise ValueError(
                "frac_pos with random_mmap is refused: balancing is for TRAIN "
                "and random_mmap is the evaluation path, which must see the "
                "natural prevalence (defect 3 of §0.8)")
        rng = np.random.default_rng(seed)
        if random_mmap:
            yield from self._mmap_batches(batch_size, shuffle, rng)
        else:
            yield from self._window_batches(batch_size, shuffle, rng,
                                            chunks_in_memory, frac_pos,
                                            whole_chunks)

    def _balance(self, sel: np.ndarray, rng, frac_pos: float) -> np.ndarray:
        """Subsample the majority class, without repeating examples (as Wert did)."""
        pos = sel[self.y[sel] == 1]
        neg = sel[self.y[sel] == 0]
        if not len(pos) or not len(neg):
            return sel
        want_neg = int(round(len(pos) * (1 - frac_pos) / frac_pos))
        if want_neg <= len(neg):
            neg = rng.choice(neg, want_neg, replace=False)
        else:
            pos = rng.choice(
                pos, int(round(len(neg) * frac_pos / (1 - frac_pos))),
                replace=False)
        return np.concatenate([pos, neg])

    def _window_batches(self, bs, shuffle, rng, M, frac_pos,
                        whole_chunks=True):
        """TRAIN: a window of M chunks, shuffled together, M regrouped each epoch.

        `whole_chunks` reads each chunk **whole and sequentially into RAM**
        instead of leaving it as a memmap, and it is the DEFAULT because the
        memmap turned out to be the reason an epoch was going to take 22 hours.
        The measurement, 8 Dec 2026, on this table:

        - a single sequential read of a 1.024 GB chunk gives **328 MB/s** even
          with three STAR jobs competing, so the pool was never the problem;
        - the memmap gather gave **596 examples/s, i.e. 30 MB/s of vectors** —
          eleven times less. Two causes multiply: a batch's rows come from the
          M chunks at once, so there are M interleaved read streams, which is
          the pattern `data` collapses on (raidz1 of four spinning disks); and
          each 51,200-byte row read costs at least one 128 KB ZFS record, so a
          random gather reads two to five times the bytes it uses.
        - and the gather is **redundant by construction here**: TRAIN has 60.4k
          rows per chunk of 20,000 vectors, because the table has one row per
          (window, allele), so every vector is wanted some **3 times** per
          epoch. Read whole, those three come free from RAM.

        The cost is M GB of private RAM (12.3 GB with M=12), which is why
        §0.18.6 had moved the other way: back then two trainings ran at once
        and the page cache was the only shared copy. With one training and 133
        GB available that trade reverses. `whole_chunks=False` restores the
        memmap for the case where RAM is the scarce resource again.
        """
        groups = np.array_split(
            rng.permutation(self.chunks) if shuffle else self.chunks,
            max(1, int(np.ceil(len(self.chunks) / M))))
        for g in groups:
            open_chunks = {int(c): (np.load(self._path(c)) if whole_chunks
                                    else np.load(self._path(c), mmap_mode="r"))
                           for c in g}
            sel = np.flatnonzero(np.isin(self.chunk, g))
            if frac_pos is not None:
                sel = self._balance(sel, rng, frac_pos)
            if shuffle:
                rng.shuffle(sel)
            for i in range(0, len(sel), bs):
                yield self._batch(sel[i:i + bs], open_chunks)
            del open_chunks

    def _mmap_batches(self, bs, shuffle, rng):
        """Evaluation: rows sorted by (chunk, row), which is the disk's order.

        Loading the chunk window to keep a fraction of each would mean reading
        the whole store for a few rows. In exchange the output order stops
        being the table's, which is why `return_indices` exists: metrics are
        rebuilt by index.
        """
        del shuffle, rng  # disk order rules; shuffling evaluation adds nothing
        order = np.lexsort((self.row, self.chunk))
        cache: dict[int, np.ndarray] = {}
        for i in range(0, len(order), bs):
            idx = order[i:i + bs]
            needed = {int(c) for c in np.unique(self.chunk[idx])}
            # Only the ones no longer needed are released: a batch can span two
            # chunks, and reassigning the dict would lose the first.
            cache = {c: v for c, v in cache.items() if c in needed}
            for c in needed - cache.keys():
                cache[c] = np.load(self._path(c), mmap_mode="r")
            yield self._batch(idx, cache)

    # ---- verification ------------------------------------------------------

    def selftest(self, n: int = 20_000, seed: int = 0) -> bool:
        """That the vector served is the one of that row's sequence.

        This is THE check: if the row -> (chunk, row) translation were wrong,
        training would learn from vectors that do not belong to its labels and
        no result would give it away — not a high loss, not a low metric, not a
        warning. Each chunk carries its `chunk_*_seq.txt` with the sequences in
        the order the `.npy` rows were written, and the inventory says which
        sequence every `pos` should be.
        """
        seqs, w, chunk_size = read_inventory(self.emb)
        if w != self.w or chunk_size != self.chunk_size:
            print(f"FAILED: the store says w={w}, chunk={chunk_size} and the "
                  f"table says w={self.w}, chunk={self.chunk_size}")
            return False
        rng = np.random.default_rng(seed)
        idx = rng.choice(len(self.y), min(n, len(self.y)), replace=False)
        failures = 0
        for c in np.unique(self.chunk[idx]):
            lines = (self.emb /
                     f"chunk_{int(c):06d}_seq.txt").read_text().split("\n")
            where = idx[self.chunk[idx] == c]
            for i in where:
                expected = seqs[self.pos[i]].decode()
                if lines[self.row[i]] != expected:
                    failures += 1
                    if failures <= 3:
                        print(f"FAILED chunk {c} row {self.row[i]}: "
                              f"{lines[self.row[i]]!r} != {expected!r}")
        # And that the allele one-hot is the one the pseudosequence table says
        import pandas as pd
        ps = pd.read_parquet(
            self.man["pseudosecuencias"],
            columns=["alelo", "pseudosecuencia"]).drop_duplicates("alelo")
        groove = dict(zip(ps.alelo, ps.pseudosecuencia))
        for i in idx[:2000]:
            name = self.alleles[self.allele[i]]
            string = "".join(AA[k] for k in self.pseudo_idx[self.allele[i]])
            if groove[name] != string:
                failures += 1
                if failures <= 6:
                    print(f"FAILED pseudosequence of {name}: {string!r} != "
                          f"{groove[name]!r}")
        print(f"selftest: {len(idx):,} rows, {failures} failures")
        return failures == 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true",
                    help="write the compact table and its manifest")
    ap.add_argument("--build-augmented", action="store_true",
                    help="the same for the augmented chain: TRAIN with "
                         "variants and VALIDATION/TEST with original windows")
    ap.add_argument("--augmented", type=Path,
                    help="augment_blosum62.py output directory, with its "
                         "manifest.json")
    ap.add_argument("--fragments", type=Path)
    ap.add_argument("--embeddings", type=Path)
    ap.add_argument("--splits", type=Path)
    ap.add_argument("--pseudo", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--split", default="train")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--only-present-chunks", action="store_true")
    ap.add_argument("--only-originals", action="store_true")
    ap.add_argument("--n", type=int, default=20_000)
    a = ap.parse_args()
    if a.build and a.build_augmented:
        ap.error("--build and --build-augmented are mutually exclusive")
    if a.build_augmented:
        missing = [n for n, v in (("--augmented", a.augmented),
                                  ("--fragments", a.fragments),
                                  ("--embeddings", a.embeddings),
                                  ("--splits", a.splits),
                                  ("--pseudo", a.pseudo)) if v is None]
        if missing:
            ap.error(f"--build-augmented needs {', '.join(missing)}")
        build_augmented_table(a.augmented, a.fragments, a.embeddings, a.splits,
                              a.pseudo, a.out)
        return 0
    if a.build:
        missing = [n for n, v in (("--fragments", a.fragments),
                                  ("--embeddings", a.embeddings),
                                  ("--splits", a.splits),
                                  ("--pseudo", a.pseudo)) if v is None]
        if missing:
            ap.error(f"--build needs {', '.join(missing)}")
        build_table(a.fragments, a.embeddings, a.splits, a.pseudo, a.out)
        return 0
    ds = AlleleDataset(a.out, split=a.split,
                       only_originals=a.only_originals,
                       only_present_chunks=a.only_present_chunks)
    if a.selftest:
        return 0 if ds.selftest(a.n) else 1
    batch = next(ds.batches(batch_size=256, shuffle=True))
    print({k: (v.shape, v.dtype) for k, v in batch.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())

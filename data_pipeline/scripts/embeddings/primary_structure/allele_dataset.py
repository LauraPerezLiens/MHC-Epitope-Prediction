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
        --pseudo reference/alleles/pseudosequences_20261214/allele_pseudosequences.parquet \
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
from typing import NamedTuple

import numpy as np

AA = "ACDEFGHIKLMNPQRSTVWXY"          # the 20 canonical residues and X
AA_IDX = {c: i for i, c in enumerate(AA)}
PSEUDO_LEN = 34
SPLITS = ("train", "val", "test")


class Regime(NamedTuple):
    """A class balance for TRAIN, served alongside the others from one read.

    `frac_pos` None is the natural prevalence, untouched. Otherwise the window
    is brought to that fraction of positives, by subsampling the majority
    (`oversample` False, Wert's way) or by repeating the minority
    (`oversample` True, the way Laura had been training). See `_balance`.
    """
    name: str
    frac_pos: float | None
    oversample: bool


#: The three Laura asked for on 16 Dec 2026. `under` and `over` both give a
#: 50/50 batch and differ only in which class gives way, which is what makes
#: them comparable: same data, same read, same models, same batch composition.
REGIMES = {
    "natural": Regime("natural", None, False),
    "under": Regime("under", 0.5, False),
    "over": Regime("over", 0.5, True),
}

# The two window-table filenames this loader reads. They carry the SAME schema
# and differ only in granularity: `windows_alelo.parquet` has one row per
# (window, allele) and is what the pseudosequence and allele-one-hot arms need;
# `windows_una_por_ventana.parquet` is its collapse to one row per window, which
# is what the family arm needs so a promiscuous window is not counted once per
# allele. They were given different names on 15 Dec 2026 precisely because a
# column listing cannot tell them apart. A directory holds one or the other.
WINDOW_TABLE_NAMES = ("windows_alelo.parquet", "windows_una_por_ventana.parquet")


def _window_table_files(fragments: Path) -> list[Path]:
    """Every window table under `fragments`, whichever of the two names it uses."""
    files: list[Path] = []
    for name in WINDOW_TABLE_NAMES:
        files.extend(Path(fragments).rglob(name))
    return sorted(files)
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
    return pos.astype(np.int64), missing


class StoreSet:
    """One or more embedding stores, addressed as a single position space.

    WHY MORE THAN ONE STORE, AND WHY APPENDING IS NOT AN OPTION
    ----------------------------------------------------------
    The consolidated store's **last chunk is partial**: 16,619 chunks of 20,000
    vectors and a final one of 9,002. New sequences therefore cannot be written
    behind it continuing the numbering, because `pos // 20000` would address
    every position after that point wrongly -- and **silently**: it would read
    the wrong vector for the right sequence, and no loss, metric or warning
    would show it. Rewriting the tail instead means rewriting 16 TB on a raidz1
    of four spinning disks, which is days.

    So new sequences go into **their own store**, and the stores are chained
    here into one position space:

        pos in [0, n0)           -> store 0, chunk  pos        // c0
        pos in [n0, n0 + n1)     -> store 1, chunk (pos - n0)  // c1

    and likewise for the chunk keys, so that a single integer still names a
    chunk across the whole set and the shuffling by chunk windows needs no
    change. `row` is unaffected: it is the offset inside its own chunk.

    Each store keeps its own sorted inventory. A sequence is looked up in store
    0 first and only the misses go on to store 1, which is what makes the
    lookup cost the same as with one store for the 99.9 % that are in the big
    one. The stores must be **disjoint** -- `missing_from_store.py` builds the
    second from exactly what the first does not hold -- and that is CHECKED
    here rather than assumed: a sequence present in both would have two
    addresses, and the vector served would depend on lookup order.
    """

    def __init__(self, dirs, verbose: bool = True) -> None:
        if isinstance(dirs, (str, Path)):
            dirs = [dirs]
        self.dirs = [Path(d) for d in dirs]
        if not self.dirs:
            raise SystemExit("ABORTED: no embedding store given")
        self.seqs: list[np.ndarray] = []
        self.chunk_sizes: list[int] = []
        widths = set()
        for d in self.dirs:
            s, w, c = read_inventory(d)
            self.seqs.append(s)
            self.chunk_sizes.append(c)
            widths.add(w)
            if verbose:
                print(f"store {d.name}: {len(s):,} sequences, w={w}, "
                      f"chunk={c:,}", flush=True)
        if len(widths) != 1:
            raise SystemExit(f"ABORTED: the stores have different window "
                             f"widths {sorted(widths)}; they are not the same "
                             f"chain")
        self.w = widths.pop()
        self.ns = [len(s) for s in self.seqs]
        # Where each store starts in the position space, and in the chunk-key
        # space. `ceil` on the chunk count so a partial last chunk still
        # occupies a key of its own.
        self.offsets = np.cumsum([0] + self.ns[:-1]).astype(np.int64)
        counts = [int(np.ceil(n / c))
                  for n, c in zip(self.ns, self.chunk_sizes)]
        self.chunk_offsets = np.cumsum([0] + counts[:-1]).astype(np.int64)
        self.total = int(sum(self.ns))
        self.n_chunks = int(sum(counts))
        self._check_disjoint(verbose)

    def _check_disjoint(self, verbose: bool) -> None:
        """No sequence in two stores: otherwise it would have two addresses."""
        for i in range(1, len(self.seqs)):
            _, missing = _positions(self.seqs[0], self.seqs[i])
            shared = int((~missing).sum())
            if shared:
                example = self.seqs[i][~missing][0].decode()
                raise SystemExit(
                    f"ABORTED: {shared:,} sequences of {self.dirs[i].name} are "
                    f"also in {self.dirs[0].name} (e.g. {example}). The stores "
                    f"are not disjoint and a position would be ambiguous.")
            if verbose:
                print(f"  {self.dirs[i].name}: disjoint from "
                      f"{self.dirs[0].name}", flush=True)

    def positions(self, query: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Global position of each sequence, and which are in no store."""
        pos = np.zeros(len(query), dtype=np.int64)
        missing = np.ones(len(query), dtype=bool)
        for i, seqs in enumerate(self.seqs):
            if not missing.any():
                break
            where = np.flatnonzero(missing)
            p, m = _positions(seqs, query[where])
            found = where[~m]
            pos[found] = p[~m] + self.offsets[i]
            missing[found] = False
        # int32 on the way out: the whole set is 332 M positions and the
        # augmented table has 1,246 M rows, so eight bytes a row would cost 5 GB
        # of disk and of RAM for a range that fits in four.
        return pos.astype(np.int32), missing

    def _store_of(self, pos: np.ndarray) -> np.ndarray:
        return np.searchsorted(self.offsets, pos, side="right") - 1

    def decode(self, pos: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Global position -> (global chunk key, row inside its chunk)."""
        pos = np.asarray(pos, dtype=np.int64)
        s = self._store_of(pos)
        local = pos - self.offsets[s]
        size = np.asarray(self.chunk_sizes, dtype=np.int64)[s]
        ckey = self.chunk_offsets[s] + local // size
        return ckey.astype(np.int64), (local % size).astype(np.int32)

    def _store_of_chunk(self, ckey: int) -> tuple[int, int]:
        s = int(np.searchsorted(self.chunk_offsets, ckey, side="right") - 1)
        return s, int(ckey - self.chunk_offsets[s])

    def path(self, ckey: int) -> Path:
        s, c = self._store_of_chunk(int(ckey))
        return self.dirs[s] / f"chunk_{c:06d}_residues.npy"

    def seq_path(self, ckey: int) -> Path:
        s, c = self._store_of_chunk(int(ckey))
        return self.dirs[s] / f"chunk_{c:06d}_seq.txt"

    def seq_at(self, pos: int) -> bytes:
        s = int(self._store_of(np.int64(pos)))
        return self.seqs[s][int(pos) - int(self.offsets[s])]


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


def _addresses(stores: StoreSet, query: np.ndarray, where: str) -> np.ndarray:
    """Global position of each sequence, aborting if any is absent.

    Used for the rows that actually enter the table: one of them without a
    vector means the store does not belong to this data, and carrying on would
    train on vectors foreign to their labels.
    """
    pos, missing = stores.positions(query)
    if missing.any():
        examples = [s.decode() for s in query[missing][:3]]
        raise SystemExit(
            f"ABORTED: {int(missing.sum()):,} sequences of {where} are not in "
            f"the embedding inventory (e.g. {examples}). The store does not "
            f"belong to this data.")
    return pos


def _partition_map(stores: StoreSet, splits: Path, w: int,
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

    split_by_pos = np.full(stores.total, -1, dtype=np.int8)
    ignored = rows_read = 0
    pf = pq.ParquetFile(splits)
    for b in pf.iter_batches(columns=["fragmento", "split"],
                             batch_size=2_000_000):
        frag = np.asarray(b.column(0).to_pylist(), dtype=f"S{w}")
        name = np.asarray(b.column(1).to_pylist())
        pos, missing = stores.positions(frag)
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
                    f"split (e.g. {stores.seq_at(p[clash][0]).decode()}). The partition "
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

    EVERY allele of the reference table is kept, with or without a groove.
    Laura's decision 7 of 14 Dec 2026 is that the allele enters as a ONE-HOT,
    so an allele does not need a pseudosequence to be usable and the vocabulary
    is every label that appears; keeping them recovers the low-resolution
    serotypes (`HLA-A2`, `HLA-DR`, `H2-d class I`...), 134,798 rows of
    53,509,748 in the window table. Dropping them here used to abort the build
    on the first one.

    An allele without a groove gets 34 `X`, the unknown residue that is already
    in the alphabet, so the one-hot keeps its width; `has_pseudo` says which
    they are, and the arms that read the groove must use it instead of training
    on a row of X as though it were a measured surface.
    """
    import pandas as pd

    ps = pd.read_parquet(pseudo, columns=["alelo", "pseudosecuencia"])
    ps = ps.drop_duplicates("alelo").sort_values("alelo").reset_index(drop=True)
    has_pseudo = (ps.pseudosecuencia.notna()
                  & (ps.pseudosecuencia != "")).to_numpy()
    present = ps.pseudosecuencia[has_pseudo]
    lengths = set(present.str.len())
    if lengths != {PSEUDO_LEN}:
        raise SystemExit(f"ABORTED: pseudosequences of length {lengths}, "
                         f"expected {PSEUDO_LEN}")
    letters = set("".join(present))
    if not letters <= set(AA):
        raise SystemExit(f"ABORTED: letters outside the alphabet: "
                         f"{sorted(letters - set(AA))}")
    alleles = ps.alelo.to_numpy()
    filled = ps.pseudosecuencia.where(has_pseudo, "X" * PSEUDO_LEN)
    index = np.array([[AA_IDX[c] for c in s] for s in filled], dtype=np.uint8)
    return ps, alleles, {a: i for i, a in enumerate(alleles)}, index, has_pseudo


def build_table(fragments: Path, embeddings: Path, splits: Path, pseudo: Path,
                out: Path, verbose: bool = True) -> dict:
    """Write the compact training table, verifying it along the way."""
    import pyarrow.parquet as pq

    repo = Path(__file__).resolve().parents[4]
    stores = StoreSet(embeddings, verbose)
    w = stores.w
    if verbose:
        print(f"inventory: {stores.total:,} sequences in {len(stores.dirs)} "
              f"store(s), w={w}, {stores.n_chunks:,} chunks", flush=True)

    (ps, alleles, allele_to_idx,
     pseudo_idx, has_pseudo) = _load_pseudosequences(pseudo)
    if verbose:
        print(f"pseudosequences: {len(alleles)} alleles, "
              f"{ps.pseudosecuencia.nunique()} distinct grooves", flush=True)

    # --- the partition is built PER SEQUENCE, and checked to be able to ---
    # build_splits.py certifies that no fragment crosses splits, so the
    # sequence determines the split. That is not assumed here: it is checked,
    # and the build aborts if one sequence brings two.
    split_by_pos = _partition_map(stores, splits, w, verbose)

    # --- the rows ---
    files = _window_table_files(fragments)
    if not files:
        raise SystemExit(f"ABORTED: no {' nor '.join(WINDOW_TABLE_NAMES)} "
                         f"under {fragments}")
    # `centrado` is optional: it came from the generator that folded the
    # centred variant in as a column, and the sliding generator of 14 Dec does
    # not write it. Without it the `only_centered` arm simply does not exist
    # for that table, which the loader already says.
    columns = ["familia", "especie", "accession", "fragmento", "label", "alelo"]
    has_centrado = "centrado" in set(
        pq.ParquetFile(files[0]).schema_arrow.names)
    if has_centrado:
        columns.append("centrado")
    families: list[str] = []
    species_of_family: dict[str, str] = {}
    keys = ["pos", "alelo", "label", "familia", "split"]
    if has_centrado:
        keys.append("centrado")
    pieces: dict[str, list[np.ndarray]] = {k: [] for k in keys}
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
            pos = _addresses(stores, frag, str(path))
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
            if has_centrado:
                pieces["centrado"].append(
                    np.asarray(d["centrado"], dtype=bool))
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
    np.save(out / "tiene_pseudosecuencia.npy", has_pseudo)
    (out / "alelos.json").write_text(json.dumps(
        {"alelos": alleles.tolist(), "alfabeto": AA, "largo": PSEUDO_LEN,
         "tiene_pseudosecuencia": has_pseudo.tolist()},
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
        "embeddings": [str(d) for d in stores.dirs],
        "particion": str(splits),
        "sha256_particion": _sha256(Path(splits)),
        "pseudosecuencias": str(pseudo),
        "sha256_pseudosecuencias": _sha256(Path(pseudo)),
        "ventana": w,
        "tam_chunk": stores.chunk_sizes,
        "secuencias_por_almacen": stores.ns,
        "desplazamiento_de_almacen": stores.offsets.tolist(),
        "desplazamiento_de_chunk": stores.chunk_offsets.tolist(),
        "secuencias_en_el_almacen": stores.total,
        "alelos": int(len(alleles)),
        "alelos_con_pseudosecuencia": int(has_pseudo.sum()),
        "surcos_distintos": int(ps.pseudosecuencia.nunique()),
        "dim_pseudo_onehot": PSEUDO_LEN * len(AA),
        "familias": families,
        "especie_de_familia": species_of_family,
        "filas": total,
        "por_split": summary,
        "filas_centrado": (int(arrays["centrado"].sum())
                           if has_centrado else None),
        # Not `total` any more: the vocabulary now keeps the alleles without a
        # groove, so this says how many rows a groove arm could actually use.
        "filas_con_pseudosecuencia": int(
            has_pseudo[np.asarray(arrays["alelo"])].sum()),
        "filas_indistinguibles": _indistinguishable_rows(
            np.asarray(arrays["pos"]), np.asarray(arrays["alelo"]),
            np.asarray(arrays["label"])),
        "sha256_salida": {f"{k}.npy": _sha256(out / f"{k}.npy")
                          for k in sorted(arrays)},
        "nota_particion": "the partition is resolved PER SEQUENCE and the "
                          "script aborts if any sequence appears in two "
                          "splits, so the property is checked, not assumed",
        "nota_direcciones": "pos is the position in the CHAINED inventory of "
                            "the stores: store = searchsorted("
                            "desplazamiento_de_almacen, pos); chunk = "
                            "desplazamiento_de_chunk[store] + (pos - "
                            "desplazamiento_de_almacen[store]) // "
                            "tam_chunk[store]; row = the remainder. The last "
                            "chunk of the consolidated store holds 9,002 "
                            "vectors and not 20,000, which is why new "
                            "sequences cannot be appended behind it",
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
    stores = StoreSet(embeddings, verbose)
    w = stores.w
    if verbose:
        print(f"inventory: {stores.total:,} sequences in {len(stores.dirs)} "
              f"store(s), w={w}, {stores.n_chunks:,} chunks", flush=True)

    aug_man = json.loads((Path(augmented) / "manifest.json").read_text())
    if not aug_man.get("solo_train"):
        raise SystemExit(
            "ABORTED: the augmentation manifest does not say solo_train. If "
            "there are VALIDATION or TEST variants, training on them is "
            "leakage: a variant sits at cosine 0.9883 from its original.")
    if verbose:
        print(f"augmentation: method {aug_man['metodo']}, "
              f"{aug_man['totales']['filas_de_salida']:,} rows", flush=True)

    (ps, alleles, allele_to_idx,
     pseudo_idx, has_pseudo) = _load_pseudosequences(pseudo)
    split_by_pos = _partition_map(stores, splits, w, True)

    # --- the window -> alleles map, from windows_alelo.parquet -------------
    window_files = _window_table_files(fragments)
    if not window_files:
        raise SystemExit(f"ABORTED: no {' nor '.join(WINDOW_TABLE_NAMES)} "
                         f"under {fragments}")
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
            pos = _addresses(stores, frag, str(path))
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
            raise SystemExit(f"ABORTED: two window tables of the same "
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
                pos_variant = _addresses(stores, frag, str(path))
                pos_original = _addresses(stores, orig, str(path))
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
    np.save(out / "tiene_pseudosecuencia.npy", has_pseudo)
    (out / "alelos.json").write_text(json.dumps(
        {"alelos": alleles.tolist(), "alfabeto": AA, "largo": PSEUDO_LEN,
         "tiene_pseudosecuencia": has_pseudo.tolist()},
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
        "embeddings": [str(d) for d in stores.dirs],
        "particion": str(splits),
        "sha256_particion": _sha256(Path(splits)),
        "pseudosecuencias": str(pseudo),
        "sha256_pseudosecuencias": _sha256(Path(pseudo)),
        "ventana": w,
        "tam_chunk": stores.chunk_sizes,
        "secuencias_por_almacen": stores.ns,
        "desplazamiento_de_almacen": stores.offsets.tolist(),
        "desplazamiento_de_chunk": stores.chunk_offsets.tolist(),
        "secuencias_en_el_almacen": stores.total,
        "alelos": int(len(alleles)),
        "alelos_con_pseudosecuencia": int(has_pseudo.sum()),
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
        "nota_direcciones": "pos is the position in the CHAINED inventory of "
                            "the stores: store = searchsorted("
                            "desplazamiento_de_almacen, pos); chunk = "
                            "desplazamiento_de_chunk[store] + (pos - "
                            "desplazamiento_de_almacen[store]) // "
                            "tam_chunk[store]; row = the remainder. The last "
                            "chunk of the consolidated store holds 9,002 "
                            "vectors and not 20,000, which is why new "
                            "sequences cannot be appended behind it",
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
                 variants_per_epoch: int | None = None,
                 verbose: bool = True) -> None:
        self.dir = Path(table)
        self.man = json.loads((self.dir / "manifest.json").read_text())
        # One store or several: the manifests of 2 and 13 Dec wrote a single
        # string, the ones from 14 Dec on write a list. Both are accepted so
        # the tables already on disk keep working.
        emb = self.man["embeddings"]
        self.emb_dirs = ([Path(emb)] if isinstance(emb, str)
                         else [Path(d) for d in emb])
        self.emb = self.emb_dirs[0]
        self.w = int(self.man["ventana"])
        sizes = self.man["tam_chunk"]
        self.chunk_sizes = ([int(sizes)] if isinstance(sizes, int)
                            else [int(s) for s in sizes])
        self.chunk_size = self.chunk_sizes[0]
        # Offsets come from the manifest when it has them; for the older
        # single-store tables there is nothing to chain.
        self.pos_offsets = np.asarray(
            self.man.get("desplazamiento_de_almacen", [0]), dtype=np.int64)
        self.chunk_offsets = np.asarray(
            self.man.get("desplazamiento_de_chunk", [0]), dtype=np.int64)
        if len(self.pos_offsets) != len(self.emb_dirs):
            raise SystemExit(
                f"ABORTED: {self.dir} names {len(self.emb_dirs)} stores and "
                f"{len(self.pos_offsets)} offsets. Without one offset per "
                f"store every address after the first store would be wrong, "
                f"and wrong in silence.")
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

        # --- the variant budget, if there is one ---------------------------
        self.variants_per_epoch = variants_per_epoch
        self.verbose = verbose
        self._base = None
        self._buckets = 1
        if variants_per_epoch is not None:
            if "es_original" not in col:
                raise SystemExit(
                    f"ABORTED: {self.dir} has no 'es_original' column, so it "
                    f"is not an augmented table and there are no variants to "
                    f"budget for")
            if variants_per_epoch < 1:
                raise SystemExit(
                    "ABORTED: variants_per_epoch must be at least 1; to train "
                    "without variants use only_originals")
            n_var = int(self.man["aumento_variantes_por_original"]) \
                if "aumento_variantes_por_original" in self.man else 25
            self._n_variants = n_var
            self._buckets = max(1, int(round(n_var / variants_per_epoch)))
            # The base mask is kept so each epoch can redraw; one byte a row,
            # which on the augmented table is 1.2 GB -- the price of rotating
            # the variants instead of fixing one subsample for the whole run.
            self._base = sel
            if verbose:
                print(f"  variant budget: {variants_per_epoch} of {n_var} per "
                      f"original, {self._buckets} rotating groups", flush=True)
            sel = self._epoch_mask(0)
        self.sel = np.flatnonzero(sel).astype(np.int32)
        if not len(self.sel):
            raise SystemExit("ABORTED: no rows left after the filters")

        self.return_indices = False
        self._materialise()

        if only_present_chunks:
            there = np.array([self._path(c).exists() for c in self.chunks])
            if not there.all():
                keep = np.isin(self.chunk, self.chunks[there])
                # Narrow `sel` and rebuild from it, rather than filtering each
                # array: the chunk index of `_materialise` would otherwise be
                # left pointing at rows that are no longer there.
                self.sel = self.sel[keep]
                self._materialise()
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

    def _materialise(self) -> None:
        """Bring the selected rows into memory, in the narrowest dtype each
        column admits, and build the index that locates a chunk's rows.

        WHY THE DTYPES ARE NARROWED
        ---------------------------
        On the augmented table this method is the process's largest allocation
        and `self.sel` alone was 8.9 GB. Measured on 21 Dec 2026, the steady
        resident set was 46 GB with a 77 GB peak, on a server shared with
        another user's work, so every column is kept in the smallest type that
        cannot overflow:

        - `sel`   int64 -> int32: the table has 1,121,601,898 rows, under the
          2,147,483,647 an int32 holds.  -4.5 GB
        - `pos`   is **not kept**: `_decode` turns it into (chunk, row) and the
          training loop never needs it again. `_pos_at` reads the few rows
          `--selftest` wants straight from the column memmap.  -4.5 GB
        - `y`     float32 -> the uint8 of the column; `_batch` casts the 2,048
          rows of a batch, which costs nothing.  -3.4 GB
        - `chunk` int32 -> uint16: 16,640 chunk keys.  -2.2 GB
        - `row`   int32 -> uint16: 20,000 vectors a chunk.  -2.2 GB

        THE CHUNK INDEX, WHICH IS WHAT THE WINDOW READS
        -----------------------------------------------
        `_window_batches` needs the rows of the 12 chunks it has open. It used
        to find them with `np.flatnonzero(np.isin(self.chunk, g))`, a full scan
        of all 1.11 billion rows **once per window**. Measured in isolation on
        21 Dec 2026: **78-84 s a window**, and with 1,387 windows an epoch that
        is **30-32 h of pure CPU per epoch**, more than the whole read.

        Sorting the rows by chunk key once leaves every chunk's rows in one
        contiguous range, so a window is 12 slices and a sort of the ~800k
        indices it holds. The sort is what makes the result **identical** to
        the scan it replaces, which returned the indices ascending: same rows,
        same order, so no RNG draw downstream shifts.
        """
        col = self.columns
        pos = np.asarray(col["pos"])[self.sel]
        self.allele = np.asarray(col["alelo"])[self.sel]
        self.y = np.asarray(col["label"])[self.sel]
        self.family = np.asarray(col["familia"])[self.sel]
        chunk, row = self._decode(pos)
        del pos
        self.chunk = chunk.astype(np.uint16)
        self.row = row.astype(np.uint16)
        del chunk, row
        self.chunks = np.unique(self.chunk)
        # Rows sorted by chunk key, and where each key's range begins. The
        # int64 that argsort returns is freed at once; its peak costs 8.9 GB
        # for a few seconds, against the 30 h an epoch it saves.
        order = np.argsort(self.chunk, kind="stable")
        self._order = order.astype(np.int32)
        del order
        self._start = np.zeros(int(self.chunk.max()) + 2, dtype=np.int64)
        self._start[1:] = np.cumsum(np.bincount(
            self.chunk, minlength=len(self._start) - 1))

    def _rows_of_chunks(self, keys) -> np.ndarray:
        """The selected rows that live in chunks `keys`, ascending.

        Identical to `np.flatnonzero(np.isin(self.chunk, keys))`, which is
        what it replaces; see `_materialise`.
        """
        parts = [self._order[self._start[int(c)]:self._start[int(c) + 1]]
                 for c in keys]
        out = np.concatenate(parts) if parts else np.empty(0, np.int32)
        out.sort()
        return out

    def _pos_at(self, i: int) -> int:
        """The global position of selected row `i`, read from disk on demand.

        `pos` is not held in memory (see `_materialise`); only `--selftest`
        needs it, for a handful of rows.
        """
        return int(self.columns["pos"][int(self.sel[i])])

    def _epoch_mask(self, epoch: int) -> np.ndarray:
        """Base mask plus this epoch's share of the variants.

        WHY A BUDGET AT ALL
        -------------------
        The augmented TRAIN is 1,233,997,804 rows: 47.5 M originals and 25
        variants of each. One epoch over all of it reads **63 TB** of fp16
        vectors, which on this array is 35 h at the single-stream ceiling and
        56 h at the loader's measured rate. Ten epochs would be three weeks.
        Wert2021 never paid that: `BLOSUMSIM` ran **on-batch** with `N_AUG=1`,
        one variant per batch, so the augmentation was always a small part of
        what the network saw (§0.7.6). The budget restores that regime over a
        materialised augmentation: all the originals, every epoch, plus `k` of
        the 25 variants of each.

        WHY BY BUCKET AND NOT BY DRAWING PER ORIGINAL
        ---------------------------------------------
        Drawing k variants for each of 47.5 M originals means grouping 1,234 M
        rows by `pos_original` once an epoch. The bucket does the same job
        without the grouping: a variant's bucket is a hash of its original and
        its mutated position, so an original's 25 variants are spread over the
        buckets and each epoch takes one bucket. It is cheap, it is
        reproducible from the epoch number alone, and -- the reason to prefer
        it to picking k positions globally -- **two originals in the same epoch
        get different mutated positions**, so an epoch is not "the one where
        everything is mutated at residue 7".

        WHAT IT COSTS SCIENTIFICALLY, AND IT MUST BE DECLARED
        ----------------------------------------------------
        Each epoch sees a different subset, so **the epochs are not passes over
        the same data**: comparing a loss curve with the unaugmented arm's
        epoch by epoch compares different things. What stays comparable is the
        number of originals seen, which is the same in both arms.
        """
        if self._base is None:
            raise RuntimeError("no variant budget was set")
        if self._buckets <= 1:
            return self._base
        orig = self.columns["pos_original"]
        mut = self.columns["pos_mutada"]
        esorig = self.columns["es_original"]
        want = int(epoch) % self._buckets
        keep = np.zeros(len(self._base), dtype=bool)
        # In slices, so the int64 intermediate never materialises over 1,234 M
        # rows at once: that alone would be 10 GB.
        step = 50_000_000
        for a in range(0, len(keep), step):
            sl = slice(a, min(a + step, len(keep)))
            base = self._base[sl]
            if not base.any():
                continue
            is_orig = np.asarray(esorig[sl]).astype(bool)
            h = (np.asarray(orig[sl]).astype(np.int64) * np.int64(2654435761)
                 + np.asarray(mut[sl]).astype(np.int64))
            keep[sl] = base & (is_orig | ((h % self._buckets) == want))
        return keep

    def set_epoch(self, epoch: int) -> None:
        """Redraw this epoch's variants. A no-op without a variant budget.

        Call it before each epoch's `batches()`. Without a budget it does
        nothing, so the training loop can call it unconditionally.
        """
        if self._base is None:
            return
        self.sel = np.flatnonzero(self._epoch_mask(epoch)).astype(np.int32)
        self._materialise()
        if self.verbose:
            print(f"  epoch {epoch}: {len(self.y):,} rows | prevalence "
                  f"{100 * self.y.mean():.4f} %", flush=True)

    def _decode(self, pos: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Global position -> (global chunk key, row inside its chunk).

        With one store this is the old `pos // chunk` and `pos % chunk`. With
        two it cannot be, because the consolidated store's last chunk holds
        9,002 vectors instead of 20,000: continuing the division past it would
        address every later position wrongly, and silently -- the vector read
        would be the wrong one for the right sequence, with no metric to show
        it. So each store is resolved in its own local space and the chunk keys
        are chained.
        """
        pos = np.asarray(pos, dtype=np.int64)
        s = np.searchsorted(self.pos_offsets, pos, side="right") - 1
        local = pos - self.pos_offsets[s]
        size = np.asarray(self.chunk_sizes, dtype=np.int64)[s]
        ckey = self.chunk_offsets[s] + local // size
        return ckey.astype(np.int32), (local % size).astype(np.int32)

    def _store_of_chunk(self, c: int) -> tuple[int, int]:
        s = int(np.searchsorted(self.chunk_offsets, int(c), side="right") - 1)
        return s, int(c) - int(self.chunk_offsets[s])

    def _path(self, c: int) -> Path:
        s, local = self._store_of_chunk(c)
        return self.emb_dirs[s] / f"chunk_{local:06d}_residues.npy"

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
                 # And the family index, for the coarsest arm: the allele
                 # reduced to HLA-A / HLA-B / ... , eleven columns.
                 "familia": self.family[idx],
                 # float32 here and not in the column: the loss needs a
                 # float and `_to_device` infers the dtype from the array,
                 # but keeping 1.1 billion labels as float32 cost 3.4 GB.
                 "y": self.y[idx].astype(np.float32)}
        if self.return_indices:
            batch["idx"] = idx
        return batch

    def batches(self, batch_size: int = 2048, shuffle: bool = True,
                seed: int = 0, chunks_in_memory: int = 12,
                random_mmap: bool = False, frac_pos: float | None = None,
                indices: bool = False, whole_chunks: bool = True,
                regimes: "list[Regime] | None" = None,
                skip_windows: int = 0):
        """Batches of the split. `random_mmap` is the evaluation path.

        `regimes` serves SEVERAL class balances from one read of the store;
        see `_window_batches`. `frac_pos` is the single-regime shorthand and
        the two are mutually exclusive.

        `skip_windows` resumes an interrupted epoch: it is the number of chunk
        windows already trained, and those are skipped WITHOUT being read. It
        is exact rather than approximate because each window draws its own RNG
        from (seed, window index), so a window behaves identically whether or
        not the ones before it ran — see `_window_batches`.
        """
        self.return_indices = indices
        if frac_pos is not None and random_mmap:
            raise ValueError(
                "frac_pos with random_mmap is refused: balancing is for TRAIN "
                "and random_mmap is the evaluation path, which must see the "
                "natural prevalence (defect 3 of §0.8)")
        if regimes and random_mmap:
            raise ValueError(
                "regimes with random_mmap is refused, for the same reason: "
                "the regimes are TRAIN's class balances and evaluation must "
                "see the natural prevalence")
        if regimes and frac_pos is not None:
            raise ValueError(
                "give either frac_pos or regimes, not both: frac_pos is the "
                "one-regime shorthand")
        if not regimes:
            regimes = [Regime("natural", frac_pos, False)]
        rng = np.random.default_rng(seed)
        if random_mmap:
            if skip_windows:
                raise ValueError(
                    "skip_windows is for resuming TRAIN; the evaluation path "
                    "has no windows to skip")
            yield from self._mmap_batches(batch_size, shuffle, rng)
        else:
            yield from self._window_batches(batch_size, shuffle, rng,
                                            chunks_in_memory, regimes,
                                            whole_chunks, skip_windows, seed)

    def _balance(self, sel: np.ndarray, rng, frac_pos: float,
                 oversample: bool = False) -> np.ndarray:
        """Bring `sel` to `frac_pos` positives, by subsampling or by repeating.

        TWO WAYS, AND THEY ARE NOT THE SAME EXPERIMENT
        ----------------------------------------------
        `oversample=False` **drops majority examples** and never repeats one,
        which is what Wert's `BalancedSequence` did: at 50/50 on this table it
        keeps every positive and throws away about 87 % of the decoys, so an
        epoch sees 0.22x the rows.

        `oversample=True` **keeps every example and repeats the minority** with
        replacement, which is what Laura had been doing before: at 50/50 every
        decoy is seen once and every positive about eight times, so an epoch
        sees 1.78x the rows.

        Both give a 50/50 batch and they differ in what they risk: the first
        wastes most of the background, the second overfits positives it shows
        eight times an epoch. Which is why they are two arms and not a flag.

        Neither saves a single byte of disk: the chunk window is read whole
        **before** this is called, so all three regimes cost the same read.
        That is the whole reason they are served from one pass.
        """
        pos = sel[self.y[sel] == 1]
        neg = sel[self.y[sel] == 0]
        if not len(pos) or not len(neg):
            return sel
        if oversample:
            # The majority class is kept entire; the minority is drawn WITH
            # replacement up to the wanted count. Which class is the minority
            # is not assumed: at frac_pos > prevalence it is the positives, and
            # the same code serves the other direction.
            want_pos = int(round(len(neg) * frac_pos / (1 - frac_pos)))
            if want_pos >= len(pos):
                pos = rng.choice(pos, want_pos, replace=True)
            else:
                neg = rng.choice(
                    neg, int(round(len(pos) * (1 - frac_pos) / frac_pos)),
                    replace=True)
            return np.concatenate([pos, neg])
        want_neg = int(round(len(pos) * (1 - frac_pos) / frac_pos))
        if want_neg <= len(neg):
            neg = rng.choice(neg, want_neg, replace=False)
        else:
            pos = rng.choice(
                pos, int(round(len(neg) * frac_pos / (1 - frac_pos))),
                replace=False)
        return np.concatenate([pos, neg])

    def _window_batches(self, bs, shuffle, rng, M, regimes,
                        whole_chunks=True, skip_windows=0, seed=0):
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

        SEVERAL CLASS BALANCES FROM ONE READ
        ------------------------------------
        The same argument that puts six models in one pass puts the regimes in
        one pass, and here it is not an optimisation but the only design that
        fits the pool. An epoch reads **17.0 TB** of fp16 vectors — 16,640
        chunks of 1.024 GB — in 20.4 h, i.e. 232 MB/s sustained, and that read
        does not shrink when a regime drops rows: `open_chunks` loads the
        window whole BEFORE `_balance` chooses anything. So natural,
        subsampled and oversampled each cost the same 17.0 TB, and run one
        after another they cost 61 TB and 60 h. Worse, run at the same time:
        the raidz1 of four spinning disks gives ~503 MB/s on a single stream
        and collapses to tens of MB/s on interleaved ones.

        Served from one window, the three regimes see **the same bytes read
        once** and the comparison between them carries no other difference.
        Their batches are interleaved at random, in proportion to how many
        each produces, so none of them trains ahead of the others within the
        window; every batch names its regime so the loop steps only that
        regime's models.

        ONE RNG PER WINDOW, SO THAT RESUMING IS EXACT
        ---------------------------------------------
        The shared `rng` decides the window ORDER and nothing else; everything
        inside a window — the balance, the shuffle, the interleaving of the
        regimes — draws from an RNG seeded with (seed, window index). That
        makes a window's content independent of how many windows ran before it,
        which is what lets `skip_windows` resume an interrupted epoch exactly
        instead of approximately. With one serially-consumed RNG, skipping a
        window would shift the stream for every window after it, and the
        resumed epoch would not be the epoch that was interrupted.

        Each batch carries `ventana`, its window index, and `ventanas`, how
        many there are: the training loop needs the first to record where it
        is and the second to step a per-epoch scheduler smoothly.
        """
        groups = np.array_split(
            rng.permutation(self.chunks) if shuffle else self.chunks,
            max(1, int(np.ceil(len(self.chunks) / M))))
        if skip_windows >= len(groups):
            raise ValueError(
                f"skip_windows={skip_windows} but the epoch has only "
                f"{len(groups)} windows: a finished epoch is resumed as the "
                f"next epoch, not as a skip to the end of this one")
        for wi, g in enumerate(groups):
            if wi < skip_windows:
                continue
            rng = np.random.default_rng(
                np.random.SeedSequence([int(seed), int(wi)]))
            open_chunks = {int(c): (np.load(self._path(c)) if whole_chunks
                                    else np.load(self._path(c), mmap_mode="r"))
                           for c in g}
            window = self._rows_of_chunks(g)
            slices: list[tuple[str, np.ndarray]] = []
            for r in regimes:
                sel = (window if r.frac_pos is None else
                       self._balance(window, rng, r.frac_pos, r.oversample))
                if shuffle:
                    # A copy, so that the regimes cannot shuffle each other's
                    # view: with frac_pos None, `sel` IS `window`.
                    sel = rng.permutation(sel)
                slices += [(r.name, sel[i:i + bs])
                           for i in range(0, len(sel), bs)]
            # Interleave the regimes. Shuffling the list of batches mixes them
            # in proportion to how many each contributed, with no bookkeeping.
            if shuffle and len(regimes) > 1:
                rng.shuffle(slices)
            for name, idx in slices:
                b = self._batch(idx, open_chunks)
                b["regimen"] = name
                b["ventana"] = wi
                b["ventanas"] = len(groups)
                yield b
            del open_chunks, slices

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
        stores = StoreSet(self.emb_dirs, verbose=False)
        if stores.w != self.w or stores.chunk_sizes != self.chunk_sizes:
            print(f"FAILED: the stores say w={stores.w}, "
                  f"chunk={stores.chunk_sizes} and the table says w={self.w}, "
                  f"chunk={self.chunk_sizes}")
            return False
        if (stores.offsets.tolist() != self.pos_offsets.tolist()
                or stores.chunk_offsets.tolist()
                != self.chunk_offsets.tolist()):
            print(f"FAILED: the chaining of the stores has changed since the "
                  f"table was built ({stores.offsets.tolist()} vs "
                  f"{self.pos_offsets.tolist()}). Every address after the "
                  f"first store would be wrong.")
            return False
        rng = np.random.default_rng(seed)
        idx = rng.choice(len(self.y), min(n, len(self.y)), replace=False)
        failures = 0
        for c in np.unique(self.chunk[idx]):
            s, local = self._store_of_chunk(c)
            lines = (self.emb_dirs[s] /
                     f"chunk_{local:06d}_seq.txt").read_text().split("\n")
            where = idx[self.chunk[idx] == c]
            for i in where:
                expected = stores.seq_at(self._pos_at(i)).decode()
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
        # An allele with no groove in the reference table is stored as 34 `X`
        # (see _load_pseudosequences), so that is what must be expected of it
        # here; comparing against the table's null would fail every
        # low-resolution serotype and say nothing about the data.
        for i in idx[:2000]:
            name = self.alleles[self.allele[i]]
            string = "".join(AA[k] for k in self.pseudo_idx[self.allele[i]])
            ref = groove.get(name)
            ref = "X" * PSEUDO_LEN if ref is None or ref != ref or ref == "" \
                else ref
            if ref != string:
                failures += 1
                if failures <= 6:
                    print(f"FAILED pseudosequence of {name}: {string!r} != "
                          f"{ref!r}")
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
    ap.add_argument("--embeddings", type=Path, nargs="+",
                    help="one or more embedding stores, IN THE ORDER THEY ARE "
                         "CHAINED. The order is part of every address the "
                         "table stores: giving them in another order later "
                         "would read wrong vectors without any sign of it.")
    ap.add_argument("--splits", type=Path)
    ap.add_argument("--pseudo", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--split", default="train")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--only-present-chunks", action="store_true")
    ap.add_argument("--only-originals", action="store_true")
    ap.add_argument("--variantes-por-epoca", type=int, default=None,
                    dest="variants_per_epoch",
                    help="how many of the 25 BLOSUM variants of each original "
                         "an epoch sees. Without it an epoch is all 1,234 M "
                         "rows, 63 TB of reads. With 2 it is about three times "
                         "the unaugmented arm, and the variants rotate.")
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
                       variants_per_epoch=a.variants_per_epoch,
                       only_present_chunks=a.only_present_chunks)
    if a.selftest:
        return 0 if ds.selftest(a.n) else 1
    batch = next(ds.batches(batch_size=256, shuffle=True))
    print({k: (v.shape, v.dtype) for k, v in batch.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())

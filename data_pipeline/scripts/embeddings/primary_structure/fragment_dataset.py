#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
fragment_dataset.py — Loader for the fragments and their ProtT5 embeddings.

WHAT PROBLEM THIS SOLVES
------------------------
The data lives in three artefacts that are NOT in the same order:

  fragments_wW_ss/.../fragments_ss.parquet   3,338,349 rows (examples)
  embeddings_prott5_wW/chunk_*_residues.npy  2,214,057 vectors (unique)
  splits_wW/splits.parquet                   the partition of each row

There are fewer vectors than rows because 34 % of the fragments repeat across
families and were embedded once. And they are sorted alphabetically by
sequence, not in row order. `index.parquet` is the translation:
sequence -> (chunk, row within the chunk).

Note on naming: the parquet column names stay in Spanish (`familia`,
`fragmento`, `ventana`, `fila`, ...) on purpose. They name data already written
to disk by the generators, so renaming them here would only desynchronise the
code from the files.

FEATURE MODES
-------------
  `primary`            (w, 1024)  ProtT5 only
  `primary_secondary`  (w, 1027)  ProtT5 + 3 one-hot channels of C/H/E
  `primary_sbert`      (w, 1792)  ProtT5 + per-residue SecondaryBERT
  `sbert`              (w,  768)  SecondaryBERT only
  `secondary`          (w,    3)  the C/H/E one-hot only

The concatenation order —ProtT5, one-hot, SecondaryBERT— is a contract: the
scaler standardises the first 1024 columns and leaves the rest, so changing it
would misalign the statistics.

The three one-hot channels are the cheap way of testing whether secondary
structure contributes. **And the SecondaryBERT arms are the ones that close the
question**, because the one-hot arm can be objected to on the grounds that 3
channels among 21,507 features drown: `w x 768` = 16,128 features matches the
weight of the two modalities in the input. What they do NOT do is add new
information: SecondaryBERT's input is exactly the C/H/E string that the one-hot
already encodes without loss, so what gets measured is whether a pre-trained
recoding helps. It is the negative result that CLAUDE.md §0.5.6 proposes to
publish, and this way it is measured from both sides.

> **Rows without secondary structure are ALWAYS dropped, in `primary` mode
> too.** They are 5,246 of 3,338,349 (0.157 %). Dropping them in both modes is
> what makes the comparison clean: both arms see exactly the same rows and the
> only difference is the 3 channels. `--allow-missing-ss` keeps them in
> `primary` mode, but then the arms stop being comparable row by row.

THE SHUFFLING, AND WHY IT IS NOT ROW BY ROW
-------------------------------------------
The embeddings weigh ~100 GB per window in 142 files, and `/data` is ZFS with
161 GB of RAM available: it does not all fit in cache. Shuffling row by row
would force a random read of 43 KB per example, spread over the 142 files.

But shuffling in blocks of a single chunk has a problem of its own that is easy
to miss: **the sequences were written sorted alphabetically**, so one chunk
holds fragments that all start with the same prefix. A batch drawn from a single
chunk would be strongly correlated.

The solution used here is a **window of several chunks**: `M` chunks are opened
at a time (16 by default, some 13 GB), all their rows are shuffled together and
served as batches; then it moves on to the next `M`. And which chunks go
together **is reshuffled every epoch**, so two rows do not always land in the
same window. With 142 chunks and M=16 each batch mixes 16 different alphabetic
neighbourhoods.

With `--random-mmap` pure random access by memory map is used, which shuffles
perfectly but depends on the filesystem cache. It is there so the two strategies
can be compared.

VERIFICATION
------------
`--selftest` checks the vector-sequence correspondence without needing the
model: each chunk carries its `chunk_*_seq.txt` with the sequences in the order
the rows of the `.npy` were written, so it is enough to check that line `r` of
that file is exactly the sequence of the row. It is the decisive check: if the
translation were wrong, training would learn from vectors that do not match
their labels, and no result would give it away.

USAGE
-----
    from fragment_dataset import FragmentDataset

    ds = FragmentDataset(
        fragments="data/fragments_w21_ss",
        embeddings="data/embeddings_prott5_w21",
        splits="data/splits_w21/splits.parquet",
        split="train",
        features="primary_secondary",
        exclude_contradictory=True,
    )
    for batch in ds.batches(batch_size=512, shuffle=True, seed=0):
        ...                      # dict of pieces; see `batches`

    # integrity check, no GPU needed:
    #   P=/home/nap/miniconda3/envs/nap_env/bin/python
    #   $P -u data_pipeline/scripts/embeddings/primary_structure/fragment_dataset.py \\
    #       --fragments data/fragments_w21_ss --embeddings data/embeddings_prott5_w21 \\
    #       --splits data/splits_w21/splits.parquet --selftest
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

Q3 = "CHE"
Q3_IDX = {c: i for i, c in enumerate(Q3)}
# 255 is "unknown letter": it matches no index, so its one-hot vector stays at
# zero without needing a separate branch.
_LUT_Q3 = np.full(256, 255, dtype=np.uint8)
for _i, _c in enumerate(Q3):
    _LUT_Q3[ord(_c)] = _i
_ARANGE3 = np.arange(3, dtype=np.uint8)

# Input modalities: (uses ProtT5, uses C/H/E one-hot, uses SecondaryBERT).
# The per-residue dimension is derived from here, never written by hand.
MODALITIES = {
    "primary":           (True,  False, False),
    "primary_secondary": (True,  True,  False),
    "primary_sbert":     (True,  False, True),
    "sbert":             (False, False, True),
    "secondary":         (False, True,  False),
}
DIM_PROTT5, DIM_SBERT = 1024, 768


class FragmentDataset:
    """Fragments of one partition, with their embeddings and their structure."""

    def __init__(
        self,
        fragments: str | Path,
        embeddings: str | Path,
        splits: str | Path,
        split: str = "train",
        features: str = "primary",
        exclude_contradictory: bool = False,
        families: list[str] | None = None,
        species: list[str] | None = None,
        allow_missing_ss: bool = False,
        only_present_chunks: bool = False,
        embeddings_sbert: str | Path | None = None,
        preloaded_sbert: np.ndarray | None = None,
        verbose: bool = True,
    ) -> None:
        if features not in MODALITIES:
            raise ValueError(f"unknown features: {features!r}; "
                             f"available: {sorted(MODALITIES)}")
        self.features = features
        self.uses_prott5, self.uses_onehot, self.uses_sbert = MODALITIES[features]
        if self.uses_sbert and embeddings_sbert is None:
            raise ValueError(f"features={features!r} needs embeddings_sbert")
        self.emb_dir = Path(embeddings)
        self.sbert_dir = Path(embeddings_sbert) if embeddings_sbert else None

        cols = ["familia", "especie", "clase", "fragmento", "secondary_structure",
                "label", "alelo", "accession", "pmid", "ss_status",
                "contradictorio", "ventana"]
        parts = []
        for f in sorted(Path(fragments).rglob("fragments_ss.parquet")):
            parts.append(pd.read_parquet(f, columns=cols))
        if not parts:
            raise SystemExit(f"no fragments_ss.parquet under {fragments}")
        D = pd.concat(parts, ignore_index=True)
        self.w = int(D.ventana.iloc[0])
        n0 = len(D)

        sp = pd.read_parquet(splits, columns=["fragmento", "accession", "split"])
        # The partition is by (fragment, protein): the same sequence may be in
        # several families, but by construction always in the same partition, so
        # the join is consistent.
        sp = sp.drop_duplicates(["fragmento", "accession"])
        D = D.merge(sp, on=["fragmento", "accession"], how="left")
        no_split = int(D.split.isna().sum())
        if no_split:
            raise SystemExit(f"ABORTED: {no_split:,} rows with no partition assigned")

        steps = [("partition " + split, D.split == split)]
        if not allow_missing_ss or self.uses_onehot or self.uses_sbert:
            steps.append(("with secondary structure", D.ss_status == "ok"))
        if exclude_contradictory:
            steps.append(("without contradiction", ~D.contradictorio))
        if families:
            steps.append(("chosen families", D.familia.isin(families)))
        if species:
            steps.append(("chosen species", D.especie.isin(species)))
        for name, m in steps:
            before = len(D)
            D = D[m.reindex(D.index, fill_value=False)]
            if verbose:
                print(f"  {name:28s} {before:9,} -> {len(D):9,}")
        if not len(D):
            raise SystemExit("ABORTED: no row survives the filters")

        if self.uses_prott5:
            idx = pd.read_parquet(self.emb_dir / "index.parquet")
            D = D.merge(idx, on="fragmento", how="left")
            orphans = int(D.chunk.isna().sum())
            if orphans:
                raise SystemExit(
                    f"ABORTED: {orphans:,} rows whose fragment is not in the "
                    f"embeddings. The index.parquet does not correspond to "
                    f"these fragments.")
            D["chunk"] = D.chunk.astype("int32")
            D["fila"] = D.fila.astype("int32")

        self.table = D.reset_index(drop=True)
        self.chunks = sorted(self.table.chunk.unique()) if self.uses_prott5 else []
        self.dtype = np.dtype(np.float32)
        self.return_indices = False
        self.sbert = None

        # That the embeddings of the chunks involved really exist. Without this
        # the failure shows up halfway through the first epoch, as an opaque
        # FileNotFoundError.
        if only_present_chunks and self.uses_prott5:
            # Only to validate the logic while generation is half done.
            have = {c for c in self.chunks
                    if (self.emb_dir / f"chunk_{c:06d}_residues.npy").exists()}
            self.table = self.table[self.table.chunk.isin(have)].reset_index(drop=True)
            self.chunks = sorted(self.table.chunk.unique())
            if verbose:
                print(f"  (only present chunks: {len(self.chunks)} chunks, "
                      f"{len(self.table):,} examples)")
        missing = [c for c in self.chunks
                   if not (self.emb_dir / f"chunk_{c:06d}_residues.npy").exists()]
        if missing:
            raise SystemExit(
                f"ABORTED: the embeddings of {len(missing)} of "
                f"{len(self.chunks)} chunks involved are missing (e.g. "
                f"{missing[:5]}). If generation is still running, wait for it "
                f"to finish.")

        if self.uses_sbert:
            self._load_sbert(verbose, preloaded_sbert)
        self._arrays(verbose)
        if verbose:
            print(f"  -> {len(self.table):,} examples out of {n0:,} | "
                  f"prevalence {100*self.table.label.mean():.2f} % | "
                  f"window {self.w} | chunks involved {len(self.chunks)}")

    def _arrays(self, verbose: bool) -> None:
        """Moves what the hot loop uses to numpy and drops the rest.

        `table.iloc[idx]` over 2.5 M rows with object columns is not free, and
        it happens once per batch. Here the vectors the loop needs —label,
        chunk, row, SecondaryBERT row and the Q3 indices— are extracted once,
        and the table is kept only for the per-family metrics, which are
        resolved by index and outside the loop.

        The Q3 indices are precomputed as `(N, w)` uint8: 52 MB for 2.5 M rows,
        and they save concatenating the strings on every batch. Besides, sending
        `(B, w)` uint8 to the GPU instead of `(B, w, 3)` fp16 is 6 times less to
        move, and the one-hot is built there.
        """
        self._label = self.table.label.to_numpy(dtype=np.float32)
        self._chunk = (self.table.chunk.to_numpy(dtype=np.int32)
                       if self.uses_prott5 else None)
        self._row = (self.table.fila.to_numpy(dtype=np.int32)
                     if self.uses_prott5 else None)
        self._srow = (self.table.sbert_row.to_numpy(dtype=np.int64)
                      if self.uses_sbert else None)
        self._q3 = None
        if self.uses_onehot:
            raw = "".join(self.table.secondary_structure.values)
            self._q3 = _LUT_Q3[np.frombuffer(raw.encode("ascii"),
                                             dtype=np.uint8)
                               ].reshape(len(self.table), self.w).copy()
        # Columns no longer needed. `fragmento` and `secondary_structure` are
        # kept because the selftest uses them to check the vector-sequence
        # correspondence, which is the verification that cannot be lost.
        spare = [c for c in ("alelo", "ss_status", "contradictorio", "ventana",
                             "split", "pmid") if c in self.table.columns]
        self.table = self.table.drop(columns=spare)
        for c in ("familia", "especie", "clase"):
            if c in self.table.columns:
                self.table[c] = self.table[c].astype("category")
        if verbose:
            mb = self.table.memory_usage(deep=True).sum() / 1e6
            print(f"  table in memory {mb:,.0f} MB "
                  f"({len(spare)} columns dropped)")

    # ------------------------------------------------------------ SecondaryBERT
    def _load_sbert(self, verbose: bool,
                    preloaded: np.ndarray | None = None) -> None:
        """Loads ALL of SecondaryBERT into RAM and keeps each example's row.

        It fits comfortably and that simplifies the rest: the embeddings are
        deduplicated by **Q3 string**, not by fragment —257,691 unique strings
        for 2,210,409 fragments in w21, 11.7 %—, so they are 8.3 GB in w21 and
        16.6 in w25. With the whole tensor in memory there is no need to
        coordinate two different chunk partitions: ProtT5's index and this one.
        """
        idx = pd.read_parquet(self.sbert_dir / "index.parquet")
        size = int(idx.fila.max()) + 1 if len(idx) else 0
        # Global row = chunk * chunk_size + row. The size is derived from the
        # index itself so it need not be passed as a parameter.
        self._sbert_size = size
        idx["sbert_row"] = (idx.chunk.astype("int64") * size
                            + idx.fila.astype("int64"))
        D = self.table.merge(idx[["secondary_structure", "sbert_row"]],
                             on="secondary_structure", how="left")
        orphans = int(D.sbert_row.isna().sum())
        if orphans:
            raise SystemExit(
                f"ABORTED: {orphans:,} rows whose Q3 string is not in the "
                f"SecondaryBERT embeddings. The index.parquet does not "
                f"correspond to these fragments.")
        self.table = D
        self.table["sbert_row"] = self.table.sbert_row.astype("int64")

        if preloaded is not None:
            # The tensor is shared between TRAIN, VALIDATION and TEST of the
            # same process: they are the SAME vectors, indexed by Q3 string, and
            # one copy per partition would triple the memory for nothing.
            self.sbert = preloaded
        else:
            parts = []
            for f in sorted(self.sbert_dir.glob("chunk_*_residues.npy")):
                parts.append(np.load(f))
            if not parts:
                raise SystemExit(f"no chunk_*_residues.npy in {self.sbert_dir}")
            self.sbert = np.concatenate(parts, axis=0)
            del parts
        if self.sbert.shape[1] != self.w or self.sbert.shape[2] != DIM_SBERT:
            raise SystemExit(
                f"ABORTED: SecondaryBERT has shape {self.sbert.shape}, "
                f"expected (N, {self.w}, {DIM_SBERT})")
        top = int(self.table.sbert_row.max())
        if top >= self.sbert.shape[0]:
            raise SystemExit(
                f"ABORTED: the index points at row {top:,} and there are only "
                f"{self.sbert.shape[0]:,} SecondaryBERT vectors")
        if verbose:
            print(f"  SecondaryBERT in RAM: {self.sbert.shape} "
                  f"{self.sbert.dtype} = {self.sbert.nbytes/1e9:.1f} GB | "
                  f"distinct Q3 strings in this partition "
                  f"{self.table.sbert_row.nunique():,}")

    # ----------------------------------------------------------------- helpers
    def __len__(self) -> int:
        return len(self.table)

    @property
    def dim(self) -> int:
        return (DIM_PROTT5 * self.uses_prott5 + 3 * self.uses_onehot
                + DIM_SBERT * self.uses_sbert)

    def _onehot(self, strings: pd.Series, dtype=np.float32) -> np.ndarray:
        """(n, w, 3) one-hot of C/H/E. An unknown letter leaves the vector at 0.

        Vectorised: the strings are concatenated and read as bytes, a 256-entry
        table translates the letter into an index and the one-hot comes out by
        broadcast comparison. The version with two Python loops cost 39 % of the
        epoch time of the `primary_secondary` arm (measured: 2,789 ex/s against
        4,571 for the `primary` arm, on the same data).
        """
        n = len(strings)
        raw = "".join(strings.values)
        if len(raw) != n * self.w:
            raise SystemExit(
                f"ABORTED: some structure is not {self.w} long; "
                f"{len(raw)} characters for {n} rows")
        k = _LUT_Q3[np.frombuffer(raw.encode("ascii"), dtype=np.uint8)]
        return (k.reshape(n, self.w, 1) == _ARANGE3).astype(dtype)

    def _residues(self, c: int) -> np.ndarray:
        return np.load(self.emb_dir / f"chunk_{c:06d}_residues.npy", mmap_mode="r")

    def _batch(self, idx: np.ndarray, mm: dict | None = None) -> dict:
        """Assembles the batch and delivers it IN PIECES, without concatenating on CPU.

        Returns a dictionary with `prott5` (B, w, 1024) fp16, `q3` (B, w) uint8
        and `sbert` (B, w, 768) fp16, according to the modality, plus `y` and,
        if asked for, `idx`.

        **Concatenating on CPU was the bottleneck.** Joining ProtT5 with
        SecondaryBERT into a `(B, w, 1792)` is 154 MB of memcpy per batch, and
        88 MB with the one-hot: pure CPU work that adds nothing, because the GPU
        concatenates that in microseconds. The `q3` travels as a uint8 index —43
        KB per batch instead of 258 KB— and the one-hot is built on the GPU.

        The concatenation order training must respect is **ProtT5, one-hot,
        SecondaryBERT**, and it is a contract: the scaler standardises the first
        1024 columns and leaves the rest.
        """
        batch: dict = {"y": self._label[idx]}
        if self.uses_prott5:
            n = len(idx)
            pt = np.empty((n, self.w, DIM_PROTT5), dtype=np.float16)
            ch, ro = self._chunk[idx], self._row[idx]
            for c in np.unique(ch):
                m = np.flatnonzero(ch == c)
                r = ro[m]
                # Sorting the rows before reading them turns a scattered gather
                # into a nearly sequential sweep of the chunk; the destination is
                # reordered to match, so the batch's shuffling stays intact.
                o = np.argsort(r, kind="stable")
                pt[m[o]] = mm[int(c)][r[o]]
            batch["prott5"] = pt
        if self.uses_onehot:
            batch["q3"] = self._q3[idx]
        if self.uses_sbert:
            batch["sbert"] = self.sbert[self._srow[idx]]
        if self.return_indices:
            batch["idx"] = idx
        return batch

    # ------------------------------------------------------------------ batches
    def batches(self, batch_size: int = 512, shuffle: bool = True,
                seed: int = 0, chunks_in_memory: int = 16,
                random_mmap: bool = False, indices: bool = False,
                frac_pos: float | None = None):
        """Iterates batches as a **dictionary of pieces**, not as a single tensor.

        Possible keys: `prott5` (B, w, 1024) fp16, `q3` (B, w) uint8, `sbert`
        (B, w, 768) fp16, `y` (B,) float32 and, with `indices=True`, `idx` with
        the indices into `self.table` to break the metrics down by family.

        It is delivered in pieces on purpose: concatenating them on CPU is 154
        MB of memcpy per batch in the SecondaryBERT arm, work the GPU does in
        microseconds. Everything travels in the precision it has on disk.

        `frac_pos` forces the fraction of positives of each batch by
        subsampling the surplus class, in the style of Wert2021's
        `BalancedSequence`. **It is only valid for TRAIN**: applying it to
        VALIDATION or TEST is defect 3 of CLAUDE.md §0.8, which made the metrics
        incomparable. Here it refuses to apply with `random_mmap`, which is the
        evaluation path.
        """
        self.return_indices = indices
        if frac_pos is not None:
            if not 0.0 < frac_pos < 1.0:
                raise ValueError(f"frac_pos outside (0, 1): {frac_pos}")
            if random_mmap:
                raise ValueError(
                    "frac_pos with random_mmap: that is the evaluation path "
                    "and it must keep the natural prevalence (§0.8)")
        rng = np.random.default_rng(seed)
        if not self.uses_prott5:
            # Without ProtT5 there is nothing on disk to sweep: SecondaryBERT
            # and the one-hot are in RAM. Shuffling row by row is free, and
            # sweeping the 93 GB of ProtT5 not to use them would be absurd.
            yield from self._ram_batches(batch_size, shuffle, rng, frac_pos)
        elif random_mmap:
            yield from self._mmap_batches(batch_size, shuffle, rng)
        else:
            yield from self._window_batches(batch_size, shuffle, rng,
                                            chunks_in_memory, frac_pos)

    def _balanced_batches(self, sel, bs, rng, frac_pos):
        """Slices `sel` into batches with exactly `frac_pos` positives.

        Subsamples the surplus class, like Wert2021's `BalancedSequence`: it
        does not repeat examples, so the epoch sees all of the minority class
        and only part of the other, a different part each epoch because the two
        groups are shuffled first. With prevalence 30.43 % and 50/50, one epoch
        uses 1.52 M of TRAIN's 2.49 M.
        """
        lab = self._label[sel]
        pos, neg = sel[lab == 1], sel[lab == 0]
        rng.shuffle(pos)
        rng.shuffle(neg)
        npos = max(int(round(bs * frac_pos)), 1)
        nneg = max(bs - npos, 1)
        for i in range(min(len(pos) // npos, len(neg) // nneg)):
            yield np.concatenate([pos[i * npos:(i + 1) * npos],
                                  neg[i * nneg:(i + 1) * nneg]])

    def _ram_batches(self, bs, shuffle, rng, frac_pos=None):
        """Everything in memory: perfect row-by-row shuffle, no disk access."""
        order = (rng.permutation(len(self._label)) if shuffle
                 else np.arange(len(self._label)))
        if frac_pos is not None:
            for idx in self._balanced_batches(order, bs, rng, frac_pos):
                yield self._batch(idx)
            return
        for i in range(0, len(order), bs):
            yield self._batch(order[i:i + bs])

    def _window_batches(self, bs, shuffle, rng, M, frac_pos=None):
        """Window of M chunks, read by memory map and WITHOUT copying them.

        The previous version did `np.asarray(memmap)` of the group's 16 chunks:
        13.8 GB of private copy per process, which with two trainings at once is
        27.6 GB the system cannot share. Reading from the memmap, the pages live
        in the **page cache**, which IS common to both processes —they read the
        same files— and is evictable if needed. Private RAM drops to that of the
        batch.
        """
        order = list(self.chunks)
        if shuffle:
            rng.shuffle(order)          # reshuffles WHICH chunks go together
        for k in range(0, len(order), M):
            group = order[k:k + M]
            sel = np.flatnonzero(np.isin(self._chunk, group))
            if not len(sel):
                continue
            mm = {c: self._residues(c) for c in group}   # memmaps, no copy
            if frac_pos is not None:
                # The balancing is WITHIN the chunk window, not global: each
                # batch still comes out of the same 16 neighbourhoods, so it does
                # not undo the shuffling of §0.15.2.
                for idx in self._balanced_batches(sel, bs, rng, frac_pos):
                    yield self._batch(idx, mm)
            else:
                if shuffle:
                    rng.shuffle(sel)
                for i in range(0, len(sel), bs):
                    yield self._batch(sel[i:i + bs], mm)
            mm.clear()

    def _mmap_batches(self, bs, shuffle, rng):
        """Memory-mapped access: reads ONLY the rows that are needed.

        It is the right path for evaluation. With the chunk window, scoring
        VALIDATION —308 k rows spread over the 111 chunks— forces loading the
        111 whole chunks, 93 GB, to keep 2,800 rows of each. Here 13 GB are read
        instead of 93.

        Without shuffling the rows are swept **sorted by (chunk, row)**, which
        is the disk order: it turns 308 k scattered reads into a nearly
        sequential sweep. The output order stops being the table's, and that is
        why `indices=True` exists: the metrics are reconstructed by index, not
        by position.
        """
        mm = {int(c): self._residues(int(c)) for c in self.chunks}
        if shuffle:
            row_order = rng.permutation(len(self._label))
        else:
            row_order = np.lexsort((self._row, self._chunk))
        for i in range(0, len(row_order), bs):
            yield self._batch(row_order[i:i + bs], mm)

    # --------------------------------------------------------------- integrity
    def selftest(self, n: int = 20_000, seed: int = 0) -> bool:
        """Checks that the vector served corresponds to the row's sequence.

        It relies on `chunk_*_seq.txt`, which stores the sequences in the same
        order as the rows of the `.npy`. If the translation were wrong, training
        would learn from vectors that do not match their labels and no result
        would give it away.
        """
        rng = np.random.default_rng(seed)
        m = min(n, len(self.table))
        s = self.table.iloc[rng.choice(len(self.table), m, replace=False)]
        failures = 0
        if self.uses_prott5:
            for c, g in s.groupby("chunk"):
                seqs = (self.emb_dir / f"chunk_{int(c):06d}_seq.txt"
                        ).read_text().split("\n")
                res = self._residues(int(c))
                if len(seqs) != res.shape[0]:
                    print(f"  chunk {c}: {len(seqs)} sequences and "
                          f"{res.shape[0]} rows", file=sys.stderr)
                    failures += 1
                    continue
                for r, frag in zip(g.fila.values, g.fragmento.values):
                    if seqs[r] != frag:
                        failures += 1
                        if failures < 4:
                            print(f"  chunk {c} row {r}: expected {frag} and "
                                  f"found {seqs[r]}", file=sys.stderr)
            print(f"selftest ProtT5: {m:,} rows checked | failures {failures}")

        if self.uses_sbert:
            # Same check for SecondaryBERT, but the key is the Q3 STRING and the
            # row is global, so the chunk has to be undone.
            fsb = 0
            cache: dict[int, list[str]] = {}
            for grow, q3 in zip(s.sbert_row.values, s.secondary_structure.values):
                c, r = divmod(int(grow), self._sbert_size)
                if c not in cache:
                    cache[c] = (self.sbert_dir / f"chunk_{c:06d}_seq.txt"
                                ).read_text().split("\n")
                if cache[c][r] != q3:
                    fsb += 1
                    if fsb < 4:
                        print(f"  sbert chunk {c} row {r}: expected {q3} and "
                              f"found {cache[c][r]}", file=sys.stderr)
            print(f"selftest SecondaryBERT: {m:,} rows checked | failures {fsb}")
            failures += fsb

        # Shape and finiteness of a real batch, piece by piece.
        batch = next(iter(self.batches(batch_size=256, shuffle=True, seed=seed,
                                       chunks_in_memory=2)))
        dim_seen = 0
        ok = True
        for k, expected in (("prott5", DIM_PROTT5), ("sbert", DIM_SBERT)):
            if k in batch:
                v = batch[k]
                good = v.shape[1:] == (self.w, expected) and np.isfinite(v).all()
                ok &= bool(good)
                dim_seen += expected
                print(f"  {k:7s} {v.shape} {v.dtype} | expected "
                      f"({self.w}, {expected}) and finite: {good}")
        if "q3" in batch:
            v = batch["q3"]
            # 255 is "unknown letter"; there should be none here because the
            # rows without structure have already been filtered out.
            good = v.shape[1:] == (self.w,) and not (v == 255).any()
            ok &= bool(good)
            dim_seen += 3
            print(f"  q3      {v.shape} {v.dtype} | expected ({self.w},) and "
                  f"no unknown letters: {good}")
        ok &= dim_seen == self.dim
        print(f"  total dimension {dim_seen} | declared {self.dim}: "
              f"{dim_seen == self.dim} | y {batch['y'].shape}")
        return failures == 0 and ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fragments", required=True)
    ap.add_argument("--embeddings", required=True)
    ap.add_argument("--splits", required=True)
    ap.add_argument("--split", default="train")
    ap.add_argument("--embeddings-sbert",
                    help="per-residue SecondaryBERT directory; required for "
                         "--features primary_sbert and sbert")
    ap.add_argument("--features", choices=tuple(sorted(MODALITIES)),
                    default="primary_secondary")
    ap.add_argument("--exclude-contradictory", action="store_true")
    ap.add_argument("--allow-missing-ss", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    ds = FragmentDataset(
        fragments=args.fragments, embeddings=args.embeddings, splits=args.splits,
        split=args.split, features=args.features,
        embeddings_sbert=args.embeddings_sbert,
        exclude_contradictory=args.exclude_contradictory,
        allow_missing_ss=args.allow_missing_ss,
    )
    if args.selftest:
        return 0 if ds.selftest() else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

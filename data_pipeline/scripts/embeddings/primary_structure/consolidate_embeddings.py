#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
consolidate_embeddings.py — A single embedding store built from several.

Note on naming: the artefact file names on disk (`sequences.txt`,
`faltantes.txt`, `progreso.json`, `manifest_inventario.json`,
`manifest_fusion.json`) and the manifest keys stay as they are, because they
name files already written.

WHAT FOR
--------
After regenerating the augmentation with the correct 2 Dec partition, the
sequences needed are spread between different stores:

  embeddings_prott5_w25_deslizante_repo_20261127   285.3 M vectors (14.0 TB)
      the 27 Nov augmentation, incomplete (14,266 of 16,549 chunks) and with an
      inventory of its own of 330.96 M sequences
  embeddings_prott5_w25_deslizante_20261202         15.70 M vectors (0.8 TB)
      every window of the current dataset: VALIDATION, TEST and TRAIN's
      originals
  (to be generated)                                 ~94 M vectors
      the variants that are in neither of the two

Reading from three places at once is possible —it is enough to store
`(store, chunk, row)` in the table— but it leaves the old store's 14 TB
immobilised forever as a dependency of training, along with its 8.6 GB
inventory. This script merges them into **one**, with its own inventory, and
deletes the sources as it consumes them.

WHY THE MERGE IS SEQUENTIAL, AND NOT A 12 TB RANDOM ACCESS
----------------------------------------------------------
Every inventory is **sorted alphabetically**, so if the output inventory is
walked in order, each sequence's position in any source grows too. The merge is
therefore a sequential read of each source and a sequential write of the output,
not a `seek` per vector. That is what makes it cost hours of I/O and not days.

And it is what allows **deleting as it goes**: once the output passes position
`p` of a source, that source's chunks below `p` will not be read again. The disk
peak disappears: the source is freed at the same rate the output grows.

THE DELETION IS IRREVERSIBLE, AND SO IT CARRIES THREE BRAKES
------------------------------------------------------------
The old store's 14 TB are four days of GPU. If a chunk were deleted before its
content were safe in the output, an interruption would leave a hole that only
recomputing fixes. The brakes:

  1. **Atomic writing.** Each output chunk is written to `.partial` and renamed
     when finished, so a truncated chunk never exists under its final name.
  2. **A safety delay.** A source's chunk is not deleted as soon as it is passed,
     but `--delay-chunks` chunks later (50 by default, some 48 GB). If the
     process dies, there are always sources left to resume the last chunks
     written.
  3. **Deletion optional and explicit.** Without `--delete` nothing is deleted:
     the whole merge can be rehearsed over a range with `--until`.

And the progress is saved to `progreso.json` after each chunk, so `--resume`
continues where it left off without re-reading what is already done.

SUBCOMMANDS
-----------
    inventory    builds the output inventory (the sorted union of what the
                 augmented table and the dataset ask for) and writes the list of
                 sequences that are in NO source, to hand to
                 `embed_fragments_prott5.py --sequence-list`
    merge        writes the output store, reading from the sources

    python consolidate_embeddings.py inventory \\
        --augmented data/augmented_w25_alelo_20261202_justo_repo \\
        --dataset data/embeddings_prott5_w25_deslizante_20261202/sequences.txt \\
        --source data/embeddings_prott5_w25_deslizante_repo_20261127 \\
        --source data/embeddings_prott5_w25_deslizante_20261202 \\
        --out data/embeddings_prott5_w25_alelo_20261202_consolidado

    python consolidate_embeddings.py merge \\
        --source data/embeddings_prott5_w25_deslizante_repo_20261127 \\
        --source data/embeddings_prott5_w25_deslizante_20261202 \\
        --source data/embeddings_prott5_w25_faltantes_20261202 \\
        --out data/embeddings_prott5_w25_alelo_20261202_consolidado \\
        --delete data/embeddings_prott5_w25_deslizante_repo_20261127 \\
        --delay-chunks 50
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

W = 25
DIM = 1024
WIDTH = W + 1  # the sequence and its newline


def _git_commit(repo: Path) -> str | None:
    try:
        h = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=20)
        if h.returncode:
            return None
        s = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                           capture_output=True, text=True, timeout=60)
        return h.stdout.strip() + ("-sucio" if s.stdout.strip() else "")
    except (OSError, subprocess.SubprocessError):
        return None


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def inventory_of(p: Path) -> np.ndarray:
    """The sequences of a `sequences.txt`, as a sorted `S25` array."""
    raw = np.memmap(p, mode="r", dtype=np.uint8).reshape(-1, WIDTH)
    seqs = np.ascontiguousarray(raw[:, :W]).view(f"S{W}").ravel()
    if not np.all(seqs[:-1] < seqs[1:]):
        raise SystemExit(f"ABORTED: {p} is not sorted and deduplicated")
    return seqs


class Source:
    """A source store: its inventory, its chunk size and what it holds.

    Availability is the key to everything: a vector can only be read if its
    chunk really exists on disk. The 27 Nov store was interrupted at 86 %, so
    its inventory promises 330.96 M sequences and serves only 285.3 M. Taking
    the inventory on trust without looking at the files is the mistake that
    would produce a `FileNotFoundError` halfway through a merge of hours.
    """

    def __init__(self, d: Path, whole_chunks: bool = False) -> None:
        self.dir = Path(d)
        self.whole_chunks = bool(whole_chunks)
        self.seqs = inventory_of(self.dir / "sequences.txt")
        self.chunks = {int(p.name[6:12]) for p in
                       self.dir.glob("chunk_*_residues.npy")}
        if not self.chunks:
            raise SystemExit(f"ABORTED: {self.dir} has no chunk left")
        # The size is read from the LOWEST chunk present, never from chunk 0:
        # with `--delete` the store is consumed from the beginning, so on a
        # `--resume` chunk 0 is long gone. Reading chunk 0 was the bug that
        # made the resume of 9 Dec abort after 310 source chunks deleted.
        lo, hi = min(self.chunks), max(self.chunks)
        c = self.dir / f"chunk_{lo:06d}_residues.npy"
        shape = np.load(c, mmap_mode="r").shape
        if shape[1:] != (W, DIM):
            raise SystemExit(f"ABORTED: {c} has shape {shape}, expected "
                             f"(n, {W}, {DIM})")
        size = int(shape[0])
        n = (len(self.seqs) + size - 1) // size
        if lo == hi and lo > 0 and hi >= n:
            # The only chunk left is the store's last one and it is short, so
            # its rows are not the size: solve the size from the inventory.
            rest = len(self.seqs) - size
            if rest <= 0 or rest % lo:
                raise SystemExit(f"ABORTED: {self.dir} has only chunk {lo} "
                                 f"left and its size cannot be deduced from "
                                 f"an inventory of {len(self.seqs):,}")
            size = rest // lo
            n = (len(self.seqs) + size - 1) // size
        if hi >= n:
            raise SystemExit(f"ABORTED: {self.dir} has chunk {hi} but its "
                             f"inventory of {len(self.seqs):,} in chunks of "
                             f"{size:,} only reaches chunk {n - 1}")
        self.size = size
        self.open: tuple[int, np.ndarray] | None = None
        self.deleted_up_to = -1

    def __repr__(self) -> str:
        return (f"<{self.dir.name}: {len(self.seqs):,} in inventory, "
                f"{len(self.chunks):,} chunks present, size {self.size:,}>")

    def positions(self, query: np.ndarray) -> np.ndarray:
        """Each sequence's position, or -1 if absent or its chunk is missing."""
        pos = np.searchsorted(self.seqs, query)
        beyond = pos >= len(self.seqs)
        pos[beyond] = 0
        absent = beyond | (self.seqs[pos] != query)
        pos = pos.astype(np.int64)
        pos[absent] = -1
        present = pos >= 0
        if present.any():
            ch = pos[present] // self.size
            on_disk = np.isin(ch, np.fromiter(self.chunks, dtype=np.int64,
                                              count=len(self.chunks)))
            idx = np.flatnonzero(present)
            pos[idx[~on_disk]] = -1
        return pos

    def read(self, pos: np.ndarray, dst: np.ndarray) -> None:
        """The vectors of `pos` (sorted) into `dst`, chunk by chunk.

        The rows are gathered from a memmap, which is the DEFAULT because it was
        measured to be the faster of the two on this pool. `--read-whole-chunks`
        reads each chunk whole into RAM instead, and the reasoning that looked
        obvious is written here because the measurement refuted it:

          in isolation, reading a chunk whole runs at 503 MB/s and gathering
          scattered rows through a memmap at 75 MB/s, so reading all of it
          should win as soon as a seventh of it is needed

        Measured end to end, whole chunks gave **33 s per output chunk and the
        memmap 28 s**. The premise was wrong: `data` is a **raidz1 of four
        spinning disks**, and the merge keeps three read streams and one write
        stream open at once. `zpool iostat` during the merge gives **32 MB/s
        reading and 26 MB/s writing**, a fifteenth of the isolated figure: the
        cost is the heads seeking between four places, not the access pattern,
        and reading more bytes per chunk only makes it worse.

        **The conclusion is about the merge, not about this function: 34 TB of
        mixed I/O on this pool is some 5 days, and no read strategy fixes it.**
        """
        ch = pos // self.size
        for c in np.unique(ch):
            where = np.flatnonzero(ch == c)
            if self.open is None or self.open[0] != int(c):
                a = np.load(self.dir / f"chunk_{int(c):06d}_residues.npy",
                            mmap_mode="r")
                self.open = (int(c), np.asarray(a) if self.whole_chunks else a)
            dst[where] = self.open[1][pos[where] % self.size]

    def free_up_to(self, pos: int, delay: int) -> list[Path]:
        """Deletes the chunks already passed, leaving `delay` of margin.

        Returns what was deleted, for the record. It does not delete the chunk
        that is open nor the `delay` before it: if the process dies, the last
        thing written can be resumed from the source.
        """
        limit = int(pos) // self.size - delay
        deleted = []
        while self.deleted_up_to < limit - 1:
            self.deleted_up_to += 1
            if self.deleted_up_to not in self.chunks:
                continue
            for suf in ("residues", "eos", "seq"):
                ext = "txt" if suf == "seq" else "npy"
                p = self.dir / f"chunk_{self.deleted_up_to:06d}_{suf}.{ext}"
                if p.exists():
                    p.unlink()
                    deleted.append(p)
            self.chunks.discard(self.deleted_up_to)
        return deleted


# ------------------------------------------------------------------- inventory
def cmd_inventory(a) -> int:
    import pyarrow.parquet as pq

    repo = Path(__file__).resolve().parents[4]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    # What training is going to ask for: the augmented table's sequences
    # (TRAIN's originals and their variants) plus the complete dataset's, which
    # is the only thing that brings VALIDATION and TEST, because the
    # augmentation is TRAIN only.
    asked = out / "sequences.txt.partial"
    seen = 0
    with asked.open("wb") as fh, subprocess.Popen(
            ["sort", "-u", "-S", "4G", "--parallel=4", "-T", str(out)],
            stdin=subprocess.PIPE, stdout=fh,
            env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}) as sorter:
        try:
            for f in sorted(Path(a.augmented).rglob("augmented.parquet")):
                pf = pq.ParquetFile(f)
                for b in pf.iter_batches(columns=["fragmento"],
                                         batch_size=2_000_000):
                    s = b.column(0).to_pylist()
                    seen += len(s)
                    sorter.stdin.write(("\n".join(s) + "\n").encode("ascii"))
                print(f"  {f.parent.name}: {seen:,} accumulated", flush=True)
            for line in Path(a.dataset).open("rb"):
                sorter.stdin.write(line)
                seen += 1
        except BaseException:
            sorter.kill()
            raise
        finally:
            sorter.stdin.close()
        if sorter.wait():
            raise SystemExit("ABORTED: the inventory sort failed")
    size = asked.stat().st_size
    if size % WIDTH:
        raise SystemExit("ABORTED: inventory with records of irregular width")
    n = size // WIDTH
    asked.replace(out / "sequences.txt")
    print(f"output inventory: {n:,} unique sequences out of {seen:,} read",
          flush=True)

    # What is missing from every source.
    seqs = inventory_of(out / "sequences.txt")
    sources = [Source(Path(d)) for d in a.source]
    for f in sources:
        print(f"  source {f!r}", flush=True)
    held = np.zeros(len(seqs), dtype=np.int8)
    share = {}
    for i, f in enumerate(sources, 1):
        free = held == 0
        pos = f.positions(seqs[free])
        present = pos >= 0
        idx = np.flatnonzero(free)[present]
        held[idx] = i
        share[f.dir.name] = int(present.sum())
        print(f"  {f.dir.name}: contributes {int(present.sum()):,}", flush=True)
    missing = np.flatnonzero(held == 0)
    p_missing = out / "faltantes.txt"
    with p_missing.open("wb") as fh:
        for i in range(0, len(missing), 1_000_000):
            piece = seqs[missing[i:i + 1_000_000]]
            fh.write(b"\n".join(piece) + b"\n")
    print(f"{len(missing):,} sequences missing "
          f"({100*len(missing)/len(seqs):.2f} %) -> {p_missing}", flush=True)
    bytes_missing = len(missing) * (W + 1) * DIM * 2
    bytes_out = len(seqs) * (W + 1) * DIM * 2
    man = {
        "generado_por": "data_pipeline/scripts/embeddings/primary_structure/"
                        "consolidate_embeddings.py inventory",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "aumento": str(a.augmented),
        "dataset": str(a.dataset),
        "fuentes": [str(d) for d in a.source],
        "secuencias_de_salida": int(len(seqs)),
        "aporta_cada_fuente": share,
        "faltantes": int(len(missing)),
        "bytes_estimados_faltantes": bytes_missing,
        "bytes_estimados_salida": bytes_out,
        "sha256_sequences": _sha256(out / "sequences.txt"),
        "sha256_faltantes": _sha256(p_missing),
        "nota": "faltantes.txt se pasa a embed_fragments_prott5.py "
                "--sequence-list; despues, 'fusionar' escribe la salida",
    }
    (out / "manifest_inventario.json").write_text(
        json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"to generate {bytes_missing/2**40:.2f} TiB; final output "
          f"{bytes_out/2**40:.2f} TiB", flush=True)
    return 0


# ----------------------------------------------------------------------- merge
def cmd_merge(a) -> int:
    repo = Path(__file__).resolve().parents[4]
    out = Path(a.out)
    seqs = inventory_of(out / "sequences.txt")
    sources = [Source(Path(d), a.read_whole_chunks) for d in a.source]
    deletable = {str(Path(d).resolve()) for d in (a.delete or [])}
    for f in sources:
        mark = " (will be deleted as it goes)" if str(f.dir.resolve()) in deletable else ""
        print(f"  source {f!r}{mark}", flush=True)
    if a.delay_chunks < 1:
        raise SystemExit("ABORTED: --delay-chunks must be >= 1; with no margin, "
                         "an interruption leaves an unrecoverable hole")
    if a.until and deletable:
        raise SystemExit("ABORTED: --until is for rehearsing the merge over a "
                         "range, and --delete destroys the sources. Together "
                         "they would delete data in a rehearsal that is not "
                         "going to finish.")

    p_prog = out / "progreso.json"
    done = 0
    if a.resume and p_prog.exists():
        done = int(json.loads(p_prog.read_text())["chunks_escritos"])
        print(f"resuming at chunk {done:,}", flush=True)

    n_chunks = (len(seqs) + a.chunk - 1) // a.chunk
    last = min(n_chunks, a.until) if a.until else n_chunks
    print(f"output: {len(seqs):,} sequences in {n_chunks:,} chunks of "
          f"{a.chunk:,}; writing from {done} to {last - 1}", flush=True)
    t0 = time.time()
    deleted_total = 0
    for c in range(done, last):
        start, end = c * a.chunk, min((c + 1) * a.chunk, len(seqs))
        block = seqs[start:end]
        res = np.empty((len(block), W, DIM), dtype=np.float16)
        filled = np.zeros(len(block), dtype=bool)
        for f in sources:
            pending = np.flatnonzero(~filled)
            if not len(pending):
                break
            pos = f.positions(block[pending])
            present = pos >= 0
            if not present.any():
                continue
            idx = pending[present]
            view = np.empty((int(present.sum()), W, DIM), dtype=np.float16)
            f.read(pos[present], view)
            res[idx] = view
            filled[idx] = True
            if str(f.dir.resolve()) in deletable:
                gone = f.free_up_to(int(pos[present].max()), a.delay_chunks)
                deleted_total += len(gone)
        if not filled.all():
            raise SystemExit(
                f"ABORTED at chunk {c}: {int((~filled).sum()):,} sequences that "
                f"no source holds (e.g. {block[~filled][0].decode()}). Generate "
                f"faltantes.txt before merging; nothing of this chunk has been "
                f"deleted.")
        # Atomic writing: a truncated chunk never exists under the good name.
        # It is written by descriptor and not by name, because `np.save` appends
        # `.npy` to any path that does not end in `.npy` and would leave the
        # temporary as `...npy.partial.npy`, which the rename would not find.
        p = out / f"chunk_{c:06d}_residues.npy"
        tmp = p.with_suffix(".npy.partial")
        with tmp.open("wb") as fh:
            np.save(fh, res)
            fh.flush()
        tmp.replace(p)
        p_seq = out / f"chunk_{c:06d}_seq.txt"
        tmp = p_seq.with_suffix(".txt.partial")
        tmp.write_bytes(b"\n".join(block) + b"\n")
        tmp.replace(p_seq)
        p_prog.write_text(json.dumps({"chunks_escritos": c + 1,
                                      "secuencias": int(end),
                                      "borrados": deleted_total}))
        if (c + 1) % 20 == 0 or c + 1 == last:
            v = (end - done * a.chunk) / max(time.time() - t0, 1e-9)
            left = (len(seqs) - end) / max(v, 1e-9) / 3600
            print(f"  chunk {c:06d} | {end:,}/{len(seqs):,} | {v:,.0f} seq/s | "
                  f"{deleted_total:,} files deleted | {left:.1f} h left",
                  flush=True)

    man = {
        "generado_por": "data_pipeline/scripts/embeddings/primary_structure/"
                        "consolidate_embeddings.py merge",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "fuentes": [str(d) for d in a.source],
        "borradas_a_medida": sorted(deletable),
        "retardo_chunks": a.delay_chunks,
        "lectura": "chunk completo cacheado en RAM" if a.read_whole_chunks
                   else "filas recogidas desde memmap",
        "secuencias": int(len(seqs)),
        "chunks": int(last),
        "tam_chunk": int(a.chunk),
        "ficheros_borrados": deleted_total,
        "segundos": round(time.time() - t0, 1),
        "nota_eos": "la salida NO lleva chunk_*_eos.npy: el vector de </s> solo "
                    "servia para reconstruir el promedio historico, y esta "
                    "cadena no promedia (hallazgo Z)",
    }
    (out / "manifest_fusion.json").write_text(
        json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"DONE in {(time.time()-t0)/3600:.2f} h", flush=True)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    i = sub.add_parser("inventory")
    i.add_argument("--augmented", required=True, type=Path)
    i.add_argument("--dataset", required=True, type=Path,
                   help="sequences.txt of the complete dataset's store, which is "
                        "the only thing that brings VALIDATION and TEST")
    i.add_argument("--source", action="append", required=True, type=Path)
    i.add_argument("--out", required=True, type=Path)

    f = sub.add_parser("merge")
    f.add_argument("--source", action="append", required=True, type=Path,
                   help="in order of preference")
    f.add_argument("--out", required=True, type=Path)
    f.add_argument("--delete", action="append", default=None, type=Path,
                   help="sources deleted as they are consumed; without this "
                        "nothing is deleted")
    f.add_argument("--delay-chunks", type=int, default=50,
                   help="safety margin before deleting, in chunks of the source "
                        "(50 are some 48 GB)")
    f.add_argument("--chunk", type=int, default=20_000)
    f.add_argument("--until", type=int, default=0,
                   help="only the first N chunks, to rehearse")
    f.add_argument("--resume", action="store_true")
    f.add_argument("--read-whole-chunks", action="store_true",
                   help="read each source chunk whole into RAM instead of "
                        "gathering its rows from a memmap. Measured SLOWER on "
                        "this pool (33 s versus 28 s per output chunk); it is "
                        "kept to be able to repeat the comparison on a pool "
                        "where seeking is not the bottleneck")

    a = ap.parse_args()
    return cmd_inventory(a) if a.cmd == "inventory" else cmd_merge(a)


if __name__ == "__main__":
    sys.exit(main())

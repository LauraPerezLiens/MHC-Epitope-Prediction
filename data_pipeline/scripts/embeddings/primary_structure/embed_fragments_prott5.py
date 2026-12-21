#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
embed_fragments_prott5.py — ProtT5 PER RESIDUE over the fragments.

Note on naming: the output file names and the manifest keys stay as they are,
because they name data already written to disk.

WHAT CHANGES WITH RESPECT TO THE HISTORICAL PIPELINE
----------------------------------------------------
1. **There is no mean pooling.** The hidden state of EVERY residue is stored:
   `(N, w, 1024)` instead of `(N, 1024)`. Laura's decision of 25 Nov, and it is
   the right one because **from the per-residue vector any aggregate can be
   derived afterwards, and from the average nothing can be recovered**. It costs
   ~23x more disk and not one second more of GPU.

   The `</s>` token's vector is also stored separately, so the historical
   pipeline's average, which included it, can be reproduced too.

2. **Only the UNIQUE fragment is embedded.** 34 % of the rows repeat a sequence,
   because the same protein region is a decoy in several families. It is
   embedded once and training joins by sequence.

3. **No padding and no mask.** Every fragment of a configuration measures
   exactly `w`, so the batch is rectangular by construction: there are no
   padding positions to exclude, which was §6's source of error.

4. **The tokenizer is read from `spiece.model` itself.** `transformers` 5.x does
   not load ProtT5's SentencePiece (it mistakes it for a tiktoken and asks for
   `tiktoken`), and `sentencepiece` is in no environment on this server.
   ProtT5's vocabulary is 28 pieces and it is extracted from the model's file
   with a minimal protobuf reader: it is NOT hard-coded, it is read from the
   model, so it cannot drift from it. The 20 amino acids appear as `_A`, `_L`,
   ... because ProtT5's input comes with spaces between residues.

ON THE HISTORICAL EOS
---------------------
`prott5_v2.py:121` declared `pooling="float32 mean of final hidden states at
active positions including EOS"`, and it did indeed average over the whole
sequence, `</s>` included. For a window of 25 aa that is 1/26 of the vector,
3.8 % that is not a residue. Here it is kept separate, and whoever wants to
reproduce the historical average can put it back together.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    # two GPUs, one per process, leaving 2 and 3 free
    for g in 0 1; do
      CUDA_VISIBLE_DEVICES=$g $P -u \\
        data_pipeline/scripts/embeddings/primary_structure/embed_fragments_prott5.py \\
        --fragments data/fragments_w21 --out data/embeddings_prott5_w21 \\
        --shard $g --shards 2 &
    done; wait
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
import pandas as pd

MODEL = "model/prott5/94a6abc029ae13029317b140b7424e012bf8dfbf"
DIM = 1024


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


def read_vocabulary(spiece: Path) -> dict[str, int]:
    """Extracts {piece: id} from `spiece.model` with a minimal protobuf reader.

    The file is a `ModelProto`: repeated field 1 `pieces`, and each
    `SentencePiece` has its text in its field 1. The id is the order of
    appearance. The word-start marker U+2581 is stripped so the key is the amino
    acid's letter.
    """
    d = spiece.read_bytes()

    def vi(b: bytes, i: int) -> tuple[int, int]:
        r = s = 0
        while True:
            x = b[i]
            i += 1
            r |= (x & 0x7F) << s
            s += 7
            if not x & 0x80:
                return r, i

    pieces: list[str] = []
    i = 0
    while i < len(d):
        tag, i = vi(d, i)
        field, wt = tag >> 3, tag & 7
        if wt == 2:
            n, i = vi(d, i)
            sub = d[i:i + n]
            i += n
            if field == 1:
                j, text = 0, None
                while j < len(sub):
                    t2, j = vi(sub, j)
                    f2, w2 = t2 >> 3, t2 & 7
                    if w2 == 2:
                        m, j = vi(sub, j)
                        v = sub[j:j + m]
                        j += m
                        if f2 == 1:
                            text = v.decode("utf-8")
                    elif w2 == 5:
                        j += 4
                    elif w2 == 0:
                        _, j = vi(sub, j)
                    else:
                        break
                if text:
                    pieces.append(text)
        elif wt == 0:
            _, i = vi(d, i)
        elif wt == 5:
            i += 4
        else:
            break
    vocab = {(p[1:] if p.startswith("▁") else p): k for k, p in enumerate(pieces)}
    absent = [a for a in "ACDEFGHIKLMNPQRSTVWY" if a not in vocab]
    if absent:
        raise SystemExit(f"ABORTED: the vocabulary does not carry {absent}")
    for special in ("</s>", "<unk>", "<pad>"):
        if special not in vocab:
            raise SystemExit(f"ABORTED: the special token {special} is missing")
    return vocab


def unique_fragments(frag_dir: Path) -> tuple[list[str], int]:
    """Unique sequences, in a deterministic order, and the window length."""
    seen: set[str] = set()
    w = None
    for f in sorted(frag_dir.rglob("fragments.parquet")):
        d = pd.read_parquet(f, columns=["fragmento", "ventana"])
        if len(d):
            v = int(d.ventana.iloc[0])
            if w is None:
                w = v
            elif w != v:
                raise SystemExit(f"ABORTED: different windows in the same "
                                 f"directory ({w} and {v})")
        seen.update(d.fragmento)
    bad = [s for s in list(seen)[:1000] if len(s) != w]
    if bad:
        raise SystemExit(f"ABORTED: fragments that do not measure {w}: {bad[:3]}")
    return sorted(seen), int(w)


def unique_augmented(directory: Path) -> tuple[list[str], int]:
    """Reads the sequences of a finished augmentation, originals included."""
    import pyarrow.parquet as pq

    manifest = json.loads((directory / "manifest.json").read_text())
    families = manifest["por_familia"]
    if not families:
        raise ValueError(f"Augmentation with no families: {directory}")
    seen: set[str] = set()
    total = 0
    for family in families:
        path = directory / family["familia"] / "augmented.parquet"
        parquet = pq.ParquetFile(path)
        if parquet.metadata.num_rows != family["filas_de_salida"]:
            raise ValueError(f"Incomplete Parquet: {path}")
        total += parquet.metadata.num_rows
        for batch in parquet.iter_batches(columns=["fragmento"]):
            seen.update(batch.column(0).to_pylist())
    if total != manifest["totales"]["filas_de_salida"] or not seen:
        raise ValueError(f"Incorrect augmentation count: {directory}")
    lengths = {len(s) for s in seen}
    if len(lengths) != 1 or 0 in lengths:
        raise ValueError(f"Incompatible window lengths: {lengths}")
    return sorted(seen), lengths.pop()


def main() -> int:
    ap = argparse.ArgumentParser()
    source = ap.add_mutually_exclusive_group(required=False)
    source.add_argument("--fragments", type=Path)
    source.add_argument("--augmented", type=Path,
                        help="augmentation directory with manifest.json")
    ap.add_argument("--sequence-list", type=Path,
                    help="inventory of fixed-width ASCII sequences, one per line, "
                         "already deduplicated and sorted; it is the source of "
                         "truth and makes --fragments and --augmented unnecessary")
    ap.add_argument("--window", type=int, default=25,
                    help="length of --sequence-list's sequences")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--model", type=Path, default=Path(MODEL))
    ap.add_argument("--batch", type=int, default=1024,
                    help="1024 is the measured optimum: ~520 frag/s and 6.2 GiB of VRAM")
    ap.add_argument("--chunk", type=int, default=20_000,
                    help="fragments per output file (~860 MB with w=21)")
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--shards", type=int, default=1)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    import torch
    from transformers import T5EncoderModel

    if not torch.cuda.is_available():
        print("ERROR: no CUDA", file=sys.stderr)
        return 2
    repo = Path(__file__).resolve().parents[4]
    args.out.mkdir(parents=True, exist_ok=True)

    vocab = read_vocabulary(args.model / "spiece.model")
    EOS, UNK = vocab["</s>"], vocab["<unk>"]

    if args.sequence_list is None and args.fragments is None and args.augmented is None:
        ap.error("a source of sequences is needed: --sequence-list, "
                 "--fragments or --augmented")
    if args.sequence_list is not None:
        if args.window < 1:
            ap.error("--sequence-list requires a positive window")
        w = args.window
        size = args.sequence_list.stat().st_size
        if not size or size % (w + 1):
            ap.error("empty inventory, or with an incorrect record length")
        seqs = np.memmap(args.sequence_list, mode="r", dtype=f"S{w + 1}")
    elif args.augmented is not None:
        seqs, w = unique_augmented(args.augmented)
    else:
        seqs, w = unique_fragments(args.fragments)
    print(f"[shard {args.shard}/{args.shards}] {len(seqs):,} unique fragments, w={w}",
          flush=True)

    # The global index, written once by shard 0: it is the contract that lets
    # training join fragment -> (chunk, row).
    idx_p = args.out / "index.parquet"
    if args.shard == 0 and (args.force or not idx_p.exists()):
        import pyarrow as pa
        import pyarrow.parquet as pq

        tmp = idx_p.with_suffix(".parquet.partial")
        schema = pa.schema([("fragmento", pa.string()), ("chunk", pa.int64()),
                            ("fila", pa.int64())])
        with pq.ParquetWriter(tmp, schema, compression="zstd") as writer:
            for start in range(0, len(seqs), 250_000):
                end = min(start + 250_000, len(seqs))
                positions = np.arange(start, end)
                block = seqs[start:end]
                if args.sequence_list is not None:
                    block = [s[:-1].decode("ascii") for s in block]
                writer.write_table(pa.Table.from_arrays(
                    [pa.array(block), pa.array(positions // args.chunk),
                     pa.array(positions % args.chunk)], schema=schema))
        tmp.replace(idx_p)
        print(f"  index written: {idx_p}", flush=True)

    mdl = T5EncoderModel.from_pretrained(args.model, dtype=torch.float16).cuda().eval()

    n_chunks = (len(seqs) + args.chunk - 1) // args.chunk
    mine = [c for c in range(n_chunks) if c % args.shards == args.shard]
    print(f"  total chunks {n_chunks}, of this shard {len(mine)}", flush=True)

    total_shard = sum(min(args.chunk, len(seqs) - c * args.chunk) for c in mine)
    already = 0
    t0 = time.time()
    done = 0
    for c in mine:
        r_p = args.out / f"chunk_{c:06d}_residues.npy"
        e_p = args.out / f"chunk_{c:06d}_eos.npy"
        s_p = args.out / f"chunk_{c:06d}_seq.txt"
        if r_p.exists() and e_p.exists() and s_p.exists() and not args.force:
            already += min(args.chunk, len(seqs) - c * args.chunk)
            print(f"  [skip ] chunk {c:06d}", flush=True)
            continue
        block = seqs[c * args.chunk:(c + 1) * args.chunk]
        if args.sequence_list is not None:
            block = [s[:-1].decode("ascii") for s in block]
        res = np.empty((len(block), w, DIM), dtype=np.float16)
        eos = np.empty((len(block), DIM), dtype=np.float16)
        with torch.no_grad():
            for i in range(0, len(block), args.batch):
                b = block[i:i + args.batch]
                ids = torch.tensor(
                    [[vocab.get(ch, UNK) for ch in s] + [EOS] for s in b],
                    dtype=torch.long, device="cuda")
                if int((ids == UNK).sum()):
                    raise SystemExit("ABORTED: amino acid outside the vocabulary")
                out = mdl(input_ids=ids,
                          attention_mask=torch.ones_like(ids)).last_hidden_state
                # out[:, :w] are the residues; out[:, w] is `</s>`.
                res[i:i + len(b)] = out[:, :w].cpu().numpy()
                eos[i:i + len(b)] = out[:, w].cpu().numpy()
        if not np.isfinite(res).all():
            raise SystemExit(f"ABORTED: non-finite values in chunk {c}")
        np.save(r_p, res)
        np.save(e_p, eos)
        s_p.write_text("\n".join(block))
        done += len(block)
        rate = done / (time.time() - t0)
        left = (total_shard - already - done) / rate if rate else 0
        print(f"  chunk {c:06d}: {len(block):,} frag | {rate:,.0f} frag/s | "
              f"~{left/60:,.0f} min left", flush=True)

    man_p = args.out / f"manifest_shard{args.shard}.json"
    man_p.write_text(json.dumps({
        "generado_por": "data_pipeline/scripts/embeddings/primary_structure/"
                        "embed_fragments_prott5.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit_git": _git_commit(repo),
        "fragmentos": str(args.fragments or args.augmented),
        "entrada_aumentada": args.augmented is not None,
        "modelo": str(args.model),
        "ventana": w,
        "dim": DIM,
        "fragmentos_unicos": len(seqs),
        "chunk": args.chunk,
        "batch": args.batch,
        "shard": args.shard, "shards": args.shards,
        "chunks_de_este_shard": mine,
        "fragmentos_escritos_ahora": done,
        "pooling": "ninguno: se guarda el estado oculto por residuo, (N, w, 1024) fp16",
        "eos": "guardado aparte en chunk_*_eos.npy, (N, 1024) fp16, para poder "
               "reproducir el promedio del pipeline historico, que lo incluia",
        "tokenizacion": "vocabulario leido de spiece.model; un token por residuo "
                        "mas </s> al final; sin padding porque todos los "
                        "fragmentos miden w",
        "vocab_aminoacidos": {a: vocab[a] for a in "ACDEFGHIKLMNPQRSTVWY"},
    }, indent=2, ensure_ascii=False))
    print(f"\n[shard {args.shard}] {done:,} fragments in "
          f"{(time.time()-t0)/60:.1f} min\nManifest: {man_p}\nDONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
embed_structure_secondarybert.py — SecondaryBERT PER RESIDUE over the fragments.

Note on naming: the index column names (`secondary_structure`, `chunk`, `fila`)
and the manifest keys stay in Spanish, because they name data written to disk
and read back by `fragment_dataset.py`.

WHAT FOR
--------
The loader's secondary-structure arm uses **3 one-hot channels** of C/H/E.
Laura's request of 25 Nov: that SecondaryBERT without mean pooling be
**another arm**, besides the one-hot. She is right, and it is worth saying
precisely what each one compares, because they are not the same thing.

> **The per-residue one-hot already contains ALL the information SecondaryBERT
> receives.** Its input is exactly the C/H/E string, and 3 one-hot channels
> encode it without loss. SecondaryBERT cannot, therefore, add information:
> only a **learned recoding**. This was NOT the case in the historical
> pipeline, where both went averaged and averaging the one-hot leaves only 3
> numbers — the C/H/E fractions — which does destroy almost everything.
>
> **And that is why this arm is the one that properly closes the line of
> §0.5.6.** The one-hot arm can be objected to on the grounds that 3 channels
> over 21,507 features drown, so a null result would be about scale and not
> about content. SecondaryBERT gives `w x 768` = 16,128 features, of the same
> order as ProtT5's 21,504: it matches the weight of the two modalities in the
> input and removes the objection.

DEDUPLICATE BY THE Q3 STRING, NOT BY THE FRAGMENT
-------------------------------------------------
Many different sequences share a structure: **257,691 unique Q3 strings for
2,210,409 unique fragments in w21**, 11.7 %. Since the model's input is only the
Q3 string, it is embedded once per string and joined by it. That is **8.3 GB
instead of 71.3** in w21, and 16.6 instead of 74.3 in w25.

In passing, the number says something about the data: 8.6 fragments per
structure string means Q3 is a very coarse description of the window.

THE HISTORICAL AVERAGE IS REPRODUCED EXACTLY
--------------------------------------------
`generate_secondary_bert_embeddings.py:253` does
`last_hidden_state[:, 1:-1, :].mean(dim=1)`: an average over the residues
**excluding `[CLS]` and `[SEP]`**. **This corrects §7.1, which claimed the
historical extraction used `[CLS]` of the last layer.** It did not. The
practical consequence is a good one: unlike ProtT5 — where the historical code
included the EOS in the average and that is why it cannot be reproduced from
the residues alone — here averaging the per-residue tensor gives the historical
vector with no approximation. `[CLS]` is stored separately anyway, just in case.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    # on CPU, so as not to take a third GPU while training uses two
    $P -u data_pipeline/scripts/embeddings/secondary_structure/\\
embed_structure_secondarybert.py \\
        --fragments data/fragments_w21_ss --out data/embeddings_sbert_w21 \\
        --device cpu --threads 24
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

MODEL = Path("model/secondary_bert")
DIM = 768
# The ids are fixed by the checkpoint's tokenizer; they are verified against
# tokenizer.json before being used, not taken on trust.
CLS_ID, SEP_ID = 2, 3
Q3_ID = {"C": 5, "H": 6, "E": 7}


def _git_commit(repo: Path) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        h = r.stdout.strip()
        if not h:
            return None
        # §19 asks for the commit AND the state of the repository: returning the
        # bare hash with a modified tree points at code that is not the code
        # that ran, and whoever reproduces from that commit will not see the
        # changes.
        s = subprocess.run(["git", "-C", str(repo), "status", "--porcelain",
                            "--untracked-files=no"],
                           capture_output=True, text=True, timeout=10)
        return h + ("-sucio" if s.stdout.strip() else "")
    except Exception:
        return None


def verify_vocabulary(model_dir: Path) -> None:
    """That the hard-coded ids match the checkpoint's tokenizer."""
    tk = json.loads((model_dir / "tokenizer.json").read_text())
    v = tk["model"]["vocab"]
    expected = {"[CLS]": CLS_ID, "[SEP]": SEP_ID, **Q3_ID}
    bad = {k: (v.get(k), i) for k, i in expected.items() if v.get(k) != i}
    if bad:
        raise SystemExit(f"ABORTED: the tokenizer does not match: {bad}")
    print(f"  vocabulary verified against tokenizer.json: {expected}")


def unique_strings(frag_dir: Path) -> tuple[list[str], int, dict]:
    """Unique Q3 strings of the fragments with structure, and the window."""
    seen: set[str] = set()
    w = None
    rows = with_ss = 0
    frags: set[str] = set()
    for f in sorted(frag_dir.rglob("fragments_ss.parquet")):
        d = pd.read_parquet(f, columns=["fragmento", "secondary_structure",
                                        "ss_status", "ventana"])
        if len(d):
            v = int(d.ventana.iloc[0])
            if w is None:
                w = v
            elif w != v:
                raise SystemExit(f"ABORTED: different windows ({w} and {v})")
        rows += len(d)
        d = d[d.ss_status == "ok"]
        with_ss += len(d)
        seen.update(d.secondary_structure)
        frags.update(d.fragmento)
    bad = [s for s in list(seen)[:2000] if len(s) != w or set(s) - set("CHE")]
    if bad:
        raise SystemExit(f"ABORTED: invalid Q3 strings: {bad[:3]}")
    stats = {"filas": rows, "filas_con_ss": with_ss,
             "fragmentos_unicos": len(frags), "cadenas_q3_unicas": len(seen)}
    return sorted(seen), int(w), stats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fragments", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--model", type=Path, default=MODEL)
    ap.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    ap.add_argument("--threads", type=int, default=0,
                    help="torch threads on CPU; 0 leaves the default value")
    ap.add_argument("--batch", type=int, default=1024)
    ap.add_argument("--chunk", type=int, default=20_000)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    import torch
    from transformers import BertModel

    repo = Path(__file__).resolve().parents[4]
    args.out.mkdir(parents=True, exist_ok=True)
    if args.device == "cuda" and not torch.cuda.is_available():
        print("ERROR: no CUDA", file=sys.stderr)
        return 2
    if args.threads:
        torch.set_num_threads(args.threads)
    print(f"device {args.device} | torch threads {torch.get_num_threads()}",
          flush=True)

    verify_vocabulary(args.model)
    seqs, w, stats = unique_strings(args.fragments)
    if 2 + w > 30:
        raise SystemExit(f"ABORTED: {2+w} tokens and max_position_embeddings=30")
    print(f"  rows {stats['filas']:,} | with structure {stats['filas_con_ss']:,} | "
          f"unique fragments {stats['fragmentos_unicos']:,} | "
          f"unique Q3 strings {len(seqs):,} "
          f"({100*len(seqs)/stats['fragmentos_unicos']:.1f} %) | w={w}", flush=True)

    # The index is keyed by the Q3 STRING, not by the fragment: it is the
    # loader's join key.
    idx_p = args.out / "index.parquet"
    if args.force or not idx_p.exists():
        pd.DataFrame({
            "secondary_structure": seqs,
            "chunk": [i // args.chunk for i in range(len(seqs))],
            "fila": [i % args.chunk for i in range(len(seqs))],
        }).to_parquet(idx_p, index=False, compression="zstd")
        print(f"  index written: {idx_p}", flush=True)

    mdl = BertModel.from_pretrained(args.model).to(args.device).eval()
    npar = sum(p.numel() for p in mdl.parameters())
    print(f"  model loaded: {npar:,} parameters", flush=True)

    n_chunks = (len(seqs) + args.chunk - 1) // args.chunk
    t0 = time.time()
    done = 0
    for c in range(n_chunks):
        r_p = args.out / f"chunk_{c:06d}_residues.npy"
        l_p = args.out / f"chunk_{c:06d}_cls.npy"
        s_p = args.out / f"chunk_{c:06d}_seq.txt"
        if r_p.exists() and l_p.exists() and s_p.exists() and not args.force:
            print(f"  [skip] chunk {c:06d}", flush=True)
            continue
        block = seqs[c * args.chunk:(c + 1) * args.chunk]
        res = np.empty((len(block), w, DIM), dtype=np.float16)
        cls = np.empty((len(block), DIM), dtype=np.float16)
        with torch.no_grad():
            for i in range(0, len(block), args.batch):
                b = block[i:i + args.batch]
                ids = torch.tensor(
                    [[CLS_ID] + [Q3_ID[ch] for ch in s] + [SEP_ID] for s in b],
                    dtype=torch.long, device=args.device)
                out = mdl(input_ids=ids,
                          attention_mask=torch.ones_like(ids)).last_hidden_state
                # out[:, 0] is [CLS]; out[:, 1:1+w] are the residues; the last
                # one is [SEP]. The average of out[:, 1:-1] reproduces exactly
                # the vector of the historical pipeline.
                res[i:i + len(b)] = out[:, 1:1 + w].cpu().numpy()
                cls[i:i + len(b)] = out[:, 0].cpu().numpy()
        if not np.isfinite(res).all():
            raise SystemExit(f"ABORTED: non-finite values in chunk {c}")
        np.save(r_p, res)
        np.save(l_p, cls)
        s_p.write_text("\n".join(block))
        done += len(block)
        rate = done / (time.time() - t0)
        print(f"  chunk {c:06d}: {len(block):,} strings | {rate:,.0f} str/s | "
              f"~{(len(seqs)-done)/rate/60:,.1f} min left", flush=True)

    man_p = args.out / "manifest.json"
    man_p.write_text(json.dumps({
        "generado_por": "data_pipeline/scripts/embeddings/secondary_structure/"
                        "embed_structure_secondarybert.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit_git": _git_commit(repo),
        "fragmentos": str(args.fragments),
        "modelo": str(args.model),
        "parametros": npar,
        "ventana": w, "dim": DIM,
        "clave_del_indice": "secondary_structure (la cadena Q3), NO el fragmento",
        "motivo": ("la entrada del modelo es solo la cadena Q3, asi que se embebe "
                   "una vez por cadena: 257.691 unicas para 2.210.409 fragmentos "
                   "en w21, el 11,7 %"),
        **stats,
        "chunk": args.chunk, "batch": args.batch, "device": args.device,
        "pooling": "ninguno: estado oculto por residuo, (N, w, 768) fp16",
        "cls": ("guardado aparte en chunk_*_cls.npy. OJO: la extraccion "
                "historica NO usaba [CLS] —§7.1 lo afirmaba y es falso—, sino "
                "last_hidden_state[:, 1:-1, :].mean(dim=1), es decir promedio "
                "sobre los residuos excluyendo [CLS] y [SEP]. Ese promedio se "
                "reproduce exactamente desde este tensor por residuo"),
        "limitacion_informativa": (
            "el one-hot por residuo de C/H/E ya contiene toda la informacion que "
            "este modelo recibe; lo que este brazo mide es si una recodificacion "
            "preentrenada ayuda, no si aporta informacion nueva"),
        "segundos": round(time.time() - t0, 1),
    }, indent=2, ensure_ascii=False))
    print(f"\n{done:,} strings in {(time.time()-t0)/60:.1f} min\n"
          f"Manifest: {man_p}\nDONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

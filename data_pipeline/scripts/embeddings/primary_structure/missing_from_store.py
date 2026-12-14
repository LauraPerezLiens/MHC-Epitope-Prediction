#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
missing_from_store.py — Which of these sequences are NOT yet in the embedding
store.

WHY IT EXISTS
-------------
The consolidated store holds 332,389,002 vectors in 16,620 chunks and its index
was deleted when the three sources were merged on 12 Dec 2026. Rebuilding an
index of all of them would cost either 8.3 GB resident (a sorted S25 array) or a
pass writing it to disk, and it is not what is needed: the question is always the
other way round — a few hundred thousand CANDIDATE sequences, and which of them
already have a vector.

So the direction is inverted: the candidate set, which is small, is held in
memory, and the store's `chunk_*_seq.txt` are streamed once, striking off the
ones that appear. That is ~8.6 GB of sequential reading and a few hundred MB of
memory, instead of indexing 332 million.

It answers EXACTLY, not by hashing: a false "already there" would silently leave
a fragment with no vector, and nothing downstream would report it — the training
loader joins by sequence and the row would simply vanish.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/embeddings/primary_structure/missing_from_store.py \\
        --candidates /ruta/candidatas.txt \\
        --store data/embeddings_prott5_w25_alelo_20261202_consolidado \\
        --out /ruta/faltan.txt
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", required=True, type=Path,
                    help="one sequence per line")
    ap.add_argument("--store", required=True, type=Path, nargs="+",
                    help="directory with chunk_*_seq.txt")
    ap.add_argument("--out", required=True, type=Path,
                    help="the candidates with no vector, one per line")
    ap.add_argument("--report", type=Path, default=None)
    a = ap.parse_args()

    cand = {ln.strip() for ln in a.candidates.read_text().splitlines() if ln.strip()}
    if not cand:
        print("ABORTA: la lista de candidatas esta vacia")
        return 2
    print(f"candidatas: {len(cand):,}")

    # Several stores are allowed, and from 14 Dec there are two: the
    # consolidated one plus the one the new sequences went into. A sequence is
    # already embedded if ANY store holds it, so all of them are struck off.
    seqs = [f for d in a.store for f in sorted(d.glob("chunk_*_seq.txt"))]
    if not seqs:
        print(f"ABORTA: no hay chunk_*_seq.txt en "
              f"{', '.join(str(d) for d in a.store)}")
        return 2
    print(f"chunks del almacen: {len(seqs):,}")

    found: set[str] = set()
    lineas = 0
    for i, f in enumerate(seqs, start=1):
        with f.open() as fh:
            for ln in fh:
                lineas += 1
                s = ln.strip()
                if s in cand:
                    found.add(s)
        if i % 1000 == 0 or i == len(seqs):
            print(f"  {i}/{len(seqs)} chunks | {lineas:,} secuencias leidas | "
                  f"encontradas {len(found):,}/{len(cand):,}", flush=True)
        if len(found) == len(cand):
            print("  todas las candidatas encontradas: no hace falta seguir")
            break

    falta = sorted(cand - found)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text("\n".join(falta) + ("\n" if falta else ""))
    print(f"\nya en el almacen : {len(found):,}")
    print(f"HAY QUE EMBEBER  : {len(falta):,}")
    print(f"salida           : {a.out}")

    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(json.dumps({
            "fecha_utc": datetime.now(timezone.utc).isoformat(),
            "candidatas": len(cand),
            "almacen": [str(d) for d in a.store],
            "chunks_leidos": i,
            "secuencias_leidas": lineas,
            "ya_en_el_almacen": len(found),
            "a_embeber": len(falta),
            "salida": str(a.out),
        }, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

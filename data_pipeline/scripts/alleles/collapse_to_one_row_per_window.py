#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
collapse_to_one_row_per_window.py — one row per window, keeping the allele columns.

WHY IT EXISTS
-------------
`attach_allele_pseudosequence.py` writes **one row per (window, allele)**: a
window whose epitope IEDB annotates for three alleles of the family occupies
three rows, with the same sequence and the same label, and only the `alelo`
column differing. That is what an arm that writes the allele as a 458-wide
one-hot or as its 34-position groove needs.

It is NOT what an arm that writes the allele as its **family** needs. There the
eleven columns are already determined by the family, so those three rows are the
**same example counted three times**: same vector, same label, same one-hot.
Training on them weights the promiscuous windows by how many alleles happen to
present them, which is exactly the defect of finding AB (44 % of the centred
method's positives were the same window repeated once per allele) coming back in
another shape. Measured here: 4,489,279 rows of 58,002,669, all of them
positive, and prevalence 18.20 % instead of the windows' 11.34 %.

So this collapses the table back to one row per window. The allele columns are
KEPT as they are -- `alelos` already lists every annotated allele separated by
`;`, and `n_alelos` counts them -- so nothing is lost and the allele arms can
still be built from the per-allele table, which is not touched.

WHICH ROW SURVIVES
------------------
The first in the file's order, which for a positive window is the first allele
of `alelos`. For the family arm the choice is immaterial (every row of a window
carries the same family), and for anything else the per-allele table is the one
to use.

THE OUTPUT FILE IS NAMED DIFFERENTLY ON PURPOSE (15 Dec 2026)
--------------------------------------------------------------
The input is `windows_alelo.parquet` and the output is
`windows_una_por_ventana.parquet`. Until 15 Dec both carried the same name, and
since the collapse keeps the schema untouched the two tables were
indistinguishable by anything but their row count -- which is precisely what
distinguishes them, and the one thing a column listing does not show. Two files
with the same name, the same columns and a different granularity is a trap:
pointing a run at the wrong directory would train on 58,002,669 rows at 18.20 %
prevalence instead of 53,509,748 at 11.34 %, and nothing would fail.

The consumers (`allele_dataset.py`, `build_splits.py`, `augment_blosum62.py`)
accept BOTH names, so a directory written before the rename still works.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/alleles/collapse_to_one_row_per_window.py \\
        --in  data/fragments_w25_coord_20261214_alelo \\
        --out data/fragments_w25_coord_20261214_ventana
"""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

KEY = ["accession", "fragmento"]

# The input's name, and the output's: deliberately different. See the docstring.
IN_NAME = "windows_alelo.parquet"
OUT_NAME = "windows_una_por_ventana.parquet"


def git_commit() -> str:
    try:
        h = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                           text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"],
                               capture_output=True, text=True,
                               check=True).stdout.strip()
        return h + ("-sucio" if dirty else "")
    except Exception:
        return "desconocido"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--batch", type=int, default=2_000_000)
    a = ap.parse_args()

    files = sorted(a.src.rglob(IN_NAME))
    if not files:
        print(f"ABORTA: no hay {IN_NAME} bajo {a.src}")
        return 2

    per_family, tot_in, tot_out, tot_pos = [], 0, 0, 0
    for path in files:
        rel = path.relative_to(a.src)
        dst = a.out / rel.parent / OUT_NAME
        dst.parent.mkdir(parents=True, exist_ok=True)
        pf = pq.ParquetFile(path)
        writer = None
        # The file is written window by window in order, so a window's rows are
        # consecutive; but nothing in the format guarantees it, so the survivor
        # is chosen on the key itself rather than on adjacency. `carry` holds the
        # keys seen in earlier batches, as the 25-byte sequence and the
        # accession joined -- 53 M of those is ~2 GB in the worst case, and per
        # family it is a fraction of that.
        seen: set[bytes] = set()
        n_in = n_out = n_pos = 0
        fam = None
        for b in pf.iter_batches(batch_size=a.batch):
            d = b.to_pydict()
            fam = fam or d["familia"][0]
            n_in += b.num_rows
            keep = np.zeros(b.num_rows, dtype=bool)
            acc, frag = d["accession"], d["fragmento"]
            for i in range(b.num_rows):
                k = (acc[i] + "\x00" + frag[i]).encode()
                if k not in seen:
                    seen.add(k)
                    keep[i] = True
            sub = b.filter(pa.array(keep))
            n_out += sub.num_rows
            n_pos += int(np.asarray(sub.column("label")).sum())
            if writer is None:
                writer = pq.ParquetWriter(dst, sub.schema, compression="zstd")
            writer.write_table(pa.Table.from_batches([sub]))
        if writer is not None:
            writer.close()
        print(f"  {fam:8s}: {n_in:,} rows -> {n_out:,} windows | "
              f"positive {n_pos:,} ({100 * n_pos / max(n_out, 1):.2f} %)",
              flush=True)
        per_family.append({"familia": fam, "filas_de_entrada": n_in,
                           "ventanas": n_out, "positivas": n_pos})
        tot_in += n_in
        tot_out += n_out
        tot_pos += n_pos

    print(f"\nTOTAL {tot_in:,} rows -> {tot_out:,} windows | "
          f"positive {tot_pos:,} | prevalence "
          f"{100 * tot_pos / max(tot_out, 1):.2f} %")

    (a.out / "manifest.json").write_text(json.dumps({
        "generado_por": "data_pipeline/scripts/alleles/"
                        "collapse_to_one_row_per_window.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": git_commit(),
        "entrada": str(a.src),
        "forma": "una fila por ventana; el alelo superviviente es el primero "
                 "del fichero, y `alelos` conserva la lista completa",
        "para_que": "el brazo que escribe el alelo como su FAMILIA (11 "
                    "columnas): con una fila por (ventana, alelo) esas filas "
                    "serian el mismo ejemplo contado varias veces",
        "totales": {"filas_de_entrada": tot_in, "ventanas": tot_out,
                    "positivas": tot_pos,
                    "prevalencia_pct": round(100 * tot_pos / max(tot_out, 1), 4)},
        "por_familia": per_family,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Manifest: {a.out / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

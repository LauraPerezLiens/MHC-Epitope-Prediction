#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
mark_centered_subset.py — Marks which rows of the sliding variant are the centred one.

Note on naming: the columns it adds (`centrado`, `centrado_label`) and the
manifest keys and filename stay in Spanish, because they name data written to
disk and read back by the loader.

WHAT FOR
--------
The sliding variant **contains** the centred one, measured on 1 Dec 2026 over
the two outputs already cleaned of serotypes:

  - 2,467,563 of 2,477,109 centred fragments are in the sliding one (99.615 %)
  - **a centred positive that the sliding one calls a decoy: 0, in all 11
    families**
  - a centred decoy that the sliding one calls positive: 83,957
  - missing: 5,950 from proteins that each cleanup removed differently, and
    ~570 that are decoys of proteins **with no positive at all** (the centred
    generator sliced as background proteins whose epitope never got placed; the
    sliding one does not process them). 0.02 %, and debatable in themselves.

The zero of discrepant positives is the result that makes this possible: the
geometry fits, with no off-by-one and no trouble with the windows shifted at the
ends of the protein.

With this, the centred arm stops needing a data chain of its own and becomes **a
filter over the sliding one**, like the other arms of §0.16. And since
`augment_blosum62.py --method repo` is deterministic — one variant per position,
with the highest-scoring BLOSUM62 substitute — a fragment's variants are the
same sequences wherever it comes from, so the embeddings and the augmentation of
the sliding variant serve as they are.

THE TWO COLUMNS, AND WHY THERE ARE TWO
--------------------------------------
  `centrado`        the row is one of the centred generator's fragments
  `centrado_label`  the label the centred generator gave it; -1 if it is not one

The old label is kept **on purpose**. The two formulations do not label the same
way: the centred one excised epitopes by their coordinates in their own protein,
so a stretch that matches in sequence an epitope annotated in ANOTHER protein
stayed a decoy; the sliding one labels by sequence and catches it. That is
83,957 rows, 4.5 % of the centred decoys, concentrated in class I mouse (H2-K
31,255 and H2-D 24,700, 67 %), because there the epitopes are packed into a few
heavily mapped proteins.

My reading is that **the sliding one is right and those 83,957 were false
negatives** of the centred one, the same mechanism that §0.20.2 corrected at
source. But by keeping `centrado_label` the decision is not closed by the
format: the centred arm can be trained with one label or the other and the
difference measured, which is more than having the two chains separately
allowed.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/fragments/mark_centered_subset.py \\
        --windows data/fragments_w25_deslizante_20261201_sinserotipo \\
        --centered data/fragments_w25_centrado_20261201_sinserotipo
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq


def _git_commit(repo: Path) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        h = r.stdout.strip()
        if not h:
            return None
        s = subprocess.run(["git", "-C", str(repo), "status", "--porcelain",
                            "--untracked-files=no"],
                           capture_output=True, text=True, timeout=10)
        return h + ("-sucio" if s.stdout.strip() else "")
    except Exception:
        return None


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--windows", required=True, type=Path,
                    help="directory of the sliding variant (modified in place)")
    ap.add_argument("--centered", required=True, type=Path)
    ap.add_argument("--batch", type=int, default=500_000)
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]

    windows = sorted(args.windows.rglob("windows.parquet"))
    centered = sorted(args.centered.rglob("fragments.parquet"))
    if not windows or not centered:
        print("ERROR: windows.parquet or fragments.parquet missing",
              file=sys.stderr)
        return 2

    # The pairing is per file, that is per (species, class, family): the same
    # sequence can be positive in one family and a decoy in another, so a global
    # key would confuse families.
    by_rel = {f.parent.relative_to(args.centered): f for f in centered}

    cnt = {"filas": 0, "marcadas": 0, "centrados": 0, "centrados_hallados": 0,
           "etiqueta_igual": 0, "centrado_0_deslizante_1": 0,
           "centrado_1_deslizante_0": 0}
    per_family: dict[str, dict[str, int]] = {}
    written: list[Path] = []

    for wf in windows:
        rel = wf.parent.relative_to(args.windows)
        cf = by_rel.get(rel)
        if cf is None:
            print(f"  {rel}: no centred counterpart, everything marked False")
            keys: dict[str, int] = {}
        else:
            c = pd.read_parquet(cf, columns=["accession", "fragmento", "label"])
            keys = dict(zip(c.accession + "\t" + c.fragmento, c.label.astype(int)))
            cnt["centrados"] += len(c)

        tmp = wf.with_suffix(".parquet.tmp")
        pf = pq.ParquetFile(wf)
        writer = None
        found = 0
        for batch in pf.iter_batches(batch_size=args.batch):
            t = batch.to_pandas()
            k = t.accession + "\t" + t.fragmento
            cl = k.map(keys)
            t["centrado"] = cl.notna()
            t["centrado_label"] = cl.fillna(-1).astype("int8")
            n = int(t.centrado.sum())
            found += n
            cnt["filas"] += len(t)
            cnt["marcadas"] += n
            m = t[t.centrado]
            cnt["etiqueta_igual"] += int((m.label == m.centrado_label).sum())
            cnt["centrado_0_deslizante_1"] += int(((m.centrado_label == 0) &
                                                   (m.label == 1)).sum())
            cnt["centrado_1_deslizante_0"] += int(((m.centrado_label == 1) &
                                                   (m.label == 0)).sum())
            for fam, g in t.groupby("familia"):
                d = per_family.setdefault(fam, {"filas": 0, "centradas": 0,
                                                "discrepantes": 0})
                d["filas"] += len(g)
                d["centradas"] += int(g.centrado.sum())
                gm = g[g.centrado]
                d["discrepantes"] += int((gm.label != gm.centrado_label).sum())
            table = pa.Table.from_pandas(t, preserve_index=False)
            if writer is None:
                writer = pq.ParquetWriter(tmp, table.schema)
            writer.write_table(table)
        writer.close()
        tmp.replace(wf)
        written.append(wf)
        cnt["centrados_hallados"] += found
        print(f"  {rel}: {found:,} rows marked as centred")

    # A centred positive that the sliding one calls a decoy would be a geometry
    # failure, not a difference of criterion: it is checked, not assumed.
    if cnt["centrado_1_deslizante_0"]:
        print(f"\nERROR: {cnt['centrado_1_deslizante_0']:,} centred positives "
              f"appear as decoys in the sliding variant", file=sys.stderr)
        return 3

    print(f"\nrows of the sliding variant       : {cnt['filas']:,}")
    print(f"marked as centred                 : {cnt['marcadas']:,}"
          f"  ({cnt['marcadas']/cnt['filas']*100:.2f} %)")
    print(f"centred fragments on input        : {cnt['centrados']:,}")
    print(f"  found                           : {cnt['centrados_hallados']:,}"
          f"  ({cnt['centrados_hallados']/cnt['centrados']*100:.3f} %)")
    print(f"  missing                         : "
          f"{cnt['centrados']-cnt['centrados_hallados']:,}")
    print(f"identical label                   : {cnt['etiqueta_igual']:,}")
    print(f"  centred decoy -> positive       : {cnt['centrado_0_deslizante_1']:,}")
    print(f"  centred positive -> decoy       : {cnt['centrado_1_deslizante_0']:,}"
          f"   (must be 0)")

    man_p = args.windows / "manifest_centrado.json"
    man = {
        "generado_por": "data_pipeline/scripts/fragments/mark_centered_subset.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "deslizante": str(args.windows),
        "centrado": str(args.centered),
        "columnas_anadidas": {
            "centrado": "la fila es uno de los fragmentos del generador centrado",
            "centrado_label": "etiqueta que le puso el generador centrado; -1 si no",
        },
        "emparejamiento": "por (especie, clase, familia) y (accession, fragmento)",
        "conteos": cnt,
        "por_familia": per_family,
        "verificacion": "0 positivos centrados etiquetados como senuelo en la deslizante",
        "nota_etiquetas": ("las discrepancias van todas en la direccion senuelo -> "
                           "positivo: la centrada extirpaba epitopos por coordenadas "
                           "y se le quedaban como fondo tramos que coinciden en "
                           "secuencia con epitopos anotados en otras proteinas"),
        "sha256": {str(f.relative_to(args.windows)): _sha256(f) for f in written},
    }
    man_p.write_text(json.dumps(man, indent=2, ensure_ascii=False))
    print(f"\nManifest: {man_p}\nDONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

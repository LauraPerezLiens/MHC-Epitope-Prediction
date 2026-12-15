#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
attach_secondary_structure.py — Q3 secondary structure over the fragments.

Note on naming: the added column names (`secondary_structure`,
`ss_ocurrencias`, `ss_status`), the `ss_status` values and the manifest keys
stay as they are, because they name data written to disk and read by the
stages downstream.

THE DESIGN POINT THAT MATTERS
-----------------------------
The secondary structure is predicted over **the complete protein** and then
**cut** by the fragment's coordinates. It is NOT predicted over the isolated
fragment, and the difference is not minor: ProteinUnet needs context, and a
25-aa fragment taken out of its protein gives a different —and worse—
prediction than the same stretch predicted inside the protein. Cutting is also
free: **32,922 predictions instead of 53.5 million windows**.

That is what the historical pipeline already did and it is worth keeping:
`predict_secondary_structure.py` runs over the whole protein, with windows of
1,024 residues and 200 of overlap, averaging probabilities before assigning
states.

WHAT IS VERIFIED, AND IT IS NOT OPTIONAL
----------------------------------------
Cutting by coordinates is only valid if the stored sequence is the same one
those coordinates were computed over. So, for each fragment:

  1. The structure string and the protein's sequence are the same length.
  2. The stretch `[frag_inicio-1 : frag_fin]` of the protein is **identical** to
     the fragment. If it is not, the row is marked `sequence_mismatch` and is
     given NO structure: assigning it would misalign the structural datum with
     the sequence datum, which is a silent and serious error.

Checked when building: the 30,933 proteins with historical structure have a
sequence **identical** to ours, zero discrepancies.

The decoys carry no coordinates (`frag_inicio` empty), so they are located by
searching for the fragment as an exact substring of its protein. If it appears
more than once the first is used: the structure stretch may differ between
occurrences, and that is marked in `ss_ocurrencias`.

`ss_status` STATES
------------------
  `ok`                       structure assigned and verified
  `protein_not_found`        the protein has no computed structure
  `protein_non_canonical`    the protein carries B, U, X or Z: ProteinUnet
                             rejects it. 190 proteins, 0.16 % of the fragments.
                             Those rows are left without structure.
  `length_mismatch`          structure and sequence of different lengths
  `sequence_mismatch`        the protein's stretch is not the fragment
  `not_located`              a decoy that is not found in its protein

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/fragments/attach_secondary_structure.py \\
        --fragments data/fragments_w21 \\
        --structure data/secondary_structure_20261125/secondary_structure.parquet \\
        --out data/fragments_w21_ss
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

CANONICAL_AA = set("ACDEFGHIKLMNPQRSTVWY")
Q3 = set("CHE")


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


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def one_family(df: pd.DataFrame, seqs: dict[str, str], ss: dict[str, str],
               w: int) -> tuple[pd.DataFrame, Counter]:
    stats = Counter()
    out_ss: list[str | None] = []
    out_oc: list[int | None] = []
    out_st: list[str] = []

    for r in df.itertuples(index=False):
        acc = r.accession
        prot = seqs.get(acc)
        struct = ss.get(acc)
        if struct is None:
            # Tell "was not computed" apart from "cannot be computed".
            reason = ("protein_non_canonical"
                      if prot is not None and not set(prot) <= CANONICAL_AA
                      else "protein_not_found")
            out_ss.append(None); out_oc.append(None); out_st.append(reason)
            stats[reason] += 1
            continue
        if prot is None or len(prot) != len(struct):
            out_ss.append(None); out_oc.append(None); out_st.append("length_mismatch")
            stats["length_mismatch"] += 1
            continue

        if pd.notna(r.frag_inicio):
            a = int(r.frag_inicio) - 1
            b = int(r.frag_fin)
            oc = 1
        else:
            a = prot.find(r.fragmento)
            if a < 0:
                out_ss.append(None); out_oc.append(None); out_st.append("not_located")
                stats["not_located"] += 1
                continue
            b = a + w
            oc = prot.count(r.fragmento)

        if prot[a:b] != r.fragmento:
            out_ss.append(None); out_oc.append(None); out_st.append("sequence_mismatch")
            stats["sequence_mismatch"] += 1
            continue
        stretch = struct[a:b]
        if len(stretch) != w or not set(stretch) <= Q3:
            out_ss.append(None); out_oc.append(None); out_st.append("length_mismatch")
            stats["length_mismatch"] += 1
            continue
        out_ss.append(stretch); out_oc.append(oc); out_st.append("ok")
        stats["ok"] += 1

    df = df.copy()
    df["secondary_structure"] = out_ss
    df["ss_ocurrencias"] = out_oc
    df["ss_status"] = out_st
    return df, stats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fragments", required=True, type=Path)
    ap.add_argument("--structure", required=True, type=Path,
                    help="parquet with columns accession, secuencia, estructura")
    ap.add_argument("--proteins", type=Path,
                    default=Path("data/parent_proteins_20261125/parent_proteins.parquet"))
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--format", choices=("parquet", "csv", "both"), default="parquet",
                    help=("output format. Only Parquet by default, Laura's decision\n"
                          "of 27 Nov: the CSV is asked for explicitly when the columns\n"
                          "need inspecting by eye. The tables run to millions of rows\n"
                          "and their CSV can be two orders of magnitude larger."))
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]
    args.out.mkdir(parents=True, exist_ok=True)

    pt = pd.read_parquet(args.proteins)
    seqs = dict(zip(pt.accession, pt.secuencia))
    st = pd.read_parquet(args.structure)
    ss = dict(zip(st.accession, st.estructura))
    print(f"proteins: {len(seqs):,} | with structure: {len(ss):,} "
          f"({100*len(ss)/len(seqs):.2f} %)")

    man = {
        "generado_por": "data_pipeline/scripts/fragments/attach_secondary_structure.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit_git": _git_commit(repo),
        "fragmentos": str(args.fragments),
        "estructura": str(args.structure),
        "metodo": ("la estructura se predice sobre la proteina completa y se CORTA por "
                   "las coordenadas del fragmento; no se predice sobre el fragmento "
                   "aislado, que daria una prediccion distinta y peor por falta de "
                   "contexto"),
        "verificacion": ("para cada fila se comprueba que el tramo de la proteina es "
                         "identico al fragmento; si no, no se asigna estructura"),
        "familias": {},
    }
    tot: Counter = Counter()
    for f in sorted(args.fragments.rglob("fragments.parquet")):
        rel = f.relative_to(args.fragments).parent
        df = pd.read_parquet(f)
        w = int(df.ventana.iloc[0]) if len(df) else 0
        out, stats = one_family(df, seqs, ss, w)
        tot.update(stats)
        d = args.out / rel
        d.mkdir(parents=True, exist_ok=True)
        outputs = {}
        if args.format in ("parquet", "both"):
            p = d / "fragments_ss.parquet"
            out.to_parquet(p, index=False, compression="zstd")
            outputs[str(p)] = {"sha256": _sha256(p), "bytes": p.stat().st_size}
        if args.format in ("csv", "both"):
            p = d / "fragments_ss.csv"
            out.to_csv(p, index=False)
            outputs[str(p)] = {"sha256": _sha256(p), "bytes": p.stat().st_size}
        man["familias"][str(rel)] = {"filas": len(out), "ventana": w,
                                     "estados": dict(stats), "salidas": outputs}
        ok = stats.get("ok", 0)
        print(f"[{str(rel):22s}] {len(out):9,} rows | ok {ok:9,} "
              f"({100*ok/len(out) if len(out) else 0:6.2f} %) | "
              + " ".join(f"{k} {v:,}" for k, v in stats.items() if k != "ok"))

    n = sum(tot.values())
    man["estados_totales"] = dict(tot)
    man["cobertura_pct"] = round(100.0 * tot.get("ok", 0) / n, 4) if n else 0.0
    (args.out / "manifest.json").write_text(json.dumps(man, indent=2, ensure_ascii=False))
    print(f"\nTOTAL {n:,} rows | with structure {tot.get('ok',0):,} "
          f"({man['cobertura_pct']:.3f} %)")
    for k, v in sorted(tot.items(), key=lambda kv: -kv[1]):
        if k != "ok":
            print(f"  {k:24s} {v:9,}  ({100*v/n:.3f} %)")
    print(f"Manifest: {args.out/'manifest.json'}\nDONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

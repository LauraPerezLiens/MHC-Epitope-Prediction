#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
build_fragments.py — Fixed-length protein fragments, positives and decoys.

Note on naming: the output table's column names, the statistics keys and the
manifest keys stay in Spanish, because they name data written to disk and read
by the stages downstream.

THE DESIGN, AND WHERE IT COMES FROM
-----------------------------------
Decided by Laura on 25 Nov 2026, following Wert2021's method and not the
TFG/TFM line's:

  * **Positive**: a window of `w` aa **centred on the epitope**, one fragment
    per (family, allele, peptide). It is not a sliding window: the sliding one
    generates neighbours with 96 % overlap, which manufactures leakage and makes
    the same fragment positive and negative depending on which subpeptide is
    looked at.
  * **Decoy**: the parent protein with ALL its known epitopes excised, and the
    rest chopped into consecutive fragments of `w` aa **with no overlap**.
    Length-matched by construction, and from the same proteome, so the
    background is hard: the model cannot get it right by global composition nor
    by "this protein is one of those that have epitopes".

The prevalence is not chosen: it emerges from the proteins' length, just like
Wert2021's 2.67 %.

WERT'S SEVEN DEFECTS THAT ARE CORRECTED HERE
--------------------------------------------
His `peptides_extraction.py` has verified faults that this script avoids:

 1. **Empty windows at the N terminus.** If the epitope's centre is less than
    w/2 from the start, its start index goes negative and Python returns `''`.
    Here the window is **shifted inwards** (clamped) so it ALWAYS measures
    exactly `w`, and it is marked with `desplazada`.
 2. **Positives truncated at the C terminus**, for the same reason. Same fix:
    clamp.
 3. **Off-by-one when excising**: his `s2[:p1] + s2[p2+1:]` eats one residue too
    many. Here the cut is exact.
 4. **A tolerant Smith-Waterman**: it placed the epitope somewhere even when it
    was not literally in the protein. Here IEDB's coordinates are used and it
    **is verified** that the peptide really is there; if not, it is searched for
    as an exact substring; if that fails too, the row is discarded and counted.
 5. **Order-dependent deduplication**: if a window came out positive in one
    protein and negative in another, whichever was processed first won. Here
    **the positive always wins**, for having experimental evidence, and the
    number of collisions is recorded.
 6. **It skips the first protein** of the file on purpose (`if index == 0`).
    Here none is skipped.
 7. **The last chunk is discarded** without comment. Here it is discarded too,
    but because it measures less than `w` and the length has to stay fixed; and
    it is counted.

ALSO
----
  * The epitopes excised before chopping are **all of the family's**, of any
    allele. That is conservative on purpose: in a positive-unlabeled problem,
    turning into a negative a peptide that is an epitope of another allele of
    the same family would introduce false negatives.
  * The decoys come out **with no allele**. Pairing a decoy with an allele is a
    modelling decision, not a data-construction one: for a per-allele model they
    are paired downstream with the allele being trained.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    # Laura's configuration: 15 aa in class I, 20 in class II
    $P -u data_pipeline/scripts/fragments/build_fragments.py \\
        --clean data/data_raw_full_20261124_clean \\
        --proteins data/parent_proteins_20261125/parent_proteins.parquet \\
        --out data/fragments_15_20 --w-class-i 15 --w-class-ii 20
    # the historical baseline: 25 aa for both
    $P -u ... --out data/fragments_25_25 --w-class-i 25 --w-class-ii 25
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


CANONICAL_AA = set("ACDEFGHIKLMNPQRSTVWY")


def _git_commit(repo: Path) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        h = r.stdout.strip()
        if not h:
            return None
        # §19 asks for the commit AND the repository's state: returning the bare
        # hash with a modified tree points at code that is not the one that ran,
        # and whoever reproduces from that commit will not see the changes.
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


def locate(seq: str, pep: str, start, end) -> tuple[int, int] | None:
    """Returns (i, j), 0-based half-open, where `pep` is inside `seq`.

    IEDB is believed first: if the declared coordinates contain exactly the
    peptide, they are used. If not, it is searched for as an exact substring,
    because IEDB's coordinates may refer to another isoform. If it does not
    appear either, None is returned and the row is discarded: placing the
    peptide where it is not, as Wert's tolerant Smith-Waterman did, produces a
    badly centred positive.
    """
    try:
        i = int(float(start)) - 1          # IEDB is 1-based inclusive
        j = int(float(end))
        if 0 <= i < j <= len(seq) and seq[i:j] == pep:
            return i, j
    except (TypeError, ValueError):
        pass
    k = seq.find(pep)
    if k >= 0:
        return k, k + len(pep)
    return None


def centred_window(n: int, i: int, j: int, w: int) -> tuple[int, int] | None:
    """A window of EXACTLY `w` aa centred on [i, j), fitted into [0, n).

    If the protein is shorter than `w`, None is returned: there is no way to
    give a fixed-length window, and truncating or padding would introduce an
    artefact.
    """
    if n < w:
        return None
    centre = (i + j) // 2
    a = centre - w // 2
    a = max(0, min(a, n - w))             # clamp: shift inwards
    return a, a + w


def chop(seq: str, taken: list[tuple[int, int]], w: int) -> tuple[list[str], int]:
    """Chops what is left of `seq` after removing `taken`, into chunks of `w`.

    `taken` are 0-based half-open intervals. Overlapping ones are merged, the
    gaps are walked and each gap is split into consecutive chunks with no
    overlap. Returns the chunks and how many tails were discarded for measuring
    less than w.
    """
    if not taken:
        gaps = [(0, len(seq))]
    else:
        merged: list[list[int]] = []
        for a, b in sorted(taken):
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        gaps, cur = [], 0
        for a, b in merged:
            if a > cur:
                gaps.append((cur, a))
            cur = max(cur, b)
        if cur < len(seq):
            gaps.append((cur, len(seq)))
    chunks, tails = [], 0
    for a, b in gaps:
        seg = seq[a:b]
        for k in range(0, len(seg) - len(seg) % w, w):
            chunks.append(seg[k:k + w])
        if len(seg) % w:
            tails += 1
    return chunks, tails


def one_family(df: pd.DataFrame, prot: dict[str, str], w: int,
               family: str, species: str, cls: str) -> tuple[pd.DataFrame, dict]:
    """Builds one family's positives and decoys."""
    acc = df["epitope__molecule_parent_iri"].map(
        lambda s: s.rsplit("/", 1)[-1] if isinstance(s, str) else None)
    df = df.assign(acc_base=acc)

    # One positive per (allele, peptide): the rows repeat the same measurement.
    uni = df.drop_duplicates(["mhc_restriction__name", "epitope__name", "acc_base"])

    pos, taken = [], {}
    st = {"sin_proteina": 0, "no_localizado": 0, "proteina_corta": 0,
          "epitopo_mas_largo_que_la_ventana": 0, "fragmento_no_canonico": 0,
          "desplazadas": 0}
    for r in uni.itertuples(index=False):
        seq = prot.get(r.acc_base)
        if not seq:
            st["sin_proteina"] += 1
            continue
        loc = locate(seq, r.epitope__name,
                     r.epitope__starting_position, r.epitope__ending_position)
        if loc is None:
            st["no_localizado"] += 1
            continue
        i, j = loc
        # The epitope is excised for the decoys even when it produces no
        # positive: if it does not fit in the window it is still a known epitope
        # and cannot show up as a decoy.
        taken.setdefault(r.acc_base, []).append((i, j))
        # An epitope longer than the window does not fit: the centred window
        # would contain only a piece of it, and that fragment is NOT the
        # epitope. Out.
        if j - i > w:
            st["epitopo_mas_largo_que_la_ventana"] += 1
            continue
        v = centred_window(len(seq), i, j, w)
        if v is None:
            st["proteina_corta"] += 1
            continue
        a, b = v
        # The UniProt protein may carry X, U, B or Z, which the canonical
        # peptide filter did not see because it acted on the epitope and not on
        # the fragment. A fragment with an ambiguous residue is not usable.
        if not set(seq[a:b]) <= CANONICAL_AA:
            st["fragmento_no_canonico"] += 1
            continue
        ideal_centre = (i + j) // 2 - w // 2
        if a != ideal_centre:
            st["desplazadas"] += 1
        pos.append({
            "fragmento": seq[a:b], "label": 1,
            "epitopo": r.epitope__name, "alelo": r.mhc_restriction__name,
            "accession": r.acc_base,
            "frag_inicio": a + 1, "frag_fin": b,
            "epitopo_inicio": i + 1, "epitopo_fin": j,
            "epitopo_offset": i - a, "epitopo_long": j - i,
            "desplazada": a != ideal_centre,
            "pmid": r.reference__pmid, "metodo": r.assay__method,
        })

    # Decoys: the protein without its known epitopes, chopped with no overlap.
    neg, tails = [], 0
    for a_cc, seq in prot.items():
        if a_cc not in taken:
            continue                       # only proteins that contribute epitopes
        chunks, c = chop(seq, taken[a_cc], w)
        tails += c
        before = len(chunks)
        chunks = [t for t in chunks if set(t) <= CANONICAL_AA]
        st["fragmento_no_canonico"] += before - len(chunks)
        for t in chunks:
            neg.append({"fragmento": t, "label": 0, "epitopo": None, "alelo": None,
                        "accession": a_cc, "frag_inicio": None, "frag_fin": None,
                        "epitopo_inicio": None, "epitopo_fin": None,
                        "epitopo_offset": None, "epitopo_long": None,
                        "desplazada": False, "pmid": None, "metodo": None})

    P = pd.DataFrame(pos)
    Nn = pd.DataFrame(neg)

    # Deduplication of POSITIVES by (protein, sequence, label), asked for by
    # Laura on 27 Nov. It was needed: `pos` has one row per (allele, peptide),
    # so two alleles of the family presenting the SAME peptide produced two rows
    # with the same fragment, the same protein and the same label. They were
    # identical examples counted twice.
    #
    # The surplus rows are not discarded: they are AGGREGATED. Keeping the first
    # would lose the other rows' allele, and promiscuity —33.76 % of the positive
    # fragments are positive in several alleles, one in 97 (0.13.4)— is exactly
    # the information needed for the allele-in-the-input experiment. Alleles,
    # epitopes, pmids and methods are joined with ';', as in the sliding
    # generator, and the coordinates are taken from the most centred
    # representative.
    n_raw_pos = len(P)
    merged_pos = 0
    if len(P):
        P = P.sort_values(
            ["accession", "fragmento", "desplazada", "epitopo_inicio"],
            kind="stable",
        )
        agg = {
            "epitopo": lambda s: ";".join(sorted({str(x) for x in s if pd.notna(x)})),
            "alelo": lambda s: ";".join(sorted({str(x) for x in s if pd.notna(x)})),
            "pmid": lambda s: ";".join(sorted({str(x) for x in s if pd.notna(x)})),
            "metodo": lambda s: ";".join(sorted({str(x) for x in s if pd.notna(x)})),
        }
        first = [
            "frag_inicio", "frag_fin", "epitopo_inicio", "epitopo_fin",
            "epitopo_offset", "epitopo_long", "desplazada",
        ]
        agg.update({c: "first" for c in first})
        P = (P.groupby(["accession", "fragmento", "label"], sort=False, as_index=False)
               .agg(agg))
        P["n_alelos"] = P["alelo"].map(lambda s: len(s.split(";")) if s else 0)
        P["n_epitopos"] = P["epitopo"].map(lambda s: len(s.split(";")) if s else 0)
        merged_pos = n_raw_pos - len(P)

    # A repeated decoy is a single observation. This dedup is GLOBAL, not per
    # protein: stricter than the one asked for, and kept as it is because two
    # decoys with the same sequence are the same input vector even if they come
    # from different proteins.
    n_raw_neg = len(Nn)
    if len(Nn):
        Nn = Nn.drop_duplicates("fragmento")
    # Positive/decoy collision: the positive wins, for having evidence.
    collisions = 0
    if len(P) and len(Nn):
        pos_sequences = set(P.fragmento)
        m = Nn.fragmento.isin(pos_sequences)
        collisions = int(m.sum())
        Nn = Nn[~m]

    out = pd.concat([P, Nn], ignore_index=True) if len(P) or len(Nn) else pd.DataFrame()
    if len(out):
        out.insert(0, "clase", cls)
        out.insert(0, "familia", family)
        out.insert(0, "especie", species)
        out["ventana"] = w

    n_pos, n_neg = len(P), len(Nn)
    st.update({
        "ventana": w, "positivos": n_pos, "senuelos": n_neg,
        "positivos_antes_de_dedup": n_raw_pos,
        "positivos_fundidos_misma_proteina_misma_secuencia": merged_pos,
        "senuelos_antes_de_dedup": n_raw_neg,
        "senuelos_duplicados_retirados": n_raw_neg - len(Nn) - collisions,
        "colisiones_positivo_senuelo": collisions,
        "colas_menores_que_w_descartadas": tails,
        "proteinas_usadas": len(taken),
        "prevalencia_pct": round(100.0 * n_pos / (n_pos + n_neg), 4) if n_pos + n_neg else 0.0,
    })
    return out, st


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True, type=Path)
    ap.add_argument("--proteins", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--w-class-i", type=int, required=True,
                    help="window for MHC class I, in aa")
    ap.add_argument("--w-class-ii", type=int, required=True,
                    help="window for MHC class II, in aa")
    ap.add_argument("--only", action="append", default=None,
                    help="limit to one family, e.g. mouse/mhc-I/H2-K")
    ap.add_argument("--format", choices=("parquet", "csv", "both"), default="parquet",
                    help=("output format. Only Parquet by default, Laura's decision\n"
                          "of 27 Nov: the CSV is asked for explicitly when the columns\n"
                          "need inspecting by eye. The tables run to millions of rows\n"
                          "and their CSV can be two orders of magnitude larger."))
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]
    args.out.mkdir(parents=True, exist_ok=True)

    pt = pd.read_parquet(args.proteins)
    prot_all = dict(zip(pt.accession, pt.secuencia))
    print(f"proteins available: {len(prot_all):,}")

    man = {
        "generado_por": "data_pipeline/scripts/fragments/build_fragments.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit_git": _git_commit(repo),
        "dataset_limpio": str(args.clean),
        "proteinas": str(args.proteins),
        "ventana_clase_I": args.w_class_i,
        "ventana_clase_II": args.w_class_ii,
        "diseno": ("positivo = ventana centrada en el epitopo; senuelo = proteina madre "
                   "con sus epitopos conocidos recortados, troceada sin solape. "
                   "Prevalencia emergente, no elegida."),
        "familias": {},
    }
    tot_p = tot_n = 0
    for f in sorted(args.clean.rglob("mhc_export_full_slim.parquet")):
        rel = f.relative_to(args.clean).parent
        if args.only and str(rel) not in args.only:
            continue
        species, class_dir, family = rel.parts[0], rel.parts[1], rel.parts[2]
        cls = "I" if class_dir == "mhc-I" else "II"
        w = args.w_class_i if cls == "I" else args.w_class_ii

        df = pd.read_parquet(f)
        print(f"[{family:8s} class {cls:2s} w={w:2d}] {len(df):8,} rows -> ",
              end="", flush=True)
        out, st = one_family(df, prot_all, w, family, species, cls)
        man["familias"][str(rel)] = st

        d = args.out / rel
        d.mkdir(parents=True, exist_ok=True)
        outputs = {}
        if len(out):
            if args.format in ("parquet", "both"):
                p = d / "fragments.parquet"
                out.to_parquet(p, index=False, compression="zstd")
                outputs[str(p)] = {"sha256": _sha256(p), "bytes": p.stat().st_size}
            if args.format in ("csv", "both"):
                p = d / "fragments.csv"
                out.to_csv(p, index=False)
                outputs[str(p)] = {"sha256": _sha256(p), "bytes": p.stat().st_size}
        st["salidas"] = outputs
        tot_p += st["positivos"]
        tot_n += st["senuelos"]
        print(f"{st['positivos']:7,} pos + {st['senuelos']:8,} neg "
              f"= {st['positivos']+st['senuelos']:8,}  prev {st['prevalencia_pct']:5.2f} %"
              f"  (shifted {st['desplazadas']:,}, not located {st['no_localizado']:,})")

        (args.out / "manifest.json").write_text(
            json.dumps(man, indent=2, ensure_ascii=False))

    man["total_positivos"] = tot_p
    man["total_senuelos"] = tot_n
    man["prevalencia_global_pct"] = (
        round(100.0 * tot_p / (tot_p + tot_n), 4) if tot_p + tot_n else 0.0)
    (args.out / "manifest.json").write_text(
        json.dumps(man, indent=2, ensure_ascii=False))
    print(f"\nTOTAL {tot_p:,} positives + {tot_n:,} decoys = {tot_p+tot_n:,}"
          f"  prevalence {man['prevalencia_global_pct']:.2f} %")
    print(f"Manifest: {args.out/'manifest.json'}\nDONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

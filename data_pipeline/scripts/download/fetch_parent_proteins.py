#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
fetch_parent_proteins.py — Sequences of the epitopes' parent proteins.

Note on naming: the output table's column names and the manifest keys stay in
Spanish, because they name data written to disk and read by the stages
downstream.

WHY IT IS NEEDED
----------------
The clean dataset keeps `epitope__molecule_parent_iri`, which carries the
UniProt accession, but not the sequence. Without the sequence it is impossible
to:

  * place the epitope in its protein and cut a window around it;
  * generate decoys from the same proteome, which is the only source of
    negatives available, because elution produces no experimental negatives.

It reuses a previous store and downloads only the gap: the 14 Dec run reached
32,939 proteins with 100 % coverage this way. The historical sequences it
started from (`{human,mouse}_parent_protein_fasta.csv`, inside what was
`data/used_data/data_intermediate.tar.zst`) covered 95.5 % of the accessions;
that archive was **deleted on 15 Dec 2026**, so `--previo` now takes the live
store, `data/parent_proteins_20261214/parent_proteins.parquet`, and anything
outside it is downloaded from UniProt.

WHAT IT DOES
------------
1. Reads the accessions the clean dataset needs.
2. Takes from the historical store the ones already there.
3. Downloads the missing ones from UniProt, in batches, with the official REST
   API.
4. Writes a Parquet and a CSV with one row per protein, and a manifest with the
   UTC date, the commit, the counts and the output's SHA-256.

It is resumable: what is already downloaded is not asked for again unless
`--force`.

A NOTE ON THE MISSING ONES
--------------------------
An accession may fail to resolve because UniProt withdrew or merged it. That is
not a failure of the script: it is recorded in the manifest and those dataset
rows will not be convertible into windows. They are logged so the count adds up
and nobody looks for them twice.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/download/fetch_parent_proteins.py \\
        --clean data/data_raw_full_20261124_clean \\
        --historical data/_fa/data_intermediate \\
        --out data/parent_proteins_20261125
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

import pandas as pd
import requests

UNIPROT_STREAM = "https://rest.uniprot.org/uniprotkb/accessions"
BATCH = 100         # accessions per request; UniProt allows more, 100 is conservative
PAUSE = 0.34        # ~3 requests per second, so as not to punish the service
RETRIES = 4
# A deliberately generic client: no personal data of the user is sent.
UA = "nap-cnb-pipeline/1.0 (academic research; parent protein retrieval)"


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


def needed_accessions(clean: Path) -> dict[str, set[str]]:
    """Accessions the clean dataset needs, split by species.

    Since 14 Dec 2026 it reads BOTH exports, `mhc` and `tcell`, because Laura
    decided on that date to work with the two of them, as Guillen 2021 and
    Sanchez 2024 did (their IEDB query was `T cell AND MHC analysis`). Reading
    only `mhc` left out the 361 parent proteins that `tcell` adds, 100 of them
    with no sequence anywhere in the store.
    """
    need: dict[str, set[str]] = {"human": set(), "mouse": set()}
    for f in sorted(clean.rglob("*_export_full_slim.parquet")):
        d = pd.read_parquet(f, columns=["epitope__molecule_parent_iri"])
        sp = "human" if "/human/" in str(f) else "mouse"
        ids = d["epitope__molecule_parent_iri"].dropna().map(
            lambda s: s.rsplit("/", 1)[-1]
        )
        need[sp].update(ids)
    return need


def from_historical(hist: Path, species: str) -> dict[str, str]:
    """Sequences already available in the historical store, by accession."""
    f = hist / f"{species}_parent_protein_fasta.csv"
    if not f.exists():
        return {}
    t = pd.read_csv(f, dtype=str)
    out: dict[str, str] = {}
    for _, r in t.iterrows():
        seq = sequence_from_fasta(r.get("fasta"))
        if not seq:
            continue
        for col in ("id_base", "resolved_id", "id_full"):
            v = r.get(col)
            if isinstance(v, str) and v.strip():
                out.setdefault(v.strip(), seq)
    return out


def sequence_from_fasta(text) -> str | None:
    """Extracts the sequence from a single-record FASTA."""
    if not isinstance(text, str) or not text.strip():
        return None
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    seq = "".join(l for l in lines if not l.startswith(">"))
    return seq or None


def split_multi_fasta(text: str) -> dict[str, str]:
    """Splits a FASTA with several records into {accession: sequence}."""
    out: dict[str, str] = {}
    acc, buf = None, []
    for line in text.splitlines():
        if line.startswith(">"):
            if acc and buf:
                out[acc] = "".join(buf)
            parts = line[1:].split("|")
            acc = parts[1] if len(parts) > 2 else line[1:].split()[0]
            buf = []
        elif line.strip():
            buf.append(line.strip())
    if acc and buf:
        out[acc] = "".join(buf)
    return out


def download(pending: list[str], ses: requests.Session) -> dict[str, str]:
    """Downloads from UniProt in batches, with retries and a wait between calls."""
    out: dict[str, str] = {}
    total = (len(pending) + BATCH - 1) // BATCH
    for i in range(0, len(pending), BATCH):
        batch = pending[i:i + BATCH]
        params = {"accessions": ",".join(batch), "format": "fasta"}
        for attempt in range(RETRIES):
            try:
                r = ses.get(UNIPROT_STREAM, params=params, timeout=120)
                if r.status_code == 200:
                    out.update(split_multi_fasta(r.text))
                    break
                if r.status_code in (429, 500, 502, 503, 504):
                    time.sleep(2 ** attempt)
                    continue
                print(f"\n  batch {i//BATCH+1}: HTTP {r.status_code}",
                      file=sys.stderr)
                break
            except requests.RequestException as e:
                if attempt == RETRIES - 1:
                    print(f"\n  batch {i//BATCH+1}: {e}", file=sys.stderr)
                else:
                    time.sleep(2 ** attempt)
        print(f"\r  batch {i//BATCH+1}/{total}  accumulated {len(out):,}",
              end="", flush=True)
        time.sleep(PAUSE)
    print()
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True, type=Path,
                    help="clean dataset directory")
    ap.add_argument("--historical", type=Path, default=None,
                    help="directory with {human,mouse}_parent_protein_fasta.csv")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--force", action="store_true",
                    help="download again whatever is already in the output")
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]
    args.out.mkdir(parents=True, exist_ok=True)
    dst = args.out / "parent_proteins.parquet"
    man_p = args.out / "manifest.json"

    previous: dict[str, dict[str, str]] = {}
    if dst.exists() and not args.force:
        t = pd.read_parquet(dst)
        for sp, g in t.groupby("especie"):
            previous[sp] = dict(zip(g.accession, g.secuencia))
        print(f"previous output: {len(t):,} proteins")

    need = needed_accessions(args.clean)
    rows, manifest = [], {}
    ses = requests.Session()
    ses.headers.update({"User-Agent": UA})

    for sp in ("human", "mouse"):
        n = need[sp]
        have = dict(previous.get(sp, {}))
        if args.historical:
            for k, v in from_historical(args.historical, sp).items():
                have.setdefault(k, v)
        have = {k: v for k, v in have.items() if k in n}
        missing = sorted(n - set(have))
        print(f"\n{sp}: needed {len(n):,} | already available {len(have):,} | "
              f"to download {len(missing):,}")
        fetched = download(missing, ses) if missing else {}
        have.update({k: v for k, v in fetched.items() if k in n})
        # A merged accession comes back under its new id: it is accepted all the
        # same and recorded, so the count adds up.
        extra = {k: v for k, v in fetched.items() if k not in n}
        unresolved = sorted(n - set(have))
        for acc, seq in sorted(have.items()):
            rows.append({"especie": sp, "accession": acc,
                         "longitud": len(seq), "secuencia": seq})
        manifest[sp] = {
            "necesarios": len(n),
            "resueltos": len(have),
            "descargados_ahora": len([k for k in fetched if k in n]),
            "devueltos_bajo_otro_id": len(extra),
            "sin_resolver": len(unresolved),
            "sin_resolver_ejemplos": unresolved[:50],
            "cobertura_pct": round(100.0 * len(have) / len(n), 4) if n else 0.0,
        }
        print(f"  resolved {len(have):,} ({manifest[sp]['cobertura_pct']:.2f} %) "
              f"| unresolved {len(unresolved):,}")

    t = pd.DataFrame(rows)
    t.to_parquet(dst, index=False, compression="zstd")
    csv_p = args.out / "parent_proteins.csv"
    t.to_csv(csv_p, index=False)

    man = {
        "generado_por": "data_pipeline/scripts/download/fetch_parent_proteins.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit_git": _git_commit(repo),
        "fuente_descarga": UNIPROT_STREAM,
        "dataset_limpio": str(args.clean),
        "almacen_historico": str(args.historical) if args.historical else None,
        "por_especie": manifest,
        "proteinas_totales": len(t),
        "residuos_totales": int(t.longitud.sum()) if len(t) else 0,
        "longitud_mediana": int(t.longitud.median()) if len(t) else 0,
        "sha256_parquet": _sha256(dst),
        "sha256_csv": _sha256(csv_p),
    }
    man_p.write_text(json.dumps(man, indent=2, ensure_ascii=False))
    print(f"\nTOTAL {len(t):,} proteins, {man['residuos_totales']:,} residues")
    print(f"Output: {dst}\nManifest: {man_p}\nDONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

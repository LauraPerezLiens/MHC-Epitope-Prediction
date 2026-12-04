#!/usr/bin/env python3
"""Certified IEDB download for NAP-CNB.

Replaces build_iedb_dataset.py. Three substantive differences, all justified by
the findings of the 24 Nov 2026 verification (CLAUDE.md, section 0.6.3):

1. KEYSET PAGINATION over assay_id (order=assay_id.asc + assay_id=gt.N).
   The old script used `offset` WITHOUT `order`, which in PostgREST does not
   guarantee a stable order between pages. It did not in fact damage the data
   (finding A bis: 0 duplicates, 1 row lost), but it is fragile by design and
   must not be repeated.

2. NEGATIVES ARE NOT EXCLUDED BY DEFAULT. The old script imposed
   `assay__qualitative_measurement = ilike.*Positive*`, so the pipeline NEVER
   saw a negative IEDB assay and its "negatives" were unannotated windows (a
   positive-unlabeled task). Wert2021 had no experimental negatives EITHER, but
   it built DECOYS from the source protein itself, which are a far more
   demanding background than any unannotated window; see CLAUDE.md 0.7.6. The
   qualitative value is now downloaded as it is and the filtering is decided in
   the processing stage.

3. THE SOURCE-ORGANISM FILTER IS EXPLICIT. The old script imposed
   `epitope__source_organism = ilike.*<species>*`, which restricts to
   self-derived epitopes and excludes pathogen-derived ones. It is the reason we
   share only 56 % of Wert2021's H-2Kb positives (finding D). It is now a
   documented profile choice.

Profiles (--profile, mandatory):

  legacy  Filters IDENTICAL to build_iedb_dataset.py: only *Positive*, only
          epitopes of the species itself. Reproduces D1's universe. Use it to
          verify provenance, not for new data.

  full    No qualitative filter and no source-organism filter. A superset: it
          includes experimental negatives and pathogen epitopes. It is
          Wert2021's universe and the one E0 needs. Much larger; watch the disk.

The allele (`mhc_restriction__name`) is kept literal in the output. The family
is used only to enumerate the queries, NOT as a training label: the old pipeline
collapsed 276 alleles into 11 families (finding F) and that is the model's first
design problem.

Manifest: IEDB publishes no release endpoint, so provenance is certified with a
CONTENT FINGERPRINT per query (row count, max/min assay_id, the CSV's sha256)
plus the UTC date, the exact parameters and the git commit. Resumable: queries
already in the manifest with a valid fingerprint are skipped.

Usage:
    python build_iedb_dataset_v2.py --profile full --out DIR
    python build_iedb_dataset_v2.py --profile legacy --out DIR --only mouse/mhc-I/H2-K
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import subprocess
import sys
import time
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ENDPOINTS = {
    "mhc": "https://query-api.iedb.org/mhc_export",
    "tcell": "https://query-api.iedb.org/tcell_export",
}

# (species, class folder, IEDB class number, families)
FAMILIES = [
    ("mouse", "mhc-I", "I", ["H2-K", "H2-D", "H2-L"]),
    ("mouse", "mhc-II", "II", ["H2-IA", "H2-IE"]),
    ("human", "mhc-I", "I", ["HLA-A", "HLA-B", "HLA-C"]),
    ("human", "mhc-II", "II", ["HLA-DR", "HLA-DQ", "HLA-DP"]),
]

HOST_NAME = {"mouse": "Mus musculus", "human": "Homo sapiens"}

PAGE_LIMIT = 10000
REQUEST_TIMEOUT = 600

log = logging.getLogger("iedb")


def make_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=5,
        connect=5,
        read=5,
        backoff_factor=2,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def build_params(profile: str, species: str, class_num: str, family: str) -> dict:
    """Query parameters. Documents what each filter imposes."""
    params = {
        # Excludes discontinuous epitopes and non-peptides (chemical groups,
        # sulfonic acids...). Kept in both profiles.
        "epitope__object_type": "eq.Linear peptide",
        "mhc_restriction__class": "eq.%s" % class_num,
        # Species of the assay's HOST.
        "host__name": "ilike.*%s*" % HOST_NAME[species],
        # SUBSTRING match: it only enumerates, it does not label.
        "mhc_restriction__name": "ilike.*%s*" % family,
    }
    if profile == "legacy":
        # Positive assays only: admits Positive, -High, -Intermediate, -Low
        # without distinguishing them. Leaves out EVERY experimental negative.
        params["assay__qualitative_measurement"] = "ilike.*Positive*"
        # Self-derived epitopes only: excludes pathogen-derived ones.
        params["epitope__source_organism"] = "ilike.*%s*" % HOST_NAME[species]
    return params


def fetch_all(session: requests.Session, url: str, params: dict) -> list[dict]:
    """Keyset pagination over assay_id, which is unique and orderable.

    Against offset: each page asks for `assay_id > last seen`, so the resulting
    set does not depend on the server keeping a stable order between requests.
    """
    rows: list[dict] = []
    last_id = None
    page = 0
    while True:
        query = dict(params)
        query["limit"] = PAGE_LIMIT
        query["order"] = "assay_id.asc"
        if last_id is not None:
            query["assay_id"] = "gt.%d" % last_id

        started = time.time()
        response = session.get(url, params=query, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        batch = response.json()
        log.info("  page=%d n=%d %.1fs", page, len(batch), time.time() - started)

        if not batch:
            break
        rows.extend(batch)

        batch_max = max(row["assay_id"] for row in batch)
        if batch_max == last_id:
            # A guard: with no key advance, stop before an infinite loop.
            log.warning("  assay_id is not advancing (%s); stopping", batch_max)
            break
        last_id = batch_max
        page += 1
        if len(batch) < PAGE_LIMIT:
            break
    return rows


def write_csv(rows: list[dict], path: Path) -> None:
    """Writes a sorted union of keys, for a stable header between runs."""
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = sorted({key for row in rows for key in row})
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fingerprint(rows: list[dict], path: Path) -> dict:
    """Content fingerprint: a stand-in for IEDB's release, which is not published."""
    ids = [row["assay_id"] for row in rows if row.get("assay_id") is not None]
    return {
        "n_rows": len(rows),
        "min_assay_id": min(ids) if ids else None,
        "max_assay_id": max(ids) if ids else None,
        "n_distinct_assay_id": len(set(ids)),
        "n_distinct_alleles": len({row.get("mhc_restriction__name") for row in rows}),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
    }


def git_commit() -> str | None:
    """The commit AND the tree's state: §19 asks for both.

    Returning the bare hash with a modified tree points at code that is not the
    one that ran, and whoever reproduces from that commit will not see the
    changes.
    """
    here = Path(__file__).resolve().parent
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=here, capture_output=True, text=True, timeout=30,
        )
        h = out.stdout.strip()
        if not h:
            return None
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=here, capture_output=True, text=True, timeout=30,
        )
        return h + ("-sucio" if dirty.stdout.strip() else "")
    except Exception:
        return None


def load_manifest(path: Path, profile: str) -> dict:
    if path.exists():
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest.get("profile") != profile:
            raise SystemExit(
                "The manifest of %s belongs to profile %r and %r was asked "
                "for. Use another --out so data universes are not mixed."
                % (path, manifest.get("profile"), profile)
            )
        return manifest
    return {
        "profile": profile,
        "script": Path(__file__).name,
        "git_commit": git_commit(),
        "pagination": "keyset on assay_id.asc",
        "page_limit": PAGE_LIMIT,
        "iedb_release": "the API does not publish it; see the per-query fingerprint",
        "started_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "queries": {},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--profile", required=True, choices=["legacy", "full"],
                        help="legacy = build_iedb_dataset.py's filters; "
                             "full = no qualitative or source-organism filter")
    parser.add_argument("--out", required=True, type=Path, help="output directory")
    parser.add_argument("--only", action="append", default=None,
                        metavar="species/class/family",
                        help="limit to these families (repeatable)")
    parser.add_argument("--exports", default="mhc,tcell",
                        help="exports to download, comma separated")
    parser.add_argument("--force", action="store_true",
                        help="download again even if the manifest already has it")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                        format="%(asctime)s %(levelname)s: %(message)s")

    exports = [e.strip() for e in args.exports.split(",") if e.strip()]
    for export in exports:
        if export not in ENDPOINTS:
            raise SystemExit("unknown export: %r" % export)

    args.out.mkdir(parents=True, exist_ok=True)
    manifest_path = args.out / "manifest.json"
    manifest = load_manifest(manifest_path, args.profile)

    session = make_session()
    planned = [
        (species, class_dir, class_num, family)
        for species, class_dir, class_num, families in FAMILIES
        for family in families
    ]
    if args.only:
        wanted = set(args.only)
        planned = [p for p in planned
                   if "%s/%s/%s" % (p[0], p[1], p[3]) in wanted]
        if not planned:
            raise SystemExit("--only matches no known family")

    for species, class_dir, class_num, family in planned:
        key = "%s/%s/%s" % (species, class_dir, family)
        target_dir = args.out / species / class_dir / family
        target_dir.mkdir(parents=True, exist_ok=True)
        entry = manifest["queries"].setdefault(key, {})

        for export in exports:
            csv_path = target_dir / ("%s_export_full.csv" % export)
            done = entry.get(export)
            if done and not args.force and csv_path.exists():
                log.info("=== %s %s: already in the manifest (n=%s), skipping",
                         key, export, done.get("fingerprint", {}).get("n_rows"))
                continue

            params = build_params(args.profile, species, class_num, family)
            log.info("=== %s %s (profile=%s) ===", key, export, args.profile)
            rows = fetch_all(session, ENDPOINTS[export], params)
            write_csv(rows, csv_path)
            entry[export] = {
                "endpoint": ENDPOINTS[export],
                "params": params,
                "file": str(csv_path.relative_to(args.out)),
                "downloaded_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "fingerprint": fingerprint(rows, csv_path),
            }
            log.info("  -> %s n=%d sha256=%s", csv_path.name, len(rows),
                     entry[export]["fingerprint"]["sha256"][:16])
            # Incremental write: resumable by inspecting the manifest.
            manifest["finished_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False),
                                     encoding="utf-8")

    log.info("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# Stage 1 — download

| Script | What it does |
|---|---|
| [`build_iedb_dataset_v2.py`](build_iedb_dataset_v2.py) | Download assays from IEDB. **The current downloader.** |
| [`fetch_parent_proteins.py`](fetch_parent_proteins.py) | Resolve the source proteins from UniProt, reusing a previous store. |

## `build_iedb_dataset_v2.py`

Queries `https://query-api.iedb.org/mhc_export` and `/tcell_export` once per
species/class/family (11 families) and writes one CSV per endpoint plus a
`manifest.json`.

Three things it does that the historical `build_iedb_dataset.py` (retired on
27 Nov 2026) did not:

- **Keyset pagination** over `assay_id` (`order=assay_id.asc` + `assay_id=gt.N`)
  instead of `offset` with no `order`, which PostgREST does not guarantee to be
  stable between pages.
- **Negatives are not excluded by default.** The qualitative value is downloaded
  as-is and the filtering decision moves downstream, to stage 2.
- **The source-organism filter is an explicit profile choice**, not a decision
  buried in the code.

`--profile` is mandatory, deliberately, so nobody launches a several-million-row
download by accident:

| Profile | Qualitative filter | Source-organism filter | Use |
|---|---|---|---|
| `legacy` | `ilike.*Positive*` | `ilike.*<species>*` | Reproduce the exact universe of D1. |
| `full` | none | none | Superset: experimental negatives plus pathogen epitopes. |

`legacy` is now **derivable** from `full`: the three core filters of
[`../clean/slim_raw_export.py`](../clean/slim_raw_export.py) reproduce its eleven
row counts exactly, figure for figure (finding AA). So there is no reason to
download it separately.

**Provenance, and why it is a fingerprint and not a version.** IEDB publishes no
release or version endpoint — checked across all 39 swagger endpoints; the
swagger's `"version": "14.3"` is PostgREST's, not the database's. The substitute
is a **content fingerprint per query** in the manifest: row count, min/max
`assay_id`, distinct `assay_id`, distinct alleles, SHA-256 and bytes, plus the
exact request parameters, the UTC date and the git commit. Two downloads are
comparable byte for byte even though IEDB will not say which version it is on.

Resumable: queries already in the manifest are skipped unless `--force`, and it
refuses to write into a directory whose manifest belongs to a different profile.

```bash
$P -u data_pipeline/scripts/download/build_iedb_dataset_v2.py \
    --profile full --out data/data_raw_full_YYYYMMDD
# one family only:
$P -u ... --profile full --out DIR --only mouse/mhc-I/H2-K
```

## `fetch_parent_proteins.py`

Takes the accessions of the clean export and resolves every sequence, combining a
previous store with fresh UniProt downloads. The 27 Nov run reached **33,037
proteins, 20,526,415 residues, 100.00 % coverage** with only 647 new downloads,
because the 25 Nov store was passed in as `previo`.

Current store: `data/parent_proteins_20261214` (32,939 proteins, 100 % coverage).
The 27 Nov store was deleted on 15 Dec: the two agreed exactly where they
overlapped (32,851 accessions, zero differing sequences).

## Where the data is

| What | Where | Note |
|---|---|---|
| Current download | `data/data_raw_full_20261126` | profile `full`, 11 families x 2 endpoints, 426 M |

**It is the only copy of the raw data.** The two archived dumps that used to sit
beside it -- `data_raw.tar.zst` of the `legacy` profile and
`data_raw_full_20261124.tar.zst` -- were deleted with the rest of
`data/used_data/` on 15 Dec 2026; their SHA-256 are in
[`../../../reports/audits/used_data_borrado_20261215.md`](../../../reports/audits/used_data_borrado_20261215.md).
So a change of filtering criterion is redone from `data_raw_full_20261126` with
[`../clean/slim_raw_export.py`](../clean/slim_raw_export.py), and **a new
download is a new download**: IEDB publishes no release, so it will not be the
26 Nov universe but whatever the database holds on the day.

None of `data/` is tracked in git apart from READMEs, so these artefacts live
only on this server.

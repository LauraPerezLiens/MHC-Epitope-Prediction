# Stage 2 — clean the raw export

| Script | What it does |
|---|---|
| [`slim_raw_export.py`](slim_raw_export.py) | Cut the 113/162 raw columns down to a working set, apply the core row filters, census the values. |
| [`validate_clean_export.py`](validate_clean_export.py) | Certify the clean export before fragments are built from it. |
| [`drop_serotype_rows.py`](drop_serotype_rows.py) | Remove the 46 class I serotypes, which name a serological group and not an allele. |

## `slim_raw_export.py`

The raw export has 113 columns (`mhc_export`) and 162 (`tcell_export`), and the
schema is identical across all 11 families, so one curated list serves all of
them. The curated list is **fixed, not derived from any one file's fill rate**:
a column that is empty in H2-K can be well populated in HLA-A or in class II.

Two column profiles: `--columns core` (default, the working set — 12 columns in
`mhc`, 22 in `tcell`) and `--columns full` (the wide curated list, an inventory
for looking things up, no row filters).

### The three core filters

Laura's decision of 27 Nov 2026: **the clean export is a faithful inventory of
what IEDB measures, and each step downstream applies the filters it needs.** The
core went from eight filters to three, the same ones in `mhc` and in `tcell`:

| Filter | What it does |
|---|---|
| `epitope__object_type == "Linear peptide"` | **An assertion**: it removes no rows, because the IEDB query already filters it upstream. If anything else showed up, the download is not what we think it is. |
| `assay__qualitative_measurement` starts with `Positive` | The label. Accepts `Positive` and the High / Intermediate / Low variants without distinguishing them. |
| `epitope__species` is the branch's own species | `Homo sapiens` in the human families, `Mus musculus` in the murine ones. |

Plus one added later the same day: **the epitope's start and end position cannot
be empty** — a row that does not say where the epitope is cannot be centred or
turned into a window. It costs 1,263 rows in `mhc` (0.1 %) and 2,592 in `tcell`
(12.9 %).

**`assay__method` is NOT filtered**: every assay type is kept.

Five filters left the core and became explicit options: `--drop-modified`,
`--only-canonical`, `--require-accession`, `--drop-mutant-alleles`,
`--require-complete`. Three consequences worth remembering:

- **Rows with no parent-protein accession get through.** They cannot become a
  window, so the filter reappears inevitably in
  [`../fragments/epitope_classification.py`](../fragments/epitope_classification.py),
  which now records its discards in the manifest instead of dropping them in
  silence.
- **`epitope__modifications` is kept as a column in `mhc`** (11 columns to 12).
  Without it, now that it is not filtered, an oxidised peptide would be
  indistinguishable from an unmodified one. The filter itself moved to the
  window step, where it is still on by default.
- **Non-canonical peptides (43 rows) and lab mutant alleles (6,930, 0.35 %) get
  through.**

> `require_complete` was also incompatible with `tcell`, and that is why `tcell`
> had never worked: measured on H2-IE it took **115 of 115 surviving rows**,
> because `epitope__modifications` is empty by construction right after the
> modification filter, and `reference__submission_id` is the alternative to
> `pmid` and the two are never both present.

Output is Parquet by default; `--format {parquet,csv,both}` and `--emit-csv`
(which writes the CSV next to an existing Parquet without re-reading the raw
files) cover the cases where the columns have to be inspected by eye.

Other modes: `--census` (value counts for every categorical column, aggregated
over all 11 families, written into the manifest) and `--audit-dropped` (fill rate
of the **discarded** columns — the safety check on the curation: any discarded
column with appreciable fill is a curation error).

```bash
$P -u data_pipeline/scripts/clean/slim_raw_export.py \
    --raw data/data_raw_full_20261126 \
    --out data/data_raw_full_20261126_clean \
    --kind mhc --columns core --census
```

## `validate_clean_export.py`

The review Laura required before generating fragments. Verdict on
`data_raw_full_20261126_clean`: **PASS** — zero structural failures and 0.36 %
of peptides not locatable.

The number to retain: **IEDB's coordinates are wrong in 6.8 % of the rows**
(147,122). The peptide is in the protein, just not where IEDB says — another
isoform, or another version of the UniProt entry. That is not a defect of the
filtering and the pipeline is already designed not to trust them: stage 4
verifies them against the sequence and, if they fail, locates the peptide as an
exact substring. So those rows are usable.

Report: [`../../../reports/audits/clean_export_validation_20261127.json`](../../../reports/audits/clean_export_validation_20261127.json).

## `drop_serotype_rows.py`

A serotype such as `HLA-A2` or `HLA-B7` names a serological group, not an
allele, so it has no pseudosequence of its own and cannot feed an
allele-conditioned model. Low-resolution class II labels (`HLA-DR` bare) are a
different problem and are handled in stage 3.

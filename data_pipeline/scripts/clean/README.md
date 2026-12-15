# Stage 2 — clean the raw export

| Script | What it does |
|---|---|
| [`slim_raw_export.py`](slim_raw_export.py) | Cut the 113/162 raw columns down to a working set, apply the core row filters, census the values. |
| [`validate_clean_export.py`](validate_clean_export.py) | Certify the clean export before fragments are built from it. |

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

The review Laura required before generating fragments. Re-run on **15 Dec 2026**
against the live export, `data_raw_full_20261201_clean_final`, because the
export the 27 Nov audit certified no longer exists:

| | 27 Nov, `..._20261126_clean` | **15 Dec, `..._20261201_clean_final`** |
|---|---:|---:|
| Rows | 2,178,019 | **2,061,590** |
| Exact coordinates | 84.2 % | 1,742,624 (84.5 %) |
| Locatable at another position | 147,122 | 136,609 |
| **Usable** | 1,974,884 | **1,879,233 (91.2 %)** |
| Non-canonical peptide | 178,627 | 166,683 |
| Without accession | 10,561 | 9,799 |
| **Not locatable (a real failure)** | 0.36 % | **6,890, 0.33 %** |
| Verdict | PASS | **FIT to generate fragments**, 0 structural failures |

The number to retain: **IEDB's coordinates are wrong in about 6.6 % of the
rows**. The peptide is in the protein, just not where IEDB says — another
isoform, or another version of the UniProt entry. That is not a defect of the
filtering and the pipeline is already designed not to trust them: stage 4
verifies them against the sequence and, if they fail, locates the peptide as an
exact substring. So those rows are usable.

**The CSV is no longer required, and that was a false alarm worth recording.**
Check 1 demanded a CSV beside every parquet, which was right in November and
wrong from 27 Nov on, when parquet became the only default output. Run as it
stood, the script reported **22 structural failures and a NOT FIT verdict with
every substantive check passing**: all 22 were `csv_ausente`. A missing CSV is
now recorded, not counted; `--require-csv` brings the old behaviour back for a
tree where the CSV is meant to be there. Same lesson as CLAUDE.md 0.20.10 — a
check that does not understand the design of the artefact it validates produces
false alarms, and a false alarm costs as much as a failure not caught.

Reports: [`../../../reports/audits/clean_final_validation_20261215.json`](../../../reports/audits/clean_final_validation_20261215.json)
(live) and [`../../../reports/audits/clean_export_validation_20261127.json`](../../../reports/audits/clean_export_validation_20261127.json)
(27 Nov, kept as the record of an export that is gone).

## `drop_serotype_rows.py` was deleted on 15 Dec 2026

It took the rows with no assignable allele **out of the fragments**. Rule R7 of
stage 3's `finalize_allele_labels.py` already deletes them **in the export**, one
step earlier and far cheaper, so the script did the same work twice and no live
data folder came from it. A serotype such as `HLA-A2` or `HLA-B7` names a
serological group, not an allele, so it has no pseudosequence of its own and
cannot feed an allele-conditioned model; that reasoning, and the 46 serotypes it
covers, are in [`../../../reference/alleles/README.md`](../../../reference/alleles/README.md).

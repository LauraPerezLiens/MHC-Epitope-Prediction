# Data

Local datasets are excluded from Git. Only this README is versioned.

> Index rewritten on **15 Dec 2026**. The version it replaces was written on 9
> Dec and corrected on 13 Dec, and had fallen a whole chain behind: it described
> `training_table_w25_alelo_20261213/` as "the table the training reads" and did
> not mention a single folder of the **14 Dec chain**, which is the live one.
> The folders it listed that no longer exist are in "Deleted" below, with what
> each one was and why it went.

## ⚠️ Folders are NOT moved or renamed

The chain is wired together by literal `data/<name>` paths recorded in the
manifests. Moving or renaming a folder breaks the provenance CLAUDE.md §19
requires, and breaks whichever step reads that path. To tidy up, update this
index; do not reorganise the tree.

> A **file** inside `fragments_w25_coord_20261214_ventana/` was renamed on
> 15 Dec, from `windows_alelo.parquet` to `windows_una_por_ventana.parquet`, so
> that it stops sharing a name with the per-allele table it is the collapse of.
> The folder did not move and no manifest cited the filename. See "The two
> tables have the SAME columns" below.

> One rename has been done, on 15 Dec: `augmented_w25_coord_20261214_completo`
> to `augmented_w25`, so that one folder of augmentation is left. The training
> table's manifest was repointed in the same step and carries a note saying it
> is the same augmentation and nothing was recomputed. A rename of the
> **embedding stores** is pending Laura's go-ahead, and it cannot be done while
> a training runs: the loader builds every chunk path from the names in the
> table's manifest and opens files per batch, so a rename mid-run is a
> `FileNotFoundError` on the next chunk.

## The live chain (w25 sliding windows, label by coordinate)

In dependency order. Every step declares its input in its `manifest.json`.

| Folder | Size | What it is |
|---|---:|---|
| `data_raw_full_20261126/` | 426 M | **Raw IEDB download**, `full` profile, 26 Nov: the CSVs as the API served them, 11 families x 2 endpoints. **It is the only copy of the raw data**, so a change of filtering criterion is redone from here with `slim_raw_export.py`. |
| `data_raw_full_20261201_clean_final/` | 33 M | That export **with the allele resolved down to a concrete allele**, by `finalize_allele_labels.py` (1 Dec). Of 2,152,988 input rows it keeps **2,043,700** and drops 109,288: the ones that could not be taken from family down to allele (64,293 were unresolved `HLA-DR`). Assigned by 7 rules: `iedb` 1,898,113, `estudio_curado` 83,332, `tipaje_donante` 29,156, the rest minor. **This is the live input of the windows.** |
| `parent_proteins_20261214/` | 31 M | **The live parent proteins**: 32,939 from UniProt, 20,449,592 residues, median 461 aa. Reads from `clean_final`. |
| `fragments_w25_coord_20261214/` | 252 M | **The windows.** 25 aa, step 1, **one row per window**, `label=1` if the window contains a whole epitope. **53,513,390 rows, prevalence 11.34 %.** The label is **by coordinate**, Laura's decision of 14 Dec. |
| `fragments_w25_coord_20261214_alelo/` | 500 M | The windows **expanded to one row per (window, allele)**, with the 34-aa pseudosequence attached. 58,002,669 rows, factor 1.084, prevalence 18.20 %. **This is the table an allele arm needs** (one-hot of 458, or the groove). |
| `splits_w25_coord_20261214_alelo/` | 313 M | **The one live partition**, written by the same step through `--out-splits`. **One row per window, not per allele**, despite the `_alelo` in its name: the key `(familia, accession, fragmento)` is unique and its 53,509,748 rows match `_ventana` exactly. Its SHA-256 `c2234100…` is the one the training table records, verified identical on 15 Dec. 80.0/10.1/10.1 with prevalence 11.18/11.96/12.03 %. |
| `fragments_w25_coord_20261214_ventana/` | 294 M | Back to **one row per window**, keeping the allele columns. 53,509,748 rows, prevalence 11.34 %. **This is what the live training table is built from.** Its file is `windows_una_por_ventana.parquet`, not `windows_alelo.parquet`: same schema, different granularity. |
| `augmented_w25/` | 3.2 G | **BLOSUM62 augmentation**, `repo` method (one variant per position, deterministic highest-scoring substitute), **TRAIN only**: 42,723,686 originals x 26 = **1,110,815,836 rows**. 14 columns; `group_id` is the unit of independence. |
| `training_table_w25_coord_20261214_aug_ventana/` | 5.0 G | **The table the training reads.** Columnar `.npy`, not parquet: `pos`, `split`, `label`, `familia`, `alelo`, `es_original`, `pos_mutada`, `pos_original`, `pseudo_idx`, `tiene_pseudosecuencia`. 1,110,815,836 augmented TRAIN rows + 10,786,062 unaugmented VAL/TEST. |
| `scalers_w25_coord_20261214_aug/` | — | **Being fitted on 15 Dec**: the exact pass over this TRAIN, on the GPU, ~13.5 h. See "The scaler" below. |

### Why `_alelo` is expanded and then collapsed back

It is not a detour. The per-allele table is what an arm that writes the allele as
a 458-wide one-hot or as its 34-position groove needs. It is **not** what the arm
that writes the allele as its **family** needs: there the eleven columns are
already determined by the family, so the extra rows are the *same example counted
several times* — same vector, same label, same one-hot. Measured:
**4,489,279 rows of 58,002,669, all of them positive**, and they are what lifts
prevalence from 11.34 % to 18.20 %. That is finding AB coming back in another
shape. Collapsing loses nothing: `alelos` already lists every annotated allele
separated by `;` and `n_alelos` counts them.

### The two tables have the SAME columns, and different filenames

This is the one thing to know before opening either of them. The collapse keeps
the schema untouched, so `_alelo` and `_ventana` are **indistinguishable by
their column list** — all seventeen columns are the same, down to `alelo`,
`pseudosecuencia` and `n_x`. What tells them apart is the row count, which is
precisely what a column listing does not show:

| | `_alelo` | `_ventana` |
|---|---:|---:|
| File | `windows_alelo.parquet` | `windows_una_por_ventana.parquet` |
| One row per | **(window, allele)** | **window** |
| Rows | 58,002,669 | 53,509,748 |
| Positives | 10,558,274 | 6,068,983 |
| Prevalence | **18.20 %** | **11.34 %** |
| For the arm that writes the allele as | the 34-aa groove, or a one-hot of 458 | its **family**, 11 columns |

Until 15 Dec 2026 **both files were called `windows_alelo.parquet`**, and they
were renamed for exactly this reason: pointing a run at the wrong directory
would have trained on 58 M rows at 18.20 % instead of 53.5 M at 11.34 %, and
nothing would have failed — no exception, no shape error, just a quietly
different experiment. The `_alelo` file keeps its name; only the collapse's
output changed.

The consumers — `allele_dataset.py`, `build_splits.py`, `augment_blosum62.py` —
**accept both names**, so a directory written before the rename still works.
`allele_dataset.py` holds the list in `WINDOW_TABLE_NAMES`; add any third name
there and in the other two scripts' ordered tuples. A directory holds one of the
two, never both, so their relative order is immaterial.

## Embeddings: one store, chained with two small ones

| Folder | Size | Vectors | What it is |
|---|---:|---:|---|
| `embeddings_prott5_w25_alelo_20261202_consolidado/` | **16 T** | **332,389,002** | **The store.** `(n, 25, 1024)` fp16, originals and BLOSUM62 variants together, **sorted by sequence**, 16,620 chunks of 20,000. Result of the merge that ran 81.35 h and finished 12 Dec. No `chunk_*_eos.npy`: the `</s>` vector only served to rebuild the historical mean pooling, and this chain does not average (finding Z). |
| `embeddings_prott5_w25_coord_20261214/` | 18 G | 349,821 | The **new windows** of the 14 Dec chain that were not in the store. |
| `embeddings_prott5_w25_coord_20261214_variantes/` | 2.0 G | 39,156 | The **new variants** that were not either — of 387,234 candidates, 348,078 were already in the store. |

**These are not three stores: they are one store split in three, and the live
table reads all three.** Its manifest records the chain, and the order is part of
every address:

```
embeddings                : [consolidado, coord_20261214, coord_20261214_variantes]
secuencias_por_almacen    : [332389002, 349821, 39156]
desplazamiento_de_almacen : [0, 332389002, 332738823]
```

The `pos` column is a position in that **concatenated** inventory. Giving the
stores in another order does not raise: it reads other vectors and reports
nothing.

> **The chaining exists so that 16 TB does not have to be rewritten.** When the
> 14 Dec chain brought 389,977 new sequences — **0.117 %** — the alternative was
> to insert them in their alphabetical place, which is the 81.35 h the December
> merge cost. Checked on 15 Dec: the arithmetic closes exactly at both ends (the
> last chunk of store 1 ends at 332,738,823, which is store 2's offset; store 2
> ends at 332,777,979, the total), and every TRAIN row falls inside one of the
> three ranges — 1,110,323,369 + 392,685 + 99,782 = 1,110,815,836.

> ⚠️ **The lesson of the December deletion, worth keeping.** No vector was lost,
> and that was checked. But the 780 GB store held the 15.7 M original windows
> **together**, and in the single store they sit scattered one in twenty-six
> among the variants: 765 useful rows per chunk of 20,000. Since the loader reads
> whole chunks — measured, reading whole gives 361 MB/s and a memmap gather
> 28 MB/s of useful bytes — the unaugmented arm's epoch went from reading 805 GB
> to **17.0 TB to use 651 GB**. **For an artifact read in the hot loop, the
> layout on disk is part of its value, not just its bytes.** The augmented arm is
> unaffected: it uses all 332 M, so the single store is its correct layout, which
> is what the merge was for.

## The scaler, and why it is being refitted

| Folder | Size | What it is |
|---|---:|---|
| `scalers_w25_alelo_20261202/` | 259 K | The finished scaler of the 2 Dec chain (`scaler.npz` `9a47b119…`). Its own audit, [`reports/audits/scaler_transfer_20261213.json`](../reports/audits/scaler_transfer_20261213.json), had already ruled it `reutilizable: false` against the consolidated store, so its only remaining use was to make `results/w25_alelo_primary`'s weights scorable — and those went the same day. |
| `scalers_w25_alelo_20261213_aug/` | 827 K | A **half-finished** fit: `next_chunk` 1,800 of 16,620. **Not resumable into anything usable** — see below. |
| `scalers_w25_coord_20261214_aug/` | — | **The one being fitted**, exact, over today's TRAIN. |

Laura's decision of 15 Dec was to stop the training and do it properly rather
than keep a run nobody can vouch for. Two things make the existing evidence
unusable **in both directions**:

* The audit **sampled whole chunks**, and the store is in alphabetical order, so
  its 200 chunks are alphabetical neighbourhoods and not a sample of rows. Its
  own `cautelas` say exactly that. So its `60.6 % of channels within tolerance`
  neither condemns nor clears the old scaler.
* The half-finished fit has the same flaw and worse: its checkpoint stops at the
  **first 11 % of the alphabet**, and it was fitted against the 13 Dec table of
  **1,233,997,804** TRAIN rows, while today's has **1,110,815,836**. Resuming it
  would give the right scaler of the wrong set.

**The disk is the whole cost.** Measured in the script's own header: reading one
chunk is 2.00 s (512 MB/s, the raidz1 ceiling in **one** stream), accumulating it
in NumPy is 6.4 s, on one 3090 **0.020 s**. So the pass is I/O-bound at 91 % and
costs ~13.5 h with the array to itself; several concurrent streams collapse to
~32 MB/s and would turn that into days. **Nothing else reads `/data` while it
runs, and the training starts only when it is done.**

`compute_scaler_augmented_gpu.py` was extended on 15 Dec to take the **chain** of
stores: it accepted one `--embeddings` and derived a chunk's offset as
`chunk x 20,000`, which is wrong the moment a second store restarts its chunk
numbering at 0. It now computes the offset from the manifest and **aborts if the
stores given are not the ones the manifest records, in the same order** — that
error does not raise, it weights each chunk with another chunk's weights and
writes a plausible-looking scaler. Verified before launching: the script's own
selftest gives GPU against float64 NumPy at relative **8.9e-08**, and the weight
count is **1,110,815,836**, exactly the manifest's.

## Reusable, from closed lines

| Folder | Size | What it is |
|---|---:|---|
| `secondary_structure_20261215/` | 25 M | Q3 (C/H/E) **per whole protein**, keyed by `accession` and carrying the whole sequence beside the whole Q3 string so a slice can be checked before use. **32,922 proteins, 99.39 % of the live parent proteins**; the 201 left are non-canonical (`B`/`U`/`X`/`Z`), which ProteinUnet cannot read, so **everything predictable is predicted**. Sources: 30,933 historical (29 May), 1,320 ProteinUnet of 25 Nov, **669 ProteinUnet of 15 Dec**. Built by `extend_secondary_structure_store.py`, which predicts only the gap. Verified on writing: length of structure equals length of sequence in all, alphabet only C/H/E, no duplicate accessions, sequences identical to the parent proteins', and **zero inherited structures altered**. The line is **closed** as a negative result (§0.19.3), so this is archive material for writing that result up, not an input of the live pipeline. |
| `secondary_structure_20261125/` | 55 M | **Redundant, pending deletion.** The predecessor store, the one the 15 Dec run extended. Checked on 15 Dec: its 32,253 accessions are **all** in the new store and **not one structure differs**, so it holds nothing the live store does not. The 41 M CSV beside the parquet is a rendering of the same thing. |

## Deleted on 15 Dec 2026

About **81 GB**, all of it superseded, each checked for owner `nap` and zero open
files (`lsof +D`) before going.

| What | Size | Why |
|---|---:|---|
| `augmented_w25` (the 2 Dec one) and `training_table_w25_alelo_20261213_aug` | 8.7 G | The augmentation of the 2 Dec chain and its table. The 14 Dec decision superseded them and that table has **no result**: nothing in `results/` came from it. |
| `augmented_w25_coord_20261214` | 1.7 M | Not an augmentation: the **scaffolding** that produced the candidate list — 13,326 originals, to find out which variants needed embedding. Its answer lives in `listas/` and in the two small stores. |
| `parent_proteins_20261127/` | 31 M | The 33,037 proteins of the 1-2 Dec chain. The live chain uses `parent_proteins_20261214` (32,939, 100 % coverage), and the two **agree exactly** where they overlap: 32,851 shared accessions, **zero differing sequences**. Its 186 exclusive proteins are parents of `data_raw_full_20261126_clean`, an export that no longer exists. SHA-256 of what went: parquet `6f23427a…`, csv `756f316d…`. |
| `listas/` | 3.9 M | The two working lists of 14 Dec, neither read by any script. `faltan_variantes_20261214.txt` (39,156, `97b89913…`) was **verified redundant**: exactly the sequences of the variants store's `chunk_*_seq.txt`, zero differences. `candidatas_variantes_20261214.txt` (387,234 unique, `90ae9d3e…`) was the record of what was *considered*; Laura's decision of 15 Dec was to drop it too. What it certified: of 387,234 candidate variants, 348,078 were already in the store and **39,156** had to be embedded. |
| `scalers_w25_alelo_20261213_aug/` | 827 K | A `scaler_progreso.npz` (`588e8785…`) and nothing else: an **abandoned partial fit** of 14 Dec, superseded before it finished by the 14 Dec chain. No `scaler.npz` was ever written. |
| `embeddings_prott5_w25_alelo_20261213_control` | 39 G | A compact store **5 % written** (40 chunks of 786) for the unaugmented arm **of the 2 Dec chain**. Dead on both counts. |
| `fragments_w25_deslizante_20261201_final2`, `fragments_w25_deslizante_20261202_alelo`, `splits_w25_deslizante_20261201_final2` | 1.1 G | The windows labelled **by containment** (prevalence 15.60 %) and their expansion. Replaced by the label by coordinate. |
| `training_table_w25_alelo_20261202_justo`, `training_table_w25_alelo_20261213` | 594 M | The first was already declared useless: its `pos` addresses the 15,703,251-sequence store the merge consumed, so every address points somewhere else. The second is the unaugmented arm whose store went with it. |
| `used_data/` | **31 G** | The four verified archives, none of them feeding anything live. `data_uniref50.tar.zst` **26 G** was the BERTs' MLM pretraining corpus, of the **closed** SecondaryBERT line. `data_intermediate.tar.zst` 5.0 G held the historical classifications and `secondary_struct_{human,mouse}.csv`, the origin of the store's 30,933 `historico_20260529` entries — **those predictions are still live inside `secondary_structure_20261215/`**, and ProteinUnet recomputes that many in about 80 min of CPU if it ever came to it. The two IEDB raw dumps, 214 M, were dated snapshots of a database that **publishes no release** and so cannot be asked for again in that state; the live download is `data_raw_full_20261126`. **Record of the four, with their SHA-256: [`reports/audits/used_data_borrado_20261215.md`](../reports/audits/used_data_borrado_20261215.md).** |
| `splits_w25_alelo_20261202_justo/` and `splits_w25_coord_20261214/` | 315 M | The two **ancestor partitions**. The first was the only one built from scratch by connected component (0 fragments and 0 proteins across splits, 11,193 of 108,320 `pmid` crossing and declared); the second was the `extend_splits.py` output that the allele step superseded. The live partition is a **full table, not a delta**, so nothing at runtime referred to them — only docstrings and examples. **Their manifests survive, embedded in `splits_w25_coord_20261214_alelo/manifest.json`**, which had none of its own: they are the only record of how 99.69 % of today's rows were placed and of the 32,630 fragments resolved after the fact. |
| `claude_md_backups/` | 193 K | **Moved, not deleted**, to `docs/archive/CLAUDE_historico_completo.md`: it is not data. It still has its own line in `.gitignore`, because `docs/` *is* versioned and `CLAUDE.md` has deliberately never been. |

> **One thing that is now stale because of this:** `neural_network/fragments/queue_allele.py`
> has hardcoded paths to two of those tables (lines 71-72), and one of them,
> `training_table_w25_alelo_20261202_justo_aug`, never existed under that name.
> That script is the queue of the old matrix and was already broken before 15 Dec.

## Space: look at `/data/nap`, not `/data`

They are **different ZFS datasets**. `df -h /data` shows the parent and hides the
real usage. `zfs list` shows all three at once, including `data/tomomd`, which is
not touched (CLAUDE.md §0.0.1).

## Paths cited in manifests that no longer exist

They break nothing live, but it is worth knowing when reading a manifest:

- `data/data_raw_full_20261201_clean_rescatado` — intermediate link of the 1 Dec
  allele rescue, deleted afterwards. Cited by
  `clean_final/manifest_asignacion.json`.
- `data/fragments_w25_centrado_20261201_final2` — the centred arm, dropped once
  it was found that the sliding one contains it 100 %.
- `data/data_raw_full_20261126_clean` — the intermediate filtered export, deleted
  on 9 Dec. It was cited by `parent_proteins_20261127/manifest.json`, which went
  on 15 Dec, so nothing points at it any more. It is regenerated
  from the raw data, but getting from there back to `clean_final` also requires
  redoing the allele rescue, whose `clean_rescatado` link no longer exists.
- `data/augmented_w25_alelo_20261202_justo_repo` — the 9 Dec rename of the 2 Dec
  augmentation, which was itself deleted on 15 Dec.
- `data/augmented_w25_coord_20261214_completo` — the 15 Dec rename to
  `augmented_w25`. The training table's manifest was repointed and says so.
- The three deleted embedding stores and the index — cited by
  `embeddings_prott5_w25_alelo_20261202_consolidado/manifest_fusion.json` as its
  sources, which is provenance and correct.

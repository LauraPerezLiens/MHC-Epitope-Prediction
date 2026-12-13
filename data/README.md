# Data

Local datasets are excluded from Git. Only this README and
[used_data/README.md](used_data/README.md) are versioned.

> Index rewritten on **9 Dec 2026** and corrected on **13 Dec 2026**. The 9 Dec
> rewrite replaced one that described `data_input_nn/`,
> `data_input_nn_shuffled/` and `data_input_nn_shuffled_concatenate/`, which **no
> longer exist** (historical line closed, CLAUDE.md §0.8), and cited
> `../results/nap_cnb_v2_dataset_views/`, which does not either. The 13 Dec
> correction is bigger than a translation: the embedding section described the
> merge as abandoned and the three stores plus the index as the live design, and
> **the merge in fact completed on 12 Dec**. See below.

## ⚠️ Folders are NOT moved or renamed

The chain is wired together by literal `data/<name>` paths recorded in **12
manifests**. Moving or renaming a folder breaks the provenance CLAUDE.md §19
requires, and breaks whichever step reads that path. To tidy up, update this
index; do not reorganise the tree.

## The live chain (w25 sliding, with allele)

In dependency order. Every step declares its input in its `manifest.json`.

| Folder | Size | What it is |
|---|---:|---|
| `data_raw_full_20261126/` | 426 M | **Raw IEDB download**, `full` profile, 26 Nov: the CSVs as the API served them, 11 families x 2 endpoints. It is the raw material and the provenance backup. **It is the only copy of the raw data**: the intermediate filtered export was deleted on 9 Dec, so a change of filtering criterion is redone from here with `slim_raw_export.py`. |
| `data_raw_full_20261201_clean_final/` | 33 M | That same export **with the allele resolved down to a concrete allele**, by `finalize_allele_labels.py` (1 Dec). Of the 2,152,988 input rows it **keeps 2,043,700 and drops 109,288**: the ones that could not be taken from family down to allele (64,293 were unresolved `HLA-DR`). It assigns by 7 rules: `iedb` 1,898,113, `estudio_curado` 83,332, `tipaje_donante` 29,156, the rest minor. **This is the live input of the fragments.** |
| `parent_proteins_20261127/` | 31 M | The 33,037 UniProt parent proteins, 100 % coverage. Reads from `_clean`. |
| `secondary_structure_20261125/` | 39 M | Q3 (C/H/E) per whole protein, 99.41 % coverage. Reusable as it stands, though the line is closed (§0.19.3). |
| `fragments_w25_deslizante_20261201_final2/` | 420 M | Windows of 25 aa, step 1, one row per window. |
| `splits_w25_deslizante_20261201_final2/` | 151 M | TRAIN/VAL/TEST by connected protein-fragment component. |
| `fragments_w25_deslizante_20261202_alelo/` | 511 M | The fragments **expanded to one row per (window, allele)**. |
| `splits_w25_alelo_20261202_justo/` | 164 M | That table's partition. |
| `training_table_w25_alelo_20261213/` | 297 M | **The table the training reads**, rebuilt on 13 Dec against the single store. |
| `training_table_w25_alelo_20261213_aug/` | — | The augmented arm's table: TRAIN with the BLOSUM62 variants, VALIDATION and TEST untouched. |
| `scalers_w25_alelo_20261202/` | 259 K | Standardisation, fitted on TRAIN only. Its statistics are per channel over the vectors, so the 13 Dec re-addressing **did not invalidate it**. |

> `training_table_w25_alelo_20261202_justo/` is **superseded**: its `pos` column
> addresses the 15,703,251-sequence store the merge consumed, so every address
> in it now points somewhere else. Kept only as provenance.

## Embeddings: one store of 16 TB, after the merge completed

**Corrects what this file said before.** The merge into a single store was not
abandoned: it was launched on 9 Dec and **finished on 12 Dec at 20:27 UTC after
81.35 h**, writing 332,389,002 sequences into 16,620 chunks. Verified on 13 Dec:
counts exact, `sequences.txt` of fixed-length records and sorted, chunk/sequence
alignment exact, and 167 of 168 sampled vectors identical bit for bit to their
source — the one exception differs by 1 ULP of fp16 because the merge took it
from the preferred source, which was a different ProtT5 run.

| Folder | Size | What it is |
|---|---:|---|
| `embeddings_prott5_w25_alelo_20261202_consolidado/` | 16 T | **The store.** 332,389,002 vectors `(n, 25, 1024)` fp16, originals and BLOSUM62 variants together, sorted by sequence. No `chunk_*_eos.npy`: the `</s>` vector only served to rebuild the historical mean pooling, and this chain does not average (finding Z). |
| `embeddings_prott5_w25_alelo_20261213_control/` | 39 G of 804 G | **Partial.** The compact store of the 15.7 M original windows, for the unaugmented arm; `extract_store_subset.py --resume` continues it. Stopped at chunk 40 of 786 on 13 Dec when the augmented arm became the priority. |

**Deleted on 13 Dec**, after verifying that every vector was in the single store:
`embeddings_prott5_w25_deslizante_repo_20261127/`,
`embeddings_prott5_w25_faltantes_20261202/`,
`embeddings_prott5_w25_deslizante_20261202/` and
`embeddings_index_w25_alelo_20261202/` — some 5.2 TB.

> ⚠️ **The lesson of that deletion, worth keeping.** No vector was lost, and that
> was checked. But the 780 GB store held the 15.7 M original windows **together**,
> and in the single store they sit scattered one in twenty-six among the
> variants: 765 useful rows per chunk of 20,000. Since the loader reads whole
> chunks — measured, reading whole gives 361 MB/s and a memmap gather 28 MB/s of
> useful bytes — the unaugmented arm's epoch went from reading 805 GB to **17.0 TB
> to use 651 GB**, and from 4.5 h to some 13 h. **For an artifact read in the hot
> loop, the layout on disk is part of its value, not just its bytes.** The
> augmented arm is unaffected: it uses all 332 M, so the single store is its
> correct layout, which is what the merge was for.

## Arms and archive

| Folder | Size | What it is |
|---|---:|---|
| `augmented_w25/` | 3.2 G | BLOSUM62 augmentation, `repo` method (one variant per position, deterministic highest-scoring substitute), **TRAIN only** (§0.21): 1,064,615,350 variants over 42,584,614 windows. It was called `augmented_w25_alelo_20261202_justo_repo` and was renamed on 9 Dec: **the `wert` method's arm is not going to be done for now**, so the method suffix was redundant. Its manifests still declare the old path. |
| `claude_md_backups/` | 205 K | **The only copy of `CLAUDE.md`,** as `CLAUDE_historico_completo.md`. It exists because `CLAUDE.md` is in `.gitignore` since `835598c` and **has never been versioned**, so a large edit would be irreversible without a backup. It is 2,785 lines: the live document as it stands, and behind it, as an appendix, the **79 sections** the 27 Nov pruning (§0.22.3) removed — the IEDB data verification while it was open, the diary of the MLP stop, and the reconstruction of conversations of the former §1 to §21 — with the four commit hashes the 27 Nov `filter-branch` left dead repointed at the live ones. It replaces the two copies of 27 Nov (`antes_de_podar` and `antes_de_rehashear`), **deleted on 9 Dec 2026**: the second differed from the live document by 29 lines and added nothing unique. |
| `used_data/` | 31 G | Archives verified with SHA-256 and `verification.json`. `data_uniref50.tar.zst` **25 G**, of the UniRef line, **closed** (its script and its test were retired on 27 Nov). `data_intermediate.tar.zst` 4.8 G, `contradiction_sources/` 1.1 G, two IEDB raw dumps ~200 M. |

## Space: look at `/data/nap`, not `/data`

They are **different ZFS datasets**. `df -h /data` shows the parent and hides the
real usage. The work is in `/data/nap`: **16 T of 36 T, 45 %, with 20 T free**
after the 13 Dec deletion. `zfs list` shows all three at once, including
`data/tomomd`, which is not touched (CLAUDE.md §0.0.1).

## Paths cited in manifests that no longer exist

They break nothing live, but it is worth knowing when reading a manifest:

- `data/data_raw_full_20261201_clean_rescatado` — intermediate link of the 1 Dec
  allele rescue, deleted afterwards. Cited by
  `clean_final/manifest_asignacion.json`.
- `data/fragments_w25_centrado_20261201_final2` — the centred arm, dropped once
  it was found that the sliding one contains it 100 %.
- `data/data_raw_full_20261126_clean` — the intermediate filtered export,
  **deleted on 9 Dec 2026** by Laura's decision: the raw data and `clean_final`
  are kept, which is what the following steps consume. Cited by
  `parent_proteins_20261127/manifest.json`. It is regenerated from the raw data,
  but getting from there back to `clean_final` also requires redoing the allele
  rescue, whose `clean_rescatado` link no longer exists.
- `data/augmented_w25_alelo_20261202_justo_repo` — **renamed to
  `augmented_w25`** on 9 Dec. Cited by its own `manifest.json` in every `salida`
  row, and by the consolidated store's `manifest_inventario.json`.
- The three deleted embedding stores and the index — cited by
  `embeddings_prott5_w25_alelo_20261202_consolidado/manifest_fusion.json` as its
  sources, which is provenance and correct.

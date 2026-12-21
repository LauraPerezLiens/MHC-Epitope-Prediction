# Training on the fragment dataset (per-residue ProtT5)

Models trained on the windows the data pipeline produces, using **per-residue**
ProtT5 embeddings — `(w, 1024)` — instead of the mean-pooled `(1024,)` vectors
the historical pipeline used.

| File | What it is |
|---|---|
| [`train_allele.py`](train_allele.py) | **The trainer.** Eight models in one pass; the allele enters as groove, one-hot or family. |
| [`training_common.py`](training_common.py) | What the trainer and the summaries share. |
| [`summarize_training.py`](summarize_training.py) | Turns `history.jsonl` into readable tables. |
| [`summarize_test.py`](summarize_test.py) | Turns `resultado.json` into readable tables. Kept apart on purpose, see below. |

> **`train_fragments.py` and `queue_allele.py` were deleted.** The first was the
> trainer of the w21/w25 matrix, whose data chain no longer exists; its
> mean-pooling control is recorded below as a finding, because the control
> itself cannot be re-run. The second was that matrix's queue and was **already
> broken**: its four hardcoded paths pointed at two tables and two scalers that
> are gone, and one of them, `training_table_w25_alelo_20261202_justo_aug`,
> never existed under that name. The chain is driven by a shell script now.
>
> The one lesson of the queue that outlives it, from §0.19.6: **the exit code of
> every arm must be checked, recorded and decide the chain's own.** A chain that
> reports `code 0` for an arm that died with a traceback is worse than the
> failure, because the record says everything went fine. And checking that table
> and scaler exist **before** taking a GPU makes a missing path fail in the first
> second instead of behind an arm of several hours.

## `train_allele.py` — the allele in the input

**Eight models in one pass**, all sharing the same body and seeing the same
batches in the same order:

| Model | Input beyond the window | Width |
|---|---|---:|
| `lr`, `mlp` | nothing | — |
| `lr_pseudo`, `mlp_pseudo` | the allele's **34-position groove**, one-hot per residue | 714 |
| `lr_onehot`, `mlp_onehot` | the allele as a **one-hot of its identity** | 351 |
| `lr_familia`, `mlp_familia` | the allele as **its family** | 11 |

The MLP body is `512 → 128` by default, the historical shape, with LayerNorm,
GELU and dropout 0.30; `--hidden 512 256 128` is the deeper body of 15 Dec. The
rest: AdamW `lr 1e-3`, weight decay 0.01, batch 2048, patience 3, seed 42.

**One pass for all of them is not a shortcut. I/O dominates**: an epoch moves
hundreds of GB of fp16 off disk while the forward and backward passes are
seconds of GPU. Training them together costs almost nothing extra and
guarantees the comparison is between models and not between batch orders.
`--models` picks a subset to split a night in two; `resultado.json` records
`modelos_entrenados` and `pasada_conjunta` so a later reader can tell which kind
of comparison the numbers support.

### Protocol

Fixes the four defects §0.8 found in the historical MLP:

1. **Split by protein–fragment component or by fragment**, taken from
   `splits.parquet`, with no fragment sequence crossing partitions (§0.14.4).
2. **Model selection on VALIDATION**, never on TEST.
3. **Evaluation at natural prevalence**, not a forced 50/50 sample.
4. **Average precision and lift over prevalence**, besides ROC-AUC, broken down
   per MHC family and per species.

`--test` is off by default. Score TEST **once**, with the configuration that won
on VALIDATION; scoring every arm and keeping the best would be selecting on TEST
through the back door.

### Standardisation

Comes from `compute_scaler_augmented_gpu.py`, fitted on TRAIN only, per channel
and shared across the `w` positions. **Each TRAIN population needs its own**:
the audit of 13 Dec
([`reports/audits/scaler_transfer_20261213.json`](../../reports/audits/scaler_transfer_20261213.json))
ruled the 2 Dec scaler `reutilizable: false` against the consolidated store, and
a run standardised with it was stopped on 15 Dec for that reason.

### The augmented arm, and the variant budget

TRAIN carries the BLOSUM62 variants (method `repo`: one per position, 26 rows
per group) and **VALIDATION and TEST stay unaugmented**. The build aborts if the
augmentation manifest does not say `solo_train`, because a variant sits at cosine
0.9883 from its original and splitting a group across partitions is direct
leakage (§0.21.2).

`--variantes-por-epoca 1` takes **one variant of the 25 per original, rotating
which one across 25 groups**, so an epoch is 85,447,372 rows instead of the
table's 1,110,815,836 — and across 25 epochs every variant is seen once. Three
columns make the relation to the unaugmented rows verifiable without realigning
anything: `pos_original` (the implicit `group_id` — the original and its variants
share it and are **not** independent observations), `es_original` and
`pos_mutada`.

`tests/test_allele_dataset.py` checks the property nothing else would catch: each
variant differs from its original in one position and that position is the
declared one, and VALIDATION and TEST carry no variants at all. A break in any of
those would not raise, would not show in the loss, and would quietly make the
arms incomparable.

### Running it, in order

> These are the live chain of 14–15 Dec 2026. The walkthrough that stood here
> named the 2 Dec chain throughout — `fragments_w25_deslizante_20261202_alelo`,
> `splits_w25_alelo_20261202_justo`, `pseudosequences_20261202`,
> `training_table_w25_alelo_20261202_justo` — **and not one of those exists any
> more**.

```bash
P=/home/nap/miniconda3/envs/nap_env/bin/python

# 1. the compact training table — needs only the sequence inventory, so it can
#    be built while the embeddings are still being generated
$P data_pipeline/scripts/embeddings/primary_structure/allele_dataset.py --build-augmented \
    --fragments data/fragments_w25_coord_20261214_ventana \
    --augmented data/augmented_w25 \
    --embeddings data/embeddings_prott5_w25_alelo_20261202_consolidado \
                 data/embeddings_prott5_w25_coord_20261214 \
                 data/embeddings_prott5_w25_coord_20261214_variantes \
    --splits data/splits_w25_coord_20261214_alelo/splits.parquet \
    --pseudo reference/alleles/pseudosequences_20261214/allele_pseudosequences.parquet \
    --out data/training_table_w25_coord_20261214_aug_ventana

# 2. vector <-> sequence correspondence (the check nothing else would catch)
$P data_pipeline/scripts/embeddings/primary_structure/allele_dataset.py \
    --out data/training_table_w25_coord_20261214_aug_ventana --selftest --n 20000

# 3. the scaler, fitted on TRAIN only — AFTER the embeddings finish.
#    The three stores go in THE SAME ORDER the table's manifest records: the
#    `pos` column addresses their concatenated inventory.
CUDA_VISIBLE_DEVICES=0 $P -u data_pipeline/scripts/embeddings/primary_structure/compute_scaler_augmented_gpu.py \
    --table data/training_table_w25_coord_20261214_aug_ventana \
    --embeddings data/embeddings_prott5_w25_alelo_20261202_consolidado \
                 data/embeddings_prott5_w25_coord_20261214 \
                 data/embeddings_prott5_w25_coord_20261214_variantes \
    --out data/scalers_w25_coord_20261214_aug/scaler

# 4. training
CUDA_VISIBLE_DEVICES=0 $P -u neural_network/fragments/train_allele.py \
    --table data/training_table_w25_coord_20261214_aug_ventana \
    --scaler data/scalers_w25_coord_20261214_aug/scaler.npz \
    --variantes-por-epoca 1 --models mlp mlp_familia \
    --sonda-cada 100 --hidden 512 256 128 --epochs 8 \
    --out results/<arm>
```

**Nothing else may read `/data` while step 3 runs.** One chunk is 2.00 s, about
512 MB/s — the raidz1 ceiling in ONE stream — and several concurrent streams
collapse to ~32 MB/s, which turns 13.5 h into days.

### The VALIDATION probe

`--sonda-cada 100` scores a fixed sample of VALIDATION (`--sonda-filas`, 50,000
by default) every 100 batches, held in RAM. It exists to see within the first
hour whether an arm is going anywhere, on a run whose epoch takes many hours.
**It is a smoke signal and never a result**: the epoch is not finished, the
sample is small, and the model has seen a fraction of TRAIN.

## Outputs

- `history.jsonl` — one record per epoch with TRAIN loss and the full VALIDATION
  metrics, plus one `probe` record per probe. **It is opened in append mode**,
  so a second run writing to the same `--out` continues the same file: give a
  stopped run's history another name before reusing its directory, or the two
  will be summarised as one.
- `best_<model>.pt` — weights of the best epoch per model, by VALIDATION AP.
- `resultado.json` — arguments, git commit, scaler SHA-256, row counts and
  prevalences, parameter counts, best epoch per model, and the TEST metrics if
  `--test` was passed.

## Reading the results

`history.jsonl` and `resultado.json` are the record §19 requires, and neither can
be read by eye. **The two tools are kept apart on purpose**, and the reason is
not tidiness: mixing the two partitions in one CSV is the easiest way to quote a
TEST number months later believing it was VALIDATION's. Every row they write
carries its own `particion` column.

| Tool | Reads | Reports |
|---|---|---|
| `summarize_training.py` | `history.jsonl` | VALIDATION per epoch, best epoch per model by AP, breakdown by family and species of the last epoch |
| `summarize_test.py` | `resultado.json` | TEST per arm and model, **VALIDATION against TEST** for the same model, breakdown of one model |

```bash
$P neural_network/fragments/summarize_training.py results/<arm>
$P neural_network/fragments/summarize_test.py --model mlp results/<arm>
```

Both read the model names **from the files**, never hard-wired, so they serve any
set of arms. The second table of `summarize_test.py` is the one worth looking at
first: **if TEST falls clearly below VALIDATION, the epoch choice had been fitted
to VALIDATION's noise.** In the §0.19 matrix it did not — the largest deviation
across the 40 models was −0.0135 AP — and that is what made that 0.83 an honest
estimate. Neither tool chooses anything: they report.

## The mean-pooling control, recorded because it can no longer be run

`train_fragments.py` trained `lr_pooled` and `mlp_pooled` beside the per-residue
pair, on the same data, the same split, the same scaler and **the same batches**,
so the gap isolated the effect of not pooling and nothing else. Its result,
finding Z of §0.19.2, in TEST:

| | per residue | pooled | difference |
|---|---:|---:|---:|
| ROC-AUC | 0.8299 | 0.7512 | **+0.0787** |
| AP | 0.6944 | 0.5592 | **+0.1352** |

**AP rises 24 % in relative terms just by not averaging**, consistently across the
eight ProtT5 arms, and pooling hurts the MLP more than the LR (+0.079 against
+0.047): the extra capacity only pays if there is positional structure left to
exploit. That is why nothing in this directory pools, and why the control does
not need to be repeated.

Two caveats recorded with it, so nobody reads it as a bit-exact reproduction of
the historical representation: the mean covered the `w` residues and **excluded
the `</s>` token**, which the historical pipeline included (3.8 % of a 25-residue
window's vector); and in the `primary_secondary` arm, pooling the three one-hot
channels yielded the **fraction of C/H/E in the window** — exactly the feature
§0.2 measured at 0.592364 ROC-AUC with logistic regression.

## What to declare when reporting

- **Sliding rows are not independent observations.** Neighbouring windows share
  24 of 25 residues, so the example count is far larger than the information
  count.
- **458 alleles give 369 with a pseudosequence and 322 distinct grooves**, so
  groups of alleles are indistinguishable in that input. That is the design, not
  a defect: the pseudosequence encodes the binding groove, not the allele's name.
- **Low-resolution labels are not in the table at all**: `finalize_allele_labels.py`
  deleted the 109,288 rows that did not name a molecule, 64,293 of them bare
  `HLA-DR`.

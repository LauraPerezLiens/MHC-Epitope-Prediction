# Training on the fragment dataset (per-residue ProtT5)

Models trained on the fragments produced by the rebuilt data pipeline
(`data_pipeline/scripts/fragments/build_fragments.py`), using **per-residue**
ProtT5 embeddings — `(w, 1024)` — instead of the mean-pooled `(1024,)` vectors
the historical pipeline used.

This directory replaces nothing in `../MLP/` or `../logistic_regression/`: those
scripts read `data_input_nn_shuffled_concatenate`, which the new pipeline no
longer produces, and they carry the four protocol defects documented in §0.8 of
`CLAUDE.md` (row-level split, selection on TEST, forced 50/50 evaluation, no
average precision).

## `train_fragments.py`

One pass over the data trains **four models at once**:

| Model | Input | Shape |
|---|---|---|
| `lr_residuo` | flattened per-residue | `w × dim → 1` |
| `mlp_residuo` | flattened per-residue | `w × dim → 512 → 128 → 1` |
| `lr_pooled` | mean over positions | `dim → 1` |
| `mlp_pooled` | mean over positions | `dim → 512 → 128 → 1` |

`dim` is 1024 for `--features primary` and 1027 for `--features
primary_secondary` (three one-hot channels for the Q3 state C/H/E).

Four models in one pass is not a shortcut. **I/O dominates**: one epoch moves
~107 GB of fp16 embeddings off disk, while the MLP forward/backward is a few
seconds of GPU time. Training them together costs almost nothing extra and
guarantees all four see identical batches in identical order, which makes the
comparison tighter than four separate runs would.

### The mean-pooling control is the point

Without it, "better than the historical pipeline" cannot be claimed: the data,
the split and the representation all changed at once. The `*_pooled` models
apply the historical representation to the new data, so the gap between
`*_residuo` and `*_pooled` isolates the effect of not pooling — and nothing
else.

Two caveats, so nobody reads the control as a bit-exact reproduction:

- The mean covers the `w` residues and **excludes the `</s>` token**. The
  historical pipeline *included* it (`prott5_v2.py:121`), which is 3.8 % of a
  25-residue window's vector. The EOS vectors are stored separately
  (`chunk_*_eos.npy`) if an exact reproduction is ever needed.
- In the `primary_secondary` arm, pooling the three one-hot channels yields the
  **fraction of C/H/E in the window** — exactly the feature §0.2 measured with
  logistic regression at 0.592364 ROC-AUC. It is an anchor against a number the
  project has already recorded.

### Protocol

Fixes the four defects §0.8 found in the historical MLP:

1. **Split by protein–fragment connected component**, taken from
   `splits.parquet`, certified with zero fragment and zero protein crossing
   partitions (§0.14.4).
2. **Model selection on VALIDATION**, never on TEST.
3. **Evaluation at natural prevalence**, not a forced 50/50 sample.
4. **Average precision and lift over prevalence**, besides ROC-AUC. Metrics are
   also broken down per MHC family and per species.

`--test` is off by default. Score TEST **once**, with the configuration that won
on VALIDATION; scoring all 16 models of the matrix and keeping the best would be
selecting on TEST through the back door.

### Standardisation

Comes from `compute_scaler.py` (see
`data_pipeline/scripts/embeddings/primary_structure/`), fitted on TRAIN only.
Per channel, shared across the `w` positions; the three secondary-structure
channels are left as 0/1 because they are one-hot. The pooled arm applies the
same transform and then rescales by `std_canal / std_pool`, because averaging
`w` correlated positions shrinks the standard deviation (measured: to 0.31×,
against 0.22× if the positions were independent).

**Each contradiction arm needs its own scaler**: the arm that keeps the
contradictory rows has a different TRAIN set (2,666,904 rows against
2,494,946).

### The run matrix

Four passes, four models each, for window 21:

| Pass | `--features` | `--exclude-contradictory` | Scaler |
|---|---|---|---|
| 1 | `primary` | yes | `scaler_sin_contradicciones.npz` |
| 2 | `primary_secondary` | yes | `scaler_sin_contradicciones.npz` |
| 3 | `primary` | no | `scaler_con_contradicciones.npz` |
| 4 | `primary_secondary` | no | `scaler_con_contradicciones.npz` |

```bash
P=/home/nap/miniconda3/envs/nap_env/bin/python
CUDA_VISIBLE_DEVICES=2 $P -u neural_network/fragments/train_fragments.py \
    --fragments data/fragments_w21_ss --embeddings data/embeddings_prott5_w21 \
    --splits data/splits_w21/splits.parquet \
    --scaler data/scalers_w21/scaler_sin_contradicciones.npz \
    --features primary --exclude-contradictory \
    --out results/fragments_w21_primary_limpio
```

Always pin the GPU with `CUDA_VISIBLE_DEVICES`, use at most two, and leave at
least one entirely free (`CLAUDE.md` §0.0.4).

## Outputs

- `history.jsonl` — one `epoch_end` record per epoch with TRAIN loss and the
  full VALIDATION metrics for the four models.
- `best_<model>.pt` — weights of the best epoch per model, chosen by VALIDATION
  average precision.
- `resultado.json` — arguments, git commit, scaler SHA-256, row counts and
  prevalences, parameter counts, best epoch per model, and the TEST metrics if
  `--test` was passed.

---

## Reading the results: `summarize_training.py` and `summarize_test.py`

`history.jsonl` and `resultado.json` are the record §19 requires, and neither
can be read by eye. These two turn them into on-screen tables and CSV files.
**They are kept apart on purpose**, and the reason is not tidiness: mixing the
two partitions in one CSV is the easiest way to quote a TEST number months
later believing it was VALIDATION's. Every row they write carries its own
`particion` column.

| Tool | Reads | Reports |
|---|---|---|
| `summarize_training.py` | `history.jsonl` | VALIDATION per epoch, best epoch per model by AP, breakdown by family and species of the last epoch |
| `summarize_test.py` | `resultado.json` | TEST per arm and model, **VALIDATION against TEST** for the same model, the mean-pooling control, breakdown of one model |

```bash
P=/home/nap/miniconda3/envs/nap_env/bin/python
$P neural_network/fragments/summarize_training.py results/w25_alelo_*
$P neural_network/fragments/summarize_test.py results/w25_alelo_*
$P neural_network/fragments/summarize_test.py --model mlp results/w25_alelo_*
```

Both read the model names **from the files**, so they serve the two training
lines without an argument: `lr`/`mlp` × `residuo`/`pooled` from
`train_fragments.py`, and `lr`/`lr_pseudo`/`mlp`/`mlp_pseudo` from
`train_allele.py`. The mean-pooling section is only printed when a
`residuo`/`pooled` pair is actually present, and the breakdown defaults to the
most capable model of whichever line is being read.

The second table of `summarize_test.py` is the one worth looking at first:
**if TEST falls clearly below VALIDATION, the epoch choice had been fitted to
VALIDATION's noise.** In the §0.19 matrix it did not — the largest deviation
across the 40 models was −0.0135 AP — and that is what makes the 0.83 an honest
estimate of generalisation. Neither tool chooses anything: they report.

---

## `train_allele.py` — the allele in the input (the chain in use, 2 Dec 2026)

Supersedes `train_fragments.py` for the current data chain: sliding windows of
25 aa, one row per **(window, allele)**, with the allele's NetMHCpan
pseudosequence as part of the input. It does not replace `train_fragments.py`,
which still owns the mean-pooling control and the secondary-structure arms.

One pass trains **four models**, all on the same batches in the same order:

| Model | Input | Parameters |
|---|---|---:|
| `lr` | `25×1024 → 1` | 25,601 |
| `lr_pseudo` | `25×1024 + 714 → 1` | 26,315 |
| `mlp` | `25,600 → 512 → 128 → 1` | 13,174,785 |
| `mlp_pseudo` | `25,600 → 512 → 128`, concat 714, `→ 1` | 13,175,499 |

`mlp_pseudo` is **late fusion**: the two hidden layers summarise the peptide
without seeing the allele, and the pseudosequence one-hot (34 positions × 21
letters, `X` included) joins the 128-dimensional summary at the final layer.
`lr` and `mlp` are the controls without the allele — without them a good number
would say nothing, because the dataset, the IEDB filtering, the partition and
the shape of the table all changed since §0.19.

There is **no mean-pooling arm**: finding Z already measured it (+0.079 ROC-AUC
and +0.135 AP in w21, +0.090 and +0.140 in w25), and repeating it would cost
half of every pass.

### Running it, in order

```bash
# 1. the compact training table — needs only the sequence inventory, so it can
#    be built while the embeddings are still being generated
python data_pipeline/scripts/embeddings/primary_structure/allele_dataset.py --build \
    --fragments data/fragments_w25_deslizante_20261202_alelo \
    --embeddings data/embeddings_prott5_w25_deslizante_20261202 \
    --splits data/splits_w25_alelo_20261202_justo/splits.parquet \
    --pseudo reference/alleles/pseudosequences_20261202/allele_pseudosequences.parquet \
    --out data/training_table_w25_alelo_20261202_justo

# 2. vector <-> sequence correspondence (the check nothing else would catch)
python data_pipeline/scripts/embeddings/primary_structure/allele_dataset.py \
    --out data/training_table_w25_alelo_20261202_justo --selftest --n 20000

# 3. the scaler, fitted on TRAIN only — AFTER the embeddings finish
python data_pipeline/scripts/embeddings/primary_structure/compute_scaler.py \
    --table data/training_table_w25_alelo_20261202_justo \
    --out data/scalers_w25_alelo_20261202/scaler.npz

# 4. training
CUDA_VISIBLE_DEVICES=0 python neural_network/fragments/train_allele.py \
    --table data/training_table_w25_alelo_20261202_justo \
    --scaler data/scalers_w25_alelo_20261202/scaler.npz \
    --out results/w25_alelo_primary --epochs 12
```

`--test` scores TEST once at the end, with the weights already chosen on
VALIDATION. `--only-present-chunks` restricts the run to the chunks already
on disk, which is for trying the plumbing out while the embeddings generate —
never for a result.

### Running the logistic regression and the MLP separately

`--models` picks a subset: `--models lr lr_pseudo` for the two linear models,
`--models mlp mlp_pseudo` for the two networks. Hyperparameters and
architecture are inherited from `train_fragments.py` unchanged — AdamW
`lr 1e-3`, weight decay 0.01, dropout 0.30, batch 2048, patience 3, seed 42,
`512 → 128 → 1` with LayerNorm and GELU — so the only thing that differs from
the §0.19 matrix is the input.

**The default is still all four in one pass, and splitting them costs
something real.** One epoch moves ~800 GB from disk, so the bottleneck is I/O,
not the GPU: four models cost almost what one costs, and they see the same
batches in the same order. Run them apart and that guarantee is gone — a
difference between `lr` and `mlp` from two separate runs also carries a
different batch order. `resultado.json` records `modelos_entrenados` and
`pasada_conjunta` so a later reader can tell which kind of comparison the
numbers support. The subset exists to split a night in two, not because it is
better.

`queue_allele.py` holds the arms of this line, defined once, and runs them on two
GPUs with the exit code of each arm deciding the queue's own (the lesson of
§0.19.6: a queue that reports `codigo 0` for an arm that died with a traceback
is worse than the failure). It checks the table and scaler exist **before**
taking a GPU, so a missing path fails in the first second instead of waiting
behind an arm of several hours.

```bash
P=/home/nap/miniconda3/envs/nap_env/bin/python
$P -u neural_network/fragments/queue_allele.py --arms control --dry-run
$P -u neural_network/fragments/queue_allele.py --arms only_lr only_mlp
```

### The augmented arm

`--build-augmented` builds the same table from `augmented.parquet`, which means
TRAIN carries the BLOSUM62 variants (method `repo`: one per position, 26 rows
per group) and **VALIDATION and TEST stay unaugmented**. The build aborts if
the augmentation manifest does not say `solo_train`, because a variant sits at
cosine 0.9883 from its original and splitting a group across partitions is
direct leakage (§0.21.2).

```bash
python data_pipeline/scripts/embeddings/primary_structure/allele_dataset.py \
    --build-augmented \
    --augmented data/augmented_w25_alelo_20261202_justo_repo \
    --fragments data/fragments_w25_deslizante_20261202_alelo \
    --embeddings <consolidated store> \
    --splits data/splits_w25_alelo_20261202_justo/splits.parquet \
    --pseudo reference/alleles/pseudosequences_20261202/allele_pseudosequences.parquet \
    --out data/training_table_w25_alelo_20261202_justo_aug
```

It needs the **consolidated** store, because the variants' vectors live in the
27 Nov store and the originals' in the current one; `consolidate_embeddings.py`
merges them into a single sorted inventory first.

Three columns make the relation to the control arm verifiable without
realigning anything: `pos_original` (the implicit `group_id` — the original and
its variants share it and are **not** independent observations), `es_original`
and `pos_mutada`. `--only-originals` filters the table down to the control
arm's rows, so the same table serves both runs.

`tests/test_allele_dataset.py` checks the property that nothing else would
catch: the augmented table's originals are *exactly* the control table's rows,
each variant differs from its original in one position and that position is the
declared one, and VALIDATION and TEST carry no variants at all. A break in any
of those would not raise, would not show in the loss, and would quietly make
the two arms incomparable.

### Two things to declare when reporting

- **Prevalence is uniform again, but only because the partition was recomputed
  on the expanded table**: 24.1083 % TRAIN, 24.1097 % VALIDATION, 24.1111 %
  TEST. Filtering the old partition instead gave 24.28 / 23.56 / 23.25 %,
  because expanding positives by allele (×1.72 overall) varies by family and by
  component while decoys contribute exactly one row each. `build_splits.py`
  now prefers `windows_alelo.parquet` for exactly this reason. Per family it is
  identical to two decimals in nine of eleven; H2-L and H2-IE have 13 and 175
  positives in total and cannot be balanced.
- **351 alleles give 316 distinct pseudosequences**, so 32 groups of alleles are
  indistinguishable in the input. That is the design, not a defect: the
  pseudosequence encodes the binding groove, not the allele's name.

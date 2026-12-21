# Stage 6 — embeddings

ProtT5 and SecondaryBERT **per residue**, their scalers and the loaders that
join them to the fragments. The authority on each script is its own docstring.

| Script | What it does |
|---|---|
| [`primary_structure/embed_fragments_prott5.py`](primary_structure/embed_fragments_prott5.py) | ProtT5 per residue, `(N, w, 1024)` fp16. |
| [`primary_structure/consolidate_embeddings.py`](primary_structure/consolidate_embeddings.py) | Inventory the sequences a table will ask for, and merge several stores into one. |
| [`primary_structure/compute_scaler_augmented_gpu.py`](primary_structure/compute_scaler_augmented_gpu.py) | Standardisation fitted **on TRAIN only**, per channel, on the GPU over the columnar table. **The only scaler left.** |
| [`primary_structure/allele_dataset.py`](primary_structure/allele_dataset.py) | Builds the training table and loads it, with the allele's pseudosequence in the input. |
| [`primary_structure/missing_from_store.py`](primary_structure/missing_from_store.py) | Which sequences a table asks for that the store does not hold. |
| [`primary_structure/extract_store_subset.py`](primary_structure/extract_store_subset.py) | Pull a compact store out of a big one. |
| [`primary_structure/check_scaler_transfer.py`](primary_structure/check_scaler_transfer.py) | Decide whether a scaler can be reused on another table. |
| [`secondary_structure/embed_structure_secondarybert.py`](secondary_structure/embed_structure_secondarybert.py) | SecondaryBERT per residue, `(N, w, 768)` fp16. **Closed line** (§0.19.3); kept until the negative result is written up. |

### Two scalers were deleted on 15 Dec 2026

`compute_scaler.py` **could not even start**: it imported `fragment_dataset`, a
module deleted long ago, and failed with `ModuleNotFoundError` -- only a stale
`.pyc` in `__pycache__` hid it. What had kept it was
`compute_scaler_augmented.py`'s own reasoning, "so as not to risk the path the
w21 and w25 scalers were fitted with, certified by their SHA-256" -- and **both
of those scalers are gone**, `scalers_w21` on 27 Nov and `scalers_w25` after it.

`compute_scaler_augmented.py` (CPU) read `--augmented`, the augmentation's
parquet, while the live table is columnar `.npy`. It was **not** the GPU
version's reference implementation either: `--selftest` there compares the GPU
accumulation against float64 NumPy **inside the same script** (relative
8.9e-08). Over 1,110,815,836 rows the CPU path is not runnable in practice.

`fragment_dataset.py` has not existed for some time; this index still listed it.
The loader is `allele_dataset.py`, and its docstring explains what it does
differently.

## Why nothing is mean-pooled

**The decisive argument is not dilution, it is irreversibility.** Any aggregate
can be derived from the per-residue vector; nothing can be recovered from the
average. And it costs not one second of GPU: the model already computes all `w`
residues, pooling just threw `w-1` of them away.

Measured, with its control: dropping the average is worth **+0.079 ROC-AUC and
+0.135 AP** (finding Z), and the average keeps only **31 %** of the per-residue
standard deviation (finding Y).

## Three things the historical pipeline did not do

1. **Only the unique fragment is embedded.** The same protein region is a decoy
   in several families, so 34 % of w21 rows repeat a sequence and only 28.9 % of
   the sliding windows are unique. Training joins by sequence through
   `index.parquet` (`fragmento → chunk, fila`). On the sliding variant that
   saves 71 % of the compute and the disk.
2. **No padding and no mask.** Every fragment of one configuration measures
   exactly `w`, so the batch is rectangular by construction.
3. **The `</s>` vector is stored separately**, in `chunk_*_eos.npy`, so the
   historical average can be reconstructed — the old code included the EOS in
   the mean (1/26 of the vector at w=25, a **3.8 % that is not a residue**), and
   that is why it cannot be reproduced from the residues alone.

For SecondaryBERT the opposite holds: the historical extraction averaged
`last_hidden_state[:, 1:-1, :]`, excluding `[CLS]` and `[SEP]`, so the
historical vector **is** reproduced exactly from the per-residue tensor.

## Deduplication key: by content, not by row

ProtT5 deduplicates by the **fragment sequence**; SecondaryBERT by the **Q3
string**, because the Q3 string is all its input is — 257,691 unique strings for
2,210,409 fragments in w21, 11.7 %, which is 8.3 GB instead of 71.3.

## The scaler: four decisions

1. **Per channel, not per (position, channel).** Not to save parameters: if each
   position were normalised with its own mean, **two identical residues in
   different positions would stop giving the same vector**, destroying the
   equivariance that justifies sharing weights. Checked, not assumed — the
   script also stores the per-position statistics and measures the deviation:
   interior 0.133σ against 0.395σ at the edges, a symmetric transformer boundary
   artefact (finding X) which in passing **validates that the windows are
   centred**, since an off-by-one would not come out symmetric.
2. **The 3 secondary-structure channels are not standardised.** They are
   one-hot: their mean is the frequency of each Q3 state, and dividing by it
   turns an indicator into a number with no interpretation.
3. **Weighted by multiplicity.** The embeddings store the **unique** fragment,
   but TRAIN's distribution is that of the **rows**: 1,720,042 unique fragments
   for 2,494,946 rows, mean multiplicity 1.451, maximum 341.
4. **One scaler per TRAIN set**, not one for everything. The arm that keeps the
   contradictions has a different TRAIN and needs its own.

## The shuffle: a window of several chunks, regrouped each epoch

The embeddings do not fit in RAM and shuffling row by row would mean a random
43 KB read per example spread across every file. But shuffling in blocks of one
chunk has a trap of its own: **the sequences were written in alphabetical
order**, so a chunk holds fragments that all start with the same prefix and a
batch drawn from one chunk would be strongly correlated. So `M` chunks are
opened at a time, all their rows shuffled together, and **which chunks go
together is reshuffled every epoch**.

## The check that really matters

`--selftest` verifies the **vector ↔ sequence** correspondence without needing
the model: each chunk carries its `chunk_*_seq.txt` with the sequences in the
order the `.npy` rows were written, so it is enough to check that line `r` of
that file is exactly the sequence of row `r`.

**If that translation were wrong, training would learn from vectors that do not
match their labels, and no result would give it away** — not a high loss, not a
low metric, not a warning.

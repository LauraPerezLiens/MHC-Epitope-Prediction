# Stage 4 — build the training examples

| Script | What it does |
|---|---|
| [`epitope_classification.py`](epitope_classification.py) | **Sliding** variant: every 25-aa window with step 1, one row per window. |
| [`build_fragments.py`](build_fragments.py) | **Centred** variant: Wert2021's method, one positive per epitope plus non-overlapping decoys. |
| [`mark_centered_subset.py`](mark_centered_subset.py) | Mark inside the sliding variant which rows are the centred one. |
| [`attach_secondary_structure.py`](attach_secondary_structure.py) | Cut the per-protein Q3 prediction down to the window, verifying the match row by row. |
| [`mark_contradictions.py`](mark_contradictions.py) | Mark as a column the rows whose label contradicts another family's. |
| [`augment_blosum62.py`](augment_blosum62.py) | BLOSUM62 augmentation, both methods, **TRAIN only**. |

## The two variants, and why both exist

They are two formulations of the same problem and **they are not comparable with
each other, nor do they give the same prevalence**. Under the live label, by the
annotated coordinate, the sliding variant comes out at **11.34 %**
(`fragments_w25_coord_20261214`, 53,513,390 rows); under the label by sequence it
was 15.63 %, and the centred one 24.91 %. The sliding one multiplies the rows by
~22 and reintroduces the overlap the centred one avoided (neighbouring windows share 24 of 25 residues, so the
rows are **not independent observations** and the example count is far larger
than the information count — say so when reporting dataset sizes). The centred
one keeps row independence but depends on there being proteome left over for
decoys, which is finding W.

**The sliding variant contains the centred one**, measured on 1 Dec 2026:
2,467,563 of 2,477,109 centred fragments are in it (99.615 %), and **a centred
positive that the sliding one calls a decoy: 0, in all 11 families**. So the
centred arm no longer needs a data chain of its own — it is a filter over the
sliding one, via the `centrado` column.

## The seven defects of Wert2021's generator, corrected here

`reference/neoantigenpred_zip/.../peptides_extraction.py` had: empty windows at
the N terminus, truncated positives at the C terminus, an off-by-one when
excising, a tolerant Smith-Waterman that placed the epitope where it was not,
order-dependent deduplication, a deliberate skip of the first protein and a
silent discard of the tail. Here the window **shifts inwards** so it always
measures exactly `w`, IEDB's coordinates **are verified** against the sequence
and, if they fail, the peptide is located as an exact substring, and in a
positive/decoy collision **the positive wins**.

## Secondary structure: predicted on the WHOLE protein, then cut

Never on the isolated fragment: ProteinUnet needs context, and a 25-aa stretch
taken out of its protein gives a different and worse prediction. And cutting is
free — **32,922 predictions instead of 53.5 million windows**; the live store is
`data/secondary_structure_20261215`.
`attach_secondary_structure.py` **verifies row by row that the protein stretch is
identical to the fragment**; if it is not, no structure is assigned and the row
is marked. Assigning it without checking would misalign the structural data from
the sequence data: a silent and serious error.

## Augmentation: TRAIN only, and the script refuses without a partition

A variant sits at cosine 0.9883 from its original, so if one falls in TRAIN and
the other in TEST **the leakage is direct**. `--splits` is mandatory and the
script **aborts** if the partition has no TRAIN rows, listing the values it
found — a silent empty augmentation is worse than a crash.

`group_id` ties each original to its variants and **is the unit of statistical
independence**: 26 rows of one group are not 26 observations, and no later
partition, shuffle or sampling may separate them.

> 🔴 **What was already measured, and does not go away because the augmentation
> now exists:** the variants sit at distance 6.60 from the original after the
> scaler, **closer to each other than the distance separating genuinely opposite
> labels (12.71)**, so they add no information about the target. Wert2021 never
> wrote variants to disk; its published gain (+7.6 % precision) comes from the
> **BLOSUM62 post-process at inference**, which has two independent backings
> (Wert2021 and Ballesteros 2022) and is still not implemented.

# Stage 3 — the allele

The historical pipeline put **276 alleles into 11 family labels** (HLA-B 125
alleles, HLA-A 81, HLA-C 33), and that collapse is the structural explanation of
most of the ceiling: within one family the alleles share only half the groove —
H2-Kb and H2-Kd coincide in **17 of 34** pseudosequence positions, **fewer** than
H2-Kb and H2-Db (20/34), which are different families. Since 24 Nov 2026 the
allele is kept verbatim and the family is only a mechanism for enumerating
queries, **never a label**.

The six are **one chain, not a menu**, and they are listed in the order they run.
Each of the first three reads what the one above it wrote: rule R2 of
`finalize_allele_labels.py` says so in as many words -- `tipaje_donante` is
"already applied upstream", so `finalize` inherits the rescue and cannot redo it.
Dropping any of them would make `data/data_raw_full_20261201_clean_final`
unreproducible. `build_allele_pseudosequences.py` is the one that does not read
the chain: it reads the reference tables, and its output joins at step 5.

| # | Script | What it does | What of the live data it wrote |
|---|---|---|---|
| 1 | [`rescue_allele_from_typing.py`](rescue_allele_from_typing.py) | Recover the allele from the donor's typing and the cell line, for rows IEDB leaves unresolved. | `reference/alleles/allele_rescue_20261201/` — the **29,156** rows resolved by typing |
| 2 | [`apply_allele_rescue.py`](apply_allele_rescue.py) | Apply that rescue table to the clean export. | the rescued export |
| 3 | [`finalize_allele_labels.py`](finalize_allele_labels.py) | Resolve the final label per row by eight rules and **delete what no rule resolves**. | **`data/data_raw_full_20261201_clean_final/`**, the live input of the windows |
| 4 | [`build_allele_pseudosequences.py`](build_allele_pseudosequences.py) | Build the per-allele 34-aa pseudosequence table, class I and class II. **Side input: reads the reference tables, not the chain.** | `reference/alleles/pseudosequences_20261214/`, which the training table records by hash `fae896a9…` |
| 5 | [`attach_allele_pseudosequence.py`](attach_allele_pseudosequence.py) | Attach the pseudosequence as a column: **one row per (window, allele)**. | `data/fragments_w25_coord_20261214_alelo/` |
| 6 | [`collapse_to_one_row_per_window.py`](collapse_to_one_row_per_window.py) | Collapse it back to **one row per window**, keeping the allele columns. | **`data/fragments_w25_coord_20261214_ventana/`, the table the training reads** |

## Why 34 amino acids

It is not an arbitrary number nor a hyperparameter: they are the **polymorphic
MHC positions lying within 4.0 Å of a heavy atom of the bound peptide, with the
side chain pointing towards it**, identified on representative crystal
structures. That is, the binding groove reduced to the residues that (a) touch
the peptide and (b) vary between alleles. It includes two positions that make
contact through water (118 and 158). What the pseudosequence encodes is
therefore not "the allele" but **the chemistry of the pocket the peptide sees**,
and that is what makes the method pan-specific: alleles never seen in training
are interpolated by groove similarity.

**Class II also uses 34**: 15 from the α chain and 19 from the β chain, built with
the same 4.0 Å criterion (Karosiene et al., NetMHCIIpan-3.0). In HLA-DR the
polymorphism is almost all in the β chain, while in DP and DQ both chains are
polymorphic — which is why DQ is harder, and the most concrete prediction in
favour of feeding the allele in: **DQ is where it should show first** (it is the
only family below 0.70 with enough data).

Reference tables and their provenance:
[`../../../reference/pseudosequences/README.md`](../../../reference/pseudosequences/README.md).

## What has to be declared about these labels

- **The allele label is mostly inferred.** In H2-K only **0.7 %** has direct
  attribution and 95.9 % comes from the elution antibody, which does not
  distinguish alleles of the same family. In HLA-A **42.7 %** is "inferred
  statistically by motif", that is **it comes from a predictor**.
- **Circularity in `tcell`:** `MHC binding prediction` as the allele's evidence
  code is **35,067 rows, 20.00 % of `tcell`**. Training on them is learning
  another model's output. It does not appear once in `mhc_export`.
- **Low-resolution labels are NOT kept any more.** They were, until
  `finalize_allele_labels.py` ran on 1 Dec: it keeps 2,043,700 rows of 2,152,988
  and **deletes 109,288** by rule R7, whatever no rule could take down to a
  molecule. The biggest block is bare `HLA-DR`, **64,293 rows**, then bare
  `HLA-DQ` 8,892 and `HLA-DP` 6,075. The reason is that this stage exists to feed
  the allele in as a pseudosequence, and `HLA-DR` is not one molecule but 82: a
  row that does not name a molecule cannot be given a groove. They were real
  presented peptides — 99.7 % of the bare `HLA-DR` rows come from elution with a
  pan-DR antibody (LB3.1, L243, Tu36), which pulls down every DR molecule at once
  — so **a peptide-level model with no allele in the input could still use them**,
  by rebuilding the export from `data_raw_full_20261126` without this stage.
- **What the eight rules assigned**, for the record: `iedb` 1,898,113,
  `estudio_curado` 83,332, `tipaje_donante` 29,156, `dominancia_drb1` 21,065,
  `normalizacion_dra` 7,512, `serotipo_dominante` 3,264, `serotipo_exacto` 712,
  `ld_cadena_suelta` 546. Any analysis can be redone excluding the rules one is
  not convinced by: `alelo_origen` records which one resolved each row.

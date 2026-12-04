# Stage 3 — the allele

The historical pipeline put **276 alleles into 11 family labels** (HLA-B 125
alleles, HLA-A 81, HLA-C 33), and that collapse is the structural explanation of
most of the ceiling: within one family the alleles share only half the groove —
H2-Kb and H2-Kd coincide in **17 of 34** pseudosequence positions, **fewer** than
H2-Kb and H2-Db (20/34), which are different families. Since 24 Nov 2026 the
allele is kept verbatim and the family is only a mechanism for enumerating
queries, **never a label**.

| Script | What it does |
|---|---|
| [`build_allele_pseudosequences.py`](build_allele_pseudosequences.py) | Build the per-allele 34-aa pseudosequence table, class I and class II. |
| [`rescue_allele_from_typing.py`](rescue_allele_from_typing.py) | Recover the allele from the donor's typing and the cell line, for rows IEDB leaves unresolved. |
| [`apply_allele_rescue.py`](apply_allele_rescue.py) | Apply that rescue table to the clean export. |
| [`finalize_allele_labels.py`](finalize_allele_labels.py) | Resolve the final label per row and declare what stays unresolved. |
| [`attach_allele_pseudosequence.py`](attach_allele_pseudosequence.py) | Attach the pseudosequence as a column. |
| [`rows_lost_per_allele.py`](rows_lost_per_allele.py) | Count what each filter costs, per allele. |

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
- **Low-resolution labels are kept** (`HLA-DR` bare, `HLA-DRB1`, `H2-k class I`):
  211,598 rows (10.76 %), and HLA-DR would lose 45.14 % without them. They are
  real presented peptides, just not attributable to one allele — 99.7 % of the
  bare `HLA-DR` rows come from elution with a pan-DR antibody (LB3.1, L243,
  Tu36), which pulls down every DR molecule at once. Usable for a peptide-level
  model, but **they must be excluded from any experiment that feeds the allele in
  as a pseudosequence**, since `HLA-DR` is not one molecule but 82.

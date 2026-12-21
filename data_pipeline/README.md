# Data pipeline

The code that turns IEDB and UniProt into trainable examples. **The stage index,
with the order and the commands, is [`scripts/README.md`](scripts/README.md)**;
the authority on each script is its own docstring.

```text
IEDB mhc_export, 11 families          UniProt parent proteins
        │                                      │
        └──────────────┬───────────────────────┘
                       ▼
   1 download  →  2 clean  →  3 alleles  →  4 fragments  →  5 splits
                                   │                            │
                                   └──────► 6 embeddings ◄───────┘
                                        ProtT5 + SecondaryBERT
```

SecondaryBERT was pretrained separately, from UniRef50 clustered at 30 % identity
through ProteinUnet to masked-language modelling; see
[`scripts/secondary_structure_models/`](scripts/secondary_structure_models/README.md).
“UniRef30” names the local clustered representative set, not an official UniRef
release. **That line is closed as a negative result** (eight converging lines of
evidence), and its corpus was deleted on 15 Dec 2026, so rebuilding it would mean
downloading UniRef50 again. The branch is drawn above because the checkpoint and
the scripts are still here until the negative result is written up.

## Running it

Commands run from the `lperez_nn/` project root. The [environment
specification](../env/nap_env.yml) records the current `nap_env`; ProteinUnet
prediction needs the separate [`proteinunet_env`](../env/proteinunet_env.yml),
which pins a TensorFlow/Keras compatible with the saved model. See [environment
setup](../env/README.md).

Datasets and weights are excluded from git. **There are no archived inputs left
to restore**: `data/used_data/` was deleted on 15 Dec 2026, so stage 1 is re-run
from `data/data_raw_full_20261126`, the only copy of the raw data, and a fresh
download will not be that universe -- IEDB publishes no release. See [local
data](../data/README.md). Default
paths resolve from each script's location, so they do not depend on a username
or on the working directory; CLI path options override them.

## How to read the dataset

- **A positive window contains a recorded positive epitope entire.** The other
  windows are labelled negative but are **not** experimentally verified
  negatives: the problem is positive-unlabeled.
- **The label is by the ANNOTATED COORDINATE**, Laura's decision of 14 Dec 2026:
  a window is positive when it contains, entire, an epitope **at the position
  IEDB annotates for it**. Until that date it was the other way round -- by
  sequence, so a peptide known as an epitope of the family made every window
  containing it positive, wherever it came from. That earlier rule rested on a
  real measurement (in H2-K, 38,682 distinct epitope sequences occur 84,007 times
  across the family's proteins, 2.17 occurrences per peptide) but it asserts
  presentation at positions where nobody measured it. **Labelling by coordinate
  is why the live prevalence is 11.34 % and not 15.60 %.**
- **One row per window, not one per epitope contained.** A window with ten
  epitopes is one example, not ten. The epitopes and alleles it contains are
  annotation in columns.
- **Sliding rows are not independent observations.** Neighbouring windows share
  24 of 25 residues, so the example count is far larger than the information
  count. Say so when reporting dataset sizes.
- **BLOSUM62 variants inherit the original's label**, and the mutant's structure
  is not predicted independently. They exist only in TRAIN, and `group_id` ties
  each variant to its original: those rows must never be separated by a later
  partition or sample.
- **The allele is kept verbatim.** The family is a mechanism for enumerating
  queries, never a label. `HLA-A` is not a haplotype: it is hundreds of alleles
  with incompatible binding motifs.

Historical artefact formats, the certified-D1 contract and the planned D2 are in
[`../docs/archive/NAP_CNB_v2_retirado.md`](../docs/archive/NAP_CNB_v2_retirado.md), parte D.
**D1 is closed and D2 was never built**, so that document is history, not a
contract in force.

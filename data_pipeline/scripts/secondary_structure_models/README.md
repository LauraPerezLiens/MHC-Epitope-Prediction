# The Q3 models

Not a pipeline stage: these are the models that **supply** stage 4. ProteinUnet
predicts the three-state structure of a protein; SecondaryBERT learns a
representation of those strings.

| Script | Model | What it does |
|---|---|---|
| [`predict_secondary_structure.py`](predict_secondary_structure.py) | ProteinUnet | Predict Q3 (C/H/E) for whole proteins. Needs `proteinunet_env`. |
| [`extend_secondary_structure_store.py`](extend_secondary_structure_store.py) | ProteinUnet | **Extend the store**: work out which parent proteins are missing, predict only those, and verify the whole thing on writing. |
| [`build_secondary_mlm_dataset.py`](build_secondary_mlm_dataset.py) | SecondaryBERT | Build the masked-language-modelling corpus of Q3 strings. |
| [`train_secondary_mlm.py`](train_secondary_mlm.py) | SecondaryBERT | Pretrain it. |
| [`validate_secondary_mlm.py`](validate_secondary_mlm.py) | SecondaryBERT | Validate it: perplexity 1.29, macro-F1 0.874. |

ProteinUnet runs in **sliding windows of 1,024 residues with 200 of overlap**,
averaging probabilities before assigning states. Measured accuracy on this
server: 0.7089 over 10 proteins, against the 0.7353 the ProteinUnet paper
declares.

**The structure is predicted on the WHOLE protein and cut afterwards**, never on
the isolated fragment: ProteinUnet needs context, and a 21-25 aa stretch taken
out of its protein gives a different and worse prediction. Cutting is free --
32,922 predictions instead of millions of windows.

Live store: **`data/secondary_structure_20261215`**, rebuilt on 15 Dec by
`extend_secondary_structure_store.py` against `parent_proteins_20261214`:

| | |
|---|---:|
| Proteins | **32,922** |
| — `historico_20260529` | 30,933 |
| — `proteinunet_20261125` | 1,320 |
| — **`proteinunet_20261215`** | **669** |
| Coverage of the live parent proteins | **99.39 %** (32,738 of 32,939) |
| Without structure | 201, **every one of them non-canonical** (`B`/`U`/`X`/`Z`) |
| Entries of the previous store pruned or altered | **0** |

The 669 new ones took 1 min 42 s **on CPU** (59 of them longer than 1,024
residues, sliced with overlap; zero rejected for invalid residues), deliberately
leaving the GPUs to the scaler. Verified on writing: length of structure equals
length of sequence, alphabet only C/H/E, no duplicate accessions, and sequences
identical to the parent proteins'.

The predecessor, `secondary_structure_20261125` (32,253 proteins), is redundant:
checked on 15 Dec, **all** its accessions are in the new store and **not one
structure differs**.

> 🔴 **This line is closed as a negative result, and that is a legitimate
> contribution.** Eight independent lines of evidence converge: Guillén 2021 got
> 0.70–0.73; Sánchez 2024 never isolated its contribution; the ablation gives
> **+0.0088 over counting C/H/E in the window with a logistic regression** and a
> **negative** contribution over ProtT5 alone; SecondaryBERT on its own gives
> 0.6014; structure resolves only 4.3 % of the label contradictions; and in both
> windows **SecondaryBERT with 16,128–19,200 features ties with the one-hot's
> 63–75** (w21 0.6223 vs 0.6220; w25 0.6252 vs 0.6256). That last row removes the
> scale objection: it is not that 3 channels drown, it is that **Q3 holds no
> information ProtT5 does not already have** — which was predictable by
> construction, since SecondaryBERT's input is exactly the C/H/E string the
> one-hot encodes without loss.
>
> If it is to be rescued, the route is not insisting on the same representation
> but changing it — structure per residue of the peptide-MHC complex rather than
> of the isolated peptide — and that is a new hypothesis to be measured, not a
> continuation.

## Why the SecondaryBERT scripts are still here

**Laura's decision of 15 Dec 2026: they stay until the negative result is
written up.** `build_secondary_mlm_dataset.py`, `train_secondary_mlm.py`,
`validate_secondary_mlm.py` and
[`../embeddings/secondary_structure/embed_structure_secondarybert.py`](../embeddings/secondary_structure/embed_structure_secondarybert.py)
produce nothing the live pipeline reads, and the MLM corpus they build was
deleted with `data/used_data/` on 15 Dec, so rebuilding it would mean
downloading UniRef50 again.

They are kept for one reason: priority §0.5.6 is to **publish this line as a
negative result**, and writing it up means describing honestly the model that
produced it — 12 layers, 768 dimensions, a vocabulary of 8 pieces, perplexity
1.29, macro-F1 0.874. **When that is written, all four can go in one commit.**
The ProteinUnet pair is a different matter and stays either way: it supplies
stage 4 and it ran on 15 Dec.

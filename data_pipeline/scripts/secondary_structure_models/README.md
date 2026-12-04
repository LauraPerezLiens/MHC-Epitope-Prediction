# The Q3 models

Not a pipeline stage: these are the models that **supply** stage 4. ProteinUnet
predicts the three-state structure of a protein; SecondaryBERT learns a
representation of those strings.

| Script | Model | What it does |
|---|---|---|
| [`predict_secondary_structure.py`](predict_secondary_structure.py) | ProteinUnet | Predict Q3 (C/H/E) for whole proteins. Needs `proteinunet_env`. |
| [`build_secondary_mlm_dataset.py`](build_secondary_mlm_dataset.py) | SecondaryBERT | Build the masked-language-modelling corpus of Q3 strings. |
| [`train_secondary_mlm.py`](train_secondary_mlm.py) | SecondaryBERT | Pretrain it. |
| [`validate_secondary_mlm.py`](validate_secondary_mlm.py) | SecondaryBERT | Validate it: perplexity 1.29, macro-F1 0.874. |

ProteinUnet runs in **sliding windows of 1,024 residues with 200 of overlap**,
averaging probabilities before assigning states. Measured accuracy on this
server: 0.7089 over 10 proteins, against the 0.7353 the ProteinUnet paper
declares.

Consolidated store: `data/secondary_structure_20261125`, **32,253 proteins
(99.41 %)**, with a `fuente` column distinguishing `historico_20260529` from
`proteinunet_20261125`. Global split C 47.07 %, H 38.07 %, E 14.87 %.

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

# The data pipeline, by stage

Seven stages, in the order they run. Each directory holds the scripts of one
stage and a README that is **only a map**: the authority on what a script does,
what it verifies and what it writes is **its own docstring**, which carries the
measured numbers and the reasons. Keeping the detail in one place is deliberate
— the previous layout repeated it in the README and the two drifted apart.

Run everything from the project root with `nap_env`, except ProteinUnet
prediction, which needs `proteinunet_env`; see [environment
setup](../../env/README.md).

```bash
P=/home/nap/miniconda3/envs/nap_env/bin/python
```

| Stage | Directory | What it does |
|---|---|---|
| 1 | [`download/`](download/README.md) | Pull assays from IEDB and the parent proteins from UniProt. |
| 2 | [`clean/`](clean/README.md) | Project the raw export onto a working set and validate it. **Dropping what has no assignable allele moved to stage 3**, rule R7, which does it one step earlier; `drop_serotype_rows.py` was deleted on 15 Dec. |
| 3 | [`alleles/`](alleles/README.md) | Resolve the allele label and attach its NetMHCpan pseudosequence. |
| 4 | [`fragments/`](fragments/README.md) | Build the training examples: windows, secondary structure, contradictions, BLOSUM62 augmentation. |
| 5 | [`splits/`](splits/README.md) | TRAIN / VALIDATION / TEST by connected component of the protein–fragment graph. |
| 6 | [`embeddings/`](embeddings/README.md) | ProtT5 and SecondaryBERT per residue, the scalers and the loaders. |
| — | [`secondary_structure_models/`](secondary_structure_models/README.md) | The Q3 models themselves: ProteinUnet prediction and SecondaryBERT pretraining. Not a stage: it supplies stage 4. |

[`pq.py`](pq.py) sits beside the stages and belongs to none: it looks inside a
Parquet file or directory without loading it, which Data Wrangler cannot do on a
table of hundreds of millions of rows.

Training lives outside this tree, in
[`../../neural_network/fragments/`](../../neural_network/fragments/README.md).

## Why this layout

Until 4 Dec 2026 fourteen of the sixteen scripts that built the dataset lived in
`data_download/`, which downloads nothing, and the stages named in the index
(`data_shuffling`, `data_splitting`, `embedding_concatenation`,
`data_archiving`, `global_epitope_labels`) had been deleted without updating the
index. The historical text, and the diagnostics of the pipeline that no longer
exists, are in git history and in [`../../reports/archive/`](../../reports/archive/).

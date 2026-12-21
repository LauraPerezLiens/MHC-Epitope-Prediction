# MHC epitope prediction — NAP-CNB

Research pipeline for predicting **MHC presentation**: given a peptide (and,
in the current line, its allele), will it be eluted from that MHC molecule?
It builds the dataset from IEDB and UniProt, represents each window with
**ProtT5 per residue**, and trains logistic regression and an MLP on it.

Doctoral research in computational biology and cancer immunotherapy at the
Spanish National Centre for Biotechnology (CNB-CSIC).

> **The authority on the current state of the project is `CLAUDE.md`**, which
> lives only on this server and is not versioned. This README describes the
> repository; it does not replace that document.

## What the pipeline does

```text
IEDB (mhc_export, 11 families)  +  UniProt parent proteins
  → clean export: three core filters, a faithful inventory
  → the allele resolved verbatim + its 34-aa NetMHCpan pseudosequence
  → 25-aa windows (sliding, step 1) labelled by sequence containment
      + Q3 secondary structure, cut from the whole-protein prediction
      + BLOSUM62 augmentation (TRAIN only)
  → TRAIN/VALIDATION/TEST by connected component of the protein–fragment graph
  → ProtT5 per residue, fp16, (N, w, 1024) — no mean pooling
  → scaler fitted on TRAIN only → LR and MLP → selection on VALIDATION,
    TEST scored once
```

Two things are worth knowing before reading any number:

- **The target is presentation, not affinity or immunogenicity.** 98.64 % of the
  data is MS elution. Comparisons with NetMHCpan/MHCflurry must use their
  *eluted ligand* modes.
- **Not promoting the mean.** Dropping mean pooling is worth **+0.079 ROC-AUC
  and +0.135 AP** with everything else held constant (finding Z) — far more than
  going from a linear model to an MLP over averaged vectors (+0.019).

## Repository structure

| Directory | Contents |
|---|---|
| [`data_pipeline/scripts/`](data_pipeline/scripts/README.md) | The pipeline, in seven stages: download, clean, alleles, fragments, splits, embeddings, Q3 models |
| [`neural_network/fragments/`](neural_network/fragments/README.md) | Training, the experiment queue and the result summaries |
| [`docs/`](docs/README.md) | Pipeline documentation; `archive/` holds the historical documents |
| [`env/`](env/README.md) | Conda environments: `nap_env` and `proteinunet_env` |
| [`reference/`](reference/pseudosequences/README.md) | Pseudosequence tables, allele rescue, third-party code |
| [`tests/`](tests/README.md) | Integrity and contract tests |
| [`data/`](data/README.md), [`model/`](model/README.md), [`results/`](results/README.md) | Inventories. The artefacts themselves are outside git |
| [`reports/`](reports/README.md) | Audit reports; `archive/` holds those of the retired pipeline |

A clone contains code and documentation. Datasets, fitted scalers, weights,
training outputs and logs are excluded from git, so a clone does not hold the
artefacts needed to run every stage.

## Setup

```bash
conda env create -f env/nap_env.yml && conda activate nap_env
conda env create -f env/proteinunet_env.yml   # ProteinUnet inference only
```

Default data and model paths resolve from the project location, so they do not
depend on a username or on the working directory. See [environment
setup](env/README.md) and the [stage index](data_pipeline/scripts/README.md).

## Tests

```bash
python -m unittest discover -s tests -t . -v
```

[GitHub Actions](.github/workflows/cpu-checks.yml) runs the CPU tests, syntax
checks and focused Ruff checks in an independent minimal environment. See [test
coverage](tests/README.md).

## Evaluation scope

A positive window contains a recorded positive epitope entire; the other windows
are labelled negative **without experimental confirmation**. The problem is
therefore positive-unlabeled, and so was Wert2021's: the difference is not that
it had real negatives, it is how the decoys were built.

The current protocol selects the checkpoint on **VALIDATION** by average
precision, evaluates **TEST once** at natural prevalence, and partitions so that
**no protein and no fragment sequence** crosses splits. Three limits are
declared rather than fixed: **publication leakage** (370 of 1,146 `pmid` cross
splits; the `--unit pmid` control is pending), **the allele label is mostly
inferred** rather than directly attributed, and **no comparison against
NetMHCpan or MHCflurry on a common test set** has been run yet, which is a
requirement for publishing.

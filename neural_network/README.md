# Neural networks

Everything current lives in [`fragments/`](fragments/README.md): the trainer
(`train_allele.py`, eight models in one pass with the allele as groove, one-hot
or family) and the two summaries that read its records. The matrix trainer
`train_fragments.py` and the queue `queue_allele.py` were deleted on 15 Dec
2026 — the first because its data chain no longer exists, the second because its
four hardcoded paths had been dead since 15 Dec and one of them never existed.

The historical trainers (`MLP/` and `logistic_regression/`) were removed: they
read `data_input_nn_shuffled_concatenate`, which the pipeline no longer
produces, and they carried four protocol defects that the current loop fixes —
partitioning by row instead of by group, selecting the best model by **TEST**
loss (their VALIDATION branch was unreachable code, depending on an argument the
parser did not have), forcing a 50/50 evaluation instead of natural prevalence,
and never computing average precision.

Pretrained embedding weights are in [`../model/`](../model/README.md); the tools
that generate the embeddings are in
[`../data_pipeline/scripts/embeddings/`](../data_pipeline/scripts/embeddings/README.md).

> **How much of the historical MLP's advantage was leakage: about 75 %.** With a
> row-level partition the gap over logistic regression was +0.105 ROC-AUC; with
> a clean partition by connected component it is +0.025. The extra capacity was
> not learning generalisable structure, it was memorising the groups present in
> both TRAIN and TEST (99.70 % of groups were in more than one split).

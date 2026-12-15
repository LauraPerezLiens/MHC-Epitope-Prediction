# Training outputs

Only this README is versioned. Metrics, checkpoints, logs and evaluation caches remain local.

> **Emptied on 9 Dec 2026.** The 20 `w21_*` and `w25_*` run directories, the
> historical MLP run, `nap_cnb_v2_training`, `nap_cnb_v2_protein_split` and
> `logistic_regression_balanced` were all deleted — 3.3 GB — because the data
> chain is being rebuilt on the consolidated embedding store and none of those
> runs will be repeated as they were. **Every metric was extracted first into
> [`reports/RESULTADOS_ARCHIVO_20261209.md`](../reports/RESULTADOS_ARCHIVO_20261209.md)**:
> aggregate for the four models, broken down by family and by species, with each
> arm's provenance (commit, scaler digest, arguments, rows, prevalence), plus the
> closing line of all 78 deleted logs. What is gone and cannot be recovered: the
> weights (`best_*.pt`, 1.2 GB), the per-epoch `history.jsonl`, and D1's
> prediction parquets, which §0.5.2 named as the input of the BLOSUM62
> post-processing at inference. Their input data had already been deleted on
> 27 Nov, so none of it was reproducible anyway.
>
> What stayed here: `RESULTADOS.md` (the D1 summary) and
> `_informes_archivados_20261124.tar.zst`.
>
> **`w25_alelo_primary/` went on 15 Dec 2026** (101 MB), by Laura's decision,
> together with the only scaler that made it usable,
> `data/scalers_w25_alelo_20261202/`. Its three epochs are the pseudosequence
> arm of the 2 Dec chain, and **their metrics are already written up** in
> [`../reports/RESULTADOS_ARCHIVO_20261209.md`](../reports/RESULTADOS_ARCHIVO_20261209.md)
> §3, finding included: the pseudosequence lifts ROC-AUC from 0.6930 to 0.7693
> globally but only +0.0011 measured *within* each allele — it stratifies, it
> does not discriminate. What went is the weights
> (`best_mlp.pt` `6de081f3…`, `best_mlp_pseudo.pt` `7b172d9f…`) and the
> `history.jsonl` (`38974bd6…`). They could not have been scored anyway: that
> chain's windows, splits and embedding store were deleted on 15 Dec, and the
> scaler's own audit had already ruled it `reutilizable: false` against the
> consolidated store.
>
> **The five `resumen_*.csv` were deleted on 13 Dec 2026**: they summarised the
> 20 run directories that no longer exist, and the metrics are in
> `RESULTADOS_ARCHIVO_20261209.md`. Regenerating them is impossible, which is
> the point of having extracted the archive first.


## Interpretation

The historical MLP uses TEST STAGE to select BEST. In the audited historical comparison, TEST STAGE and TEST ALL each contained 58,012 unique rows and shared 36. TEST ALL is therefore a partially overlapping diagnostic for that comparison. Report the sample, dataset, scaler, mode and checkpoint when comparing runs.

The v2 hook selects by VALIDATION loss and evaluates TEST at the end. D1 uses original observations and exact-primary partitioning. D2 remains planned. Natural LR reports histogram-based average precision. A synthetic bin collision gave 0.5 where exact ranking gave 1.0. Global ROC-AUC can also differ from the mean of per-chunk ROC-AUC values.

A checkpoint supplies training state for its own protocol. Reproduction also needs the matching dataset and split manifests, scaler, configuration, code and evaluation sample. Some diagnostic scripts replace individual CSV and JSON files at their output paths. Use a separate destination to preserve prior reports.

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
> What stayed here: `RESULTADOS.md` (the D1 summary),
> `_informes_archivados_20261124.tar.zst`, and `w25_alelo_primary/`, the three
> interrupted epochs of the pseudosequence arm, which is a live result rather
> than a superseded one — its weights are independent of the addressing the
> merge changed.
>
> **The five `resumen_*.csv` were deleted on 13 Dec 2026**: they summarised the
> 20 run directories that no longer exist, and the metrics are in
> `RESULTADOS_ARCHIVO_20261209.md`. Regenerating them is impossible, which is
> the point of having extracted the archive first.


## Interpretation

The historical MLP uses TEST STAGE to select BEST. In the audited historical comparison, TEST STAGE and TEST ALL each contained 58,012 unique rows and shared 36. TEST ALL is therefore a partially overlapping diagnostic for that comparison. Report the sample, dataset, scaler, mode and checkpoint when comparing runs.

The v2 hook selects by VALIDATION loss and evaluates TEST at the end. D1 uses original observations and exact-primary partitioning. D2 remains planned. Natural LR reports histogram-based average precision. A synthetic bin collision gave 0.5 where exact ranking gave 1.0. Global ROC-AUC can also differ from the mean of per-chunk ROC-AUC values.

A checkpoint supplies training state for its own protocol. Reproduction also needs the matching dataset and split manifests, scaler, configuration, code and evaluation sample. Some diagnostic scripts replace individual CSV and JSON files at their output paths. Use a separate destination to preserve prior reports.

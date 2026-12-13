#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
summarize_test.py — The TEST table of the arms already scored.

Deliberately kept apart from `summarize_training.py`, which only looks at
VALIDATION. Mixing the two partitions in one CSV is the easiest way to quote a
TEST number six months from now believing it was VALIDATION's, or the other way
round. Every row carries its `particion` column.

WHAT IT PRINTS
--------------
  1. The arms x models table on TEST (ROC-AUC, AP, lift).
  2. **VALIDATION against TEST for the same model.** This is the check that
     gives meaning to having chosen the epoch on VALIDATION: if TEST falls well
     below, the epoch choice had been fitted to VALIDATION's noise.
  3. The effect of mean pooling on TEST (`*_residuo` against `*_pooled`), which
     is the control of §0.18.1.
  4. Breakdown by family and by species of the model given.

**Scoring the ten arms on TEST is a legitimate ablation table, but the primary
configuration has to have been fixed beforehand, on VALIDATION.** Picking the
best of the ten by TEST after the fact would be selecting on TEST through the
back door (§0.18.2). This tool chooses nothing: it reports.

Note on naming: the keys of `resultado.json` and the CSV column and file names
stay in Spanish on purpose. They name data already written to disk by
`train_fragments.py`, so renaming them here would only desynchronise the code
from the files.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P neural_network/fragments/summarize_test.py results/w21_*
    $P neural_network/fragments/summarize_test.py --model mlp_residuo results/w21_*
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

# The model names are NOT hard-wired: they are read from `resultado.json`.
# `train_allele.py` writes lr/mlp x plain/pseudo/onehot. A fixed list would silently report an
# empty table for the allele line, which is the chain in use.
PREFERRED_ORDER = ["lr", "lr_pseudo", "lr_onehot",
                   "mlp", "mlp_pseudo", "mlp_onehot",
                   "lr_pooled", "lr_residuo", "mlp_pooled", "mlp_residuo"]
POOLING_PAIRS = (("lr", "lr_residuo", "lr_pooled"),
                 ("mlp", "mlp_residuo", "mlp_pooled"))
# Default for the breakdown: the most capable model of each line, not the first
# in reading order — `lr` alone per family says little.
BREAKDOWN_PREFERENCE = ["mlp_residuo", "mlp_onehot", "mlp_pseudo", "mlp"]


def order_models(names) -> list[str]:
    """Known names first, in the usual reading order; the rest alphabetically."""
    s = set(names)
    return ([k for k in PREFERRED_ORDER if k in s]
            + sorted(s - set(PREFERRED_ORDER)))


def read(d: Path) -> tuple[list[dict], list[dict]]:
    """Returns (aggregate rows, breakdown rows) of one directory."""
    p = d / "resultado.json"
    if not p.exists():
        return [], []
    r = json.loads(p.read_text())
    if not r.get("test"):
        return [], []
    agg, bd = [], []
    for k in order_models(r["test"].keys()):
        t = r["test"].get(k)
        if not isinstance(t, dict):
            continue
        v = r.get("mejor_por_modelo", {}).get(k, {}).get("validation", {})
        agg.append({
            "ejecucion": d.name, "modelo": k, "particion": "TEST",
            "epoca_elegida_en_val": r.get("mejor_por_modelo", {})
                                     .get(k, {}).get("epoca"),
            "n_test": t.get("n"),
            "test_prevalencia": t.get("prevalencia"),
            "test_roc_auc": t.get("roc_auc"), "test_ap": t.get("ap"),
            "test_lift": t.get("lift_ap"), "test_mcc": t.get("mcc"),
            "test_recall": t.get("recall"),
            "test_especificidad": t.get("specificity"),
            "test_precision": t.get("precision"),
            "val_roc_auc": v.get("roc_auc"), "val_ap": v.get("ap"),
        })
        for by in ("familia", "especie"):
            for g, s in t.get(f"por_{by}", {}).items():
                bd.append({"ejecucion": d.name, "modelo": k,
                           "particion": "TEST", "por": by, "grupo": g,
                           "n_test": s.get("n"),
                           "test_prevalencia": s.get("prevalencia"),
                           "test_roc_auc": s.get("roc_auc"),
                           "test_ap": s.get("ap"),
                           "test_lift": s.get("lift_ap")})
    return agg, bd


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--model", default=None,
                    help=("model for the breakdown by family and species. By "
                          "default the first of those present, in the usual "
                          "reading order, so it works for both training lines."))
    args = ap.parse_args()

    dirs = [Path(d) for d in args.dirs]
    agg, bd = [], []
    for d in dirs:
        a, s = read(d)
        agg += a
        bd += s
    if not agg:
        print("no directory has TEST scored yet "
              "(resultado.json without the 'test' key)")
        return 0
    A = pd.DataFrame(agg)
    D = pd.DataFrame(bd)
    models = order_models(A.modelo.unique())

    print("######## TEST per arm and model ########")
    for val, label in (("test_roc_auc", "ROC-AUC"), ("test_ap", "AP")):
        print(f"\n{label}:")
        print(A.pivot_table(index="ejecucion", columns="modelo", values=val)
              .reindex(columns=models).round(4).to_string())

    print("\n######## VALIDATION against TEST ########")
    print("If TEST falls clearly below, the epoch was chosen on VALIDATION's "
          "noise.\n")
    cmp = A.assign(d_roc=A.test_roc_auc - A.val_roc_auc,
                   d_ap=A.test_ap - A.val_ap)
    print(cmp[["ejecucion", "modelo", "epoca_elegida_en_val", "val_roc_auc",
               "test_roc_auc", "d_roc", "val_ap", "test_ap", "d_ap"]]
          .round(4).to_string(index=False))

    roc = A.pivot_table(index="ejecucion", columns="modelo",
                        values="test_roc_auc")
    ap_ = A.pivot_table(index="ejecucion", columns="modelo", values="test_ap")
    # Only the fragments line has pooled arms. Printing the heading with no
    # table under it, as the first version did for the allele line, reads like
    # a control that came out empty rather than one that was never run.
    if any(res in roc.columns and pool in roc.columns
           for _, res, pool in POOLING_PAIRS):
        print("\n######## the mean pooling control, on TEST ########")
        print("`residuo` against `pooled`: same data, same partition, same "
              "scaler and the same batches, so the difference isolates the "
              "effect of NOT averaging the w positions (§0.18.1).")
    for family, res, pool in POOLING_PAIRS:
        if res not in roc.columns or pool not in roc.columns:
            continue
        t = pd.DataFrame({
            "residue ROC": roc[res], "pooled ROC": roc[pool],
            "d ROC": roc[res] - roc[pool],
            "residue AP": ap_[res], "pooled AP": ap_[pool],
            "d AP": ap_[res] - ap_[pool]})
        print(f"\n{family}:")
        print(t.round(4).to_string())

    if not D.empty:
        present = order_models(D.modelo.unique())
        chosen = args.model or next(
            (k for k in BREAKDOWN_PREFERENCE if k in present), present[0])
        sub = D[D.modelo == chosen]
        if sub.empty:
            print(f"\n{chosen!r} has no breakdown; present: "
                  f"{', '.join(present)}")
        for by in ("familia", "especie"):
            s = sub[sub["por"] == by]
            if s.empty:
                continue
            print(f"\n######## {chosen}: TEST by {by} ########")
            t = s.pivot_table(index=["grupo", "n_test", "test_prevalencia"],
                              columns="ejecucion", values="test_roc_auc")
            print(t.round(4).sort_index(
                level="n_test", ascending=False).to_string())

    root = dirs[0].parent
    A.to_csv(root / "resumen_TEST_agregado.csv", index=False)
    D.to_csv(root / "resumen_TEST_desglosado.csv", index=False)
    print(f"\nCSV: {root/'resumen_TEST_agregado.csv'}, "
          f"{root/'resumen_TEST_desglosado.csv'}")
    print("These metrics are TEST's, scored once with the weights chosen on "
          "VALIDATION. The primary configuration was fixed before looking at "
          "them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
summarize_training.py — Reads the `history.jsonl` files and prints readable tables.

`history.jsonl` holds one JSON line per epoch with the complete metrics of the
four models, breakdown by family, by species and by allele included. It is the record §19
requires, but it cannot be read by eye. This turns it into on-screen tables and
CSV files.

Note on naming: the JSON keys (`epoca`, `segundos`, `perdida_train`,
`prevalencia`, `por_familia`) and the CSV column and file names stay in
Spanish on purpose. They name data already written to disk by
`train_fragments.py`, so renaming them here would only desynchronise the code
from the files.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u neural_network/fragments/summarize_training.py \\
        results/fragments_w21_primary_limpio results/fragments_w21_primsec_limpio
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

# The model names are NOT hard-wired: they are read from each `epoch_end`
# record. `train_fragments.py` writes lr/mlp x residuo/pooled and
# `train_allele.py` writes lr/mlp x plain/pseudo/onehot. With a fixed list the
# allele line did not come out empty, which would at least be visible: the
# `.get(k, {})` below turned every absent model into a row of NaN.
PREFERRED_ORDER = ["lr", "lr_pseudo", "lr_onehot",
                   "mlp", "mlp_pseudo", "mlp_onehot",
                   "lr_residuo", "mlp_residuo", "lr_pooled", "mlp_pooled"]


def order_models(names) -> list[str]:
    """Known names first, in the usual reading order; the rest alphabetically."""
    s = set(names)
    return ([k for k in PREFERRED_ORDER if k in s]
            + sorted(s - set(PREFERRED_ORDER)))


def models_in(record: dict) -> list[str]:
    return order_models(k for k, v in record.get("validation", {}).items()
                        if isinstance(v, dict))


def per_epoch(d: Path) -> pd.DataFrame:
    rows = []
    p = d / "history.jsonl"
    if not p.exists():
        return pd.DataFrame()
    for line in p.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("type") != "epoch_end":
            continue
        for k in models_in(r):
            v = r["validation"][k]
            rows.append({
                "ejecucion": d.name, "particion": "VALIDATION",
                "epoca": r["epoca"],
                "segundos": r.get("segundos"), "modelo": k,
                "perdida_train": round(r["perdida_train"].get(k, float("nan")), 6),
                "val_ap": round(v.get("ap", float("nan")), 6),
                "val_roc_auc": round(v.get("roc_auc", float("nan")), 6),
                "val_lift": round(v.get("lift_ap", float("nan")), 4),
                "val_perdida": round(v.get("log_loss", float("nan")), 6),
                "val_mcc": round(v.get("mcc", float("nan")), 6),
                "val_recall": round(v.get("recall", float("nan")), 6),
                "val_especificidad": round(v.get("specificity", float("nan")), 6),
                "val_prevalencia": round(v.get("prevalencia", float("nan")), 6),
                "n_val": v.get("n"),
            })
    return pd.DataFrame(rows)


def breakdown(d: Path, by: str) -> pd.DataFrame:
    """Breakdown of the LAST recorded epoch, by family, species or allele."""
    p = d / "history.jsonl"
    if not p.exists():
        return pd.DataFrame()
    last = None
    for line in p.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get("type") == "epoch_end":
                last = r
    if last is None:
        return pd.DataFrame()
    rows = []
    for k in models_in(last):
        for group, v in last["validation"][k].get(f"por_{by}", {}).items():
            # `particion` is written out on every row on purpose: these metrics
            # are VALIDATION's and TEST is frozen (§13.9). Without the column, a
            # stray CSV two weeks from now does not say which partition it is
            # from.
            rows.append({"ejecucion": d.name, "particion": "VALIDATION",
                         "epoca": last["epoca"],
                         "modelo": k, by: group, "n_val": v.get("n"),
                         "val_prevalencia": round(v.get("prevalencia", float("nan")), 6),
                         "val_roc_auc": round(v.get("roc_auc", float("nan")), 6),
                         "val_ap": round(v.get("ap", float("nan")), 6),
                         "val_lift": round(v.get("lift_ap", float("nan")), 4)})
    return pd.DataFrame(rows)


def main() -> int:
    dirs = [Path(a) for a in sys.argv[1:]]
    if not dirs:
        print(__doc__)
        return 2
    ep = pd.concat([per_epoch(d) for d in dirs], ignore_index=True)
    if ep.empty:
        print("no epoch has been closed yet")
        return 0

    for run, sub in ep.groupby("ejecucion"):
        print(f"\n######## {run} ########")
        t = sub.pivot_table(index="epoca", columns="modelo",
                            values=["val_ap", "val_roc_auc"])
        print("\nVALIDATION AP and ROC-AUC per epoch:")
        print(t.round(4).to_string())
        print("\nbest epoch per model (by VALIDATION AP):")
        best = sub.loc[sub.groupby("modelo").val_ap.idxmax()]
        print(best[["modelo", "epoca", "val_ap", "val_roc_auc", "val_lift",
                    "val_mcc", "val_recall", "val_especificidad",
                    "val_prevalencia"]].to_string(index=False))

    written = []
    for by in ("familia", "especie", "alelo"):
        bd = pd.concat([breakdown(d, by) for d in dirs], ignore_index=True)
        if bd.empty:
            continue
        print(f"\n######## breakdown by {by}, last epoch ########")
        for run, sub in bd.groupby("ejecucion"):
            print(f"\n--- {run} ---")
            t = sub.pivot_table(index=[by, "n_val", "val_prevalencia"],
                                columns="modelo", values="val_roc_auc")
            print(t.round(4).sort_values("n_val", ascending=False).to_string())
            if by != "alelo":
                continue
            # Within an allele a one-hot of the allele is a constant, so it
            # cannot reorder two peptides of that allele: the macro mean is
            # what separates discriminating inside the allele from merely
            # placing each allele at its own base rate. Printed against the
            # global figure of the same epoch, which is the only pair that
            # makes the difference legible.
            macro = t.mean().rename("ROC macro (mean over alleles)")
            glob = (ep[(ep.ejecucion == run) & (ep.epoca == sub.epoca.iloc[0])]
                    .set_index("modelo").val_roc_auc
                    .rename("ROC global (all rows)"))
            print("\n" + pd.concat([macro, glob], axis=1)
                  .round(4).to_string())
        q = dirs[0].parent / f"resumen_VALIDATION_por_{by}.csv"
        bd.to_csv(q, index=False)
        written.append(q)

    q = dirs[0].parent / "resumen_VALIDATION_por_epoca.csv"
    ep.to_csv(q, index=False)
    written.insert(0, q)
    print("\nALL of these metrics are VALIDATION's. TEST stays frozen and is only "
          "scored with --test, once, with the configuration already chosen (§13.9).")
    # Only the files actually written: the first version named the three
    # unconditionally, so a run with no breakdown pointed at a CSV that was not
    # there, or worse at a stale one from an earlier run.
    print("CSV: " + ", ".join(str(q) for q in written))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
training_common.py — Provenance and metrics shared by the training scripts.

These three functions used to live in `train_fragments.py`, and `train_allele.py`
imported them from there. That script was retired on 13 Dec 2026 together with
the rest of the fragment chain, whose data and results no longer exist, so the
functions it was still being kept alive for now live here on their own.

Nothing else moved: the models, the loaders and the breakdowns stay in the
training script that uses them.
"""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def _git_commit() -> str | None:
    """The commit, and `-dirty` when there are uncommitted changes.

    §19 asks for the commit **and the state** of the repository. Returning the
    bare hash while the tree is modified makes the manifest point at code that
    is not what ran, and whoever tries to reproduce it from that commit will
    not find the changes.
    """
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        h = r.stdout.strip()
        if not h:
            return None
        s = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain",
                            "--untracked-files=no"],
                           capture_output=True, text=True, timeout=10)
        return h + ("-dirty" if s.stdout.strip() else "")
    except Exception:
        return None


def _sha256(p: Path | None) -> str | None:
    """None when there is no file: the structure-only arms are not
    standardised and run without a scaler."""
    if p is None:
        return None
    h = hashlib.sha256()
    with p.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


TOP_FRACTIONS = (0.001, 0.01, 0.05, 0.10)


def metrics(y: np.ndarray, logit: np.ndarray) -> dict:
    """ROC-AUC, AP and lift over prevalence, plus the confusion matrix.

    AP and the lift are here because §0.18.2 defect 4 was their absence: with a
    prevalence far from 50 %, ROC-AUC alone says little about how usable the
    ranking is.

    THREE GROUPS OF METRIC, AND WHY EACH IS HERE
    --------------------------------------------
    They do not measure the same thing, and mixing them is how a run gets read
    wrong:

    1. **Ranking** — ROC-AUC, AP, lift. Invariant to any monotone rescaling of
       the scores, so they are the ones that compare models trained under
       different class balances: subsampling or oversampling moves calibration,
       not the order.
    2. **Ranking at the top** — `precision_en_top` and `recall_en_top` at the
       top 0.1 / 1 / 5 / 10 % of the ranking, with their enrichment over
       prevalence. These are the ones that match what the predictor is FOR:
       nobody synthesises 5.4 M peptides, they take the best few hundred, so
       what matters is how pure that head is, not the average over the whole
       curve. AP weighs the whole curve; a model can win on AP and lose at the
       top.
    3. **Threshold-dependent** — accuracy, precision, recall, specificity, MCC,
       F1, the confusion matrix, all at 0.5, plus `f1_max` and the threshold
       that reaches it. These DO move with the class balance seen in training,
       which is the point: a model trained at natural prevalence and one
       trained at 50/50 can rank identically and still differ completely here,
       and `f1_max` separates "the ranking is poor" from "0.5 is the wrong
       threshold for this ranking".

    Calibration gets `brier` and `log_loss`. An oversampled or subsampled arm
    is expected to be badly calibrated at natural prevalence — its training
    prior is not the evaluation prior — and these two put a number on it
    instead of leaving it as a caveat.
    """
    from sklearn.metrics import (average_precision_score, confusion_matrix,
                                 f1_score, log_loss, matthews_corrcoef,
                                 precision_recall_curve, roc_auc_score)
    p = 1.0 / (1.0 + np.exp(-logit.astype(np.float64)))
    prev = float(y.mean())
    out = {"n": int(len(y)), "prevalencia": prev}
    if 0.0 < prev < 1.0:
        out["roc_auc"] = float(roc_auc_score(y, p))
        ap = float(average_precision_score(y, p))
        out["ap"] = ap
        out["lift_ap"] = ap / prev
        out["log_loss"] = float(log_loss(y, np.clip(p, 1e-7, 1 - 1e-7)))
        out["brier"] = float(np.mean((p - y) ** 2))
        pred = (p >= 0.5).astype(np.int8)
        tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
        out.update(
            accuracy=float((tp + tn) / len(y)),
            precision=float(tp / (tp + fp)) if tp + fp else 0.0,
            recall=float(tp / (tp + fn)) if tp + fn else 0.0,
            specificity=float(tn / (tn + fp)) if tn + fp else 0.0,
            f1=float(f1_score(y, pred, zero_division=0)),
            mcc=float(matthews_corrcoef(y, pred)),
            tn=int(tn), fp=int(fp), fn=int(fn), tp=int(tp))
        out["prediccion_positiva"] = float(pred.mean())
        out.update(_best_f1(y, p, precision_recall_curve))
        out.update(_at_top(y, p, prev))
    return out


def _best_f1(y, p, precision_recall_curve) -> dict:
    """The best F1 over every threshold, and where it is.

    Without it, an F1 of 0.02 at threshold 0.5 cannot be told apart from a
    useless ranking: the arms trained at 50/50 put their scores on a different
    scale from the ones trained at natural prevalence, and 0.5 means something
    different in each.
    """
    prec, rec, thr = precision_recall_curve(y, p)
    f1 = np.divide(2 * prec * rec, prec + rec,
                   out=np.zeros_like(prec), where=(prec + rec) > 0)
    i = int(np.argmax(f1))
    return {"f1_max": float(f1[i]),
            # precision_recall_curve returns one more point than thresholds:
            # the last one is (precision 1, recall 0) with no threshold.
            "umbral_f1_max": float(thr[i]) if i < len(thr) else 1.0,
            "precision_en_f1_max": float(prec[i]),
            "recall_en_f1_max": float(rec[i])}


def _at_top(y, p, prev: float) -> dict:
    """Precision and recall over the top fractions of the ranking.

    Ties matter here and are not broken arbitrarily: `kind="stable"` on the
    negated score keeps the table's order inside a tie, so two runs of the same
    model give the same number. A model that outputs a constant would otherwise
    score whatever the shuffle happened to put first.
    """
    order = np.argsort(-p, kind="stable")
    ys = y[order]
    cum = np.cumsum(ys)
    n, total = len(y), float(ys.sum())
    prec_top, rec_top, enr = {}, {}, {}
    for f in TOP_FRACTIONS:
        k = int(np.ceil(f * n))
        if k < 1 or k > n:
            continue
        hits = float(cum[k - 1])
        key = f"{100 * f:g}%"
        prec_top[key] = hits / k
        rec_top[key] = hits / total if total else 0.0
        enr[key] = (hits / k) / prev if prev else 0.0
    return {"precision_en_top": prec_top, "recall_en_top": rec_top,
            "enriquecimiento_en_top": enr}

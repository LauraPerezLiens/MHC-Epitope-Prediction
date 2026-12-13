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


def metrics(y: np.ndarray, logit: np.ndarray) -> dict:
    """ROC-AUC, AP and lift over prevalence, plus the confusion matrix.

    AP and the lift are here because §0.18.2 defect 4 was their absence: with a
    prevalence far from 50 %, ROC-AUC alone says little about how usable the
    ranking is.
    """
    from sklearn.metrics import (average_precision_score, confusion_matrix,
                                 log_loss, matthews_corrcoef, roc_auc_score)
    p = 1.0 / (1.0 + np.exp(-logit.astype(np.float64)))
    prev = float(y.mean())
    out = {"n": int(len(y)), "prevalencia": prev}
    if 0.0 < prev < 1.0:
        out["roc_auc"] = float(roc_auc_score(y, p))
        ap = float(average_precision_score(y, p))
        out["ap"] = ap
        out["lift_ap"] = ap / prev
        out["log_loss"] = float(log_loss(y, np.clip(p, 1e-7, 1 - 1e-7)))
        pred = (p >= 0.5).astype(np.int8)
        tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
        out.update(
            accuracy=float((tp + tn) / len(y)),
            precision=float(tp / (tp + fp)) if tp + fp else 0.0,
            recall=float(tp / (tp + fn)) if tp + fn else 0.0,
            specificity=float(tn / (tn + fp)) if tn + fp else 0.0,
            mcc=float(matthews_corrcoef(y, pred)),
            tn=int(tn), fp=int(fp), fn=int(fn), tp=int(tp))
    return out

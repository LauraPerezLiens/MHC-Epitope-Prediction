#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
train_fragments.py — Logistic regression and MLP on the fragments, per residue
and with the mean-pooling control.

WHAT IT TRAINS, AND WHY ALL FOUR AT ONCE
----------------------------------------
A single pass over the data trains **four models**:

  `lr_residuo`    Linear(w*dim -> 1)            linear over (w, 1024)
  `mlp_residuo`   w*dim -> 512 -> 128 -> 1      the historical MLP's shape
  `lr_pooled`     Linear(dim -> 1)              CONTROL with mean pooling
  `mlp_pooled`    dim -> 512 -> 128 -> 1        CONTROL with mean pooling

It is not about saving lines: **the bottleneck is I/O, not the GPU**. One epoch
moves ~107 GB of fp16 embeddings off disk; the MLP's forward and backward
passes are on the order of 1.6e14 FLOP, a few seconds on a 3090. Training all
four in the same pass costs practically nothing more and, along the way,
**guarantees that all four see exactly the same batches in the same order**,
which makes the comparison tighter than four independent runs would.

THE MEAN-POOLING CONTROL IS WHAT GIVES EVERYTHING ELSE MEANING
--------------------------------------------------------------
Without it, "better than the historical pipeline" cannot be sustained: the data
(centred fragments instead of sliding windows), the partition (components
instead of rows) and the representation (per residue instead of averaged) all
changed at once. The control averages the `w` positions and leaves the
historical representation over the new data, so **the difference between
`*_residuo` and `*_pooled` isolates the effect of not averaging**, and nothing
else.

Two warnings about the control, so nobody reads it as an exact reproduction of
the historical pipeline:

  1. The average is over the `w` residues and **does NOT include the `</s>`
     token**. The historical one DID (§0.11.2, `prott5_v2.py:121`), 3.8 % of the
     vector in a 25-residue window. The EOS vector is stored separately if a
     bit-exact reproduction is ever wanted.
  2. In the `primary_secondary` arm, averaging the 3 one-hot channels gives the
     **fraction of C/H/E in the window**, which is exactly the feature §0.2
     measured with logistic regression: 0.592364 ROC-AUC. It is an anchor
     against a number already published in the project.

PROTOCOL: THE FOUR THINGS §0.8 FOUND WRONG IN THE HISTORICAL MLP
----------------------------------------------------------------
  1. **Partition by components**, not by row. It comes from `splits.parquet`
     and is certified free of fragment and protein leakage (§0.14.4).
  2. **Selection on VALIDATION**, never on TEST. The historical script selected
     `BEST by TEST STAGE loss` and its correct branch was unreachable code.
  3. **Evaluation at natural prevalence**, not a forced 50/50. A ROC-AUC at
     50/50 is comparable neither with the honest 0.68 nor with Wert2021's
     0.865.
  4. **AP (average precision) besides ROC-AUC**, and the lift over prevalence.
     The historical script never imported `average_precision_score`, so it
     could not produce the metric the project compares against.

**TEST is only scored with `--test`, and the idea is to do it once, with the
configuration that won on VALIDATION.** Scoring the matrix's 16 models on TEST
and keeping the best would be selecting on TEST through the back door.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    CUDA_VISIBLE_DEVICES=2 $P -u neural_network/fragments/train_fragments.py \\
        --fragments data/fragments_w21_ss --embeddings data/embeddings_prott5_w21 \\
        --splits data/splits_w21/splits.parquet \\
        --scaler data/scalers_w21/scaler_sin_contradicciones.npz \\
        --features primary --exclude-contradictory \\
        --out results/fragments_w21_primary_limpio
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "data_pipeline/scripts/embeddings/primary_structure"))
from fragment_dataset import MODALITIES, FragmentDataset  # noqa: E402

DIM_PROTT5 = 1024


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
    """None when there is no file: the structure-only arms (one-hot or
    SecondaryBERT) are not standardised and run without a scaler."""
    if p is None:
        return None
    h = hashlib.sha256()
    with p.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------- models
def build_models(nn, flat_dim: int, pool_dim: int, dropout: float):
    def mlp(d):
        return nn.Sequential(
            nn.Linear(d, 512), nn.LayerNorm(512), nn.GELU(), nn.Dropout(dropout),
            nn.Linear(512, 128), nn.LayerNorm(128), nn.GELU(), nn.Dropout(dropout),
            nn.Linear(128, 1))
    return {
        "lr_residuo": nn.Linear(flat_dim, 1),
        "mlp_residuo": mlp(flat_dim),
        "lr_pooled": nn.Linear(pool_dim, 1),
        "mlp_pooled": mlp(pool_dim),
    }


# --------------------------------------------------------------------- metrics
def metrics(y: np.ndarray, logit: np.ndarray) -> dict:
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


def breakdown(table: pd.DataFrame, idx: np.ndarray, y: np.ndarray,
              logit: np.ndarray, by: str) -> dict:
    from sklearn.metrics import average_precision_score, roc_auc_score
    p = 1.0 / (1.0 + np.exp(-logit.astype(np.float64)))
    g = pd.DataFrame({"k": table[by].to_numpy()[idx], "y": y, "p": p})
    out = {}
    for k, sub in g.groupby("k", observed=True):
        prev = float(sub.y.mean())
        d = {"n": int(len(sub)), "prevalencia": prev}
        if 0.0 < prev < 1.0:
            d["roc_auc"] = float(roc_auc_score(sub.y, sub.p))
            d["ap"] = float(average_precision_score(sub.y, sub.p))
            d["lift_ap"] = d["ap"] / prev
        out[str(k)] = d
    return out


# ------------------------------------------------------------------------ main
def main() -> int:
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--fragments", required=True)
    ap_.add_argument("--embeddings", required=True)
    ap_.add_argument("--splits", required=True)
    ap_.add_argument("--scaler", type=Path,
                     help="required except in the arms without ProtT5, whose "
                          "features do not need it")
    ap_.add_argument("--embeddings-sbert",
                     help="per-residue SecondaryBERT; required for --features "
                          "primary_sbert and sbert")
    ap_.add_argument("--out", required=True, type=Path)
    ap_.add_argument("--features", choices=tuple(sorted(MODALITIES)),
                     default="primary")
    ap_.add_argument("--exclude-contradictory", action="store_true")
    ap_.add_argument("--epochs", type=int, default=12)
    ap_.add_argument("--batch", type=int, default=2048)
    ap_.add_argument("--lr", type=float, default=1e-3)
    ap_.add_argument("--weight-decay", type=float, default=0.01)
    ap_.add_argument("--dropout", type=float, default=0.30)
    ap_.add_argument("--frac-pos", type=float, default=None,
                     help="fraction of positives per TRAIN batch, in the style "
                          "of Wert2021's BalancedSequence (0.5 = 50/50 like "
                          "the historical MLP). Default is natural "
                          "prevalence. Does NOT affect evaluation, which is "
                          "always natural")
    ap_.add_argument("--patience", type=int, default=3)
    ap_.add_argument("--seed", type=int, default=42)
    ap_.add_argument("--chunks-in-memory", type=int, default=16)
    ap_.add_argument("--max-batches", type=int, default=0,
                     help="smoke tests only; 0 = the whole epoch")
    ap_.add_argument("--test", action="store_true",
                     help="score TEST. Do it ONCE, with the configuration that "
                          "won on VALIDATION (§13.9)")
    ap_.add_argument("--test-only", action="store_true",
                     help="do NOT train: load the best_*.pt already in --out, "
                          "score TEST with them and merge the result into the "
                          "existing resultado.json, keeping VALIDATION's "
                          "mejor_por_modelo. Implies --test. This is how TEST "
                          "gets scored without repeating the training hours "
                          "already spent")
    args = ap_.parse_args()
    if args.test_only:
        args.test = True

    import torch
    from torch import nn

    if not torch.cuda.is_available():
        print("ERROR: no CUDA", file=sys.stderr)
        return 2
    torch.backends.cuda.matmul.allow_tf32 = True
    torch.backends.cudnn.allow_tf32 = True
    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    dev = torch.device("cuda")
    args.out.mkdir(parents=True, exist_ok=True)
    print(f"GPU: {torch.cuda.get_device_name(0)} "
          f"(CUDA_VISIBLE_DEVICES decides which one)", flush=True)

    # --- scaler, fitted on TRAIN and frozen ---
    uses_prott5 = MODALITIES[args.features][0]
    mean = std = pool_factor = None
    if uses_prott5:
        if args.scaler is None:
            print(f"ERROR: --features {args.features} needs --scaler",
                  file=sys.stderr)
            return 2
        sc = np.load(args.scaler)
        mean = torch.tensor(sc["mean_canal"], dtype=torch.float32, device=dev)
        std = torch.tensor(sc["std_canal"], dtype=torch.float32, device=dev)
        # Standardising the average equals averaging the standardised values
        # and rescaling by std_canal/std_pool: averaging w correlated values
        # shrinks the deviation, and without correcting for it the pooled arm
        # would enter with features of std ~0.31 against 1.
        pool_factor = torch.tensor(sc["std_canal"] / sc["std_pool"],
                                   dtype=torch.float32, device=dev)
        print(f"scaler: {args.scaler.name} | mean std {float(std.mean()):.4f} | "
              f"median pooling correction {float(pool_factor.median()):.4f}",
              flush=True)
    else:
        # The arms without ProtT5 carry no scaler, and it is not an oversight:
        # the one-hot is 0/1 by definition, and SecondaryBERT's last layer comes
        # out of a LayerNorm, so every token vector already has mean 0 and
        # variance 1 over its 768 dimensions.
        print(f"no scaler: --features {args.features} carries no ProtT5 "
              f"columns (one-hot is 0/1 and SecondaryBERT comes out normalised "
              f"by LayerNorm)", flush=True)

    # --- data ---
    common = dict(fragments=args.fragments, embeddings=args.embeddings,
                  splits=args.splits, features=args.features,
                  embeddings_sbert=args.embeddings_sbert,
                  exclude_contradictory=args.exclude_contradictory)
    print("TRAIN:", flush=True)
    tr = FragmentDataset(split="train", **common)
    # The SecondaryBERT tensor is shared: they are the same vectors indexed by
    # Q3 string, and one copy per split would triple 8.3 GB for nothing.
    shared = dict(common, preloaded_sbert=tr.sbert)
    print("VALIDATION:", flush=True)
    va = FragmentDataset(split="val", **shared)
    te = None
    if args.test:
        print("TEST:", flush=True)
        te = FragmentDataset(split="test", **shared)
    w, dim = tr.w, tr.dim
    flat_dim = w * dim

    models = build_models(nn, flat_dim, dim, args.dropout)
    models = {k: m.to(dev) for k, m in models.items()}
    opt = {k: torch.optim.AdamW(m.parameters(), lr=args.lr,
                                weight_decay=args.weight_decay)
           for k, m in models.items()}
    loss_fn = nn.BCEWithLogitsLoss()
    for k, m in models.items():
        print(f"  {k:14s} {sum(p.numel() for p in m.parameters()):>12,} "
              f"parameters", flush=True)

    # Pinned buffers, reused across every batch. Pinned memory is what lets the
    # copy to the GPU be asynchronous and overlap with compute; unpinned, every
    # `.to(cuda)` is a synchronous stall. They are allocated once because
    # pinning memory is an expensive system call, not something worth doing
    # 1,221 times an epoch.
    pinned: dict[str, "torch.Tensor"] = {}

    def _to_device(a: np.ndarray, key: str):
        """numpy -> GPU through a pinned buffer of just the right size."""
        t = pinned.get(key)
        if t is None or t.shape[0] < a.shape[0] or t.shape[1:] != a.shape[1:]:
            t = torch.empty((max(a.shape[0], args.batch),) + a.shape[1:],
                            dtype=torch.from_numpy(a[:1]).dtype).pin_memory()
            pinned[key] = t
        n = a.shape[0]
        t[:n].copy_(torch.from_numpy(a))
        return t[:n].to(dev, non_blocking=True)

    eye3 = torch.eye(3, dtype=torch.float32, device=dev)

    def prepare(batch):
        """Build the input ON THE GPU: one-hot, concatenation, standardisation.

        None of this happens on the CPU on purpose. The one-hot comes from
        indexing a 3x3 identity with the Q3 indices — `(B, w)` uint8, 43 KB a
        batch — and concatenating up to 1,792 channels is a GPU operation.
        """
        parts = []
        if "prott5" in batch:
            X = _to_device(batch["prott5"], "prott5").float()
            X = (X - mean) / std
            parts.append(X)
        if "q3" in batch:
            parts.append(eye3[_to_device(batch["q3"], "q3").long()])
        if "sbert" in batch:
            parts.append(_to_device(batch["sbert"], "sbert").float())
        X = parts[0] if len(parts) == 1 else torch.cat(parts, dim=2)
        flat = X.reshape(X.shape[0], -1)
        pool = X.mean(dim=1)
        if pool_factor is not None:
            pool[:, :DIM_PROTT5] = pool[:, :DIM_PROTT5] * pool_factor
        return {"lr_residuo": flat, "mlp_residuo": flat,
                "lr_pooled": pool, "mlp_pooled": pool}

    @torch.no_grad()
    def evaluate(ds, name):
        for m in models.values():
            m.eval()
        ys, idxs = [], []
        logits = {k: [] for k in models}
        # Memory-mapped, NOT by chunk window: VALIDATION is 308 k rows spread
        # over the 111 chunks, so loading whole chunks would read all 93 GB to
        # keep 2,800 rows of each. Sorted by (chunk, row) it reads 13 GB in a
        # near-sequential sweep.
        for batch in ds.batches(batch_size=args.batch, shuffle=False,
                                random_mmap=True, indices=True):
            inputs = prepare(batch)
            for k, m in models.items():
                logits[k].append(m(inputs[k]).squeeze(1).float().cpu().numpy())
            ys.append(batch["y"])
            idxs.append(batch["idx"])
        y = np.concatenate(ys)
        idx = np.concatenate(idxs)
        res = {}
        for k in models:
            lg = np.concatenate(logits[k])
            res[k] = metrics(y, lg)
            res[k]["por_familia"] = breakdown(ds.table, idx, y, lg, "familia")
            res[k]["por_especie"] = breakdown(ds.table, idx, y, lg, "especie")
        print(f"  [{name}] " + " | ".join(
            f"{k} AP {res[k].get('ap', float('nan')):.4f} "
            f"ROC {res[k].get('roc_auc', float('nan')):.4f}" for k in models),
            flush=True)
        return res

    hist = (args.out / "history.jsonl").open("a")
    best = {k: {"ap": -1.0, "epoca": None} for k in models}
    no_improvement = 0
    t0 = time.time()

    previous = {}
    if args.test_only:
        # No training: the weights and the epoch choice come from the earlier
        # run. All four checkpoints are required, because scoring TEST with a
        # freshly initialised model does not raise an error, it returns a
        # number.
        missing = [k for k in models
                   if not (args.out / f"best_{k}.pt").exists()]
        if missing:
            print(f"ERROR: checkpoints missing in {args.out}: {missing}",
                  file=sys.stderr)
            return 2
        p_prev = args.out / "resultado.json"
        if p_prev.exists():
            previous = json.loads(p_prev.read_text())
            best = previous.get("mejor_por_modelo", best)
            print(f"--test-only: weights and VALIDATION from {p_prev}",
                  flush=True)
        else:
            # Without resultado.json, VALIDATION is rebuilt from the history
            # with the SAME criterion training used: highest AP, and on a tie
            # the earliest epoch, because the checkpoint is only rewritten when
            # AP improves strictly.
            p_hist = args.out / "history.jsonl"
            if not p_hist.exists():
                print(f"ERROR: neither {p_prev} nor {p_hist}; without "
                      f"VALIDATION there is no way to know which epoch the "
                      f"weights belong to", file=sys.stderr)
                return 2
            for line in p_hist.read_text().splitlines():
                if not line.strip():
                    continue
                rec = json.loads(line)
                if rec.get("type") != "epoch_end":
                    continue
                for k in models:
                    v = rec.get("validation", {}).get(k, {})
                    if v.get("ap", -1) > best[k]["ap"]:
                        best[k] = {"ap": v["ap"], "epoca": rec["epoca"],
                                   "validation": v}
            print(f"--test-only: VALIDATION rebuilt from {p_hist} (epochs "
                  f"chosen "
                  + ", ".join(f"{k}={best[k]['epoca']}" for k in models)
                  + ")", flush=True)

    for ep in range(1, (0 if args.test_only else args.epochs) + 1):
        for m in models.values():
            m.train()
        running = {k: 0.0 for k in models}
        n_batches = 0
        t_ep = time.time()
        for batch in tr.batches(batch_size=args.batch, shuffle=True,
                                seed=args.seed + ep,
                                chunks_in_memory=args.chunks_in_memory,
                                frac_pos=args.frac_pos):
            inputs = prepare(batch)
            yt = _to_device(batch["y"], "y")
            for k, m in models.items():
                opt[k].zero_grad(set_to_none=True)
                l = loss_fn(m(inputs[k]).squeeze(1), yt)
                l.backward()
                opt[k].step()
                running[k] += float(l.detach())
            n_batches += 1
            if n_batches % 200 == 0:
                rate = n_batches * args.batch / (time.time() - t_ep)
                print(f"  epoch {ep} batch {n_batches:,} | {rate:,.0f} ex/s | "
                      + " ".join(f"{k} {running[k]/n_batches:.4f}"
                                 for k in models), flush=True)
            if args.max_batches and n_batches >= args.max_batches:
                break

        train_loss = {k: running[k] / max(n_batches, 1) for k in models}
        print(f"epoch {ep} | {n_batches:,} batches | {time.time()-t_ep:.0f} s | "
              f"TRAIN loss " + " ".join(f"{k} {v:.4f}"
                                        for k, v in train_loss.items()),
              flush=True)
        val = evaluate(va, f"VAL epoch {ep}")
        hist.write(json.dumps({"type": "epoch_end", "epoca": ep,
                               "segundos": round(time.time() - t_ep, 1),
                               "perdida_train": train_loss,
                               "validation": val}) + "\n")
        hist.flush()

        improved = False
        for k in models:
            if val[k].get("ap", -1) > best[k]["ap"]:
                best[k] = {"ap": val[k]["ap"], "epoca": ep,
                           "validation": val[k]}
                torch.save(models[k].state_dict(), args.out / f"best_{k}.pt")
                improved = True
        no_improvement = 0 if improved else no_improvement + 1
        if no_improvement >= args.patience:
            print(f"early stop: {no_improvement} epochs without improving any "
                  f"model's VALIDATION AP", flush=True)
            break

    print("\n=== best epoch per model, chosen on VALIDATION ===")
    for k, v in best.items():
        m = v.get("validation", {})
        print(f"  {k:14s} epoch {v['epoca']} | AP {v['ap']:.6f} | "
              f"ROC-AUC {m.get('roc_auc', float('nan')):.6f} | "
              f"lift {m.get('lift_ap', float('nan')):.3f}")

    test_res = None
    if te is not None:
        print("\nTEST (once, with the weights chosen on VALIDATION):")
        import torch as _t
        for k, m in models.items():
            m.load_state_dict(_t.load(args.out / f"best_{k}.pt"))
        test_res = evaluate(te, "TEST")

    man = {
        "generado_por": "neural_network/fragments/train_fragments.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit_git": _git_commit(),
        "argumentos": {k: (str(v) if isinstance(v, Path) else v)
                       for k, v in vars(args).items()},
        "sha256_scaler": _sha256(args.scaler),
        "ventana": int(w), "dim_entrada": int(dim), "dim_plano": int(flat_dim),
        "filas": {"train": len(tr), "val": len(va),
                  "test": (len(te) if te is not None else None)},
        "prevalencia": {"train": float(tr.table.label.mean()),
                        "val": float(va.table.label.mean()),
                        "test": (float(te.table.label.mean())
                                 if te is not None else None)},
        "parametros": {k: sum(p.numel() for p in m.parameters())
                       for k, m in models.items()},
        "metrica_de_seleccion": "average precision on VALIDATION",
        "frac_pos_train": args.frac_pos,
        "protocolo": ("partition by protein-fragment components; selection on "
                      "VALIDATION; evaluation at natural prevalence; AP and "
                      "lift reported besides ROC-AUC"
                      + ("" if args.frac_pos is None else
                         f"; TRAIN balanced to {100*args.frac_pos:.0f} % "
                         f"positives by subsampling, in the style of "
                         f"Wert2021's BalancedSequence, WITHOUT touching "
                         f"evaluation")),
        "mean_pooling_control": ("average over the w residues, WITHOUT the "
                                 "</s> token, which the historical pipeline "
                                 "DID include"),
        "mejor_por_modelo": best,
        "test": test_res,
        "segundos_totales": round(time.time() - t0, 1),
    }
    if args.test_only and previous:
        # Training was not repeated, so its date, its commit, its arguments and
        # its duration remain the valid ones: they are kept and only TEST is
        # added, with its own provenance alongside.
        man = dict(previous, test=test_res, puntuado_en_test={
            "fecha_utc": man["fecha_utc"], "commit_git": man["commit_git"],
            "segundos": man["segundos_totales"],
            "filas": man["filas"]["test"],
            "prevalencia": man["prevalencia"]["test"],
            "pesos": "best_*.pt chosen by VALIDATION AP, without retraining"})
    (args.out / "resultado.json").write_text(json.dumps(man, indent=2,
                                                        ensure_ascii=False))
    hist.close()
    print(f"\nOutput: {args.out}\nDONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

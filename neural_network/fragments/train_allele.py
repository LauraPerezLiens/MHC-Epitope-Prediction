#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
train_allele.py — LR and MLP on per-residue primary structure, with the allele in.

WHAT IT TRAINS
--------------
A single pass over the data trains **four models**, and all four see exactly the
same batches in the same order:

  `lr`         Linear(w*1024 -> 1)                       the plain LR
  `lr_pseudo`  Linear(w*1024 + 714 -> 1)                 LR with the allele
  `mlp`        w*1024 -> 512 -> 128 -> 1                 the historical shape
  `mlp_pseudo` w*1024 -> 512 -> 128, concat 714 -> 1     MLP with the allele

`mlp_pseudo`'s shape is the one Laura asked for: **the pseudosequence enters
concatenated to the penultimate layer**, not at the input. That is late fusion:
the two hidden layers summarise the peptide without seeing the allele, and the
final decision combines that 128-dimensional summary with the groove's 714.

Training the four together is not about saving lines: **the bottleneck is I/O,
not the GPU**. One epoch reads the embedding store once, 804 GB, while the
forward and backward passes are a few seconds of a 3090 per 2,048 examples. And
it makes the comparison far tighter than four independent runs would: **the
difference between `mlp` and `mlp_pseudo` isolates the effect of adding the
allele, and nothing else.**

WHY THIS PAIR OF CONTROLS, AND NOT ANOTHER
------------------------------------------
`lr` and `mlp` are the control without the allele. Without them a 0.85 with the
pseudosequence would say nothing: between §0.19 and this, the dataset (sliding
windows instead of centred fragments), the IEDB filtering (1 Dec), the
partition and the table's shape all changed at once — it is now one row per
(window, allele) rather than one per window. With them, the question §0.19.7
left open — "the allele in the input is the next test" — gets a measured
answer.

**HLA-DQ is the thermometer.** §0.19.5 left it at 0.6418, the only family below
0.70 with enough data, and there is a structural explanation waiting for it: in
DQ both chains are polymorphic, so the family label groups alpha/beta
combinations with incompatible grooves. If the pseudosequence is worth
anything, **that is where it should show first**. Hence the per-family
breakdown is always reported, and there is a per-allele breakdown too.

MEAN POOLING IS ABSENT, DELIBERATELY
------------------------------------
The previous chain carried `lr_pooled` and `mlp_pooled` as a control. That
control has already answered: finding Z measured **+0.079 ROC-AUC and +0.135
AP** for not averaging in w21, and w25 reproduced it with +0.090 and +0.140.
The question is closed and repeating it would cost half of every pass's budget.
If the anchor is ever needed again, `train_fragments.py` still has it.

PROTOCOL
--------
  1. Partition by protein-fragment components, resolved per sequence and
     **checked** in `allele_dataset.py --build`, which aborts if one sequence
     appears in two splits.
  2. Epoch selection by **VALIDATION average precision**. Never by TEST, which
     is defect 2 of §0.8.
  3. Evaluation at **natural prevalence**, never a forced 50/50.
  4. AP and lift over prevalence besides ROC-AUC, broken down by family,
     species and allele.

TEST is only scored with `--test`, and the intent is to do it **once**, with
the configuration already chosen on VALIDATION. Scoring several configurations
on TEST and keeping the best would be selecting on TEST through the back door.

USAGE
-----
    python neural_network/fragments/train_allele.py \
        --table data/training_table_w25_alelo_20261202_justo \
        --scaler data/scalers_w25_alelo_20261202/scaler.npz \
        --out results/w25_alelo_primary --epochs 6
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "data_pipeline/scripts/embeddings/primary_structure"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from allele_dataset import AA, AlleleDataset, DIM_PROTT5  # noqa: E402
from train_fragments import _git_commit, _sha256, metrics  # noqa: E402


def build_models(nn, flat_dim: int, pseudo_dim: int, dropout: float):
    """The four models. `mlp_pseudo` needs its own class: it is not sequential."""

    class MlpPseudo(nn.Module):
        """512 -> 128 over the peptide, and the groove enters the last layer."""

        def __init__(self) -> None:
            super().__init__()
            self.body = nn.Sequential(
                nn.Linear(flat_dim, 512), nn.LayerNorm(512), nn.GELU(),
                nn.Dropout(dropout),
                nn.Linear(512, 128), nn.LayerNorm(128), nn.GELU(),
                nn.Dropout(dropout))
            self.head = nn.Linear(128 + pseudo_dim, 1)

        def forward(self, x):
            peptide, groove = x
            return self.head(torch.cat([self.body(peptide), groove], dim=1))

    class Concat(nn.Module):
        """For the LR with allele: concatenate and apply a single linear layer."""

        def __init__(self) -> None:
            super().__init__()
            self.linear = nn.Linear(flat_dim + pseudo_dim, 1)

        def forward(self, x):
            return self.linear(torch.cat(x, dim=1))

    def mlp(d):
        return nn.Sequential(
            nn.Linear(d, 512), nn.LayerNorm(512), nn.GELU(), nn.Dropout(dropout),
            nn.Linear(512, 128), nn.LayerNorm(128), nn.GELU(), nn.Dropout(dropout),
            nn.Linear(128, 1))

    return {"lr": nn.Linear(flat_dim, 1),
            "lr_pseudo": Concat(),
            "mlp": mlp(flat_dim),
            "mlp_pseudo": MlpPseudo()}


# The models that receive the (peptide, groove) tuple instead of one tensor.
WITH_PSEUDO = ("lr_pseudo", "mlp_pseudo")

# The order of the docstring's table, and the one `--models` uses.
MODELS = ("lr", "lr_pseudo", "mlp", "mlp_pseudo")


def breakdown(key: np.ndarray, names: list[str] | None, idx: np.ndarray,
              y: np.ndarray, logit: np.ndarray, top: int | None = None) -> dict:
    """Per-group metrics, from integer arrays rather than a DataFrame.

    The 59.3 M-row table is never held in pandas (see the loader), so the
    breakdown groups indices with numpy. `top` limits the output to the largest
    groups, which is what makes the per-allele breakdown usable: 351 groups,
    many of them with a handful of rows.
    """
    from sklearn.metrics import average_precision_score, roc_auc_score
    p = 1.0 / (1.0 + np.exp(-logit.astype(np.float64)))
    k = key[idx]
    out: dict[str, dict] = {}
    values, counts = np.unique(k, return_counts=True)
    if top is not None and len(values) > top:
        values = values[np.argsort(-counts)[:top]]
    for v in values:
        m = k == v
        yy, pp = y[m], p[m]
        prev = float(yy.mean())
        d = {"n": int(m.sum()), "prevalencia": prev}
        if 0.0 < prev < 1.0:
            d["roc_auc"] = float(roc_auc_score(yy, pp))
            d["ap"] = float(average_precision_score(yy, pp))
            d["lift_ap"] = d["ap"] / prev
        out[names[int(v)] if names else str(v)] = d
    return out


def main() -> int:
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--table", required=True, type=Path,
                     help="allele_dataset.py --build output")
    ap_.add_argument("--scaler", type=Path, required=True,
                     help=".npz with mean_canal and std_canal, fitted on TRAIN "
                          "ONLY")
    ap_.add_argument("--out", required=True, type=Path)
    ap_.add_argument("--no-pseudo", action="store_true",
                     help="only the two models without the allele, for a quick "
                          "pass")
    ap_.add_argument("--models", nargs="*", default=None, choices=MODELS,
                     help="subset to train, e.g. `--models lr lr_pseudo` for "
                          "the logistic regression alone. Default is all four, "
                          "in ONE pass: it costs almost the same (I/O is the "
                          "bottleneck) and guarantees they see the same "
                          "batches in the same order, so a comparison between "
                          "them carries no other difference")
    ap_.add_argument("--epochs", type=int, default=12)
    ap_.add_argument("--batch", type=int, default=2048)
    ap_.add_argument("--lr", type=float, default=1e-3)
    ap_.add_argument("--weight-decay", type=float, default=0.01)
    ap_.add_argument("--dropout", type=float, default=0.30)
    ap_.add_argument("--frac-pos", type=float, default=None,
                     help="balance TRAIN to this fraction of positives, by "
                          "subsampling and without repeating; does NOT touch "
                          "evaluation")
    ap_.add_argument("--families", nargs="*", default=None)
    ap_.add_argument("--species", nargs="*", default=None)
    ap_.add_argument("--only-centered", action="store_true",
                     help="the centred subset only (§0.20.9 bis)")
    ap_.add_argument("--patience", type=int, default=3)
    ap_.add_argument("--seed", type=int, default=42)
    ap_.add_argument("--chunks-in-memory", type=int, default=12)
    ap_.add_argument("--max-batches", type=int, default=0,
                     help="cut the epoch short, for testing")
    ap_.add_argument("--test", action="store_true",
                     help="score TEST at the end, once")
    ap_.add_argument("--only-present-chunks", action="store_true",
                     help="to try things out while the embeddings generate")
    args = ap_.parse_args()

    # Before loading the table, which is 59 M rows: a combination that leaves
    # no model must fail in the first second, not at the end of the load.
    chosen = [k for k in (args.models or MODELS)
              if not (args.no_pseudo and k in WITH_PSEUDO)]
    if not chosen:
        ap_.error(f"--models {' '.join(args.models or ())} together with "
                  f"--no-pseudo leaves no model")

    args.out.mkdir(parents=True, exist_ok=True)

    global torch
    import torch
    from torch import nn

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"device {dev}", flush=True)

    sc = np.load(args.scaler)
    mean = torch.tensor(sc["mean_canal"], dtype=torch.float32, device=dev)
    std = torch.tensor(sc["std_canal"], dtype=torch.float32, device=dev)
    print(f"scaler: {args.scaler.name} | mean std {float(std.mean()):.4f}",
          flush=True)

    common = dict(table=args.table, families=args.families,
                  species=args.species, only_centered=args.only_centered,
                  only_present_chunks=args.only_present_chunks)
    print("TRAIN:", flush=True)
    tr = AlleleDataset(split="train", **common)
    print("VALIDATION:", flush=True)
    va = AlleleDataset(split="val", **common)
    te = None
    if args.test:
        print("TEST:", flush=True)
        te = AlleleDataset(split="test", **common)

    w, flat_dim = tr.w, tr.w * DIM_PROTT5
    pseudo_dim = tr.dim_pseudo
    models = build_models(nn, flat_dim, pseudo_dim, args.dropout)
    if args.no_pseudo:
        models = {k: v for k, v in models.items() if k not in WITH_PSEUDO}
    if args.models:
        models = {k: v for k, v in models.items() if k in args.models}
    models = {k: m.to(dev) for k, m in models.items()}
    opt = {k: torch.optim.AdamW(m.parameters(), lr=args.lr,
                                weight_decay=args.weight_decay)
           for k, m in models.items()}
    loss_fn = nn.BCEWithLogitsLoss()
    for k, m in models.items():
        print(f"  {k:12s} {sum(p.numel() for p in m.parameters()):>12,} "
              f"parameters", flush=True)

    pinned: dict[str, "torch.Tensor"] = {}

    def _to_device(a: np.ndarray, key: str):
        """numpy -> GPU through a pinned buffer, which allows the async copy."""
        t = pinned.get(key)
        if t is None or t.shape[0] < a.shape[0] or t.shape[1:] != a.shape[1:]:
            t = torch.empty((max(a.shape[0], args.batch),) + a.shape[1:],
                            dtype=torch.from_numpy(a[:1]).dtype)
            # Pinning only makes sense with a GPU, and without one it is an
            # error: this way the script still serves for a CPU trial.
            t = t.pin_memory() if dev == "cuda" else t
            pinned[key] = t
        n = a.shape[0]
        t[:n].copy_(torch.from_numpy(a))
        return t[:n].to(dev, non_blocking=(dev == "cuda"))

    eye = torch.eye(len(AA), dtype=torch.float32, device=dev)

    def prepare(batch):
        """Build the input ON THE GPU: standardised, flattened, groove one-hot.

        The pseudosequence one-hot comes from indexing a 21x21 identity with the
        allele's 34 indices — 4 KB a batch instead of 5.7 MB — and is flattened
        to 714. Same as the Q3 one-hot of the previous chain, and for the same
        reason: the CPU has nothing to do here.
        """
        X = _to_device(batch["prott5"], "prott5").float()
        X = ((X - mean) / std).reshape(X.shape[0], -1)
        groove = eye[_to_device(batch["pseudo"], "pseudo").long()].reshape(
            X.shape[0], -1)
        return {k: ((X, groove) if k in WITH_PSEUDO else X) for k in models}

    @torch.no_grad()
    def evaluate(ds, name):
        for m in models.values():
            m.eval()
        ys, idxs = [], []
        logits = {k: [] for k in models}
        # Memory-mapped and in disk order: VALIDATION is 5.9 M rows spread over
        # the 786 chunks, and loading whole chunks would read all 804 GB to
        # keep a fraction of each.
        for batch in ds.batches(batch_size=args.batch, shuffle=False,
                                random_mmap=True, indices=True):
            inputs = prepare(batch)
            for k, m in models.items():
                logits[k].append(m(inputs[k]).squeeze(1).float().cpu().numpy())
            ys.append(batch["y"])
            idxs.append(batch["idx"])
        y = np.concatenate(ys)
        idx = np.concatenate(idxs)
        species = np.array([ds.man["especie_de_familia"][f]
                            for f in ds.all_families])
        _, species_idx = np.unique(species, return_inverse=True)
        res = {}
        for k in models:
            lg = np.concatenate(logits[k])
            res[k] = metrics(y, lg)
            res[k]["por_familia"] = breakdown(
                ds.family, ds.all_families, idx, y, lg)
            res[k]["por_especie"] = breakdown(
                species_idx[ds.family], list(np.unique(species)), idx, y, lg)
            res[k]["por_alelo"] = breakdown(
                ds.allele, ds.alleles, idx, y, lg, top=40)
        print(f"  [{name}] " + " | ".join(
            f"{k} AP {res[k].get('ap', float('nan')):.4f} "
            f"ROC {res[k].get('roc_auc', float('nan')):.4f}" for k in models),
            flush=True)
        return res

    hist = (args.out / "history.jsonl").open("a")
    best = {k: {"ap": -1.0, "epoca": None} for k in models}
    no_improvement = 0
    t0 = time.time()

    for ep in range(1, args.epochs + 1):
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
            if n_batches % 500 == 0:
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
        print(f"  {k:12s} epoch {v['epoca']} | AP {v['ap']:.6f} | "
              f"ROC-AUC {m.get('roc_auc', float('nan')):.6f} | "
              f"lift {m.get('lift_ap', float('nan')):.3f}")

    test_res = None
    if te is not None:
        print("\nTEST (once, with the weights chosen on VALIDATION):")
        for k, m in models.items():
            m.load_state_dict(torch.load(args.out / f"best_{k}.pt"))
        test_res = evaluate(te, "TEST")

    man = {
        "generado_por": "neural_network/fragments/train_allele.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit_git": _git_commit(),
        "argumentos": {k: (str(v) if isinstance(v, Path) else v)
                       for k, v in vars(args).items()},
        "sha256_scaler": _sha256(args.scaler),
        "tabla": json.loads((args.table / "manifest.json").read_text()),
        "ventana": int(w), "dim_plano": int(flat_dim),
        "dim_pseudo_onehot": int(pseudo_dim),
        "filas": {"train": len(tr), "val": len(va),
                  "test": (len(te) if te is not None else None)},
        "prevalencia": {"train": float(tr.y.mean()), "val": float(va.y.mean()),
                        "test": (float(te.y.mean()) if te is not None else None)},
        "parametros": {k: sum(p.numel() for p in m.parameters())
                       for k, m in models.items()},
        "metrica_de_seleccion": "average precision on VALIDATION",
        # On record in case the pass did not carry all four: a comparison
        # between models from separate runs does NOT have the same-batches,
        # same-order guarantee that the joint pass gives.
        "modelos_entrenados": list(models),
        "pasada_conjunta": len(models) == len(MODELS),
        "frac_pos_train": args.frac_pos,
        "arquitectura": {
            "lr": "Linear(w*1024 -> 1)",
            "lr_pseudo": "Linear(w*1024 + 34*21 -> 1)",
            "mlp": "w*1024 -> 512 -> 128 -> 1, LayerNorm + GELU + Dropout",
            "mlp_pseudo": "w*1024 -> 512 -> 128, concat one-hot 714, -> 1 "
                          "(late fusion: the groove enters the last layer)",
        },
        "protocolo": ("partition by protein-fragment components resolved per "
                      "sequence and checked; selection on VALIDATION; "
                      "evaluation at natural prevalence; AP and lift besides "
                      "ROC-AUC, broken down by family, species and allele"
                      + ("" if args.frac_pos is None else
                         f"; TRAIN balanced to {100*args.frac_pos:.0f} % "
                         f"positives by subsampling, without touching "
                         f"evaluation")),
        "nota_prevalencia": ("the partition was recomputed on the "
                             "allele-expanded table, so prevalence is uniform "
                             "again: 24.1083 / 24.1097 / 24.1111 %. Filtering "
                             "the old partition instead gave 24.28 / 23.56 / "
                             "23.25 %, because expanding positives by allele "
                             "varies by family and by component while decoys "
                             "contribute exactly one row each."),
        "sin_mean_pooling": ("there is no averaged arm: finding Z already "
                             "measured it (+0.079 ROC-AUC and +0.135 AP in "
                             "w21, +0.090 and +0.140 in w25) and repeating it "
                             "would cost half of every pass"),
        "mejor_por_modelo": best,
        "test": test_res,
        "segundos_totales": round(time.time() - t0, 1),
    }
    (args.out / "resultado.json").write_text(
        json.dumps(man, indent=2, ensure_ascii=False))
    hist.close()
    print(f"\nOutput: {args.out}\nDONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

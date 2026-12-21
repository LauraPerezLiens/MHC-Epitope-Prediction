#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
train_allele.py — LR and MLP on per-residue primary structure, with the allele in.

WHAT IT TRAINS
--------------
A single pass over the data trains **ten models**, and all of them see exactly
the same batches in the same order:

  `lr`         Linear(w*1024 -> 1)                       the plain LR
  `lr_pseudo`  Linear(w*1024 + 714 -> 1)                 LR, allele as groove
  `lr_onehot`  Linear(w*1024 + 351 -> 1)                 LR, allele as one-hot
  `lr_familia` Linear(w*1024 + 11 -> 1)                  LR, allele as family
  `lr_prior`   Linear(w*1024 + 1 -> 1)                   LR, allele as base rate
  `mlp`        w*1024 -> 512 -> 128 -> 1                 the historical shape
  `mlp_pseudo` w*1024 -> 512 -> 128, concat 714 -> 1     MLP, allele as groove
  `mlp_onehot` w*1024 -> 512 -> 128, concat 351 -> 1     MLP, allele as one-hot
  `mlp_familia` w*1024 -> 512 -> 128, concat 11 -> 1     MLP, allele as family
  `mlp_prior`  w*1024 + 1 -> 512 -> 128 -> 1                MLP, allele as base rate

  Since 21 Dec 2026 the four MLP arms fuse the allele at the INPUT
  (`--fusion early`). Fusing it at the head, which is what the runs of
  13-21 Dec did, makes it a per-allele constant that cannot reorder the
  peptides of one allele; see `MlpAllele`.

The shape is the one Laura asked for: **the allele enters concatenated to the
penultimate layer**, not at the input. That is late fusion: the two hidden
layers summarise the peptide without seeing the allele, and the final decision
combines that 128-dimensional summary with the allele vector.

TWO WAYS OF WRITING THE ALLELE, AND WHAT SEPARATES THEM
-------------------------------------------------------
`*_pseudo` writes the allele as its **34-position groove** over 21 letters. Two
alleles with the same pseudosequence are the same input — 351 labels give 316
distinct grooves — which is exactly what makes the method pan-specific: an
allele never seen in TRAIN is interpolated by groove similarity.

`*_onehot` writes it as **one column per label**, 351 of them, which Laura asked
for on 13 Dec 2026 as the first arm. It tells apart the 32 groups that share a
groove, and it can represent anything particular to an allele's identity that
the 34 positions do not capture. The cost is the mirror image: **it says nothing
about an allele absent from TRAIN**, and 97 of the 351 labels carry fewer than
1,000 rows, 4 of them none. Among the 351 there are also 17 laboratory mutants
(`HLA-A*02:01 K66A mutant` and the like), which here are columns of their own.

Neither is a sanity check of the other: they answer different questions, and
training them in the same pass is what makes the difference between them
attributable to the encoding and to nothing else.

Training all six together is not about saving lines: **the bottleneck is I/O,
not the GPU**. One epoch reads the embedding store once, while the forward and
backward passes are a few seconds of a 3090 per 2,048 examples. And it makes the
comparison far tighter than separate runs would: **the difference between `mlp`,
`mlp_pseudo` and `mlp_onehot` isolates the effect of the allele and of how it is
written, and nothing else.**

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

THREE CLASS BALANCES, ALSO IN ONE PASS (`--regimes`)
----------------------------------------------------
Laura asked on 16 Dec 2026 for the arms to be trained under three TRAIN class
balances, each with its own copy of every model:

  `natural`  the table's prevalence, untouched
  `under`    50/50 by DROPPING decoys, never repeating one — Wert's
             `BalancedSequence`, and what `--frac-pos` did
  `over`     50/50 by REPEATING positives with replacement, every decoy kept —
             which is how Laura had been training before this pipeline

They are served from one read for the same reason the models are, except that
here it is not a saving but the only design the pool admits: **an epoch reads
17.0 TB whatever a regime discards**, because the chunk window is loaded whole
before the balance is applied. Three separate runs would read 51 TB and take
60 h; three concurrent ones would collapse the raidz1 into its interleaved-
stream behaviour and be slower still. In one pass the three see the same bytes
read once, so a difference between them is the class balance and nothing else.

Per epoch, at this table's 11.18 % prevalence: `natural` 85.4 M rows, `under`
19.1 M (0.22x), `over` 151.8 M (1.78x, each positive about eight times).

**Evaluation is always at the natural prevalence**, for all three. The balanced
arms are therefore expected to be badly calibrated — their training prior is
not the evaluation prior — which is why `brier` and `log_loss` are reported
next to the ranking metrics instead of that being left as a caveat. And it is
why the ranking metrics are the ones that compare the three: ROC-AUC and AP are
invariant to a monotone rescaling of the scores, so they measure the ordering
and not the offset, while accuracy, precision, recall and F1 at 0.5 move with
the balance by construction. `f1_max` and its threshold separate the two
effects.

What §0.19.4 measured is the prediction to beat: at prevalence 30 % the 50/50
arm gave **-0.0014 ROC-AUC and -0.0030 AP**, i.e. nothing, and §0.18.5 had
anticipated that balancing only earns its keep near Wert's 2.67 %. At 11.18 %
this run is halfway between, which is why §0.20.6 point 4 asked for it to be
measured again rather than assumed either way.

WHAT IS SAVED
-------------
Two checkpoints per model, which answer different questions:

  `best_<model>.pt`  the epoch with the highest VALIDATION AP. The model to
                     use, and the one TEST is scored with.
  `last_<model>.pt`  the final epoch, whatever it scored, overwritten each
                     epoch.

Keeping the last one was Laura's request of 16 Dec 2026, and it earns its disk:
the distance between the two is how much the run overfitted after its best
point, and with three regimes that distance is expected to differ between them
— `over` shows each positive about eight times an epoch, so if any arm drifts
after its best epoch it is that one. `resultado.json` carries the metrics of
both, under `mejor_por_modelo` and `ultima_por_modelo`.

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

from allele_dataset import (AA, REGIMES, AlleleDataset,  # noqa: E402
                            DIM_PROTT5)
from training_common import _git_commit, _sha256, metrics  # noqa: E402

#: `model@regime` is the key of a trained model when more than one regime runs.
#: The separator cannot appear in a model name, so splitting it is unambiguous.
SEP = "@"


def base_of(key: str) -> str:
    """`mlp_onehot@under` -> `mlp_onehot`. The model, without its regime."""
    return key.split(SEP, 1)[0]


def regime_of(key: str) -> str:
    """`mlp_onehot@under` -> `under`, and `mlp_onehot` -> `natural`."""
    return key.split(SEP, 1)[1] if SEP in key else "natural"


def build_models(nn, flat_dim: int, pseudo_dim: int, onehot_dim: int,
                 family_dim: int, dropout: float,
                 hidden: tuple[int, ...] = (512, 128),
                 activation: str = "relu",
                 fusion: str = "early"):
    """The six models. Those with the allele need their own class: the allele
    vector is concatenated, so they are not sequential.

    `hidden` is the body's shape. The default is the historical 512 -> 128, so
    that a run keeps comparing with the earlier ones; Laura's target of 13 Dec
    2026 is **512 -> 256 -> 128 with the allele one-hot concatenated after**,
    which is `--hidden 512 256 128`.

    `activation` is **relu** by default, which is what the historical MLP used
    (`mlp_layernorm_shuffled_ladder100_dualeval.py`, retired in `e7c2f2a`) and
    what Laura asked for on 21 Dec 2026. `gelu` is kept because the runs of
    25-26 Nov and 17-21 Dec used it, so reproducing one of those means saying
    so explicitly rather than silently getting a different network.
    """
    act = {"relu": nn.ReLU, "gelu": nn.GELU}[activation]

    def body_layers(dims, first: int | None = None):
        layers, prev = [], flat_dim if first is None else first
        for d in dims:
            layers += [nn.Linear(prev, d), nn.LayerNorm(d), act(),
                       nn.Dropout(dropout)]
            prev = d
        return layers, prev

    class MlpAllele(nn.Module):
        """Peptide and allele, fused at the input (`early`) or at the head
        (`late`).

        🔴 WHY `early` IS THE DEFAULT SINCE 21 DEC 2026
        ----------------------------------------------
        `late` was the shape asked for on 13 Dec 2026 -- body over the peptide,
        allele concatenated to the last layer -- and it **cannot represent
        allele specificity at all**. With one linear head over
        [body(peptide), allele]:

            logit(x, a) = W_b . body(x) + W_a . a + b

        For a fixed allele `W_a . a` is a constant, so for two peptides of the
        same allele

            logit(x1, a) - logit(x2, a) = W_b . (body(x1) - body(x2))

        which does not involve `a`. The ranking of peptides WITHIN an allele is
        therefore the same for every allele, and the only thing the allele can
        learn is a per-allele offset: "this allele presents more peptides",
        never which ones. All four encodings -- pseudosequence, one-hot,
        family, prior -- reduce to different parametrisations of that one
        constant, which is why `mlp_prior`, one dimension, has exactly the
        expressive capacity of `mlp_pseudo` over the alleles of TRAIN.

        Our own measurement said so before the algebra did, and it was
        misread as a result about the representation: in
        `reports/codificacion_alelo_20261221.md` the ROC-AUC averaged WITHIN
        each allele was **0.6790 to 0.6811 across all five arms, a range of
        0.002**, while the global one spread over 0.100. That report concluded
        "the pseudosequence stratifies, it does not discriminate". The true
        reading is that **this architecture cannot discriminate within an
        allele**, whatever goes in.

        MHC specificity is an interaction: which residue fits pocket B depends
        on what sits at position 45 of the groove. A sum cannot represent a
        product. NetMHCpan concatenates peptide and pseudosequence at the
        INPUT and passes both through the hidden layers; `early` does the same,
        so the first layer sees W . [x ; a] and the nonlinearities downstream
        can form peptide x allele terms.

        `late` is kept, and only reproduces the runs of 13-21 Dec 2026. Any
        conclusion about "does the allele help" drawn with it is a conclusion
        about a model that could not use it.
        """

        def __init__(self, extra: int) -> None:
            super().__init__()
            if fusion == "early":
                layers, last = body_layers(hidden, first=flat_dim + extra)
                self.body = nn.Sequential(*layers)
                self.head = nn.Linear(last, 1)
            else:
                layers, last = body_layers(hidden)
                self.body = nn.Sequential(*layers)
                self.head = nn.Linear(last + extra, 1)

        def forward(self, x):
            peptide, allele = x
            if fusion == "early":
                return self.head(self.body(torch.cat([peptide, allele], 1)))
            return self.head(torch.cat([self.body(peptide), allele], dim=1))

    class Concat(nn.Module):
        """For the LR with allele: concatenate and apply a single linear layer."""

        def __init__(self, extra: int) -> None:
            super().__init__()
            self.linear = nn.Linear(flat_dim + extra, 1)

        def forward(self, x):
            return self.linear(torch.cat(x, dim=1))

    def mlp(d):
        """The same body, with no allele: its control."""
        layers, prev = [], d
        for h in hidden:
            layers += [nn.Linear(prev, h), nn.LayerNorm(h), act(),
                       nn.Dropout(dropout)]
            prev = h
        return nn.Sequential(*layers, nn.Linear(prev, 1))

    return {"lr": nn.Linear(flat_dim, 1),
            "lr_pseudo": Concat(pseudo_dim),
            "lr_onehot": Concat(onehot_dim),
            "lr_familia": Concat(family_dim),
            "lr_prior": Concat(1),
            "mlp": mlp(flat_dim),
            "mlp_pseudo": MlpAllele(pseudo_dim),
            "mlp_onehot": MlpAllele(onehot_dim),
            "mlp_familia": MlpAllele(family_dim),
            "mlp_prior": MlpAllele(1)}


# The models that receive a (peptide, allele) tuple instead of one tensor, and
# which of the two allele encodings each one gets.
WITH_PSEUDO = ("lr_pseudo", "mlp_pseudo")
WITH_ONEHOT = ("lr_onehot", "mlp_onehot")
# The coarsest arm Laura asked for on 13 Dec: the allele reduced to its family,
# HLA-A / HLA-B / ... , eleven columns instead of 450. It is the floor of the
# three encodings and it is the one the historical pipeline effectively had,
# because §0.6 showed it put 276 alleles into 11 family labels. If the 450-wide
# one-hot does not beat it, the allele's identity is adding nothing over
# knowing which family measured the peptide.
WITH_FAMILY = ("lr_familia", "mlp_familia")
# The floor under all three, and the arm that says whether any of them earns
# its place. Its only allele input is ONE number: the log-odds of that
# allele's prevalence in TRAIN, standardised. It cannot represent the groove,
# the family or the identity — it is a lookup table of base rates, and nothing
# else. The per-allele breakdown of 17 Dec 2026 showed the three encodings
# gaining +0.10 globally and +0.0015 within the allele, i.e. that what they
# learn is each allele's base rate; if this arm reaches the same global figure,
# that is confirmed outright and the question stops being which encoding to
# pick. It costs almost nothing to run: the loop is I/O-bound (§0.18.1), so a
# fifth head rides along in the same pass over the data.
WITH_PRIOR = ("lr_prior", "mlp_prior")
WITH_ALLELE = WITH_PSEUDO + WITH_ONEHOT + WITH_FAMILY + WITH_PRIOR

# The order of the docstring's table, and the one `--models` uses.
MODELS = ("lr", "lr_pseudo", "lr_onehot", "lr_familia", "lr_prior",
          "mlp", "mlp_pseudo", "mlp_onehot", "mlp_familia", "mlp_prior")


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
                     help="drop the two models that take the allele as its "
                          "34-position groove")
    ap_.add_argument("--no-familia", action="store_true",
                     help="leave out the two models that encode the allele as "
                          "its family alone")
    ap_.add_argument("--no-prior", action="store_true",
                     help="leave out the two models whose only allele input "
                          "is the log-odds of its TRAIN prevalence")
    ap_.add_argument("--alelos-en-desglose", type=int, default=40,
                     dest="alleles_in_breakdown",
                     help="how many of the largest alleles the per-allele "
                          "breakdown keeps (default 40). The macro mean is "
                          "over these, so two runs are only comparable with "
                          "the same value. 0 means every allele")
    ap_.add_argument("--prior-suavizado", type=float, default=100.0,
                     help="pseudo-rows towards the global prevalence in the "
                          "per-allele prior (default 100). 0 disables it, "
                          "which makes an allele with no TRAIN positives "
                          "-inf")
    ap_.add_argument("--variantes-por-epoca", type=int, default=None,
                     dest="variants_per_epoch",
                     help="augmented table only: how many of the 25 BLOSUM "
                          "variants of each original an epoch sees. Without "
                          "it an epoch is all 1,234 M rows and 63 TB of "
                          "reads, which is 35-56 h. With 2 it is about three "
                          "times the unaugmented arm and the variants rotate, "
                          "so over the epochs all 25 get seen.")
    ap_.add_argument("--no-onehot", action="store_true",
                     help="drop the two models that take the allele as a "
                          "one-hot over the 351 labels")
    ap_.add_argument("--models", nargs="*", default=None, choices=MODELS,
                     help="subset to train, e.g. `--models lr lr_pseudo` for "
                          "the logistic regression alone. Default is all six, "
                          "in ONE pass: it costs almost the same (I/O is the "
                          "bottleneck) and guarantees they see the same "
                          "batches in the same order, so a comparison between "
                          "them carries no other difference")
    ap_.add_argument("--epochs", type=int, default=12)
    ap_.add_argument("--batch", type=int, default=2048)
    ap_.add_argument("--lr", type=float, default=1e-3)
    ap_.add_argument("--weight-decay", type=float, default=0.01)
    ap_.add_argument("--dropout", type=float, default=0.30)
    ap_.add_argument("--activation", choices=("relu", "gelu"), default="relu",
                     help="hidden activation. relu is the historical MLP's "
                          "and the default since 21 Dec 2026; pass gelu to "
                          "reproduce the runs of Nov and mid-Dec 2026")
    ap_.add_argument("--fusion", choices=("early", "late"), default="early",
                     help="where the allele enters the MLP arms. early "
                          "concatenates it to the INPUT, so the hidden "
                          "layers can form peptide x allele terms; late "
                          "concatenates it to the last layer, which makes "
                          "it a per-allele constant that CANNOT change the "
                          "ranking of peptides within an allele (see "
                          "MlpAllele). early is the default since 21 Dec "
                          "2026; late only reproduces the runs of 13-21 Dec")
    ap_.add_argument("--scheduler", choices=("none", "cosine"),
                     default="cosine",
                     help="learning-rate schedule. cosine is "
                          "CosineAnnealingWarmRestarts, the historical MLP's, "
                          "stepped once per chunk window so that an epoch "
                          "lasting days still anneals smoothly instead of in "
                          "one jump")
    ap_.add_argument("--scheduler-t0", type=int, default=20,
                     dest="scheduler_t0",
                     help="length of the first cosine cycle IN EPOCHS "
                          "(default 20, the historical value). Beware: an "
                          "epoch here can last 35-56 h, so with T_0=20 the "
                          "rate barely moves over a run of three or four "
                          "epochs; for the schedule to do anything in that "
                          "span it has to be 1 or 2. Whole epochs only: "
                          "torch refuses a fractional T_0, which is why the "
                          "smoothness comes from stepping per window and not "
                          "from a shorter cycle")
    ap_.add_argument("--scheduler-tmult", type=int, default=1,
                     dest="scheduler_tmult",
                     help="each restart multiplies the cycle by this")
    ap_.add_argument("--scheduler-min-lr", type=float, default=1e-5,
                     dest="scheduler_min_lr",
                     help="the rate the cosine descends to (eta_min)")
    ap_.add_argument("--checkpoint-cada", type=int, default=25,
                     dest="checkpoint_every",
                     help="save a recovery checkpoint every N chunk windows "
                          "(0 disables it). An epoch is about 1,040 windows, "
                          "so 25 is roughly every 2.4 %% of one. It holds the "
                          "weights, the optimizer, the scheduler, the RNG and "
                          "the position, so an interrupted epoch resumes "
                          "where it was instead of starting over")
    ap_.add_argument("--resume", type=Path, default=None,
                     help="resume from a recovery checkpoint "
                          "(`checkpoint.pt` in the output directory). "
                          "--epochs stays the TOTAL target, not the remaining "
                          "count")
    ap_.add_argument("--hidden", nargs="+", type=int, default=[512, 128],
                     metavar="N",
                     help="the body's shape. Default 512 128, the historical "
                          "one, so a run keeps comparing with the earlier "
                          "ones. Laura's target of 13 Dec 2026 is "
                          "`--hidden 512 256 128`, with the allele one-hot "
                          "concatenated after the last hidden layer")
    ap_.add_argument("--frac-pos", type=float, default=None,
                     help="balance TRAIN to this fraction of positives, by "
                          "subsampling and without repeating; does NOT touch "
                          "evaluation. The one-regime shorthand: prefer "
                          "--regimes, which serves several from one read")
    ap_.add_argument("--regimes", nargs="+", default=["natural"],
                     choices=sorted(REGIMES),
                     help="the TRAIN class balances to train, EACH WITH ITS "
                          "OWN COPY of every model, all from one read of the "
                          "store: `natural` the untouched prevalence, `under` "
                          "50/50 by dropping decoys (Wert's way), `over` "
                          "50/50 by repeating positives (Laura's way). "
                          "Evaluation always sees the natural prevalence. "
                          "Running them in one pass is not an optimisation: "
                          "an epoch reads 17 TB whatever the regime drops, so "
                          "separate runs would cost 3x that and concurrent "
                          "ones would thrash the pool")
    ap_.add_argument("--families", nargs="*", default=None)
    ap_.add_argument("--species", nargs="*", default=None)
    ap_.add_argument("--only-centered", action="store_true",
                     help="the centred subset only (§0.20.9 bis)")
    ap_.add_argument("--sonda-cada", type=int, default=0,
                     metavar="LOTES",
                     help="every how many TRAIN batches to score the "
                          "VALIDATION PROBE. 0 disables it and only the "
                          "epoch-end VALIDATION is scored. 100 batches "
                          "of 2,048 is about 10 chunks of the store.")
    ap_.add_argument("--sonda-filas", type=int, default=50_000,
                     metavar="FILAS",
                     help="rows of VALIDATION in the probe. They are "
                          "drawn once, read once and kept in RAM, so a "
                          "probe costs a forward pass and no disk.")
    ap_.add_argument("--patience", type=int, default=3,
                     help="stop after N epochs in which no model improved its "
                          "VALIDATION AP. **0 disables early stopping**, so "
                          "every --epochs runs; that is the historical MLP's "
                          "behaviour and what Laura asked for on 21 Dec 2026, "
                          "and it only makes sense together with "
                          "--checkpoint-cada, because the run then has to be "
                          "stopped by hand")
    ap_.add_argument("--seed", type=int, default=42)
    ap_.add_argument("--chunks-in-memory", type=int, default=12)
    ap_.add_argument("--memmap-chunks", action="store_true",
                     help="leave the TRAIN chunks as a memmap instead of "
                          "reading them whole into RAM; measured 11x slower "
                          "on this pool, it is only for when RAM is scarce")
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
              if not (args.no_pseudo and k in WITH_PSEUDO)
              and not (args.no_onehot and k in WITH_ONEHOT)
              and not (args.no_familia and k in WITH_FAMILY)]
    if not chosen:
        ap_.error(f"--models {' '.join(args.models or ())} together with "
                  f"--no-pseudo/--no-onehot/--no-familia/--no-prior leaves "
                  f"no model")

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
    tr = AlleleDataset(split="train",
                       variants_per_epoch=args.variants_per_epoch, **common)
    print("VALIDATION:", flush=True)
    va = AlleleDataset(split="val", **common)
    # --- the VALIDATION probe ---------------------------------------------
    # A learning curve needs VALIDATION scored OFTEN, and the full split cannot
    # be: 5.4 M rows read from the store take minutes, so scoring it every ten
    # chunks would cost more than the training. The probe is a fixed random
    # sample of VALIDATION, drawn once with the run's seed, **read once** and
    # kept in RAM: after that a probe is one forward pass and not a single disk
    # read. Fixed and not redrawn, so that successive points differ by what the
    # network learnt and not by which rows came up.
    probe = None
    if args.sonda_cada:
        print("VALIDATION PROBE:", flush=True)
        probe = AlleleDataset(split="val", verbose=False, **common)
        n_take = min(args.sonda_filas, len(probe.sel))
        take = np.sort(np.random.default_rng(args.seed).choice(
            len(probe.sel), size=n_take, replace=False))
        probe.sel = probe.sel[take]
        probe._materialise()
        print(f"  {n_take:,} rows of {len(va.sel):,}, prevalence "
              f"{100 * float(probe.y.mean()):.2f} % "
              f"(VALIDATION {100 * float(va.y.mean()):.2f} %)", flush=True)

    te = None
    if args.test:
        print("TEST:", flush=True)
        te = AlleleDataset(split="test", **common)

    w, flat_dim = tr.w, tr.w * DIM_PROTT5
    pseudo_dim, n_alleles = tr.dim_pseudo, tr.n_alleles
    n_families = len(tr.all_families)
    hidden = tuple(args.hidden)
    body = " -> ".join(str(h) for h in hidden)
    models = build_models(nn, flat_dim, pseudo_dim, n_alleles, n_families,
                          args.dropout, hidden, args.activation, args.fusion)
    if args.no_pseudo:
        models = {k: v for k, v in models.items() if k not in WITH_PSEUDO}
    if args.no_onehot:
        models = {k: v for k, v in models.items() if k not in WITH_ONEHOT}
    if args.no_familia:
        models = {k: v for k, v in models.items() if k not in WITH_FAMILY}
    if args.no_prior:
        models = {k: v for k, v in models.items() if k not in WITH_PRIOR}
    if args.models:
        models = {k: v for k, v in models.items() if k in args.models}

    # --- one copy of every model per regime -------------------------------
    # A regime is a different training distribution, so it needs its own
    # weights; what it shares with the others is the read, the batches' source
    # and the evaluation. With one regime the keys stay bare, so an existing
    # run's `resultado.json` keeps the names it had.
    regimes = [REGIMES[r] for r in args.regimes]
    if args.frac_pos is not None:
        if args.regimes != ["natural"]:
            ap_.error("--frac-pos and --regimes are two ways of saying the "
                      "same thing; give one. --regimes is the general one.")
        # The legacy spelling, kept so an earlier command line still means what
        # it meant: a single subsampled regime, with bare model names.
        regimes = [REGIMES["under"]._replace(frac_pos=args.frac_pos)]
    if len(regimes) > 1:
        base_models = models
        models = {}
        for r in regimes:
            fresh = build_models(nn, flat_dim, pseudo_dim, n_alleles,
                                 n_families, args.dropout, hidden,
                                 args.activation, args.fusion)
            for k in base_models:
                models[f"{k}{SEP}{r.name}"] = fresh[k]
    models = {k: m.to(dev) for k, m in models.items()}
    opt = {k: torch.optim.AdamW(m.parameters(), lr=args.lr,
                                weight_decay=args.weight_decay)
           for k, m in models.items()}
    # --- the learning-rate schedule ---------------------------------------
    # CosineAnnealingWarmRestarts, the historical MLP's, one per model so that
    # a model's rate follows its own optimizer. It is stepped with a
    # FRACTIONAL epoch, once per chunk window: `step(epoch + window/windows)`,
    # which the class supports and which matters here more than it did in the
    # historical script, because an epoch there was minutes and here it is
    # 35-56 h. Stepped once per epoch, the rate would sit still for two days
    # and then jump.
    sched = ({k: torch.optim.lr_scheduler.CosineAnnealingWarmRestarts(
        o, T_0=args.scheduler_t0, T_mult=args.scheduler_tmult,
        eta_min=args.scheduler_min_lr) for k, o in opt.items()}
        if args.scheduler == "cosine" else {})
    if sched:
        print(f"scheduler: cosine warm restarts | T_0 {args.scheduler_t0:g} "
              f"epochs | T_mult {args.scheduler_tmult} | lr {args.lr:g} -> "
              f"{args.scheduler_min_lr:g}", flush=True)
        if args.scheduler_t0 >= 5:
            print(f"  NOTE: with T_0={args.scheduler_t0:g} epochs the rate "
                  f"falls only to "
                  f"{args.scheduler_min_lr + (args.lr - args.scheduler_min_lr) * (1 + np.cos(np.pi * min(1.0, 1.0 / args.scheduler_t0))) / 2:.2e}"
                  f" by the end of epoch 1; for the schedule to bite within a "
                  f"few epochs it has to be 1-2", flush=True)
    # Which models each regime's batches must step. With a single regime the
    # names stay bare, so they all belong to it whatever it is called — which
    # is why this is not keyed off `regime_of`, that would answer "natural" for
    # a bare name and leave a lone `--regimes under` with nothing to step.
    by_regime = ({r.name: [k for k in models if regime_of(k) == r.name]
                  for r in regimes} if len(regimes) > 1
                 else {regimes[0].name: list(models)})

    def reg_key(k: str) -> str:
        """The regime a model key belongs to, bare names included."""
        return regime_of(k) if len(regimes) > 1 else regimes[0].name
    loss_fn = nn.BCEWithLogitsLoss()
    print(f"regimes: " + ", ".join(
        f"{r.name}"
        + ("" if r.frac_pos is None else
           f" ({100*r.frac_pos:.0f} % positives by "
           f"{'repeating the minority' if r.oversample else 'dropping the majority'})")
        for r in regimes), flush=True)
    for k, m in models.items():
        print(f"  {k:24s} {sum(p.numel() for p in m.parameters()):>12,} "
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
    eye_allele = torch.eye(n_alleles, dtype=torch.float32, device=dev)
    eye_family = torch.eye(n_families, dtype=torch.float32, device=dev)
    bases = {base_of(k) for k in models}
    need_pseudo = any(k in WITH_PSEUDO for k in bases)
    need_onehot = any(k in WITH_ONEHOT for k in bases)
    need_family = any(k in WITH_FAMILY for k in bases)
    need_prior = any(k in WITH_PRIOR for k in bases)

    # --- the per-allele prior, from TRAIN and only from TRAIN -------------
    prior_t = None
    prior_vec = None
    if need_prior:
        # Counted on the rows TRAIN actually serves, augmentation and variant
        # budget included: the arm has to be the base rate of the distribution
        # the others are trained on, not of some cleaner table beside it.
        pos = np.bincount(tr.allele, weights=tr.y.astype(np.float64),
                          minlength=n_alleles)
        rows = np.bincount(tr.allele, minlength=n_alleles).astype(np.float64)
        p0 = float(tr.y.mean())
        # Smoothed towards the global prevalence, which matters for the 17
        # alleles with under a thousand TRAIN rows: without it an allele with
        # no positives would get a log-odds of -inf and one allele would decide
        # the whole feature's scale.
        p = (pos + args.prior_suavizado * p0) / (rows + args.prior_suavizado)
        logodds = np.log(p / (1.0 - p))
        # Standardised WEIGHTED BY ROWS, so the feature reaches the head on the
        # same scale as the standardised peptide and the comparison with the
        # other arms is not a comparison of learning rates.
        wgt = rows / max(rows.sum(), 1.0)
        mu = float((wgt * logodds).sum())
        sd = float(np.sqrt(float((wgt * (logodds - mu) ** 2).sum()))) or 1.0
        prior_vec = ((logodds - mu) / sd).astype(np.float32)
        prior_t = torch.from_numpy(prior_vec).to(dev)
        args.out.mkdir(parents=True, exist_ok=True)
        np.save(args.out / "prior_alelo.npy", prior_vec)
        seen = int((rows > 0).sum())
        print(f"  prior: {seen} alleles with TRAIN rows, global prevalence "
              f"{100 * p0:.4f} %, smoothing {args.prior_suavizado:g} rows, "
              f"log-odds {logodds.min():.2f} to {logodds.max():.2f}",
              flush=True)

    def prepare(batch):
        """Build the input ON THE GPU: standardised, flattened, allele one-hot.

        Both allele encodings come from indexing an identity, so the batch
        carries indices and never a vector: 4 KB instead of 5.7 MB for the
        pseudosequence, 4 KB instead of 2.9 MB for the allele one-hot. Same as
        the Q3 one-hot of the previous chain, and for the same reason: the CPU
        has nothing to do here.

          `pseudo`  21x21 identity indexed with the groove's 34 positions,
                    flattened to 714. Alleles sharing a groove are identical
                    here, which is what makes the method pan-specific.
          `onehot`  the 351x351 identity indexed with the allele itself. It
                    tells the 351 labels apart, including the 32 groups that
                    share a groove, but **says nothing about an allele absent
                    from TRAIN**: that is the trade-off being measured.

        Only the encodings some model actually asks for are built.
        """
        X = _to_device(batch["prott5"], "prott5").float()
        X = ((X - mean) / std).reshape(X.shape[0], -1)
        groove = onehot = family = prior = None
        if need_family:
            family = eye_family[_to_device(batch["familia"], "familia").long()]
        if need_pseudo:
            groove = eye[_to_device(batch["pseudo"], "pseudo").long()].reshape(
                X.shape[0], -1)
        if need_onehot or need_prior:
            # Copied once even when both arms are on: the pinned buffer is
            # keyed by column, so asking twice would copy twice.
            a_idx = _to_device(batch["alelo"], "alelo").long()
            if need_onehot:
                onehot = eye_allele[a_idx]
            if need_prior:
                prior = prior_t[a_idx].unsqueeze(1)
        # Keyed by the MODEL, not by `model@regime`: the regimes differ in
        # which rows they select, never in how a row is encoded, so the input
        # is built once and every regime's copy of a model reads the same one.
        return {k: ((X, groove) if k in WITH_PSEUDO else
                    (X, onehot) if k in WITH_ONEHOT else
                    (X, family) if k in WITH_FAMILY else
                    (X, prior) if k in WITH_PRIOR else X) for k in bases}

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
                logits[k].append(
                    m(inputs[base_of(k)]).squeeze(1).float().cpu().numpy())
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
                ds.allele, ds.alleles, idx, y, lg,
                top=args.alleles_in_breakdown or None)
        _report(name, res, ds)
        return res

    def _report(name: str, res: dict, ds) -> None:
        """The full VALIDATION/TEST table, in three blocks.

        The one-line form the probe uses is not enough at the end of an epoch:
        with three regimes the interesting differences are precisely the ones
        AP and ROC-AUC cannot show, because those two are invariant to the
        rescaling a change of class balance produces. See `metrics`.
        """
        prev = next(iter(res.values())).get("prevalencia", float("nan"))
        print(f"\n  === {name} === n {next(iter(res.values()))['n']:,} | "
              f"prevalence {100 * prev:.2f} %", flush=True)
        print(f"  {'model':<24s} {'ROC-AUC':>8s} {'AP':>8s} {'lift':>6s} "
              f"{'P@1%':>7s} {'R@1%':>7s} {'enr@1%':>7s} {'P@10%':>7s} "
              f"{'F1max':>7s} {'thr':>6s} {'MCC':>7s} {'Brier':>7s}",
              flush=True)
        for k, m in res.items():
            if "ap" not in m:
                continue
            pt, rt, en = (m["precision_en_top"], m["recall_en_top"],
                          m["enriquecimiento_en_top"])
            print(f"  {k:<24s} {m['roc_auc']:>8.4f} {m['ap']:>8.4f} "
                  f"{m['lift_ap']:>6.3f} {pt.get('1%', 0):>7.4f} "
                  f"{rt.get('1%', 0):>7.4f} {en.get('1%', 0):>7.2f} "
                  f"{pt.get('10%', 0):>7.4f} {m['f1_max']:>7.4f} "
                  f"{m['umbral_f1_max']:>6.3f} {m['mcc']:>7.4f} "
                  f"{m['brier']:>7.4f}", flush=True)
        # At threshold 0.5, which is where the regimes separate: an arm trained
        # at 50/50 calls far more rows positive than one trained at 11 %, and
        # `pred+` is what makes that visible instead of leaving it to be
        # inferred from a low precision.
        print(f"  {'model':<24s} {'acc':>8s} {'prec':>8s} {'recall':>8s} "
              f"{'spec':>8s} {'F1':>8s} {'pred+':>8s} {'logloss':>8s}",
              flush=True)
        for k, m in res.items():
            if "ap" not in m:
                continue
            print(f"  {k:<24s} {m['accuracy']:>8.4f} {m['precision']:>8.4f} "
                  f"{m['recall']:>8.4f} {m['specificity']:>8.4f} "
                  f"{m['f1']:>8.4f} {m['prediccion_positiva']:>8.4f} "
                  f"{m['log_loss']:>8.4f}", flush=True)
        # And the families, which is where §0.19.7 said to look: HLA-DQ is the
        # thermometer of whether the allele in the input is worth anything.
        fams = sorted(ds.all_families,
                      key=lambda f: -next(iter(res.values()))
                      ["por_familia"].get(f, {}).get("n", 0))
        print(f"  ROC-AUC by family")
        head = [f for f in fams
                if next(iter(res.values()))["por_familia"].get(f)]
        print(f"  {'model':<24s} " + " ".join(f"{f:>9s}" for f in head),
              flush=True)
        for k, m in res.items():
            if "ap" not in m:
                continue
            print(f"  {k:<24s} " + " ".join(
                f"{m['por_familia'].get(f, {}).get('roc_auc', float('nan')):>9.4f}"
                for f in head), flush=True)
        # And then WITHIN each allele, which is the test the per-family block
        # cannot run. A one-hot of the allele is an intercept per allele, so it
        # can raise the global ROC-AUC by putting each allele's rows at its own
        # base rate without ever reordering two peptides of the SAME allele.
        # The macro line is therefore the honest one: if it is flat, whatever
        # the global column gained is stratification, not specificity. The
        # pseudosequence was already measured this way (+0.076 global against
        # +0.0011 per allele); the per-allele block is what lets every arm be
        # read against that, instead of only the one it was measured for.
        #
        # Macro over the alleles, not over the rows: a weighted average would
        # be dominated by H2-Db and HLA-A*02:01 and would say little about the
        # rest. `breakdown` keeps the 40 largest, so a column is comparable
        # across models but not across runs with another `top`.
        models_k = [k for k, m in res.items() if "ap" in m]
        if models_k:
            ref = res[models_k[0]]["por_alelo"]
            als = sorted((a for a in ref if "roc_auc" in ref[a]),
                         key=lambda a: -ref[a]["n"])
            if als:
                print(f"\n  ROC-AUC within allele ({len(als)} largest "
                      f"alleles with both classes)")
                print(f"  {'allele':<26s} {'n':>10s} {'prev':>6s}  " +
                      " ".join(f"{k:>12s}" for k in models_k), flush=True)
                for a in als:
                    print(f"  {a:<26s} {ref[a]['n']:>10,d} "
                          f"{100 * ref[a]['prevalencia']:>5.1f}%  " + " ".join(
                              f"{res[k]['por_alelo'].get(a, {}).get('roc_auc', float('nan')):>12.4f}"
                              for k in models_k), flush=True)
                print(f"  {'MACRO (mean over alleles)':<26s} "
                      f"{'':>10s} {'':>6s}  " + " ".join(
                          f"{np.mean([res[k]['por_alelo'][a]['roc_auc'] for a in als]):>12.4f}"
                          for k in models_k), flush=True)
                print(f"  {'GLOBAL (all rows)':<26s} {'':>10s} {'':>6s}  " +
                      " ".join(f"{res[k]['roc_auc']:>12.4f}"
                               for k in models_k), flush=True)
        print("", flush=True)

    # --- the probe, read once into RAM ------------------------------------
    probe_batches: list[dict] = []
    if probe is not None:
        t_probe = time.time()
        for b in probe.batches(batch_size=args.batch, shuffle=False,
                               random_mmap=True, indices=False):
            probe_batches.append({"prott5": np.array(b["prott5"], copy=True),
                                  "familia": np.array(b["familia"], copy=True),
                                  "alelo": np.array(b["alelo"], copy=True),
                                  "pseudo": (np.array(b["pseudo"], copy=True)
                                             if "pseudo" in b else None),
                                  "y": np.array(b["y"], copy=True)})
        gb = sum(x["prott5"].nbytes for x in probe_batches) / 1e9
        print(f"probe in RAM: {len(probe_batches)} batches, {gb:.2f} GB, read "
              f"in {time.time() - t_probe:.0f} s", flush=True)

    @torch.no_grad()
    def probe_eval(ep: int, nb: int, losses: dict | None = None) -> dict:
        """AP, lift and ROC-AUC of the probe, without touching the disk.

        `losses` is the running TRAIN loss per model, passed in rather than
        read from an enclosing scope so that this stays callable on its own.
        """
        for m in models.values():
            m.eval()
        ys, logits = [], {k: [] for k in models}
        for b in probe_batches:
            inputs = prepare(b)
            for k, m in models.items():
                logits[k].append(
                    m(inputs[base_of(k)]).squeeze(1).float().cpu().numpy())
            ys.append(b["y"])
        y = np.concatenate(ys)
        res = {k: metrics(y, np.concatenate(v)) for k, v in logits.items()}
        # One line per model, with AP, lift, ROC and the running TRAIN loss, as
        # Laura asked on 16 Dec. Not the rest: the probe prints hundreds of
        # times an epoch and precision@k, F1max and MCC only become readable
        # once a model has settled, which is the epoch-end report's job. They
        # are all still computed and all still written to `history.jsonl`, so
        # nothing is lost — only the screen gets quieter.
        print(f"    [probe ep {ep} batch {nb:,}]", flush=True)
        for k in models:
            m = res[k]
            if "ap" not in m:
                continue
            print(f"      {k:<24s} AP {m['ap']:.4f} lift {m['lift_ap']:.3f} "
                  f"ROC {m['roc_auc']:.4f} "
                  f"loss {(losses or {}).get(k, float('nan')):.4f}",
                  flush=True)
        for m in models.values():
            m.train()
        return res

    hist = (args.out / "history.jsonl").open("a")
    best = {k: {"ap": -1.0, "epoca": None} for k in models}
    last = {k: {"ap": None, "epoca": None} for k in models}
    no_improvement = 0
    t0 = time.time()

    # --- recovery checkpoints ---------------------------------------------
    # An epoch of the fully augmented table reads 63 TB and lasts 35-56 h, and
    # until 21 Dec 2026 nothing was written until it closed: a crash in hour 30
    # lost all of it. The historical MLP checkpointed every 100 chunks for
    # exactly this reason, and this is that, at window granularity.
    #
    # What has to be in it for a resume to be the same run and not a similar
    # one: the weights, every optimizer's moments, every scheduler's position,
    # the counters the loss and the row report are divided by, the best-so-far
    # bookkeeping, and the RNG of torch and CUDA, which is what dropout draws
    # from. The loader needs nothing stored, because a window's content is a
    # function of (seed, window index) alone.
    ckpt_path = args.out / "checkpoint.pt"

    def save_checkpoint(ep, next_window, counters):
        tmp = ckpt_path.with_suffix(".pt.tmp")
        torch.save({
            "version": 1,
            "epoca": ep,
            "ventana_siguiente": int(next_window),
            "modelos": {k: m.state_dict() for k, m in models.items()},
            "optimizadores": {k: o.state_dict() for k, o in opt.items()},
            "schedulers": {k: s.state_dict() for k, s in sched.items()},
            "best": best, "last": last, "no_improvement": no_improvement,
            "contadores": counters,
            "torch_rng": torch.get_rng_state(),
            "cuda_rng": (torch.cuda.get_rng_state_all()
                         if torch.cuda.is_available() else []),
            # Checked on resume: a checkpoint of another configuration would
            # load its weights into a different network and train on silently.
            "firma": {"models": sorted(models), "hidden": list(hidden),
                      "activation": args.activation, "fusion": args.fusion,
                      "batch": args.batch,
                      "regimes": sorted(args.regimes), "seed": args.seed,
                      "table": str(args.table),
                      "variantes_por_epoca": args.variants_per_epoch},
        }, tmp)
        tmp.replace(ckpt_path)

    start_epoch, skip_windows, resumed = 1, 0, None
    if args.resume is not None:
        resumed = torch.load(args.resume, map_location=dev, weights_only=False)
        firma = {"models": sorted(models), "hidden": list(hidden),
                 "activation": args.activation, "fusion": args.fusion,
                 "batch": args.batch,
                 "regimes": sorted(args.regimes), "seed": args.seed,
                 "table": str(args.table),
                 "variantes_por_epoca": args.variants_per_epoch}
        if resumed["firma"] != firma:
            diff = {k: (resumed["firma"].get(k), firma[k])
                    for k in firma if resumed["firma"].get(k) != firma[k]}
            ap_.error(f"the checkpoint was written by another configuration "
                      f"and resuming it would train a different network while "
                      f"reporting this one's arguments; differences "
                      f"(checkpoint, now): {diff}")
        for k, m in models.items():
            m.load_state_dict(resumed["modelos"][k])
        for k, o in opt.items():
            o.load_state_dict(resumed["optimizadores"][k])
        for k, s in sched.items():
            s.load_state_dict(resumed["schedulers"][k])
        best, last = resumed["best"], resumed["last"]
        no_improvement = resumed["no_improvement"]
        torch.set_rng_state(resumed["torch_rng"].cpu())
        if torch.cuda.is_available() and resumed["cuda_rng"]:
            torch.cuda.set_rng_state_all([s.cpu() for s in resumed["cuda_rng"]])
        start_epoch = int(resumed["epoca"])
        skip_windows = int(resumed["ventana_siguiente"])
        print(f"resumed from {args.resume}: epoch {start_epoch}, "
              f"window {skip_windows:,} already trained", flush=True)
        if args.epochs < start_epoch:
            ap_.error(f"--epochs={args.epochs} is below the checkpoint's "
                      f"epoch {start_epoch}; --epochs is the total target")

    for ep in range(start_epoch, args.epochs + 1):
        # With a variant budget this redraws which variants this epoch sees;
        # without one it does nothing, so the loop need not know.
        tr.set_epoch(ep)
        for m in models.values():
            m.train()
        running = {k: 0.0 for k in models}
        # Per regime, because they do not get the same number of batches: at
        # 50/50 `under` produces 0.22x and `over` 1.78x of `natural`, so a loss
        # divided by the pass's batch count would be wrong for all three.
        seen = {r.name: 0 for r in regimes}
        # Rows and positives, counted from the batches themselves rather than
        # as `batches x batch_size`: the last batch of every chunk window is
        # partial, and the regimes do not produce the same number of them, so
        # the product is wrong by a different amount for each. On the small
        # test (two families, tiny windows, nearly every batch partial) it
        # reported `under` at 0.02 % positive instead of 50 %.
        rows_seen = {r.name: 0 for r in regimes}
        pos_seen = {r.name: 0 for r in regimes}
        n_batches = 0
        t_ep = time.time()
        # On a resumed epoch the counters come back from the checkpoint: the
        # loss and the row report are divided by them, so starting them at zero
        # would report the tail of the epoch as if it were the whole of it.
        epoch_skip = 0
        if resumed is not None and ep == start_epoch:
            epoch_skip = skip_windows
            c = resumed["contadores"]
            running, seen = dict(c["running"]), dict(c["seen"])
            rows_seen, pos_seen = dict(c["rows_seen"]), dict(c["pos_seen"])
            n_batches = int(c["n_batches"])
            t_ep -= float(c["segundos"])
        resumed = None  # only the first epoch of the run is resumed
        last_window = -1
        for batch in tr.batches(batch_size=args.batch, shuffle=True,
                                seed=args.seed + ep,
                                chunks_in_memory=args.chunks_in_memory,
                                whole_chunks=not args.memmap_chunks,
                                # `--frac-pos` was folded into `regimes` above,
                                # so the loader is told one thing only.
                                regimes=regimes,
                                skip_windows=epoch_skip):
            # --- window boundary: step the schedule, write the checkpoint ---
            if batch["ventana"] != last_window:
                if last_window >= 0:
                    if args.checkpoint_every and (
                            batch["ventana"] % args.checkpoint_every == 0):
                        save_checkpoint(ep, batch["ventana"], {
                            "running": running, "seen": seen,
                            "rows_seen": rows_seen, "pos_seen": pos_seen,
                            "n_batches": n_batches,
                            "segundos": time.time() - t_ep})
                last_window = batch["ventana"]
                for s in sched.values():
                    # Fractional epoch: the cosine advances within the epoch
                    # instead of jumping once at its end.
                    s.step(ep - 1 + batch["ventana"] / max(batch["ventanas"], 1))
            reg = batch["regimen"]
            inputs = prepare(batch)
            yt = _to_device(batch["y"], "y")
            for k in by_regime[reg]:
                m = models[k]
                opt[k].zero_grad(set_to_none=True)
                l = loss_fn(m(inputs[base_of(k)]).squeeze(1), yt)
                l.backward()
                opt[k].step()
                running[k] += float(l.detach())
            seen[reg] += 1
            rows_seen[reg] += int(len(batch["y"]))
            pos_seen[reg] += int(batch["y"].sum())
            n_batches += 1
            if n_batches % 500 == 0:
                rate = n_batches * args.batch / (time.time() - t_ep)
                print(f"  epoch {ep} batch {n_batches:,} | {rate:,.0f} ex/s | "
                      + " ".join(
                          f"{k} {running[k]/max(seen[reg_key(k)], 1):.4f}"
                          for k in models)
                      + " | rows " + " ".join(
                          f"{r}={rows_seen[r]:,}"
                          f"({100*pos_seen[r]/max(rows_seen[r],1):.0f}%+)"
                          for r in seen), flush=True)
            if probe_batches and n_batches % args.sonda_cada == 0:
                pr = probe_eval(ep, n_batches,
                                {k: running[k] / max(seen[reg_key(k)], 1)
                                 for k in models})
                hist.write(json.dumps({"type": "probe", "epoca": ep,
                                       "lote": n_batches,
                                       "filas_vistas": n_batches * args.batch,
                                       "perdida_train": {
                                           k: running[k]
                                           / max(seen[reg_key(k)], 1)
                                           for k in models},
                                       "lotes_por_regimen": dict(seen),
                                       "filas_por_regimen": dict(rows_seen),
                                       "sonda": pr}) + "\n")
                hist.flush()
            if args.max_batches and n_batches >= args.max_batches:
                break

        train_loss = {k: running[k] / max(seen[reg_key(k)], 1)
                      for k in models}
        print(f"epoch {ep} | {n_batches:,} batches | {time.time()-t_ep:.0f} s | "
              f"TRAIN loss " + " ".join(f"{k} {v:.4f}"
                                        for k, v in train_loss.items()),
              flush=True)
        # What each regime actually trained on, which is the number that makes
        # the arms comparable and must be on record: the same read gave
        # `natural` every row once, `under` about 22 % of them and `over` about
        # 178 %, with the positives repeated.
        print("  rows per regime: " + " | ".join(
            f"{r} {rows_seen[r]:,} rows ({rows_seen[r]/max(rows_seen['natural'], 1):.2f}x), "
            f"{100 * pos_seen[r] / max(rows_seen[r], 1):.2f} % positive"
            if "natural" in rows_seen else
            f"{r} {rows_seen[r]:,} rows, "
            f"{100 * pos_seen[r] / max(rows_seen[r], 1):.2f} % positive"
            for r in seen), flush=True)
        val = evaluate(va, f"VAL epoch {ep}")
        hist.write(json.dumps({"type": "epoch_end", "epoca": ep,
                               "segundos": round(time.time() - t_ep, 1),
                               "learning_rate": {
                                   k: o.param_groups[0]["lr"]
                                   for k, o in opt.items()},
                               "perdida_train": train_loss,
                               "lotes_por_regimen": dict(seen),
                               "filas_por_regimen": dict(rows_seen),
                               "positivos_por_regimen": {
                                   k: int(v) for k, v in pos_seen.items()},
                               "validation": val}) + "\n")
        hist.flush()

        improved = False
        for k in models:
            # The LAST epoch's weights, overwritten every epoch. Laura asked
            # for them on 16 Dec 2026 alongside the best, and they answer a
            # different question: `best_*` is the model one would deploy,
            # chosen on VALIDATION AP, while `last_*` is where training
            # actually ended. The gap between the two is how much the run
            # overfitted after its best point — and with three regimes that gap
            # is expected to differ between them, because `over` shows each
            # positive about eight times an epoch.
            torch.save(models[k].state_dict(), args.out / f"last_{k}.pt")
            last[k] = {"epoca": ep, "ap": val[k].get("ap"),
                       "validation": val[k]}
            if val[k].get("ap", -1) > best[k]["ap"]:
                best[k] = {"ap": val[k]["ap"], "epoca": ep,
                           "validation": val[k]}
                torch.save(models[k].state_dict(), args.out / f"best_{k}.pt")
                improved = True
        no_improvement = 0 if improved else no_improvement + 1
        # Written AFTER the epoch's weights and bookkeeping are on disk, with
        # the position set to the start of the next epoch: a resume from here
        # carries on with epoch ep+1 instead of replaying this one.
        if args.checkpoint_every and ep < args.epochs:
            save_checkpoint(ep + 1, 0, {
                "running": {k: 0.0 for k in models},
                "seen": {r.name: 0 for r in regimes},
                "rows_seen": {r.name: 0 for r in regimes},
                "pos_seen": {r.name: 0 for r in regimes},
                "n_batches": 0, "segundos": 0.0})
        if args.patience and no_improvement >= args.patience:
            print(f"early stop: {no_improvement} epochs without improving any "
                  f"model's VALIDATION AP", flush=True)
            break

    print("\n=== best epoch per model, chosen on VALIDATION ===")
    for k, v in best.items():
        m = v.get("validation", {})
        print(f"  {k:<24s} epoch {v['epoca']} | AP {v['ap']:.6f} | "
              f"ROC-AUC {m.get('roc_auc', float('nan')):.6f} | "
              f"lift {m.get('lift_ap', float('nan')):.3f} | "
              f"P@1% {m.get('precision_en_top', {}).get('1%', float('nan')):.4f} "
              f"| F1max {m.get('f1_max', float('nan')):.4f}")
    print("\n=== last epoch per model, and what it cost to stay ===")
    for k, v in last.items():
        m = v.get("validation", {})
        gap = ((v["ap"] or float("nan")) - best[k]["ap"]) if v["ap"] else 0.0
        print(f"  {k:<24s} epoch {v['epoca']} | AP {v['ap']:.6f} | "
              f"ROC-AUC {m.get('roc_auc', float('nan')):.6f} | "
              f"AP - best {gap:+.6f}"
              + ("  <- the best one" if v['epoca'] == best[k]['epoca'] else ""))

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
        "capas_ocultas": list(hidden),
        "dim_pseudo_onehot": int(pseudo_dim),
        "dim_onehot_alelo": int(n_alleles),
        "dim_onehot_familia": int(n_families),
        # The prior IS a parameter of the model, not a diagnostic: it was fitted
        # on TRAIN and inference would have to use the same numbers. Without it
        # on disk the arm is not reproducible.
        "prior_alelo": ({"fichero": "prior_alelo.npy",
                         "sha256": _sha256(args.out / "prior_alelo.npy"),
                         "suavizado_filas": args.prior_suavizado,
                         "ajustado_en": "train",
                         "nota": ("standardised log-odds of each allele's "
                                  "prevalence in TRAIN, weighted by rows; "
                                  "indexed by the table's allele id")}
                        if prior_vec is not None else None),
        "variantes_por_epoca": args.variants_per_epoch,
        "nota_presupuesto_de_variantes": (
            f"each epoch saw every original plus {args.variants_per_epoch} of "
            f"the 25 BLOSUM variants of each, rotating, so THE EPOCHS ARE NOT "
            f"PASSES OVER THE SAME DATA and `filas.train` is one epoch's count, "
            f"not the table's. What is comparable with the unaugmented arm is "
            f"the number of originals per epoch, which is the same."
            if args.variants_per_epoch else None),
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
        "pasada_conjunta": len({base_of(k) for k in models}) == len(MODELS),
        "frac_pos_train": args.frac_pos,
        "regimenes": {r.name: {"frac_pos": r.frac_pos,
                               "oversample": r.oversample} for r in regimes},
        "nota_regimenes": (
            "every regime's models were trained in the SAME pass over the "
            "store, from the same chunk window: `natural` saw each row once at "
            "the table's prevalence, `under` saw every positive and a "
            "subsample of the decoys, `over` saw every decoy and the positives "
            "repeated with replacement. No regime read a byte the others did "
            "not, so a difference between them is the class balance and "
            "nothing else. Evaluation is at the natural prevalence for all of "
            "them, which is why the balanced arms are expected to be "
            "miscalibrated (see `brier` and `log_loss`) while their ranking "
            "metrics stay comparable."
            if len(regimes) > 1 else None),
        "arquitectura": {
            "lr": "Linear(w*1024 -> 1)",
            "lr_pseudo": f"Linear(w*1024 + 34*21={pseudo_dim} -> 1)",
            "lr_onehot": f"Linear(w*1024 + {n_alleles} -> 1)",
            "lr_familia": f"Linear(w*1024 + {n_families} -> 1)",
            "lr_prior": "Linear(w*1024 + 1 -> 1)",
            "mlp": f"w*1024 -> {body} -> 1, LayerNorm + "
                   f"{args.activation.upper()} + Dropout",
            "fusion": (
                "early: the allele is concatenated to the INPUT, so the "
                "hidden layers can form peptide x allele terms"
                if args.fusion == "early" else
                "late: the allele is concatenated to the LAST layer, which "
                "makes it a per-allele constant and leaves the ranking of "
                "peptides within an allele identical for every allele"),
            "mlp_pseudo": (
                f"w*1024 + 34*21={pseudo_dim} -> {body} -> 1"
                if args.fusion == "early" else
                f"w*1024 -> {body}, concat groove one-hot {pseudo_dim}, -> 1"),
            "mlp_onehot": (
                f"w*1024 + {n_alleles} -> {body} -> 1"
                if args.fusion == "early" else
                f"w*1024 -> {body}, concat allele one-hot {n_alleles}, -> 1"),
            "mlp_familia": (
                f"w*1024 + {n_families} -> {body} -> 1"
                if args.fusion == "early" else
                f"w*1024 -> {body}, concat family one-hot {n_families}, -> 1"),
            "mlp_prior": (
                f"w*1024 + 1 -> {body} -> 1, the one number being the "
                f"standardised log-odds of the allele's TRAIN prevalence"
                if args.fusion == "early" else
                f"w*1024 -> {body}, concat ONE number, the standardised "
                f"log-odds of the allele's TRAIN prevalence, -> 1"),
        },
        "optimizacion": {
            "optimizador": f"AdamW lr {args.lr:g} weight_decay "
                           f"{args.weight_decay:g}",
            "activacion": args.activation,
            "fusion": args.fusion,
            "scheduler": (f"CosineAnnealingWarmRestarts T_0="
                          f"{args.scheduler_t0:g} epochs, T_mult="
                          f"{args.scheduler_tmult}, eta_min="
                          f"{args.scheduler_min_lr:g}, stepped once per chunk "
                          f"window with a fractional epoch"
                          if args.scheduler == "cosine" else "none"),
            "lote": args.batch,
            "early_stopping": ("disabled, every epoch runs"
                               if not args.patience else
                               f"{args.patience} epochs without improving any "
                               f"model's VALIDATION AP"),
            "checkpoint_cada_ventanas": args.checkpoint_every or None,
            "reanudado_de": str(args.resume) if args.resume else None,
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
        "ultima_por_modelo": last,
        "pesos_guardados": {
            "best_<modelo>.pt": "the epoch with the highest VALIDATION AP, "
                                "which is the model to use and the one TEST is "
                                "scored with",
            "last_<modelo>.pt": "the final epoch, whatever it scored. Kept so "
                                "the distance from the best one can be "
                                "measured instead of assumed; `ultima_por_"
                                "modelo` carries its metrics",
        },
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

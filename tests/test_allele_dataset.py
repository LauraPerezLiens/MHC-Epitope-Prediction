"""Tests of the per-allele loader and of its augmented arm.

The check that really matters is the last one: that the augmented table is
EXACTLY the control one plus variants in TRAIN, and that VALIDATION and TEST
carry none. If that property broke, the augmented training would not be
comparable with its control and the metric would be contaminated by leakage (a
variant sits at cosine 0.9883 from its original), without any warning giving it
away. Verified by hand on H2-IE on 2 Dec 2026; here it stays version controlled
over a synthetic toy so it does not have to be repeated by hand.

Note on naming: the array, column and manifest key names (`familia`,
`fragmento`, `alelo`, `es_original`, `filas_indistinguibles`, ...) stay in
Spanish, because they name data written to disk by the scripts under test.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

PROJECT = Path(__file__).resolve().parents[1]
LOADER = (PROJECT / "data_pipeline" / "scripts" / "embeddings" /
          "primary_structure" / "allele_dataset.py")
AUGMENT = (PROJECT / "data_pipeline" / "scripts" / "data_augmentation" /
           "augment_blosum62.py")
W = 25
AA = "ACDEFGHIKLMNPQRSTVWY"


def _protein(rng, n):
    return "".join(rng.choice(list(AA), size=n))


class AlleleDatasetToyCase(unittest.TestCase):
    """Full toy: windows per allele, partition, inventory and augmentation."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix="allele_toy_")
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        rng = np.random.default_rng(20261202)

        # --- windows per (window, allele) of two proteins of one family ---
        alleles = ["H2-IEk", "H2-IEd"]
        rows = []
        for acc, length in (("P00001", 60), ("P00002", 55)):
            seq = _protein(rng, length)
            for i in range(length - W + 1):
                frag = seq[i:i + W]
                for al in alleles:
                    rows.append({
                        "especie": "mouse", "clase": "mhc-II", "familia": "H2-IE",
                        "accession": acc, "fragmento": frag,
                        "frag_inicio": i + 1, "frag_fin": i + W,
                        "label": int(i % 7 == 0), "alelo": al,
                        "centrado": bool(i % 3 == 0),
                    })
        win = pd.DataFrame(rows)
        cls.frag = cls.root / "frag" / "H2-IE"
        cls.frag.mkdir(parents=True)
        win.to_parquet(cls.frag / "windows_alelo.parquet", index=False)

        # --- partition by protein: one whole to TRAIN, the other split ---
        unique = win.drop_duplicates(["familia", "accession", "fragmento"])
        split = np.where(unique.accession.to_numpy() == "P00001", "train",
                         np.where(np.arange(len(unique)) % 2 == 0, "val", "test"))
        cls.splits = cls.root / "splits.parquet"
        pd.DataFrame({
            "familia": unique.familia.to_numpy(),
            "accession": unique.accession.to_numpy(),
            "fragmento": unique.fragmento.to_numpy(),
            "grupo": 0, "split": split,
        }).to_parquet(cls.splits, index=False)

        # --- pseudosequences of the two alleles ---
        cls.pseudo = cls.root / "pseudo.parquet"
        pd.DataFrame({
            "alelo": alleles,
            "pseudosecuencia": ["".join(rng.choice(list(AA), 34))
                                for _ in alleles],
        }).to_parquet(cls.pseudo, index=False)

        # --- the augmentation, with the real script ---
        cls.aug = cls.root / "aug"
        cls._run(AUGMENT, "--fragments", cls.root / "frag",
                 "--splits", cls.splits, "--out", cls.aug,
                 "--method", "repo", "--format", "parquet")

        # --- inventory: every sequence any table is going to ask for --------
        # The build only reads sequences.txt and the shape of chunk 0, never the
        # vectors, so one reference chunk is enough.
        aug_par = next(cls.aug.rglob("augmented.parquet"))
        requested = set(win.fragmento) | set(
            pd.read_parquet(aug_par, columns=["fragmento"]).fragmento)
        seqs = sorted(requested)
        cls.emb = cls.root / "emb"
        cls.emb.mkdir()
        (cls.emb / "sequences.txt").write_text("".join(s + "\n" for s in seqs),
                                               encoding="ascii")
        size = max(8, (len(seqs) + 3) // 4)
        np.save(cls.emb / "chunk_000000_residues.npy",
                np.zeros((size, W, 1024), dtype=np.float16))

        cls.ctl = cls.root / "tabla_ctl"
        cls.aum = cls.root / "tabla_aum"
        cls._run(LOADER, "--build", "--fragments", cls.root / "frag",
                 "--embeddings", cls.emb, "--splits", cls.splits,
                 "--pseudo", cls.pseudo, "--out", cls.ctl)
        cls._run(LOADER, "--build-augmented", "--augmented", cls.aug,
                 "--fragments", cls.root / "frag", "--embeddings", cls.emb,
                 "--splits", cls.splits, "--pseudo", cls.pseudo,
                 "--out", cls.aum)

    @classmethod
    def _run(cls, script, *args):
        r = subprocess.run([sys.executable, "-B", str(script),
                            *[str(a) for a in args]],
                           cwd=PROJECT, capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(
                f"{Path(script).name} failed:\n{r.stdout}\n{r.stderr}")
        return r.stdout

    @staticmethod
    def _load(d):
        return {p.stem: np.asarray(np.load(p, mmap_mode="r"))
                for p in Path(d).glob("*.npy") if p.stem != "pseudo_idx"}

    def test_the_partition_is_resolved_by_sequence(self):
        c = self._load(self.ctl)
        self.assertTrue((c["split"] >= 0).all(), "rows without a partition")
        self.assertEqual(sorted(set(c["split"].tolist())), [0, 1, 2])

    def test_the_augmentation_only_touches_train(self):
        a = self._load(self.aum)
        for k, name in ((1, "val"), (2, "test")):
            m = a["split"] == k
            self.assertTrue(a["es_original"][m].all(),
                            f"{name} carries variants: that would be leakage")
        self.assertFalse(a["es_original"][a["split"] == 0].all(),
                         "TRAIN carries no variant at all")

    def test_each_variant_differs_from_the_original_at_the_declared_position(self):
        a = self._load(self.aum)
        raw = np.memmap(self.emb / "sequences.txt", mode="r",
                        dtype=np.uint8).reshape(-1, W + 1)
        seqs = np.ascontiguousarray(raw[:, :W]).view(f"S{W}").ravel()
        var = ~a["es_original"]
        x = seqs[a["pos"][var]].view("S1").reshape(-1, W)
        y = seqs[a["pos_original"][var]].view("S1").reshape(-1, W)
        diff = x != y
        self.assertTrue((diff.sum(1) == 1).all(),
                        "a variant differs at more than one position")
        self.assertTrue((diff.argmax(1) == a["pos_mutada"][var]).all(),
                        "pos_mutada is not the position that changes")

    def test_the_original_of_each_group_points_at_itself(self):
        a = self._load(self.aum)
        o = a["es_original"] & (a["split"] == 0)
        self.assertTrue((a["pos_original"][o] == a["pos"][o]).all())
        self.assertTrue((a["pos_mutada"][o] == -1).all(),
                        "the original should mark pos_mutada as not applicable")

    def test_label_and_allele_constant_within_the_group(self):
        a = self._load(self.aum)
        tr = a["split"] == 0
        key = (a["pos_original"][tr].astype(np.int64) << 16) | a["alelo"][tr]
        order = np.argsort(key, kind="stable")
        k = key[order]
        boundary = np.zeros(len(k) - 1, bool)
        boundary[np.flatnonzero(np.diff(k)) - 0] = True
        for col in ("label", "alelo"):
            v = a[col][tr][order]
            changes = np.diff(v.astype(np.int64)) != 0
            self.assertFalse(bool((changes & ~boundary).any()),
                             f"{col} changes within a group")

    def test_the_augmented_table_is_the_control_plus_variants(self):
        """The decisive check: same examples, same labels."""
        a, b = self._load(self.ctl), self._load(self.aum)
        cols = ("pos", "alelo", "label", "familia", "split")

        def signature(c, sel=None):
            v = np.zeros(len(c["pos"]) if sel is None else int(sel.sum()),
                         np.int64)
            for x in cols:
                col = c[x] if sel is None else c[x][sel]
                v = v * 1000003 + col.astype(np.int64)
            return np.sort(v)

        fa = signature(a)
        fb = signature(b, b["es_original"])
        self.assertEqual(len(fa), len(fb),
                         "the augmented one does not have the same originals")
        self.assertTrue((fa == fb).all(),
                        "the augmented originals are not the control's rows")
        self.assertTrue(
            (np.load(self.ctl / "pseudo_idx.npy") ==
             np.load(self.aum / "pseudo_idx.npy")).all())

    def test_the_manifest_declares_the_indistinguishable_rows(self):
        for d, key in ((self.ctl, "filas_indistinguibles"),
                       (self.aum, "filas_indistinguibles_entre_originales")):
            m = json.loads((Path(d) / "manifest.json").read_text())
            self.assertIn(key, m)
            self.assertIsInstance(m[key], int)


if __name__ == "__main__":
    unittest.main()

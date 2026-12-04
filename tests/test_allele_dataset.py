"""Tests del cargador por alelo y de su brazo aumentado.

La comprobacion que de verdad importa es la ultima: que la tabla aumentada es
EXACTAMENTE la de control mas variantes en TRAIN, y que VALIDATION y TEST no
llevan ninguna. Si esa propiedad se rompiera, el entrenamiento aumentado no
seria comparable con su control y la metrica estaria contaminada por fuga
(una variante esta a coseno 0,9883 de su original), sin que ningun aviso lo
delatara. Verificado a mano sobre H2-IE el 2 dic 2026; aqui queda versionado
sobre un juguete sintetico para que no haya que repetirlo a mano.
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
CARGADOR = (PROJECT / "data_pipeline" / "scripts" / "embeddings" /
            "primary_structure" / "allele_dataset.py")
AUMENTO = (PROJECT / "data_pipeline" / "scripts" / "data_augmentation" /
           "augment_blosum62.py")
W = 25
AA = "ACDEFGHIKLMNPQRSTVWY"


def _proteina(rng, n):
    return "".join(rng.choice(list(AA), size=n))


class AlleleDatasetToyCase(unittest.TestCase):
    """Juguete completo: ventanas por alelo, particion, inventario y aumento."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix="allele_toy_")
        cls.addClassCleanup(tmp.cleanup)
        cls.raiz = Path(tmp.name)
        rng = np.random.default_rng(20261202)

        # --- ventanas por (ventana, alelo) de dos proteinas de una familia ---
        alelos = ["H2-IEk", "H2-IEd"]
        filas = []
        for acc, largo in (("P00001", 60), ("P00002", 55)):
            seq = _proteina(rng, largo)
            for i in range(largo - W + 1):
                frag = seq[i:i + W]
                for al in alelos:
                    filas.append({
                        "especie": "mouse", "clase": "mhc-II", "familia": "H2-IE",
                        "accession": acc, "fragmento": frag,
                        "frag_inicio": i + 1, "frag_fin": i + W,
                        "label": int(i % 7 == 0), "alelo": al,
                        "centrado": bool(i % 3 == 0),
                    })
        win = pd.DataFrame(filas)
        cls.frag = cls.raiz / "frag" / "H2-IE"
        cls.frag.mkdir(parents=True)
        win.to_parquet(cls.frag / "windows_alelo.parquet", index=False)

        # --- particion por proteina: una entera a TRAIN, la otra partida ---
        unicos = win.drop_duplicates(["familia", "accession", "fragmento"])
        split = np.where(unicos.accession.to_numpy() == "P00001", "train",
                         np.where(np.arange(len(unicos)) % 2 == 0, "val", "test"))
        cls.splits = cls.raiz / "splits.parquet"
        pd.DataFrame({
            "familia": unicos.familia.to_numpy(),
            "accession": unicos.accession.to_numpy(),
            "fragmento": unicos.fragmento.to_numpy(),
            "grupo": 0, "split": split,
        }).to_parquet(cls.splits, index=False)

        # --- pseudosecuencias de los dos alelos ---
        cls.pseudo = cls.raiz / "pseudo.parquet"
        pd.DataFrame({
            "alelo": alelos,
            "pseudosecuencia": ["".join(rng.choice(list(AA), 34))
                                for _ in alelos],
        }).to_parquet(cls.pseudo, index=False)

        # --- el aumento, con el script real ---
        cls.aug = cls.raiz / "aug"
        cls._corre(AUMENTO, "--fragments", cls.raiz / "frag",
                   "--splits", cls.splits, "--out", cls.aug,
                   "--metodo", "repo", "--format", "parquet")

        # --- inventario: toda secuencia que alguna tabla vaya a pedir -------
        # El build solo lee sequences.txt y la forma del chunk 0, nunca los
        # vectores, de modo que un chunk de referencia basta.
        aug_par = next(cls.aug.rglob("augmented.parquet"))
        pedidas = set(win.fragmento) | set(
            pd.read_parquet(aug_par, columns=["fragmento"]).fragmento)
        seqs = sorted(pedidas)
        cls.emb = cls.raiz / "emb"
        cls.emb.mkdir()
        (cls.emb / "sequences.txt").write_text("".join(s + "\n" for s in seqs),
                                               encoding="ascii")
        tam = max(8, (len(seqs) + 3) // 4)
        np.save(cls.emb / "chunk_000000_residues.npy",
                np.zeros((tam, W, 1024), dtype=np.float16))

        cls.ctl = cls.raiz / "tabla_ctl"
        cls.aum = cls.raiz / "tabla_aum"
        cls._corre(CARGADOR, "--build", "--fragments", cls.raiz / "frag",
                   "--embeddings", cls.emb, "--splits", cls.splits,
                   "--pseudo", cls.pseudo, "--out", cls.ctl)
        cls._corre(CARGADOR, "--build-augmented", "--augmented", cls.aug,
                   "--fragments", cls.raiz / "frag", "--embeddings", cls.emb,
                   "--splits", cls.splits, "--pseudo", cls.pseudo,
                   "--out", cls.aum)

    @classmethod
    def _corre(cls, script, *args):
        r = subprocess.run([sys.executable, "-B", str(script),
                            *[str(a) for a in args]],
                           cwd=PROJECT, capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(f"{Path(script).name} fallo:\n{r.stdout}\n{r.stderr}")
        return r.stdout

    @staticmethod
    def _carga(d):
        return {p.stem: np.asarray(np.load(p, mmap_mode="r"))
                for p in Path(d).glob("*.npy") if p.stem != "pseudo_idx"}

    def test_la_particion_se_resuelve_por_secuencia(self):
        c = self._carga(self.ctl)
        self.assertTrue((c["split"] >= 0).all(), "filas sin particion")
        self.assertEqual(sorted(set(c["split"].tolist())), [0, 1, 2])

    def test_el_aumento_solo_toca_train(self):
        a = self._carga(self.aum)
        for k, nombre in ((1, "val"), (2, "test")):
            m = a["split"] == k
            self.assertTrue(a["es_original"][m].all(),
                            f"{nombre} lleva variantes: seria fuga")
        self.assertFalse(a["es_original"][a["split"] == 0].all(),
                         "TRAIN no lleva ninguna variante")

    def test_cada_variante_difiere_del_original_en_la_posicion_declarada(self):
        a = self._carga(self.aum)
        bruto = np.memmap(self.emb / "sequences.txt", mode="r",
                          dtype=np.uint8).reshape(-1, W + 1)
        seqs = np.ascontiguousarray(bruto[:, :W]).view(f"S{W}").ravel()
        var = ~a["es_original"]
        x = seqs[a["pos"][var]].view("S1").reshape(-1, W)
        y = seqs[a["pos_original"][var]].view("S1").reshape(-1, W)
        dif = x != y
        self.assertTrue((dif.sum(1) == 1).all(),
                        "una variante difiere en mas de una posicion")
        self.assertTrue((dif.argmax(1) == a["pos_mutada"][var]).all(),
                        "pos_mutada no es la posicion que cambia")

    def test_el_original_de_cada_grupo_apunta_a_si_mismo(self):
        a = self._carga(self.aum)
        o = a["es_original"] & (a["split"] == 0)
        self.assertTrue((a["pos_original"][o] == a["pos"][o]).all())
        self.assertTrue((a["pos_mutada"][o] == -1).all(),
                        "el original deberia marcar pos_mutada como no aplicable")

    def test_etiqueta_y_alelo_constantes_dentro_del_grupo(self):
        a = self._carga(self.aum)
        tr = a["split"] == 0
        clave = (a["pos_original"][tr].astype(np.int64) << 16) | a["alelo"][tr]
        orden = np.argsort(clave, kind="stable")
        k = clave[orden]
        frontera = np.zeros(len(k) - 1, bool)
        frontera[np.flatnonzero(np.diff(k)) - 0] = True
        for col in ("label", "alelo"):
            v = a[col][tr][orden]
            cambia = np.diff(v.astype(np.int64)) != 0
            self.assertFalse(bool((cambia & ~frontera).any()),
                             f"{col} cambia dentro de un grupo")

    def test_la_tabla_aumentada_es_el_control_mas_variantes(self):
        """La comprobacion decisiva: mismos ejemplos, mismas etiquetas."""
        a, b = self._carga(self.ctl), self._carga(self.aum)
        cols = ("pos", "alelo", "label", "familia", "split")

        def firma(c, sel=None):
            v = np.zeros(len(c["pos"]) if sel is None else int(sel.sum()),
                         np.int64)
            for x in cols:
                col = c[x] if sel is None else c[x][sel]
                v = v * 1000003 + col.astype(np.int64)
            return np.sort(v)

        fa = firma(a)
        fb = firma(b, b["es_original"])
        self.assertEqual(len(fa), len(fb),
                         "el aumentado no tiene los mismos originales")
        self.assertTrue((fa == fb).all(),
                        "los originales del aumentado no son las filas del control")
        self.assertTrue(
            (np.load(self.ctl / "pseudo_idx.npy") ==
             np.load(self.aum / "pseudo_idx.npy")).all())

    def test_el_manifiesto_declara_las_filas_indistinguibles(self):
        for d, clave in ((self.ctl, "filas_indistinguibles"),
                         (self.aum, "filas_indistinguibles_entre_originales")):
            m = json.loads((Path(d) / "manifest.json").read_text())
            self.assertIn(clave, m)
            self.assertIsInstance(m[clave], int)


if __name__ == "__main__":
    unittest.main()

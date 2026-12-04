#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
compute_scaler_augmented.py — Scaler de TRAIN para la cadena AUMENTADA.

POR QUE UN SCRIPT APARTE Y NO UN MODO DE compute_scaler.py
-----------------------------------------------------------
`compute_scaler.py` se apoya en `FragmentDataset`, que exige
`fragments_ss.parquet` con las columnas `ss`, `contradictorio` y `alelo`. La
cadena del 27 nov (`fragments_w25_*_20261127` -> `augment_blosum62.py` ->
`embed_fragments_prott5.py --augmented`) **no tiene estructura secundaria ni
marca de contradicciones**: la estructura secundaria queda a un lado (decision
de Laura del 30 nov, con siete evidencias convergentes en contra, §0.19.3).
Tocar `compute_scaler.py` arriesgaria la ruta con la que se ajustaron los
scalers de w21 y w25, que estan certificados con su SHA-256. Este script
reproduce **la misma matematica y el mismo formato de salida**, leyendo la
tabla aumentada directamente.

LA TABLA AUMENTADA YA ES SOLO TRAIN
-----------------------------------
`augment_blosum62.py` escribe unicamente filas de TRAIN (`solo_train: true` en
su manifiesto) porque una variante esta a coseno 0,9883 de su original y
repartirlas entre particiones seria fuga directa (§0.21.2). Por eso aqui no
hace falta `--splits`: la particion ya esta aplicada aguas arriba. El script
**comprueba** esa afirmacion en el manifiesto y aborta si no la encuentra, para
que no se pueda ajustar sin darse cuenta sobre VALIDATION o TEST.

DOS SCALERS EN UNA SOLA PASADA
------------------------------
La pasada cuesta leer el almacen entero de embeddings (2,0 TB en el centrado),
asi que se calculan los dos conjuntos de TRAIN posibles a la vez:

  * `_todas`      — originales + variantes BLOSUM62, que es lo que ve el modelo
                    si se entrena con aumento;
  * `_originales` — solo las filas con `es_original`, que es el brazo de
                    control sin aumento.

Son dos conjuntos de datos distintos y §13.7 exige que el scaler describa el
que de verdad se entrena, de modo que reutilizar uno para el otro seria usar
estadisticas ajenas. Hacerlos juntos no cuesta otra lectura: el peso entra como
una matriz (2, B) en el mismo GEMM.

PONDERACION POR MULTIPLICIDAD
-----------------------------
Los embeddings guardan el fragmento **unico** (40.448.250 unicos para
51.637.846 filas en el centrado), porque la misma secuencia es senuelo en
varias familias. La distribucion de TRAIN es la de las FILAS, asi que cada
fragmento entra con peso igual a su numero de filas. Los pesos se cuentan sobre
la tabla aumentada y se localizan por el `chunk_*_seq.txt` que escribio el
generador de embeddings, que lleva las secuencias en el orden exacto de las
filas del `.npy`. No se usa `index.parquet`: la union por cadena de 40 M de
filas costaria mas RAM y el fichero de secuencias da la correspondencia
directa, fila a fila, sin join.

USO
---
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/embeddings/primary_structure/compute_scaler_augmented.py \\
        --augmented data/augmented_w25_centrado_repo_20261127 \\
        --embeddings data/embeddings_prott5_w25_centrado_repo_20261127 \\
        --out data/scalers_w25_centrado_repo_20261127/scaler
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
import pyarrow.parquet as pq

DIM = 1024
PISO_STD = 1e-6
BRAZOS = ("todas", "originales")


def _git_commit(repo: Path) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        h = r.stdout.strip()
        if not h:
            return None
        # §19 pide el commit Y el estado: un manifiesto que apunta a un commit
        # limpio cuando el arbol estaba modificado hace irreproducible lo que
        # de verdad corrio.
        s = subprocess.run(["git", "-C", str(repo), "status", "--porcelain",
                            "--untracked-files=no"],
                           capture_output=True, text=True, timeout=10)
        return h + ("-sucio" if s.stdout.strip() else "")
    except Exception:
        return None


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def contar_pesos(augmented: Path, verbose: bool = True) -> dict[str, int]:
    """Numero de filas de TRAIN por secuencia, empaquetando los dos brazos.

    El valor es `n_todas * ESCALA + n_originales`. Un solo diccionario en lugar
    de dos ahorra la mitad de las claves, que con 40 M de secuencias son varios
    GB de sobrecarga de Python.
    """
    cuenta: dict[str, int] = {}
    ficheros = sorted(augmented.rglob("augmented.parquet"))
    if not ficheros:
        raise SystemExit(f"sin augmented.parquet bajo {augmented}")
    total = 0
    t0 = time.time()
    for i, f in enumerate(ficheros, 1):
        for lote in pq.ParquetFile(f).iter_batches(
                batch_size=1 << 20, columns=["fragmento", "es_original"]):
            d = lote.to_pydict()
            for s, orig in zip(d["fragmento"], d["es_original"]):
                cuenta[s] = cuenta.get(s, 0) + (ESCALA + 1 if orig else ESCALA)
            total += len(d["fragmento"])
        if verbose:
            print(f"  pesos {i}/{len(ficheros)} {f.parent.name}: "
                  f"{total:,} filas, {len(cuenta):,} secuencias "
                  f"({time.time()-t0:.0f} s)", flush=True)
    return cuenta


ESCALA = 1 << 20  # margen de sobra: la multiplicidad maxima medida es 341


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--augmented", required=True, type=Path)
    ap.add_argument("--embeddings", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path,
                    help="prefijo; se escriben <prefijo>_todas.npz y "
                         "<prefijo>_originales.npz con sus .json")
    ap.add_argument("--bloque", type=int, default=2000,
                    help="filas por bloque; 2000 son ~205 MB en float32 a w=25")
    ap.add_argument("--max-chunks", type=int, default=0,
                    help="solo para medir el ritmo; 0 = todos")
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[4]
    args.out.parent.mkdir(parents=True, exist_ok=True)

    # La particion ya esta aplicada por augment_blosum62.py. Se comprueba en
    # lugar de asumirse: ajustar el scaler sobre VALIDATION o TEST violaria
    # §13.7 y no dejaria ninguna senal de que ocurrio.
    man_aug = json.loads((args.augmented / "manifest.json").read_text())
    if not man_aug.get("solo_train"):
        print("ERROR: el manifiesto del aumento no dice solo_train=true. "
              "§13.7 exige ajustar el scaler SOLO en TRAIN.", file=sys.stderr)
        return 2

    chunks = sorted(int(p.name.split("_")[1])
                    for p in args.embeddings.glob("chunk_*_residues.npy"))
    if not chunks:
        raise SystemExit(f"sin chunk_*_residues.npy en {args.embeddings}")
    w = int(np.load(args.embeddings / f"chunk_{chunks[0]:06d}_residues.npy",
                    mmap_mode="r").shape[1])
    print(f"ventana {w}, dim {DIM}, {len(chunks):,} chunks")

    print("contando filas de TRAIN por secuencia...")
    cuenta = contar_pesos(args.augmented)
    n_todas = sum(v // ESCALA for v in cuenta.values())
    n_orig = sum(v % ESCALA for v in cuenta.values())
    print(f"  secuencias unicas {len(cuenta):,} | filas todas {n_todas:,} | "
          f"filas originales {n_orig:,}")

    S = np.zeros((2, w * DIM), dtype=np.float64)
    S2 = np.zeros((2, w * DIM), dtype=np.float64)
    Sp2 = np.zeros((2, DIM), dtype=np.float64)
    vistas = np.zeros(2, dtype=np.float64)
    halladas = 0
    if args.max_chunks:
        chunks = chunks[:args.max_chunks]
        print(f"  AVISO: solo {len(chunks)} chunks, el scaler NO es valido")
    t0 = time.time()
    for k, c in enumerate(chunks, 1):
        arr = np.load(args.embeddings / f"chunk_{c:06d}_residues.npy",
                      mmap_mode="r")
        seqs = (args.embeddings / f"chunk_{c:06d}_seq.txt"
                ).read_text().splitlines()
        if len(seqs) != arr.shape[0]:
            print(f"ERROR: chunk {c:06d} tiene {arr.shape[0]} filas y "
                  f"{len(seqs)} secuencias", file=sys.stderr)
            return 3
        wv = np.zeros((2, arr.shape[0]), dtype=np.float32)
        for r, s in enumerate(seqs):
            v = cuenta.get(s)
            if v:
                wv[0, r] = v // ESCALA
                wv[1, r] = v % ESCALA
        halladas += int((wv[0] > 0).sum())
        for a in range(0, arr.shape[0], args.bloque):
            b = min(a + args.bloque, arr.shape[0])
            wb = wv[:, a:b]
            if not wb.any():
                continue
            # Los productos van en float32 (BLAS) y se acumulan en float64.
            # Mezclar float64 y float32 en el `@` saca a numpy de BLAS y lo
            # manda a una ruta dos ordenes de magnitud mas lenta (§0.17.4).
            X3 = np.asarray(arr[a:b], dtype=np.float32)
            P = X3.mean(axis=1)
            X = X3.reshape(b - a, -1)
            S += (wb @ X).astype(np.float64)
            np.square(P, out=P)
            Sp2 += (wb @ P).astype(np.float64)
            np.square(X, out=X)
            S2 += (wb @ X).astype(np.float64)
        vistas += wv.sum(axis=1, dtype=np.float64)
        if k % 25 == 0 or k == 1 or k == len(chunks):
            seg = time.time() - t0
            eta = (len(chunks) - k) * seg / k / 3600
            print(f"  chunk {c:06d} ({k}/{len(chunks)}) | "
                  f"{vistas[0]:,.0f} filas | {seg/60:.1f} min | "
                  f"ETA {eta:.2f} h", flush=True)

    if halladas < len(cuenta):
        print(f"AVISO: {len(cuenta)-halladas:,} secuencias de la tabla "
              f"aumentada no aparecen en ningun chunk de embeddings")
    commit = _git_commit(repo)
    for j, brazo in enumerate(BRAZOS):
        n = float(vistas[j])
        if n <= 1:
            print(f"ERROR: brazo {brazo} sin filas", file=sys.stderr)
            return 4
        n_res = n * w
        mean_pos = (S[j] / n).reshape(w, DIM)
        var_pos = np.maximum((S2[j] / n).reshape(w, DIM) - mean_pos ** 2, 0.0)
        mean_canal = S[j].reshape(w, DIM).sum(axis=0) / n_res
        var_canal = np.maximum(S2[j].reshape(w, DIM).sum(axis=0) / n_res
                               - mean_canal ** 2, 0.0)
        std_canal = np.sqrt(var_canal)
        degenerados = int((std_canal < PISO_STD).sum())
        std_canal = np.maximum(std_canal, PISO_STD)
        std_pool = np.sqrt(np.maximum(Sp2[j] / n - mean_canal ** 2, 0.0))
        deg_pool = int((std_pool < PISO_STD).sum())
        std_pool = np.maximum(std_pool, PISO_STD)
        encogimiento = float(np.median(std_pool / std_canal))
        desv_rel = np.abs(mean_pos - mean_canal) / std_canal
        destino = args.out.with_name(args.out.name + f"_{brazo}.npz")
        print(f"\n[{brazo}] filas {n:,.0f} | residuos {n_res:,.0f}")
        print(f"  canales degenerados {degenerados} | "
              f"std media {std_canal.mean():.4f} "
              f"(min {std_canal.min():.4f}, max {std_canal.max():.4f})")
        print(f"  |media_pos - media_canal|/std: mediana "
              f"{np.median(desv_rel):.4f} | p99 "
              f"{np.percentile(desv_rel,99):.4f} | max {desv_rel.max():.4f}")
        print(f"  mean pooling: std mediana {np.median(std_pool):.4f}, "
              f"encogimiento {encogimiento:.4f} "
              f"(1/sqrt(w) = {1/np.sqrt(w):.4f} seria independencia total)")
        np.savez(destino,
                 mean_canal=mean_canal.astype(np.float32),
                 std_canal=std_canal.astype(np.float32),
                 mean_pos=mean_pos.astype(np.float32),
                 std_pos=np.sqrt(var_pos).astype(np.float32),
                 mean_pool=mean_canal.astype(np.float32),
                 std_pool=std_pool.astype(np.float32),
                 ventana=np.int32(w), dim=np.int32(DIM),
                 n_filas=np.float64(n))
        man = {
            "generado_por": "data_pipeline/scripts/embeddings/primary_structure/"
                            "compute_scaler_augmented.py",
            "fecha_utc": datetime.now(timezone.utc).isoformat(),
            "commit_git": commit,
            "aumentado": str(args.augmented),
            "embeddings": str(args.embeddings),
            "brazo": brazo,
            "brazo_nota": ("todas = originales + variantes BLOSUM62; "
                           "originales = solo es_original, brazo de control"),
            "split_ajustado": "train",
            "split_garantizado_por": ("augment_blosum62.py con solo_train=true; "
                                      "este script lo verifica y aborta si no"),
            "estructura_secundaria": ("no se usa: la linea queda cerrada "
                                      "(§0.19.3); no hay canales one-hot"),
            "contradicciones": ("no marcadas en esta cadena; el scaler es sobre "
                                "TRAIN completo"),
            "ventana": int(w),
            "dim": DIM,
            "filas_train": int(n),
            "secuencias_unicas_en_tabla": int(len(cuenta)),
            "secuencias_halladas_en_embeddings": int(halladas),
            "residuos": int(n_res),
            "politica": ("por canal, compartido entre las w posiciones; "
                         "ponderado por el numero de filas de TRAIN de cada "
                         "fragmento unico"),
            "canales_degenerados": degenerados,
            "piso_std": PISO_STD,
            "desviacion_posicion_vs_canal": {
                "mediana": float(np.median(desv_rel)),
                "p99": float(np.percentile(desv_rel, 99)),
                "max": float(desv_rel.max()),
            },
            "std_canal": {"media": float(std_canal.mean()),
                          "min": float(std_canal.min()),
                          "max": float(std_canal.max())},
            "mean_pooling": {
                "nota": ("mean_pool es identica a mean_canal por construccion; "
                         "lo que cambia es la desviacion. Promedio sobre los w "
                         "residuos, SIN el token </s>"),
                "std_mediana": float(np.median(std_pool)),
                "encogimiento_mediano": encogimiento,
                "encogimiento_si_independientes": float(1 / np.sqrt(w)),
                "canales_degenerados": deg_pool,
            },
            "sha256_npz": _sha256(destino),
            "segundos": round(time.time() - t0, 1),
        }
        destino.with_suffix(".json").write_text(
            json.dumps(man, indent=2, ensure_ascii=False))
        print(f"  -> {destino}")
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

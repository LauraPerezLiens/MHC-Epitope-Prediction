#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
queue_allele.py — Los brazos de la linea del alelo, definidos UNA vez, y su
ejecucion en dos GPU.

POR QUE ESTE FICHERO, Y NO `cola.py`
------------------------------------
`cola.py` codifica la matriz de §0.16, cuyos brazos son *features* sobre
`fragments_wW_ss` + `embeddings_prott5_wW` + `splits_wW`. La linea del alelo
tiene otros ejes y otras rutas: una sola configuracion de features (ProtT5 por
residuo, sin mean pooling) y la pseudosecuencia del alelo como entrada, con el
control y el brazo aumentado como tablas distintas. Mezclar las dos matrices en
un fichero obligaria a que cada brazo declarase cual de los dos mundos es, que
es justo la clase de condicional que convierte una tabla en un laberinto.

Lo que SI se hereda de `cola.py`, porque es la leccion de §0.19.6: **el codigo
de salida de cada brazo se comprueba, se registra y decide el de la cola**. Una
cola que informa `codigo 0` de un brazo que murio con traceback es peor que el
fallo, porque el registro dice que todo fue bien.

LOS BRAZOS
----------
  control    la tabla sin aumentar. Los cuatro modelos en UNA pasada.
  aumentado  la misma tabla con las variantes BLOSUM62 en TRAIN y VALIDATION /
             TEST intactos (§0.21.2). Necesita el almacen consolidado.
  solo_lr    los dos modelos lineales, para tener la referencia barata antes de
             gastar una noche en el MLP.
  solo_mlp   los dos MLP.

**Los cuatro modelos en una pasada es el modo por omision, y conviene no
romperlo sin motivo**: el cuello de botella es la E/S (una epoca mueve ~800 GB)
de modo que entrenarlos juntos cuesta casi lo mismo que entrenar uno, y
garantiza que ven los mismos lotes en el mismo orden. `solo_lr` y `solo_mlp`
existen para poder dividir una noche en dos, no porque separarlos sea mejor.

DOS MODOS
---------
  `--modo entrenar`  entrena y elige epoca por AP de VALIDATION.
  `--modo test`      anade `--test`: puntua TEST al final de la pasada.

**TEST se puntua una vez, con la configuracion ya elegida en VALIDATION**
(§0.18.2).

USO
---
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u neural_network/fragments/queue_allele.py --brazos control --dry-run
    $P -u neural_network/fragments/queue_allele.py --brazos solo_lr solo_mlp
    $P -u neural_network/fragments/queue_allele.py --brazos control --modo test
"""
from __future__ import annotations

import argparse
from datetime import datetime
import os
from pathlib import Path
import subprocess
import sys
import time

RAIZ = Path(__file__).resolve().parents[2]
PY = "/home/nap/miniconda3/envs/nap_env/bin/python"
ENTRENA = "neural_network/fragments/train_allele.py"

TABLA_CONTROL = "data/training_table_w25_alelo_20261202_justo"
TABLA_AUMENTO = "data/training_table_w25_alelo_20261202_justo_aug"
SCALER_CONTROL = "data/scalers_w25_alelo_20261202/scaler.npz"
SCALER_AUMENTO = "data/scalers_w25_alelo_20261202/scaler_aumentado.npz"

# nombre -> (tabla, scaler, modelos o None para los cuatro, epocas)
BRAZOS: dict[str, tuple[str, str, tuple[str, ...] | None, int]] = {
    "control":   (TABLA_CONTROL, SCALER_CONTROL, None, 6),
    "solo_lr":   (TABLA_CONTROL, SCALER_CONTROL, ("lr", "lr_pseudo"), 6),
    "solo_mlp":  (TABLA_CONTROL, SCALER_CONTROL, ("mlp", "mlp_pseudo"), 6),
    "aumentado": (TABLA_AUMENTO, SCALER_AUMENTO, None, 3),
}


def comando(nombre: str, modo: str, extra: list[str]) -> list[str]:
    tabla, scaler, modelos, epocas = BRAZOS[nombre]
    cmd = [PY, "-u", ENTRENA,
           "--table", tabla,
           "--scaler", scaler,
           "--out", f"results/w25_alelo_{nombre}",
           "--epochs", str(epocas)]
    if modelos:
        cmd += ["--models", *modelos]
    if modo == "test":
        cmd += ["--test"]
    return cmd + extra


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brazos", nargs="+", required=True,
                    choices=sorted(BRAZOS), metavar="BRAZO")
    ap.add_argument("--modo", default="entrenar", choices=("entrenar", "test"))
    ap.add_argument("--gpus", default="0,1",
                    help="§0.0.4: dos como maximo, y una libre siempre")
    ap.add_argument("--log", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--extra", nargs=argparse.REMAINDER, default=[],
                    help="argumentos sueltos para train_allele.py, al final")
    args = ap.parse_args()

    gpus = [g.strip() for g in args.gpus.split(",") if g.strip()]
    if len(gpus) > 2:
        print("ERROR: §0.0.4 limita a dos GPU", file=sys.stderr)
        return 2

    # Los insumos se comprueban ANTES de ocupar una GPU: un brazo que arranca y
    # muere en el primer segundo por una ruta que no existe habria esperado su
    # turno detras de otro de horas.
    if not args.dry_run:
        faltan = []
        for b in args.brazos:
            tabla, scaler, _, _ = BRAZOS[b]
            for ruta in (Path(RAIZ, tabla, "manifest.json"),
                         Path(RAIZ, scaler)):
                if not ruta.exists():
                    faltan.append(f"{b}: falta {ruta.relative_to(RAIZ)}")
        if faltan:
            print("ERROR: insumos que no estan:\n  " + "\n  ".join(faltan),
                  file=sys.stderr)
            return 2

    log = Path(args.log or f"logs/cola_alelo_{args.modo}.log")
    log.parent.mkdir(parents=True, exist_ok=True)

    def marca(texto: str) -> None:
        linea = f"[{datetime.now():%H:%M:%S}] {texto}"
        print(linea, flush=True)
        with log.open("a") as fh:
            fh.write(linea + "\n")

    marca(f"cola alelo modo {args.modo} | {len(args.brazos)} brazos | "
          f"GPU {','.join(gpus)}")

    pendientes = list(args.brazos)
    corriendo: dict[str, tuple] = {}
    resultados: list[tuple[str, int, float]] = []

    while pendientes or corriendo:
        for g in gpus:
            if g in corriendo or not pendientes:
                continue
            nombre = pendientes.pop(0)
            cmd = comando(nombre, args.modo, args.extra)
            if args.dry_run:
                marca(f"[seco] GPU {g}: {' '.join(cmd)}")
                resultados.append((nombre, 0, 0.0))
                continue
            p_log = Path(f"logs/{args.modo}_w25_alelo_{nombre}.log")
            fh = p_log.open("a")
            fh.write(f"\n===== {datetime.now().isoformat()} | {' '.join(cmd)}\n")
            fh.flush()
            proc = subprocess.Popen(
                cmd, cwd=RAIZ, stdout=fh, stderr=subprocess.STDOUT,
                env={**os.environ, "CUDA_VISIBLE_DEVICES": g})
            corriendo[g] = (nombre, proc, fh, time.time())
            marca(f"GPU {g} -> {nombre} (pid {proc.pid}, log {p_log})")

        if not corriendo:
            continue
        time.sleep(5)
        for g, (nombre, proc, fh, t0) in list(corriendo.items()):
            rc = proc.poll()
            if rc is None:
                continue
            fh.close()
            del corriendo[g]
            mins = (time.time() - t0) / 60
            resultados.append((nombre, rc, mins))
            marca(f"GPU {g} <- {nombre}: "
                  f"{'OK' if rc == 0 else f'FALLO codigo {rc}'} | {mins:.1f} min")

    fallos = [r for r in resultados if r[1] != 0]
    marca(f"RESUMEN: {len(resultados) - len(fallos)}/{len(resultados)} OK"
          + ("" if not fallos else
             " | FALLARON: " + ", ".join(f"{n} (codigo {c})"
                                         for n, c, _ in fallos)))
    if fallos:
        marca("COLA CON FALLOS")
        return 1
    marca("COLA ALELO COMPLETA")
    return 0


if __name__ == "__main__":
    sys.exit(main())

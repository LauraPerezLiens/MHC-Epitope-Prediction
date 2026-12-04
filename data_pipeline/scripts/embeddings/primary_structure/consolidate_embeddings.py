#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
consolidate_embeddings.py — Un solo almacen de embeddings a partir de varios.

PARA QUE
--------
Tras regenerar el aumento con la particion justa del 2 dic, las secuencias que
hacen falta estan repartidas entre almacenes distintos:

  embeddings_prott5_w25_deslizante_repo_20261127   285,3 M vectores (14,0 TB)
      el aumento del 27 nov, incompleto (14.266 de 16.549 chunks) y con un
      inventario propio de 330,96 M secuencias
  embeddings_prott5_w25_deslizante_20261202         15,70 M vectores (0,8 TB)
      todas las ventanas del dataset vigente: VALIDATION, TEST y los
      originales de TRAIN
  (por generar)                                     ~94 M vectores
      las variantes que no estan en ninguno de los dos

Leer de tres sitios a la vez es posible —basta guardar `(almacen, chunk, fila)`
en la tabla— pero deja los 14 TB del almacen viejo inmovilizados para siempre
como dependencia del entrenamiento, junto con su inventario de 8,6 GB. Este
script los funde en **uno**, con su propio inventario, y borra las fuentes a
medida que las consume.

POR QUE LA FUSION ES SECUENCIAL, Y NO UN ACCESO ALEATORIO DE 12 TB
------------------------------------------------------------------
Todos los inventarios estan **ordenados alfabeticamente**, de modo que si se
recorre el inventario de salida en orden, la posicion de cada secuencia en
cualquier fuente tambien crece. La fusion es por tanto una lectura secuencial
de cada fuente y una escritura secuencial de la salida, no un `seek` por
vector. Eso es lo que la hace costar horas de E/S y no dias.

Y es lo que permite **borrar a medida**: cuando la salida pasa de la posicion
`p` de una fuente, los chunks de esa fuente por debajo de `p` ya no se volveran
a leer. El pico de disco desaparece: la fuente se libera al mismo ritmo que
crece la salida.

EL BORRADO ES IRREVERSIBLE, Y POR ESO LLEVA TRES FRENOS
-------------------------------------------------------
Los 14 TB del almacen viejo son cuatro dias de GPU. Si se borrara un chunk
antes de que su contenido estuviese a salvo en la salida, una interrupcion
dejaria un agujero que solo se arregla recalculando. Los frenos:

  1. **Escritura atomica.** Cada chunk de salida se escribe en `.partial` y se
     renombra al terminar, de modo que nunca existe un chunk truncado con
     nombre definitivo.
  2. **Retardo de seguridad.** Un chunk de una fuente no se borra en cuanto se
     pasa, sino `--retardo-chunks` chunks mas tarde (por omision 50, unos
     48 GB). Si el proceso muere, siempre quedan fuentes para reanudar los
     ultimos chunks escritos.
  3. **Borrado opcional y explicito.** Sin `--borrar` no se borra nada: la
     fusion se puede ensayar entera sobre un rango con `--hasta`.

Y el progreso se guarda en `progreso.json` tras cada chunk, de modo que
`--reanudar` continua donde se quedo sin releer lo ya hecho.

SUBCOMANDOS
-----------
    inventario   construye el inventario de salida (union ordenada de lo que
                 pide la tabla aumentada y el dataset) y escribe la lista de
                 secuencias que NO estan en ninguna fuente, para pasarsela a
                 `embed_fragments_prott5.py --sequence-list`
    fusionar     escribe el almacen de salida leyendo de las fuentes

    python consolidate_embeddings.py inventario \\
        --aumento data/augmented_w25_alelo_20261202_justo_repo \\
        --dataset data/embeddings_prott5_w25_deslizante_20261202/sequences.txt \\
        --fuente data/embeddings_prott5_w25_deslizante_repo_20261127 \\
        --fuente data/embeddings_prott5_w25_deslizante_20261202 \\
        --out data/embeddings_prott5_w25_alelo_20261202_consolidado

    python consolidate_embeddings.py fusionar \\
        --fuente data/embeddings_prott5_w25_deslizante_repo_20261127 \\
        --fuente data/embeddings_prott5_w25_deslizante_20261202 \\
        --fuente data/embeddings_prott5_w25_faltantes_20261202 \\
        --out data/embeddings_prott5_w25_alelo_20261202_consolidado \\
        --borrar data/embeddings_prott5_w25_deslizante_repo_20261127 \\
        --retardo-chunks 50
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

W = 25
DIM = 1024
ANCHO = W + 1  # la secuencia y su salto de linea


def _git_commit(repo: Path) -> str | None:
    try:
        h = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=20)
        if h.returncode:
            return None
        s = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                           capture_output=True, text=True, timeout=60)
        return h.stdout.strip() + ("-sucio" if s.stdout.strip() else "")
    except (OSError, subprocess.SubprocessError):
        return None


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def inventario_de(p: Path) -> np.ndarray:
    """Las secuencias de un `sequences.txt`, como array `S25` ordenado."""
    bruto = np.memmap(p, mode="r", dtype=np.uint8).reshape(-1, ANCHO)
    seqs = np.ascontiguousarray(bruto[:, :W]).view(f"S{W}").ravel()
    if not np.all(seqs[:-1] < seqs[1:]):
        raise SystemExit(f"ABORTADO: {p} no esta ordenado y deduplicado")
    return seqs


class Fuente:
    """Un almacen de origen: su inventario, su tamano de chunk y que tiene.

    `disponible` es la clave de todo: un vector solo se puede leer si su chunk
    existe de verdad en el disco. El almacen del 27 nov se interrumpio al 86 %,
    de modo que su inventario promete 330,96 M secuencias y solo sirve 285,3 M.
    Dar por bueno el inventario sin mirar los ficheros es el error que
    produciria un `FileNotFoundError` a mitad de una fusion de horas.
    """

    def __init__(self, d: Path) -> None:
        self.dir = Path(d)
        self.seqs = inventario_de(self.dir / "sequences.txt")
        c0 = self.dir / "chunk_000000_residues.npy"
        if not c0.exists():
            raise SystemExit(f"ABORTADO: {self.dir} no tiene chunk 0")
        forma = np.load(c0, mmap_mode="r").shape
        if forma[1:] != (W, DIM):
            raise SystemExit(f"ABORTADO: {c0} tiene forma {forma}, se esperaba "
                             f"(n, {W}, {DIM})")
        self.tam = int(forma[0])
        self.chunks = {int(p.name[6:12]) for p in
                       self.dir.glob("chunk_*_residues.npy")}
        self.abierto: tuple[int, np.ndarray] | None = None
        self.borrado_hasta = -1

    def __repr__(self) -> str:
        return (f"<{self.dir.name}: {len(self.seqs):,} en inventario, "
                f"{len(self.chunks):,} chunks presentes, tam {self.tam:,}>")

    def posiciones(self, consulta: np.ndarray) -> np.ndarray:
        """Posicion de cada secuencia, o -1 si no esta o su chunk no existe."""
        pos = np.searchsorted(self.seqs, consulta)
        fuera = pos >= len(self.seqs)
        pos[fuera] = 0
        falta = fuera | (self.seqs[pos] != consulta)
        pos = pos.astype(np.int64)
        pos[falta] = -1
        hay = pos >= 0
        if hay.any():
            ch = pos[hay] // self.tam
            presente = np.isin(ch, np.fromiter(self.chunks, dtype=np.int64,
                                               count=len(self.chunks)))
            idx = np.flatnonzero(hay)
            pos[idx[~presente]] = -1
        return pos

    def lee(self, pos: np.ndarray, destino: np.ndarray) -> None:
        """Los vectores de `pos` (ordenadas) en `destino`, por chunk."""
        ch = pos // self.tam
        for c in np.unique(ch):
            donde = np.flatnonzero(ch == c)
            if self.abierto is None or self.abierto[0] != int(c):
                self.abierto = (int(c), np.load(
                    self.dir / f"chunk_{int(c):06d}_residues.npy", mmap_mode="r"))
            destino[donde] = self.abierto[1][pos[donde] % self.tam]

    def libera_hasta(self, pos: int, retardo: int) -> list[Path]:
        """Borra los chunks ya superados, dejando `retardo` de margen.

        Devuelve lo borrado, para el registro. No borra el chunk que esta
        abierto ni los `retardo` anteriores: si el proceso muere, lo ultimo
        escrito se puede reanudar desde la fuente.
        """
        limite = int(pos) // self.tam - retardo
        borrados = []
        while self.borrado_hasta < limite - 1:
            self.borrado_hasta += 1
            if self.borrado_hasta not in self.chunks:
                continue
            for suf in ("residues", "eos", "seq"):
                ext = "txt" if suf == "seq" else "npy"
                p = self.dir / f"chunk_{self.borrado_hasta:06d}_{suf}.{ext}"
                if p.exists():
                    p.unlink()
                    borrados.append(p)
            self.chunks.discard(self.borrado_hasta)
        return borrados


# ------------------------------------------------------------------ inventario
def cmd_inventario(a) -> int:
    import pyarrow.parquet as pq

    repo = Path(__file__).resolve().parents[4]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    # Lo que el entrenamiento va a pedir: las secuencias de la tabla aumentada
    # (originales de TRAIN y sus variantes) mas las del dataset completo, que
    # es lo unico que trae VALIDATION y TEST, porque el aumento es solo TRAIN.
    pedidas = out / "sequences.txt.partial"
    vistas = 0
    with pedidas.open("wb") as fh, subprocess.Popen(
            ["sort", "-u", "-S", "4G", "--parallel=4", "-T", str(out)],
            stdin=subprocess.PIPE, stdout=fh,
            env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}) as orden:
        try:
            for f in sorted(Path(a.aumento).rglob("augmented.parquet")):
                pf = pq.ParquetFile(f)
                for b in pf.iter_batches(columns=["fragmento"],
                                         batch_size=2_000_000):
                    s = b.column(0).to_pylist()
                    vistas += len(s)
                    orden.stdin.write(("\n".join(s) + "\n").encode("ascii"))
                print(f"  {f.parent.name}: {vistas:,} acumuladas", flush=True)
            for linea in Path(a.dataset).open("rb"):
                orden.stdin.write(linea)
                vistas += 1
        except BaseException:
            orden.kill()
            raise
        finally:
            orden.stdin.close()
        if orden.wait():
            raise SystemExit("ABORTADO: fallo la ordenacion del inventario")
    size = pedidas.stat().st_size
    if size % ANCHO:
        raise SystemExit("ABORTADO: inventario con registros de ancho irregular")
    n = size // ANCHO
    pedidas.replace(out / "sequences.txt")
    print(f"inventario de salida: {n:,} secuencias unicas de {vistas:,} leidas",
          flush=True)

    # Que falta en todas las fuentes.
    seqs = inventario_de(out / "sequences.txt")
    fuentes = [Fuente(Path(d)) for d in a.fuente]
    for f in fuentes:
        print(f"  fuente {f!r}", flush=True)
    tiene = np.zeros(len(seqs), dtype=np.int8)
    reparto = {}
    for i, f in enumerate(fuentes, 1):
        libre = tiene == 0
        pos = f.posiciones(seqs[libre])
        hay = pos >= 0
        idx = np.flatnonzero(libre)[hay]
        tiene[idx] = i
        reparto[f.dir.name] = int(hay.sum())
        print(f"  {f.dir.name}: aporta {int(hay.sum()):,}", flush=True)
    faltan = np.flatnonzero(tiene == 0)
    p_faltan = out / "faltantes.txt"
    with p_faltan.open("wb") as fh:
        for i in range(0, len(faltan), 1_000_000):
            trozo = seqs[faltan[i:i + 1_000_000]]
            fh.write(b"\n".join(trozo) + b"\n")
    print(f"faltan {len(faltan):,} secuencias ({100*len(faltan)/len(seqs):.2f} %) "
          f"-> {p_faltan}", flush=True)
    bytes_faltan = len(faltan) * (W + 1) * DIM * 2
    bytes_salida = len(seqs) * (W + 1) * DIM * 2
    man = {
        "generado_por": "data_pipeline/scripts/embeddings/primary_structure/"
                        "consolidate_embeddings.py inventario",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "aumento": str(a.aumento),
        "dataset": str(a.dataset),
        "fuentes": [str(d) for d in a.fuente],
        "secuencias_de_salida": int(len(seqs)),
        "aporta_cada_fuente": reparto,
        "faltantes": int(len(faltan)),
        "bytes_estimados_faltantes": bytes_faltan,
        "bytes_estimados_salida": bytes_salida,
        "sha256_sequences": _sha256(out / "sequences.txt"),
        "sha256_faltantes": _sha256(p_faltan),
        "nota": "faltantes.txt se pasa a embed_fragments_prott5.py "
                "--sequence-list; despues, 'fusionar' escribe la salida",
    }
    (out / "manifest_inventario.json").write_text(
        json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"por generar {bytes_faltan/2**40:.2f} TiB; salida final "
          f"{bytes_salida/2**40:.2f} TiB", flush=True)
    return 0


# -------------------------------------------------------------------- fusionar
def cmd_fusionar(a) -> int:
    repo = Path(__file__).resolve().parents[4]
    out = Path(a.out)
    seqs = inventario_de(out / "sequences.txt")
    fuentes = [Fuente(Path(d)) for d in a.fuente]
    borrables = {str(Path(d).resolve()) for d in (a.borrar or [])}
    for f in fuentes:
        marca = " (se borrara a medida)" if str(f.dir.resolve()) in borrables else ""
        print(f"  fuente {f!r}{marca}", flush=True)
    if a.retardo_chunks < 1:
        raise SystemExit("ABORTADO: --retardo-chunks debe ser >= 1; sin margen, "
                         "una interrupcion deja un agujero irrecuperable")
    if a.hasta and borrables:
        raise SystemExit("ABORTADO: --hasta es para ensayar la fusion sobre un "
                         "rango, y --borrar destruye las fuentes. Juntos "
                         "borrarian datos en un ensayo que no va a terminar.")

    p_prog = out / "progreso.json"
    hecho = 0
    if a.reanudar and p_prog.exists():
        hecho = int(json.loads(p_prog.read_text())["chunks_escritos"])
        print(f"reanudando en el chunk {hecho:,}", flush=True)

    n_chunks = (len(seqs) + a.chunk - 1) // a.chunk
    tope = min(n_chunks, a.hasta) if a.hasta else n_chunks
    print(f"salida: {len(seqs):,} secuencias en {n_chunks:,} chunks de "
          f"{a.chunk:,}; se escriben del {hecho} al {tope - 1}", flush=True)
    t0 = time.time()
    borrados_total = 0
    for c in range(hecho, tope):
        ini, fin = c * a.chunk, min((c + 1) * a.chunk, len(seqs))
        bloque = seqs[ini:fin]
        res = np.empty((len(bloque), W, DIM), dtype=np.float16)
        puesto = np.zeros(len(bloque), dtype=bool)
        for f in fuentes:
            pendiente = np.flatnonzero(~puesto)
            if not len(pendiente):
                break
            pos = f.posiciones(bloque[pendiente])
            hay = pos >= 0
            if not hay.any():
                continue
            idx = pendiente[hay]
            vista = np.empty((int(hay.sum()), W, DIM), dtype=np.float16)
            f.lee(pos[hay], vista)
            res[idx] = vista
            puesto[idx] = True
            if str(f.dir.resolve()) in borrables:
                pb = f.libera_hasta(int(pos[hay].max()), a.retardo_chunks)
                borrados_total += len(pb)
        if not puesto.all():
            raise SystemExit(
                f"ABORTADO en el chunk {c}: {int((~puesto).sum()):,} secuencias "
                f"que ninguna fuente tiene (p. ej. "
                f"{bloque[~puesto][0].decode()}). Genera faltantes.txt antes de "
                f"fusionar; no se ha borrado nada de este chunk.")
        # Escritura atomica: nunca existe un chunk truncado con nombre bueno.
        # Se escribe por descriptor y no por nombre, porque `np.save` le anade
        # `.npy` a cualquier ruta que no acabe en `.npy` y dejaria el temporal
        # como `...npy.partial.npy`, que el renombrado no encontraria.
        p = out / f"chunk_{c:06d}_residues.npy"
        tmp = p.with_suffix(".npy.partial")
        with tmp.open("wb") as fh:
            np.save(fh, res)
            fh.flush()
        tmp.replace(p)
        p_seq = out / f"chunk_{c:06d}_seq.txt"
        tmp = p_seq.with_suffix(".txt.partial")
        tmp.write_bytes(b"\n".join(bloque) + b"\n")
        tmp.replace(p_seq)
        p_prog.write_text(json.dumps({"chunks_escritos": c + 1,
                                      "secuencias": int(fin),
                                      "borrados": borrados_total}))
        if (c + 1) % 20 == 0 or c + 1 == tope:
            v = (fin - hecho * a.chunk) / max(time.time() - t0, 1e-9)
            queda = (len(seqs) - fin) / max(v, 1e-9) / 3600
            print(f"  chunk {c:06d} | {fin:,}/{len(seqs):,} | {v:,.0f} sec/s | "
                  f"borrados {borrados_total:,} ficheros | quedan {queda:.1f} h",
                  flush=True)

    man = {
        "generado_por": "data_pipeline/scripts/embeddings/primary_structure/"
                        "consolidate_embeddings.py fusionar",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit": _git_commit(repo),
        "fuentes": [str(d) for d in a.fuente],
        "borradas_a_medida": sorted(borrables),
        "retardo_chunks": a.retardo_chunks,
        "secuencias": int(len(seqs)),
        "chunks": int(tope),
        "tam_chunk": int(a.chunk),
        "ficheros_borrados": borrados_total,
        "segundos": round(time.time() - t0, 1),
        "nota_eos": "la salida NO lleva chunk_*_eos.npy: el vector de </s> solo "
                    "servia para reconstruir el promedio historico, y esta "
                    "cadena no promedia (hallazgo Z)",
    }
    (out / "manifest_fusion.json").write_text(
        json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"DONE en {(time.time()-t0)/3600:.2f} h", flush=True)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    i = sub.add_parser("inventario")
    i.add_argument("--aumento", required=True, type=Path)
    i.add_argument("--dataset", required=True, type=Path,
                   help="sequences.txt del almacen del dataset completo, que es "
                        "lo unico que trae VALIDATION y TEST")
    i.add_argument("--fuente", action="append", required=True, type=Path)
    i.add_argument("--out", required=True, type=Path)

    f = sub.add_parser("fusionar")
    f.add_argument("--fuente", action="append", required=True, type=Path,
                   help="por orden de preferencia")
    f.add_argument("--out", required=True, type=Path)
    f.add_argument("--borrar", action="append", default=None, type=Path,
                   help="fuentes que se borran a medida que se consumen; sin "
                        "esto no se borra nada")
    f.add_argument("--retardo-chunks", type=int, default=50,
                   help="margen de seguridad antes de borrar, en chunks de la "
                        "fuente (50 son unos 48 GB)")
    f.add_argument("--chunk", type=int, default=20_000)
    f.add_argument("--hasta", type=int, default=0,
                   help="solo los primeros N chunks, para ensayar")
    f.add_argument("--reanudar", action="store_true")

    a = ap.parse_args()
    return cmd_inventario(a) if a.cmd == "inventario" else cmd_fusionar(a)


if __name__ == "__main__":
    sys.exit(main())

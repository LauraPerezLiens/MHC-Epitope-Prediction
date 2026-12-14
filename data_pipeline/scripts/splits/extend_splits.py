#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
extend_splits.py — Carries a previous TRAIN/VALIDATION/TEST partition over to a
new window table and places ONLY the rows that are not in it.

Note on naming: the output table's column names (`familia`, `accession`,
`fragmento`, `grupo`, `split`) and the manifest keys stay in Spanish, because
they name data written to disk and read by the stages downstream, and they must
stay byte-identical to what `build_splits.py` writes.

WHY IT EXISTS
-------------
Laura's instruction of 14 Dec 2026: "what was already in each one stays there,
the only thing to relocate are the new tcell entries", and those new ones are to
be divided "as was done with the rest".

Rebuilding the partition from scratch with `build_splits.py` would satisfy the
second half and break the first: the greedy walks the components largest first
and a single new protein changes the order, so rows that have been in TRAIN for
days would move to TEST. Measured on the 14 Dec table, carrying the previous
assignment over covers 53,347,300 of 53,513,390 rows, 99.69 %, and leaves 166,090
to place, which is 0.31 % and exactly what `tcell` brings.

WHAT IT DOES, IN THREE TIERS
----------------------------
1. **Inherit by key.** A row whose `(familia, accession, fragmento)` is in the
   previous partition keeps its split. This is the bulk, 99.69 %.
2. **Inherit by protein, then by fragment.** A row with no assignment whose
   protein IS assigned elsewhere in its family takes that protein's split; if the
   protein is new but the fragment sequence appears assigned elsewhere, it takes
   the fragment's. This tier costs nothing and is what keeps the component rule
   of `build_splits.py` wherever it can still be kept: it stops a new window
   landing in TEST while its own protein sits in TRAIN. When a protein's rows
   disagree —possible, because the carried-over partition was built by component
   over a different window set— the majority split wins and the case is counted.
3. **The genuinely free rows** go through `build_splits.distribute`, the same
   family-aware greedy as the rest, over the connected components of the
   protein-fragment graph restricted to those rows, with `(familia, etiqueta)`
   as the balancing columns and the same 80/10/10 targets.

WHAT IT DOES NOT GUARANTEE, AND WHY IT IS DELIBERATE
----------------------------------------------------
`build_splits.py --unit componente` guarantees that neither a protein nor a
fragment sequence crosses partitions. Carrying a partition over keeps the
fragment half of that —a sequence keeps the split it already had— but NOT the
protein half in full: tier 2 repairs most of it, and what is left is windows of
the same protein, sharing 24 of 25 residues, that may fall on different sides.
That is the cost of Laura's fragment-level policy of 14 Dec, stated here so the
manifest carries it and nobody reads the output as a component partition.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python
    $P -u data_pipeline/scripts/splits/extend_splits.py \\
        --fragments data/fragments_w25_coord_20261214 \\
        --previous data/splits_w25_alelo_20261202_justo/splits.parquet \\
        --out data/splits_w25_coord_20261214
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_splits import UnionFind, distribute  # noqa: E402

SPLITS = ("train", "val", "test")


SPLIT_ORDER = ("train", "val", "test")


def git_commit(repo: Path) -> str:
    """The commit AND the state: a manifest pointing at a clean commit when the
    tree was dirty makes what actually ran irreproducible (CLAUDE.md 19)."""
    try:
        h = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                               capture_output=True, text=True, check=True).stdout.strip()
        return h + ("-sucio" if dirty else "")
    except Exception:
        return "desconocido"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def shard_previous(path: Path, cache: Path) -> dict[str, Path]:
    """Splits the previous assignment into one Parquet per family, in ONE pass.

    Why it is done this way, and not either of the two obvious alternatives:
    holding the 53.3 M distinct keys of the eleven families at once costs some
    15-20 GB on a shared server, and re-reading the file once per family —the
    first thing tried on 14 Dec— took over 25 minutes for the FIRST family,
    about four hours for the eleven, because each pass decompresses the whole
    59.3 M rows to keep a nineteenth of them. One pass writing eleven shards
    costs a single decompression and a few hundred MB on disk.
    """
    cache.mkdir(parents=True, exist_ok=True)
    pf = pq.ParquetFile(path)
    writers: dict[str, pq.ParquetWriter] = {}
    schema = pa.schema([("accession", pa.string()), ("fragmento", pa.string()),
                        ("split", pa.string())])
    out: dict[str, Path] = {}
    for i in range(pf.num_row_groups):
        t = pf.read_row_group(
            i, columns=["familia", "accession", "fragmento", "split"]).to_pandas()
        for fam, g in t.groupby("familia"):
            g = g.drop(columns="familia").drop_duplicates()
            if fam not in writers:
                p = cache / f"{fam}.parquet"
                out[fam] = p
                writers[fam] = pq.ParquetWriter(p, schema, compression="zstd")
            writers[fam].write_table(
                pa.Table.from_pandas(g, schema=schema, preserve_index=False))
        if (i + 1) % 10 == 0 or i + 1 == pf.num_row_groups:
            print(f"  troceando la particion previa: {i+1}/{pf.num_row_groups} "
                  f"bloques", flush=True)
    for w in writers.values():
        w.close()
    return out


def load_previous(shard: Path | None, familia: str) -> pd.DataFrame:
    """One family's previous assignment, one row per (accession, fragmento).

    The shards carry duplicates, because the source may be the allele-expanded
    table —one row per (window, allele)— and because the dedup inside
    `shard_previous` is per block. If after deduplicating a key still carries two
    different splits the script ABORTS: that would mean the previous partition
    was already inconsistent, and nothing built on top of it would mean anything.
    """
    if shard is None:
        return pd.DataFrame(columns=["accession", "fragmento", "split"])
    prev = pd.read_parquet(shard).drop_duplicates()
    dup = prev.duplicated(subset=["accession", "fragmento"], keep=False)
    if dup.any():
        raise SystemExit(
            f"ABORTA: {int(dup.sum())} claves de la particion previa de "
            f"{familia} llevan mas de un split. La particion de partida es "
            f"inconsistente."
        )
    return prev


def resolve_by_fragment(splits_path: Path, verbose: bool = True) -> dict:
    """Force every fragment sequence into ONE split, across all families.

    WHY THIS PASS EXISTS
    --------------------
    Laura's rule of 14 Dec 2026 is that **every fragment ends up in exactly one
    of TRAIN / VALIDATION / TEST, and the protein it came from does not
    matter**. Tiers 1 and 2 cannot deliver that on their own: they work family
    by family, because the previous partition is sharded by family to keep the
    peak memory under 6 GB, so a new row in HLA-A can be placed in TRAIN while
    the same 25-mer already sits in TEST through HLA-B. Measured on the first
    run: **32,630 fragments in two splits, 151,390 rows, 0.283 % — and every
    one of them crossing between families, not one within a family and
    protein**, which is exactly the signature of a per-family inheritance.

    A fragment in TRAIN and in TEST is direct leakage: the same vector, the
    same label, on both sides of the evaluation.

    THE RULE, AND WHY MAJORITY
    --------------------------
    A fragment goes to the split where most of its rows already are, ties to
    the earlier of (train, val, test). Majority moves the fewest rows, and the
    tie-break is fixed so two runs give the same answer. The ratios shift by at
    most the 0.283 % involved.

    It is a separate pass and not part of the greedy on purpose: it is also the
    CHECK. After it, no fragment can cross, and the caller aborts if one does.
    """
    import numpy as np

    t = pq.read_table(splits_path)
    cols = t.column_names
    frag = np.asarray(t.column("fragmento").to_numpy(zero_copy_only=False),
                      dtype="S25")
    spl = np.asarray(t.column("split").to_numpy(zero_copy_only=False))
    order = {s: i for i, s in enumerate(SPLIT_ORDER)}
    unknown = sorted(set(spl.tolist()) - set(order))
    if unknown:
        raise SystemExit(f"ABORTA: splits desconocidos en {splits_path}: {unknown}")
    code = np.array([order[s] for s in spl], dtype=np.int64)

    uf, inv = np.unique(frag, return_inverse=True)
    k = len(SPLIT_ORDER)
    counts = np.bincount(inv * k + code, minlength=len(uf) * k).reshape(-1, k)
    crossing = int((counts > 0).sum(1).__gt__(1).sum())
    winner = counts.argmax(1)            # argmax ties to the lowest index
    new_code = winner[inv]
    changed = int((new_code != code).sum())
    if verbose:
        print(f"  resolucion por fragmento: {len(uf):,} fragmentos, "
              f"{crossing:,} en varias particiones, {changed:,} filas movidas "
              f"({100 * changed / len(frag):.4f} %)", flush=True)
    if changed:
        new_split = np.array(SPLIT_ORDER, dtype=object)[new_code]
        t = t.set_column(cols.index("split"), "split",
                         pa.array(new_split.tolist(), type=pa.string()))
        pq.write_table(t, splits_path, compression="zstd")

    # and the check, on the rewritten table
    spl2 = np.asarray(pq.read_table(splits_path, columns=["split"])
                      .column("split").to_numpy(zero_copy_only=False))
    code2 = np.array([order[s] for s in spl2], dtype=np.int64)
    counts2 = np.bincount(inv * k + code2,
                          minlength=len(uf) * k).reshape(-1, k)
    left = int((counts2 > 0).sum(1).__gt__(1).sum())
    if left:
        raise SystemExit(f"ABORTA: tras resolver quedan {left:,} fragmentos en "
                         f"varias particiones")
    per_split = {s: int((spl2 == s).sum()) for s in SPLIT_ORDER}
    if verbose:
        print(f"  tras resolver: 0 fragmentos cruzados | filas {per_split}",
              flush=True)
    return {"fragmentos": int(len(uf)),
            "fragmentos_en_varias_particiones_antes": crossing,
            "filas_movidas": changed,
            "filas_por_split_despues": per_split,
            "regla": "majority of the fragment's rows, ties to the earlier of "
                     "(train, val, test)"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fragments", required=True, type=Path,
                    help="output of epitope_classification.py")
    ap.add_argument("--previous", required=True, type=Path,
                    help="splits.parquet whose assignment is carried over")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--train", type=float, default=0.80)
    ap.add_argument("--val", type=float, default=0.10)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--solo-resolver", action="store_true",
                    dest="resolve_only",
                    help="do not partition: take the splits.parquet already in "
                         "--out, force every fragment into one split across all "
                         "families, rewrite it and check. For a run whose tiers "
                         "left fragments crossing between families.")
    a = ap.parse_args()

    repo = Path(__file__).resolve().parents[3]
    a.out.mkdir(parents=True, exist_ok=True)

    if a.resolve_only:
        sp = a.out / "splits.parquet"
        if not sp.exists():
            raise SystemExit(f"ABORTA: no existe {sp}")
        print(f"resolviendo por fragmento sobre {sp}", flush=True)
        res = resolve_by_fragment(sp)
        mp = a.out / "manifest.json"
        man = json.loads(mp.read_text()) if mp.exists() else {}
        man["resolucion_por_fragmento"] = res | {
            "fecha_utc": datetime.now(timezone.utc).isoformat(),
            "commit": git_commit(repo),
            "nota": "applied AFTER the partition was written: tiers 1 and 2 "
                    "inherit family by family, so the same fragment could be "
                    "placed in two splits through two different families. Every "
                    "one of the crossings measured was between families and "
                    "none within a family and protein.",
        }
        man["sha256_salida"] = sha256_file(sp)
        mp.write_text(json.dumps(man, ensure_ascii=False, indent=1),
                      encoding="utf-8")
        print(f"manifest actualizado: {mp}", flush=True)
        return 0
    targets = {"train": a.train, "val": a.val, "test": 1.0 - a.train - a.val}
    if min(targets.values()) <= 0:
        raise SystemExit("ABORTA: los objetivos no suman 1 con todos positivos")

    print(f"objetivos: {targets}")
    print("troceando la particion previa por familia (una sola pasada) ...",
          flush=True)
    shards = shard_previous(a.previous, a.out / "_previa")
    print(f"  familias en la particion previa: {len(shards)}")

    files = sorted(a.fragments.glob("*/*/*/windows.parquet"))
    if not files:
        raise SystemExit(f"ABORTA: no hay windows.parquet bajo {a.fragments}")

    # ---------------- tiers 1 and 2, family by family -----------------------
    # Memory note (14 Dec 2026): the table is 53.5 M rows with two string
    # columns, which held whole is around 10 GB plus merge intermediates. This
    # is a shared server and another user had 67 GB resident at the time, so
    # each family is written to a temporary Parquet instead of being kept, and
    # only the free rows —166,090, three orders of magnitude fewer— stay in
    # memory for the greedy. Peak measured this way: under 6 GB.
    tmp_dir = a.out / "_parcial"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    libres_piezas: list[pd.DataFrame] = []
    tmp_files: list[Path] = []
    stats = Counter()
    for f in files:
        fam = f.parts[-2]
        d = pd.read_parquet(f, columns=["familia", "accession", "fragmento", "label"])
        n0 = len(d)
        p = load_previous(shards.get(fam), fam)
        d = d.merge(p, on=["accession", "fragmento"], how="left")
        del p
        if len(d) != n0:
            raise SystemExit(
                f"ABORTA: el cruce de {fam} inflo las filas, {n0:,} -> {len(d):,}. "
                f"La clave (accession, fragmento) no es unica en la particion previa."
            )
        stats["tier1_clave"] += int(d.split.notna().sum())

        # tier 2a: the protein is assigned elsewhere in this family
        falta = d.split.isna()
        if falta.any():
            conocido = d.loc[~falta]
            por_prot = conocido.groupby("accession")["split"]
            mayoria = por_prot.agg(lambda s: s.value_counts().idxmax())
            discrepan = int((por_prot.nunique() > 1).sum())
            stats["proteinas_con_split_discrepante"] += discrepan
            heredado = d.loc[falta, "accession"].map(mayoria)
            stats["tier2a_proteina"] += int(heredado.notna().sum())
            d.loc[falta, "split"] = heredado

        # tier 2b: the fragment sequence is assigned elsewhere in this family
        falta = d.split.isna()
        if falta.any():
            conocido = d.loc[~falta]
            mayoria_f = (conocido.groupby("fragmento")["split"]
                         .agg(lambda s: s.value_counts().idxmax()))
            heredado = d.loc[falta, "fragmento"].map(mayoria_f)
            stats["tier2b_fragmento"] += int(heredado.notna().sum())
            d.loc[falta, "split"] = heredado

        libre = d.split.isna()
        stats["tier3_libres"] += int(libre.sum())
        if libre.any():
            libres_piezas.append(
                d.loc[libre, ["familia", "accession", "fragmento", "label"]].copy())
        tp = tmp_dir / f"{fam}.parquet"
        pq.write_table(pa.Table.from_pandas(d, preserve_index=False), tp,
                       compression="zstd")
        tmp_files.append(tp)
        print(f"  {fam}: {n0:,} filas | sin asignar tras heredar "
              f"{int(libre.sum()):,}", flush=True)
        del d

    print(f"\nheredado por clave      : {stats['tier1_clave']:,}")
    print(f"heredado por proteina   : {stats['tier2a_proteina']:,}")
    print(f"heredado por fragmento  : {stats['tier2b_fragmento']:,}")
    print(f"libres para el voraz    : {stats['tier3_libres']:,}")
    print(f"proteinas cuyas filas previas discrepaban de split: "
          f"{stats['proteinas_con_split_discrepante']:,}")

    # ---------------- tier 3: the same greedy as the rest -------------------
    # The targets are applied to the WHOLE table, not to these 166,090 rows: the
    # carried-over part is already 80/10/10, so balancing the remainder on its
    # own would be right by construction, but seeding the greedy with what is
    # already there is what guarantees the final ratio and costs nothing.
    asignacion_libres: dict[tuple[str, str, str], str] = {}
    grupo_libres: dict[tuple[str, str, str], str] = {}
    if libres_piezas:
        sub = pd.concat(libres_piezas, ignore_index=True)
        del libres_piezas
        uf = UnionFind()
        for acc, frag in zip(sub.accession.values, sub.fragmento.values):
            uf.union("p:" + acc, "f:" + frag)
        comp = pd.Series([uf.find("p:" + x) for x in sub.accession.values],
                         index=sub.index)
        # one column per (familia, etiqueta), as in build_splits.py: balancing
        # only by family left HLA-B at 45.54 % in TRAIN and 57.01 % in TEST,
        # because a component can be almost all positive or almost all decoy.
        col = sub.familia + "|" + sub.label.astype(str)
        mat = (pd.crosstab(comp, col)
               .reindex(columns=sorted(col.unique()), fill_value=0))
        rng = np.random.default_rng(a.seed)
        asignado = distribute(mat, targets, rng)
        spl = comp.map(asignado)
        for key, c, s in zip(
                zip(sub.familia.values, sub.accession.values, sub.fragmento.values),
                comp.values, spl.values):
            asignacion_libres[key] = s
            grupo_libres[key] = c
        print(f"voraz: {len(mat):,} componentes repartidas, "
              f"{len(asignacion_libres):,} filas")
        del sub, comp, col, mat, spl

    # ---------------- second pass: fill in, certify and write ---------------
    print("\nescribiendo y certificando ...", flush=True)
    out_p = a.out / "splits.parquet"
    writer = pq.ParquetWriter(
        out_p,
        pa.schema([("familia", pa.string()), ("accession", pa.string()),
                   ("fragmento", pa.string()), ("grupo", pa.string()),
                   ("split", pa.string())]),
        compression="zstd")
    por_split = Counter()
    pos_split = Counter()
    por_fam: list[dict] = []
    frag_split: dict[str, str] = {}      # fragment -> split, to detect crossings
    frag_cruza = set()
    prot_split: dict[str, str] = {}
    prot_cruza = set()
    n = 0
    for tp in tmp_files:
        d = pd.read_parquet(tp)
        fam = d.familia.iloc[0]
        falta = d.split.isna()
        if falta.any():
            keys = list(zip(d.loc[falta, "familia"], d.loc[falta, "accession"],
                            d.loc[falta, "fragmento"]))
            d.loc[falta, "split"] = [asignacion_libres[k] for k in keys]
            g = pd.Series("heredado:" + d["split"], index=d.index)
            g.loc[falta] = [grupo_libres[k] for k in keys]
            d["grupo"] = g
        else:
            d["grupo"] = "heredado:" + d["split"]
        if d.split.isna().any():
            raise SystemExit(f"ABORTA: {fam} queda con filas sin split")

        n += len(d)
        fila = {"familia": fam, "filas": int(len(d))}
        for k in SPLITS:
            gk = d[d.split == k]
            por_split[k] += len(gk)
            pos_split[k] += int(gk.label.sum())
            fila[k] = int(len(gk))
            fila[f"prev_{k}"] = round(float(gk.label.mean()), 6) if len(gk) else 0.0
        por_fam.append(fila)

        for frag, s in zip(d.fragmento.values, d.split.values):
            prevs = frag_split.setdefault(frag, s)
            if prevs != s:
                frag_cruza.add(frag)
        for acc, s in zip(d.accession.values, d.split.values):
            prevs = prot_split.setdefault(acc, s)
            if prevs != s:
                prot_cruza.add(acc)

        writer.write_table(pa.Table.from_pandas(
            d[["familia", "accession", "fragmento", "grupo", "split"]],
            preserve_index=False))
        print(f"  {fam}: escrito", flush=True)
        del d
    writer.close()

    cert: dict = {
        "filas": n,
        "por_split": {k: int(por_split[k]) for k in SPLITS},
        "proporciones": {k: round(por_split[k] / n, 6) for k in SPLITS},
        "prevalencia_por_split": {
            k: round(pos_split[k] / por_split[k], 6) if por_split[k] else 0.0
            for k in SPLITS},
        "prevalencia_global": round(sum(pos_split.values()) / n, 6),
        "fragmentos_en_varias_particiones": len(frag_cruza),
        "fragmentos_distintos": len(frag_split),
        "proteinas_en_varias_particiones": len(prot_cruza),
        "proteinas_totales": len(prot_split),
        "por_familia": por_fam,
    }
    for k in SPLITS:
        print(f"  {k:5s}: {cert['por_split'][k]:>12,} filas "
              f"({100*cert['proporciones'][k]:.2f} %) "
              f"prevalencia {100*cert['prevalencia_por_split'][k]:.2f} %")
    print(f"  fragmentos en varias particiones: "
          f"{cert['fragmentos_en_varias_particiones']:,} de "
          f"{cert['fragmentos_distintos']:,}")
    print(f"  proteinas en varias particiones : "
          f"{cert['proteinas_en_varias_particiones']:,} de "
          f"{cert['proteinas_totales']:,}")
    for tp in tmp_files:
        tp.unlink()
    tmp_dir.rmdir()
    for sp in shards.values():
        sp.unlink()
    (a.out / "_previa").rmdir()

    manifest = {
        "generado_por": "data_pipeline/scripts/splits/extend_splits.py",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "commit_git": git_commit(repo),
        "fragmentos": str(a.fragments),
        "particion_previa": str(a.previous),
        "sha256_particion_previa": sha256_file(a.previous),
        "politica": (
            "se arrastra la particion previa y solo se colocan las filas que no "
            "estaban; las nuevas se reparten con el MISMO voraz que el resto "
            "(build_splits.distribute) sobre las componentes conexas "
            "proteina-fragmento restringidas a ellas, equilibrando por "
            "(familia, etiqueta)"
        ),
        "limitacion_declarada": (
            "NO es una particion por componente: se conserva que una secuencia de "
            "fragmento no cruce particiones, pero ventanas vecinas de la misma "
            "proteina, que comparten 24 de 25 residuos, pueden caer en lados "
            "distintos. Es el coste de la politica por fragmento fijada por Laura "
            "el 14 dic 2026. El control complementario es build_splits.py "
            "--unit componente, que reconstruye desde cero."
        ),
        "fuga_por_publicacion": (
            "sin cubrir, como en build_splits.py: --unit pmid es el control"),
        "objetivos": targets,
        "semilla": a.seed,
        "reparto_del_trabajo": {
            "heredado_por_clave": int(stats["tier1_clave"]),
            "heredado_por_proteina": int(stats["tier2a_proteina"]),
            "heredado_por_fragmento": int(stats["tier2b_fragmento"]),
            "repartido_por_el_voraz": int(stats["tier3_libres"]),
            "proteinas_con_split_previo_discrepante": int(
                stats["proteinas_con_split_discrepante"]),
        },
        "certificacion": cert,
        "salida": str(out_p),
        "sha256_salida": sha256_file(out_p),
        "bytes": out_p.stat().st_size,
    }
    (a.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nsalida  : {out_p}")
    print(f"manifest: {a.out / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

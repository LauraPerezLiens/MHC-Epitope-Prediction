# data/used_data — borrado el 15 dic 2026

Decision de Laura: conservar solo lo vivo. Se borraron los cuatro archivos (31 GB).
Ninguno alimentaba nada del pipeline vigente. Esto es el unico registro que queda de
que existieron y de sus huellas; los datos NO son recuperables.

| Archivo | Bytes | SHA-256 | Que era |
|---|---:|---|---|
| data_uniref50.tar.zst | 25985519121 | 966f11bc981def4c6d6e2c0b543e9f242a07f8ff9eb880c3aa29e6ef3b6a34eb | Corpus de pre-entrenamiento MLM de los BERT (bert_mlm_dataset: train/val/test, vocab). Linea de SecondaryBERT, cerrada como resultado negativo. |
| data_intermediate.tar.zst | 5078332109 | 17d7dfe210c1f6a10454a7d5747c5d2d36ed0778f5865c1c222a0ff657b879fe | Clasificaciones historicas (*_blosum.csv, *_ss.csv) y secondary_struct_{human,mouse}.csv, origen de las 30.933 entradas 'historico_20260529'. Esas predicciones siguen vivas dentro de data/secondary_structure_20261215/secondary_structure.parquet. |
| data_raw.tar.zst | 110874377 | 53fce4d01531068d12fac28ab3ca6da61cf97cc3ba335d6ef1ada68df5d2f082 | Descarga IEDB antigua, perfil legacy, con merged_unique_events.csv. |
| data_raw_full_20261124.tar.zst | 102891555 | 81a0ae81186a88cf394a93b862f46d496db856dec3e887b1e82fbf92cd5c1e57 | Descarga IEDB del 24 nov, perfil full. Superada por data_raw_full_20261126, que sigue en disco. |

Los cuatro se habian verificado en su dia con 'GNU tar --compare: complete file
content and metadata matched' contra el directorio original antes de borrar este.

> IEDB no publica su release y no se puede certificar (comprobados los 39 endpoints
> del swagger). Las dos descargas crudas eran fotos fechadas que no se pueden volver
> a pedir en ese estado. La descarga viva es data/data_raw_full_20261126.

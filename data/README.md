# Data

Los datasets locales están excluidos de Git. Solo este README y
[used_data/README.md](used_data/README.md) están versionados.

> Índice reescrito el **9 dic 2026**. El anterior describía `data_input_nn/`,
> `data_input_nn_shuffled/` y `data_input_nn_shuffled_concatenate/`, que **ya no
> existen** (línea histórica cerrada, CLAUDE.md §0.8), y citaba
> `../results/nap_cnb_v2_dataset_views/`, que tampoco. Eran cuatro referencias
> rotas.

## ⚠️ Las carpetas NO se mueven ni se renombran

La cadena está encadenada por rutas literales `data/<nombre>` grabadas en **12
manifiestos** y, sobre todo, en
`embeddings_index_w25_alelo_20261202/manifest.json`, que localiza los tres
almacenes de embeddings. Mover o renombrar una carpeta rompe el índice —y con él
el entrenamiento— y rompe la trazabilidad que exige CLAUDE.md §19. Para dar
orden, actualizar este índice; no reorganizar el árbol.

## La cadena viva (w25 deslizante con alelo)

En orden de dependencia. Cada paso declara su entrada en su `manifest.json`.

| Carpeta | Tam | Qué es |
|---|---:|---|
| `data_raw_full_20261126/` | 426 M | **Descarga cruda de IEDB**, perfil `full`, 26 nov: los CSV tal como los sirvió la API, 11 familias × 2 endpoints. Es la materia prima y el respaldo de procedencia. **Es la única copia del crudo**: el export filtrado intermedio se borró el 9 dic, así que un cambio de criterio de filtrado se rehace desde aquí con `slim_raw_export.py`. |
| `data_raw_full_20261201_clean_final/` | 33 M | Ese mismo export **con el alelo resuelto a alelo concreto**, por `finalize_allele_labels.py` (1 dic). De las 2.152.988 filas de entrada **conserva 2.043.700 y borra 109.288**: las que no se pudieron bajar de familia a alelo (64.293 eran `HLA-DR` sin resolver). Asigna por 7 reglas: `iedb` 1.898.113, `estudio_curado` 83.332, `tipaje_donante` 29.156, y el resto menores. **Esta es la entrada vigente de los fragmentos.** |
| `parent_proteins_20261127/` | 31 M | Las 33.037 proteínas madre de UniProt, cobertura 100 %. Lee de `_clean`. |
| `secondary_structure_20261125/` | 39 M | Q3 (C/H/E) por proteína completa, 99,41 % de cobertura. Reutilizable tal cual. |
| `fragments_w25_deslizante_20261201_final2/` | 420 M | Ventanas de 25 aa, paso 1, una fila por ventana. |
| `splits_w25_deslizante_20261201_final2/` | 151 M | TRAIN/VAL/TEST por componente conexa proteína–fragmento. |
| `fragments_w25_deslizante_20261202_alelo/` | 511 M | Los fragmentos **expandidos a una fila por (ventana, alelo)**. |
| `splits_w25_alelo_20261202_justo/` | 164 M | La partición de esa tabla. |
| `training_table_w25_alelo_20261202_justo/` | 297 M | **La tabla que lee el entrenamiento.** |
| `scalers_w25_alelo_20261202/` | 259 K | Estandarización, ajustada solo en TRAIN. |

## Embeddings: 19 TB, y por qué son tres carpetas y no una

332.389.002 secuencias únicas repartidas en tres almacenes. La fusión en uno
solo (16,10 TiB) **se abandonó**: a ~60 MB/s efectivos del raidz1 salía a unos
5 días y no cabía en el espacio libre. En su lugar se **indexa en el sitio**.

| Carpeta | Tam | Aporta | Chunks sin usar |
|---|---:|---:|---:|
| `embeddings_prott5_w25_deslizante_repo_20261127/` | 14 T | 226.011.315 | **0** |
| `embeddings_prott5_w25_faltantes_20261202/` | 4,4 T | 90.674.436 | **0** |
| `embeddings_prott5_w25_deslizante_20261202/` | 780 G | 15.703.251 | **0** |
| `embeddings_prott5_w25_alelo_20261202_consolidado/` | 4,2 G | El **inventario** (`sequences.txt`, `faltantes.txt`), insumo del índice. No contiene vectores. |
| `embeddings_index_w25_alelo_20261202/` | 1,4 G | **El índice**: `pos.npy` + `store.npy`. Localizó el 100 % en 11,3 min. |

**Los tres almacenes son necesarios: 0 chunks sin usar en cada uno, 0 TiB
liberables.** No borrar ninguno; no mover ninguno.

## Brazos y archivo

| Carpeta | Tam | Qué es |
|---|---:|---|
| `augmented_w25/` | 3,2 G | Aumento BLOSUM62, método `repo` (una variante por posición, sustituto determinista de mayor score), **solo sobre TRAIN** (§0.21). Brazo pendiente de medir; el entrenamiento del 8–9 dic corrió **sin** él. Se llamaba `augmented_w25_alelo_20261202_justo_repo` y se renombró el 9 dic: **el brazo del método `wert` no se va a hacer por ahora**, así que el sufijo del método sobraba. Sus manifiestos siguen declarando la ruta vieja. |
| `claude_md_backups/` | 205 K | **Copia única de `CLAUDE.md`,** `CLAUDE_historico_completo.md`. Existe porque `CLAUDE.md` está en `.gitignore` desde `835598c` y **nunca ha estado versionado**, así que una edición grande sería irreversible sin respaldo. Son 2.785 líneas: el documento vigente tal cual, y detrás, como anexo, las **79 secciones** que la poda del 27 nov (§0.22.3) eliminó — la verificación de datos IEDB mientras estaba abierta, el diario de la parada del MLP y la reconstrucción de conversaciones de las antiguas §1 a §21 —, con los cuatro hashes de commit que el `filter-branch` del 27 nov dejó muertos reapuntados a los vigentes. Sustituye a las dos copias del 27 nov (`antes_de_podar` y `antes_de_rehashear`), **borradas el 9 dic 2026**: la segunda difería del documento vigente en 29 líneas y no aportaba nada único. |
| `used_data/` | 31 G | Archivos verificados con SHA-256 y `verification.json`. `data_uniref50.tar.zst` **25 G**, de la línea UniRef, **cerrada** (su script y su test se retiraron el 27 nov). `data_intermediate.tar.zst` 4,8 G, `contradiction_sources/` 1,1 G, dos crudos de IEDB ~200 M. |

## Espacio: mirar `/data/nap`, no `/data`

Son **datasets ZFS distintos**. `df -h /data` muestra el padre (219 G, 2 %) y
oculta el uso real. El trabajo está en `/data/nap`: **19,2 T de 36 T, 54 %, con
16,6 T libres.** `zfs list` los muestra los tres de golpe, incluido
`data/tomomd`, que no se toca (CLAUDE.md §0.0.1).

## Rutas citadas en manifiestos que ya no existen

No rompen nada activo, pero conviene saberlo al leer un manifiesto:

- `data/data_raw_full_20261201_clean_rescatado` — eslabón intermedio del rescate
  de alelo del 1 dic, borrado después. Lo cita `clean_final/manifest_asignacion.json`.
- `data/fragments_w25_centrado_20261201_final2` — el brazo centrado, descartado
  cuando se comprobó que la deslizante lo contiene al 100 %.
- `data/data_raw_full_20261126_clean` — el export filtrado intermedio,
  **borrado el 9 dic 2026** por decisión de Laura: se conservan el crudo y
  `clean_final`, que es lo que consumen los pasos siguientes. Lo cita
  `parent_proteins_20261127/manifest.json`. Se regenera desde el crudo, pero
  volver de ahí a `clean_final` exige rehacer también el rescate de alelo,
  cuyo eslabón `clean_rescatado` ya no existe.
- `data/augmented_w25_alelo_20261202_justo_repo` — **renombrado a
  `augmented_w25`** el 9 dic. Lo cita su propio `manifest.json` en cada fila
  de `salida`, y el `manifest_inventario.json` del almacén consolidado.

# Experimentos sobre D1 — informes originales

Los once informes de los experimentos de D1, unidos el 15 de diciembre de 2026
tal como se escribieron. Las métricas citables están en
[`reports/RESULTADOS_ARCHIVO_20261209.md`](../RESULTADOS_ARCHIVO_20261209.md) y
el diagnóstico en [la auditoría consolidada](../auditoria_consolidada.md).

**La línea está cerrada.** D1 era la cadena histórica sobre `data_input_nn` con
vectores promediados; los seis primeros informes documentan la preparación del
aumento BLOSUM62 materializado a disco y los cinco últimos las líneas base de LR
y MLP, la ablación por modalidad y la partición por componentes de proteína. Lo
que se conserva de todo ello es la conclusión: el nivel 0,66–0,68 era
generalización real, y alrededor del 75 % de la ventaja aparente del MLP sobre
el modelo lineal era fuga.

Queda al lado el único artefacto de datos que sobrevivió,
[`d1_blosum_integrity_manifest.jsonl`](d1_blosum_integrity_manifest.jsonl), con
los hashes de los ficheros que el informe de integridad verificó.

1. [NAP-CNB · Inventario de artefactos BLOSUM62 existentes](#1-nap-cnb--inventario-de-artefactos-blosum62-existentes) — `d1_blosum_existing_inventory.md`
2. [NAP-CNB · Recuperación del inventario histórico BLOSUM62](#2-nap-cnb--recuperación-del-inventario-histórico-blosum62) — `d1_blosum_historical_recovery.md`
3. [NAP-CNB · Integridad y procedencia de los artefactos históricos BLOSUM62](#3-nap-cnb--integridad-y-procedencia-de-los-artefactos-históricos-blosum62) — `d1_blosum_artifact_provenance.md`
4. [NAP-CNB · Organización de artefactos históricos BLOSUM62](#4-nap-cnb--organización-de-artefactos-históricos-blosum62) — `d1_blosum_data_organization.md`
5. [NAP-CNB · Verificación de integridad física BLOSUM62](#5-nap-cnb--verificación-de-integridad-física-blosum62) — `d1_blosum_integrity_verification.md`
6. [NAP-CNB · Preparación estadística y de metadatos BLOSUM62](#6-nap-cnb--preparación-estadística-y-de-metadatos-blosum62) — `d1_blosum_preparation.md`
7. [NAP-CNB · Baseline LR original D1](#7-nap-cnb--baseline-lr-original-d1) — `d1_lr_original_baseline.md`
8. [NAP-CNB · E3 · LR con aumento BLOSUM62](#8-nap-cnb--e3--lr-con-aumento-blosum62) — `d1_lr_blosum_baseline.md`
9. [NAP-CNB · Baseline MLP original D1](#9-nap-cnb--baseline-mlp-original-d1) — `d1_mlp_original_baseline.md`
10. [NAP-CNB · Ablación por modalidad sobre D1](#10-nap-cnb--ablación-por-modalidad-sobre-d1) — `d1_mlp_ablation.md`
11. [NAP-CNB · Partición por componentes de proteína sobre D1](#11-nap-cnb--partición-por-componentes-de-proteína-sobre-d1) — `d1_protein_split.md`

---

## 1. NAP-CNB · Inventario de artefactos BLOSUM62 existentes

El corpus histórico tiene archivos de secuencias y metadatos, representaciones por modalidad y una vista concatenada. El manifiesto de reordenamiento registra **1.449.852.950 filas históricas** agrupadas en **55.763.575 grupos** según la auditoría previa. Las filas mezclan originales y derivados. La cobertura por secuencia única, la correspondencia entre revisiones y la cobertura de variantes respecto a D1 permanecen indeterminadas.

### Presencia física y cobertura documental

Los tamaños son aparentes y se expresan en unidades decimales. Los recuentos de archivos y la presencia de recibos se comprobaron en los árboles completos. Las cifras de filas y grupos proceden de los manifiestos y auditorías indicados. Cada vista histórica se cuenta por separado y sus filas pueden representar el mismo corpus.

| Conjunto y ruta | Formato y tamaño observado | Registros o claves documentados | Representación y evidencia |
|---|---|---|---|
| Intermedios históricos, `data/used_data/data_intermediate.tar.zst` | TAR.ZST de 5,078 GB, con SHA-256 y recibo `data_intermediate.verification.json` | El recibo histórico verifica la copia del árbol. El recuento de filas únicas queda indeterminado | El listado del TAR confirmó once miembros CSV de clasificación BLOSUM62. Los CSV históricos documentan la relación original–derivado y la procedencia familiar. El archivo no constituye un almacén de vectores. |
| Familias, `data/data_input_nn/*/*/*/*_blosum_ProtT5_chunks/` | 14.503 NPY.ZST, 3,589 TB de vectores. 14.503 CSV.ZST de metadatos, 3,219 GB. Once índices maestros comprimidos, 2,033 GB | 1.449.852.950 filas mixtas documentadas. Cardinalidad de primarias derivadas únicas sin certificar | ProtT5 histórico de 1.024 float32 por fila según la inspección previa. Existe recibo para cada bloque. La identidad y la revisión del embedding por variante siguen sin certificar para D1. |
| SecondaryBERT histórico, `data/data_input_nn/*/*/*/*_SecondaryBERT_by_group/chunks/` | 551 NPY.ZST, 131,317 GB de vectores | 55.763.575 filas de grupo documentadas | 768 float32 por entrada estructural según la inspección previa. Recibo para los 551 bloques. La representación se almacena por grupo y no acredita una estructura medida por variante. |
| Reordenado, `data/data_input_nn_shuffled/` | 14.499 NPY.ZST, 3,868 TB de vectores. Índice maestro comprimido de 26,081 GB y manifiesto comprimido presente | 1.449.852.950 filas mixtas documentadas | En esta vista los bloques corresponden a la modalidad primaria. El manifiesto histórico declara referencias a SecondaryBERT en otro almacén. Los 14.499 bloques tienen recibo. |
| Concatenado, `data/data_input_nn_shuffled_concatenate/` | 14.499 NPY directos, 10,393 TB de vectores. Manifiesto JSON, metadatos y recibos presentes | 1.449.852.950 filas mixtas declaradas en el manifiesto local | 1.792 float32 según contrato y cabeceras muestreadas en la inspección previa. Los 14.499 archivos tienen recibo. La completitud a nivel de bloque histórico no certifica correspondencia individual con D1. |
| Índice SecondaryBERT certificado, `results/nap_cnb_v2_secondarybert/index.sqlite` | SQLite de 416.288.768 bytes con referencias externas | 1.847.436 claves C/H/E de la selección original | Cobertura certificada para estructuras originales. La certificación tiene ese mismo alcance cuando se cita como evidencia. |

El manifiesto local del reordenamiento enumera once índices maestros familiares en CSV plano. Las once rutas planas están ausentes y las once copias `.zst` están presentes. Los índices de dirección y los CSV por bloque son artefactos distintos. Los identificadores de grupo se interpretan dentro de su fuente histórica. La presencia de un recibo junto a un archivo acredita que el recibo está disponible. Las comprobaciones de payload y cabeceras citadas pertenecen a las auditorías previas.

### Cobertura por fila y límites

| Categoría | Evidencia disponible |
|---|---|
| Registros aumentados encontrados | Se confirmó presencia de archivos históricos con metadatos de secuencia. El total mixto incluye originales. No hay un recuento certificado separado de derivados únicos. |
| Representación completa | La vista concatenada histórica declara ambas modalidades para el corpus mixto. La inspección previa confirmó el ancho combinado en sus bloques de muestra. La cantidad de variantes individuales con correspondencia certificada para D1 es indeterminada. |
| Representación parcial | Hay almacenes separados de ProtT5 por fila y SecondaryBERT por grupo. La presencia de estas modalidades por separado no cuantifica cuántas variantes tienen exactamente una de ellas. |
| Sin representación identificable | No hay un total certificado. Un registro sin enlace demostrado no implica que falte el archivo o el vector. |
| Correspondencia no verificada | Quedan indeterminados la correspondencia por variante con los originales certificados, la unicidad a escala del corpus y la versión de los embeddings históricos por lote. |
| Inventario aumentado certificado | La búsqueda de archivos y manifiestos no localizó una entrega D2 certificada. D1 y su catálogo corresponden a originales. |

El cotejo de esta fase se limitó a inventario físico y evidencia publicada. No se construyó un cruce de secuencias derivadas con embeddings ni un listado por variante de representaciones faltantes. Ese cruce prepararía un corpus de proteínas mutadas para el entrenamiento del predictor de epítopos y queda fuera del alcance de esta revisión. Los recuentos coincidentes se trataron como evidencia de cardinalidad, nunca como prueba de identidad.

- [Auditoría histórica y estado de D2](../../docs/PIPELINE.md)
- [Inspección previa de cabeceras, direcciones y recibos](../../docs/PIPELINE.md)
- [Manifiesto histórico de reordenamiento](../../data/data_input_nn_shuffled_concatenate/reorder_manifest.json)
- [Certificación del índice SecondaryBERT](../../results/nap_cnb_v2_secondarybert/secondarybert_report.md)

---

## 2. NAP-CNB · Recuperación del inventario histórico BLOSUM62

**Fecha** 23 de noviembre de 2026 (UTC).

Se leyeron los once CSV del archivo histórico y se contaron **1.449.852.950 registros**, de los cuales **1.394.089.375** tienen `blosum_seq` distinto de `original_seq`. Otros **55.763.575** contienen la misma secuencia en ambas columnas. Estos son recuentos de filas, con posible repetición de secuencias. [Inventario estructurado](../../results/nap_cnb_v2_blosum_preparation/recovery/inventory.json)

### Registros y representaciones por familia

En las columnas de embeddings se indica **bloques documentados / bloques con SHA-256 expandido pendiente**. SecondaryBERT se cuenta por grupo. Los bloques concatenados pertenecen a una vista mixta.

| Familia | Filas CSV | Fila original | Fila aumentada | ProtT5 | SecondaryBERT | Concatenado |
|---|---:|---:|---:|---:|---:|---|
| HLA-A | 265.581.108 | 10.214.658 | 255.366.450 | 2.656 / 2.653 | 100 / 97 | Mixto |
| HLA-B | 276.639.038 | 10.639.963 | 265.999.075 | 2.767 / 2.765 | 104 / 102 | Mixto |
| HLA-C | 202.499.934 | 7.788.459 | 194.711.475 | 2.025 / 2.023 | 77 / 75 | Mixto |
| HLA-DP | 130.710.450 | 5.027.325 | 125.683.125 | 1.308 / 1.306 | 50 / 48 | Mixto |
| HLA-DQ | 62.125.466 | 2.389.441 | 59.736.025 | 622 / 620 | 24 / 22 | Mixto |
| HLA-DR | 197.293.902 | 7.588.227 | 189.705.675 | 1.973 / 1.971 | 75 / 73 | Mixto |
| H2-D | 110.365.892 | 4.244.842 | 106.121.050 | 1.104 / 1.102 | 42 / 40 | Mixto |
| H2-K | 156.593.450 | 6.022.825 | 150.570.625 | 1.566 / 1.564 | 59 / 57 | Mixto |
| H2-L | 115.648 | 4.448 | 111.200 | 2 / 1 | 1 / 0 | Mixto |
| H2-IA | 46.559.006 | 1.790.731 | 44.768.275 | 466 / 464 | 18 / 16 | Mixto |
| H2-IE | 1.369.056 | 52.656 | 1.316.400 | 14 / 12 | 1 / 0 | Mixto |

Las filas del CSV coinciden por familia con las cifras declaradas de ProtT5 y suman 1.449.852.950 en cada vista. La coincidencia acredita cardinalidad agregada. Sigue sin acreditarse la correspondencia por registro entre los CSV y los embeddings.

### Miembros del TAR y esquema

- **HLA-A** · `data_intermediate/human/mhc-I/HLA-A/classification_human_mhc-I_HLA-A_blosum.csv`
- **HLA-B** · `data_intermediate/human/mhc-I/HLA-B/classification_human_mhc-I_HLA-B_blosum.csv`
- **HLA-C** · `data_intermediate/human/mhc-I/HLA-C/classification_human_mhc-I_HLA-C_blosum.csv`
- **HLA-DP** · `data_intermediate/human/mhc-II/HLA-DP/classification_human_mhc-II_HLA-DP_blosum.csv`
- **HLA-DQ** · `data_intermediate/human/mhc-II/HLA-DQ/classification_human_mhc-II_HLA-DQ_blosum.csv`
- **HLA-DR** · `data_intermediate/human/mhc-II/HLA-DR/classification_human_mhc-II_HLA-DR_blosum.csv`
- **H2-D** · `data_intermediate/mouse/mhc-I/H2-D/classification_mouse_mhc-I_H2-D_blosum.csv`
- **H2-K** · `data_intermediate/mouse/mhc-I/H2-K/classification_mouse_mhc-I_H2-K_blosum.csv`
- **H2-L** · `data_intermediate/mouse/mhc-I/H2-L/classification_mouse_mhc-I_H2-L_blosum.csv`
- **H2-IA** · `data_intermediate/mouse/mhc-II/H2-IA/classification_mouse_mhc-II_H2-IA_blosum.csv`
- **H2-IE** · `data_intermediate/mouse/mhc-II/H2-IE/classification_mouse_mhc-II_H2-IE_blosum.csv`

Los once CSV comparten el esquema `protein_group_id`, `group_id`, `original_seq`, `blosum_seq`, `contains_epitope`, `selected_epitope`, `epitope_pos_score`. `group_id` identifica localmente el grupo de la fila original. `protein_group_id` identifica el grupo de procedencia de proteína dentro de la fuente histórica. La combinación con el miembro del TAR o su ID de fuente delimita el ámbito de los identificadores. Los campos de etiqueta y puntuación son históricos. El archivo de clasificación por familia aporta el contexto de procedencia. La revisión contó **0** filas con alguna secuencia vacía y **0** con algún identificador local vacío. El recuento de variantes distintas y la revisión exacta de la ejecución de aumento quedan indeterminados. [Procedencia histórica](d1_blosum_artifact_provenance.md)

Se procesaron los miembros seleccionados con GNU tar y Zstandard en streaming, con prioridad baja de CPU y E/S. Se cotejaron **110.052.645.616 bytes** de miembros CSV con los tamaños de sus entradas TAR. Se recorrió el contenedor comprimido de **5.078.332.109 bytes** en 2 min 41 s y se conservaron solo los agregados. El SHA-256 del TAR procede de la revisión anterior. Los miembros carecen de huellas independientes localizadas.

### Disponibilidad y pendientes

- **Secuencia aumentada documentada.** La secuencia original y la columna BLOSUM62 están presentes y son distintas según la regla de recuento. Los datos pueden volver a consultarse por nombre interno del TAR.
- **ProtT5 documentado.** Los 14.503 bloques familiares de 1.024 float32 tienen rutas, índices de origen y recibos. La revisión de hashes conserva 14.481 comprobaciones de contenido expandido pendientes en este conjunto.
- **SecondaryBERT documentado.** Los 551 bloques canónicos de 768 float32 registran 55.763.575 entradas de grupo declaradas. Quedan 530 hashes de contenido expandido pendientes. Los manifiestos y recibos identifican las copias comprimidas.
- **Concatenado documentado.** Los 14.499 NPY de 1.792 float32 están disponibles como vista mixta. Quedan 14.493 huellas pendientes. Su reparto por familia y su correspondencia por variante siguen sin acreditarse.
- **Componente físicamente ausente.** Faltan las rutas planas de los once índices maestros familiares y de las 1.128 dependencias comunes de la concatenación. Se conservan las copias comprimidas y sus recibos. El árbol concatenado carece de copias locales de los índices mixtos de dirección y split. Estos se conservan comprimidos en el reordenado. Quedan pendientes los hashes de contenido expandido de diez índices maestros familiares.
- **Correspondencia no acreditada.** La cantidad de registros con una representación ausente es indeterminada. La evidencia identifica los componentes a nivel de archivo. La disponibilidad por registro depende de una correspondencia individual que estos recuentos y metadatos dejan abierta. [Manifiesto de integridad](d1_blosum_integrity_manifest.jsonl) · [Catálogo de rutas](d1_blosum_data_organization.md)

### Conclusión

Los once CSV, los dos almacenes históricos por modalidad, el concatenado mixto y sus catálogos se pueden consultar y reutilizar como artefactos históricos sin nuevos cálculos. Queda acreditada la presencia de las filas BLOSUM62 en los CSV y la disponibilidad de las representaciones a nivel de archivo. La disponibilidad por variante, la integridad completa de los bloques pendientes y la correspondencia con D1 permanecen sin acreditar.

---

## 3. NAP-CNB · Integridad y procedencia de los artefactos históricos BLOSUM62

**Fecha de revisión** 23 de noviembre de 2026 (UTC).

Se partió del inventario existente y de sus rutas. La revisión cotejó archivos de control, recibos, referencias y cabeceras. La lectura completa de payloads se acotó al TAR de intermedios, a archivos de control pequeños y a una muestra dirigida de bloques e índices. Las cifras de filas históricas describen una mezcla de originales y derivados. [Inventario de partida](d1_blosum_existing_inventory.md)

### 1. Artefactos examinados

Las rutas de la tabla son relativas al repositorio. Las rutas absolutas de los recibos apuntan al mismo árbol bajo `/data/nap/lperez_nn`. Los tamaños en GB y TB son decimales.

| Identificador y ruta | Formato, dimensiones, tamaño y registros | Origen y generación documentados |
|---|---|---|
| Intermedios, `data/used_data/data_intermediate.tar.zst` | TAR.ZST de 5.078.332.109 B. El inventario localizó once CSV BLOSUM62. Cardinalidad de filas por CSV y unicidad sin certificar. SHA-256 del TAR en el lateral `.sha256` y el recibo `.verification.json`. | Copia archivada de `data/data_intermediate`, comparada con GNU tar el 10-11-2026. La auditoría sitúa el historial del generador BLOSUM62 desde `9731ea3`. El recibo certifica la operación de archivo y carece de revisión ejecutada, semilla y dependencias por CSV. |
| ProtT5 familiar, `data/data_input_nn/{especie}/{clase}/{familia}/*_blosum_ProtT5_chunks/chunk_*_X.npy.zst` | 14.503 NPY.ZST, ~3,589 TB, 1.024 float32 por fila según contrato histórico. 1.449.852.950 filas declaradas. Hay CSV.ZST por bloque (~3,219 GB) y recibos `.archive.json` con dos SHA-256, bytes y firma original. | Once fuentes de clasificación BLOSUM62. Se documenta `Rostlab/prot_t5_xl_half_uniref50-enc`. La revisión exacta, el tokenizador y la ejecución por lote quedan sin acreditar. |
| Índices maestros familiares, `master_index.csv.zst` en cada directorio ProtT5 anterior | Once CSV.ZST, ~2,033 GB según el inventario, con recibos de ambas huellas. Cinco columnas en las once cabeceras: `chunk_id,row_idx_in_chunk,y,protein_group_id,group_id`. Los recuentos por familia se publicaron en la auditoría de fuentes. | El manifiesto de reordenamiento identifica el CSV plano de cada familia por `source.id`. Cada índice conserva direcciones dentro de su propia familia. |
| SecondaryBERT familiar, `data/data_input_nn/{especie}/{clase}/{familia}/*_SecondaryBERT_by_group/` | 551 NPY.ZST canónicos `chunks/chunk_*_X_ss.npy.zst`, ~131,317 GB, 768 float32 por entrada, 55.763.575 entradas de grupo declaradas. Manifiestos CSV, configuración JSON, índices y arrays de IDs archivados con dos huellas por recibo. | Once fuentes familiares con `config_version=2` y bloques de hasta 102.400 grupos, `model/secondary_bert`, tokens C/H/E y pooling documentados. La huella de configuración y metadatos de pesos registrada es `7714351fc71dd4c3b929d9835d00bdb7d4869e982b9fb32054e4bf9c3846b72d`. La auditoría certificada posterior excluye `chunks_pooled`. |
| Vista reordenada, `data/data_input_nn_shuffled/` | Bajo `mixed/classification_mixed_ProtT5_chunks/`, 14.499 NPY.ZST de 1.024 float32, ~3,868 TB, arrays de metadatos por bloque y `master_index.csv.zst` de 26.080.827.296 B. Manifiesto con 1.449.852.950 filas, 100.000 por bloque nominal y 52.950 en el último. | `reorder_manifest.json.zst` identifica once índices maestros y once almacenes SecondaryBERT, con offsets de grupo, semilla 42 y 1.024 buckets. Archivo por fichero `verified_zstd_v1` y marcador `verified_zstd_tree_v1` fechado el 14-11-2026 por mtime. El marcador cuenta solo los archivos comprimidos en su ejecución. |
| Vista concatenada, `data/data_input_nn_shuffled_concatenate/` | Bajo `mixed/classification_mixed_ProtT5_chunks/`, 14.499 NPY directos, 1.792 float32, ~10,393 TB y 1.449.852.950 filas declaradas. Recibos `chunk_*_X.json`, arrays `chunk_metadata/*_{y,group_id,split_id}.npy`, `feature_layout.json` y copia de `reorder_manifest.json`. | Formato `primary_secondary_float32_v1`, `normalized=false`, `complete=true`. El layout apunta al árbol reordenado. Los recibos observados van del 10 al 13-11-2026 por mtime de los extremos. |
| Índice SecondaryBERT certificado, `results/nap_cnb_v2_secondarybert/index.sqlite` | SQLite de 416.288.768 B, con 551 rutas de shard. El informe certificado declara 1.847.436 claves C/H/E exactas para 49.123.503 ventanas originales. Usa digests de clave y, para vectores nuevos, de clave más vector. | Fase 3C cerrada el 20-11-2026. Combina referencias a bloques históricos con vectores del piloto y de la ejecución final. Su certificación se ciñe a la selección original. |

Las rutas familiares se identifican de forma unívoca por el siguiente ID del manifiesto y por el directorio indicado en la tabla anterior. Las filas de ProtT5 provienen de la auditoría de fuentes. Los grupos proceden de los intervalos SecondaryBERT.

| ID y familia | ProtT5, bloques / filas declaradas | Índice familiar, bytes comprimidos / planos | SecondaryBERT, bloques / grupos |
|---|---:|---:|---:|
| 0 · HLA-A | 2.656 / 265.581.108 | 382.265.020 / 6.822.216.988 | 100 / 10.214.658 |
| 1 · HLA-B | 2.767 / 276.639.038 | 400.186.530 / 7.128.633.822 | 104 / 10.639.963 |
| 2 · HLA-C | 2.025 / 202.499.934 | 284.309.256 / 5.117.133.274 | 77 / 7.788.459 |
| 3 · HLA-DP | 1.308 / 130.710.450 | 180.482.463 / 3.224.143.594 | 50 / 5.027.325 |
| 4 · HLA-DQ | 622 / 62.125.466 | 83.577.271 / 1.487.472.422 | 24 / 2.389.441 |
| 5 · HLA-DR | 1.973 / 197.293.902 | 274.432.458 / 4.950.076.800 | 75 / 7.588.227 |
| 6 · H2-D | 1.104 / 110.365.892 | 149.664.937 / 2.691.863.710 | 42 / 4.244.842 |
| 7 · H2-K | 1.566 / 156.593.450 | 215.759.547 / 3.886.794.274 | 59 / 6.022.825 |
| 8 · H2-L | 2 / 115.648 | 95.080 / 1.915.068 | 1 / 4.448 |
| 9 · H2-IA | 466 / 46.559.006 | 61.354.106 / 1.098.329.122 | 18 / 1.790.731 |
| 10 · H2-IE | 14 / 1.369.056 | 1.227.663 / 25.758.466 | 1 / 52.656 |

Los valores `source_signature` del archivo Zstandard contienen dispositivo, inodo, tamaño y mtime en nanosegundos del original. Las firmas de entrada de concatenación registran ruta, tamaño y mtime, o un SHA-256 de la lista serializada de esas ternas. El segundo mecanismo fija la lista de metadatos y tiene un alcance distinto del SHA-256 del payload. Los mtimes indican una generación observada en el filesystem. En el primer bloque de HLA-A los mtimes originales observados fueron 09-06-2026 para ProtT5 y 28-09-2026 para SecondaryBERT. En el primer bloque reordenado fue 29-10-2026 y en el manifiesto de reordenamiento, 07-11-2026. Las etiquetas de formato especifican el contrato de almacenamiento. Fuentes históricas (`../../results/nap_cnb_v2_embedding_audit/embedding_sources.tsv`, artefacto retirado) · [Archivador](../../data_pipeline/scripts/data_archiving/archive_inputs.py) · [Concatenación](../../data_pipeline/scripts/embedding_concatenation/concatenate_primary_secondary.py) · [Auditoría BLOSUM62](../../docs/PIPELINE.md)

### 2. Criterios de clasificación

Las categorías de integridad física y procedencia se aplican por separado. La clasificación indica el alcance concreto de la comprobación.

| Categoría | Criterio |
|---|---|
| Integridad física verificada | Se releyó el archivo completo y se reprodujo la huella esperada, o se verificó la estructura interna cuando se indica expresamente ese alcance, como en SQLite. Para Zstandard, se especifica si se verificaron los bytes archivados y los descomprimidos. |
| Integridad documentada, pendiente de verificación | Existe recibo, manifiesto o validación anterior. Puede haber comprobaciones actuales de presencia, tamaños, cabeceras y sintaxis. Sigue pendiente reproducir la comprobación del contenido completo para ese archivo. |
| Procedencia parcialmente documentada | Hay fuentes identificadas, configuración o firmas de entrada, con eslabones históricos todavía sin fijar mediante huellas de contenido y versiones ejecutadas. |
| Procedencia no acreditada | La evidencia disponible es insuficiente para demostrar una correspondencia concreta, por ejemplo, variante–embedding o una equivalencia de revisiones. |
| Archivo ausente | La ruta literal carece del archivo esperado. Se indica si hay representación comprimida o si el árbol de origen quedó vacío tras el archivo. |

### 3. Garantías verificadas

- El TAR de intermedios coincide con los 5.078.332.109 B del recibo y con el SHA-256 de ambos registros, `17d7dfe210c1f6a10454a7d5747c5d2d36ed0778f5865c1c222a0ff657b879fe`. La comprobación releyó el TAR comprimido.
- El manifiesto de reordenamiento reproduce ambas huellas de su recibo. Su flujo descomprimido coincide byte a byte con la copia local de la vista concatenada. El layout resuelve el árbol reordenado y coincide con el manifiesto en número de bloques y filas.
- Los archivos de control SecondaryBERT se cotejaron en ambos flujos, con los SHA-256 del comprimido y del contenido expandido. Se incluyeron once configuraciones, once manifiestos familiares y el manifiesto mezclado.
- Las once cabeceras de los índices maestros familiares comparten el esquema de cinco columnas. Se releyó completo el índice de H2-L, el menor por bytes comprimidos. Coincidieron ambos SHA-256 y los 1.915.068 B descomprimidos. Se contaron 115.648 líneas de datos tras la cabecera.
- Reprodujeron ambas huellas el CSV de metadatos de ProtT5 HLA-A `000000` (3.875.658 B expandidos), el índice de IDs SecondaryBERT mezclado (55.763.575 enteros int64, 446.108.728 B expandidos) y el array `group_id` de SecondaryBERT HLA-A `000000` (102.400 enteros int64, 819.328 B expandidos).
- Los seis arrays concatenados `y`, `group_id` y `split_id` de los bloques `000000` y `014498` reproducen las huellas originales registradas en los recibos de archivo de la vista reordenada.
- Para el bloque `000000` de ProtT5 HLA-A, SecondaryBERT HLA-A y ProtT5 reordenado se verificaron ambos SHA-256, los tamaños descomprimidos y las cabeceras NPY. Las formas observadas fueron 100.000 × 1.024, 102.400 × 768 y 100.000 × 1.024, respectivamente, en float32. Los NPY concatenados `000000` y `014498` también reproducen el SHA-256 de su recibo, con 716.800.128 B y 379.545.728 B.
- SQLite devolvió `ok` en `PRAGMA quick_check` en modo de solo lectura e inmutable. Las 551 rutas planas del catálogo tienen copia `.zst` y recibo, comprobados por existencia. La comprobación de SQLite cubre su estructura interna y la resolución de rutas comprimidas.
- Los once manifiestos SecondaryBERT familiares concatenados por número acumulado de filas reproducen las 551 rutas y los intervalos del manifiesto mezclado. Los intervalos cubren 55.763.575 posiciones sin huecos. Los `group_id_offset` del manifiesto de reordenamiento se aplican a identificadores de grupo, mientras que los límites `start` y `end` se refieren a posiciones de almacenamiento.
- Se reconstruyeron 1.128 ternas de dependencias de la concatenación a partir de los recibos de archivo. Incluyen el índice maestro mixto, el índice y el manifiesto SecondaryBERT mezclados, los vectores canónicos, el manifiesto de reordenamiento y los índices, manifiestos e IDs de grupo familiares que enumera el procedimiento. El SHA-256 de las ternas serializadas es `0cfa8281af79228fc1d0b0f39b63014e58b3b1b788e4963a6a464892e458f99e`. Coincide con las 150 listas explícitas de los recibos `000000`–`000149`. También coincide con las 14.349 firmas compactas restantes. Se trata de coherencia de metadatos entre generaciones de recibo.

- Los 14.499 NPY concatenados tienen cabecera NPY 1.0, float32 little-endian, orden C y 1.792 columnas. Los tamaños suman 10.392.547.801.472 B y las cabeceras suman 1.449.852.950 filas. Se cotejaron tamaño y filas de salida, sintaxis del SHA-256 y firma primaria de los 14.499 recibos. Están presentes los tres arrays auxiliares de cada bloque.
- Coinciden los tamaños comprimidos de los 14.503 bloques ProtT5 familiares, sus 14.503 CSV por bloque, los once índices familiares, los 551 bloques SecondaryBERT canónicos y los 14.499 bloques reordenados con sus recibos. Los tamaños originales declarados para las matrices, descontando 128 B de cabecera según el esquema observado, son compatibles con 1.449.852.950 filas en cada vista primaria y 55.763.575 en SecondaryBERT. Para los archivos comprimidos fuera de la muestra, esta comprobación se basa en los tamaños declarados en los recibos.

### 4. Garantías respaldadas por documentación

- El recibo y el log del 10-11-2026 registran que `GNU tar --compare` cotejó contenido y metadatos del árbol de intermedios antes de retirar el original. La igualdad actual del TAR con su SHA-256 conserva esa copia documentada. Faltan huellas independientes de cada CSV y un acta de ejecución que vincule su generación a entradas y versiones concretas. [Recibo del TAR](../../data/used_data/data_intermediate.verification.json) · [Log de archivo](../../data/used_data/archive_20261110.log)
- El archivador `verified_zstd_v1` registra la huella del fichero original y la de la copia comprimida, comprueba la copia descomprimida y protege la operación con firmas de estado. El recibo registra ese procedimiento para los archivos cuyo contenido queda por verificar en esta revisión. [Implementación del archivador](../../data_pipeline/scripts/data_archiving/archive_inputs.py)
- La fase 3C documenta una auditoría previa de los 551 bloques SecondaryBERT canónicos y comprobaciones numéricas sobre 264 claves C/H/E exactas de once bloques. Esa evidencia se refiere a la modalidad y a sus claves de entrada. La huella histórica de configuración usa metadatos de pesos. El SHA-256 posterior de los pesos locales y la identidad numérica de la muestra tienen alcances propios. [Informe certificado de SecondaryBERT](../../results/nap_cnb_v2_secondarybert/secondarybert_report.md)
- Las cifras de 1.449.852.950 filas y 55.763.575 grupos se cotejaron como cardinalidades declaradas. La proporción de 26 filas por grupo es compatible con el procedimiento nominal de aumento. La uniformidad efectiva y la unicidad quedan indeterminadas. [Auditoría de aumento](../../docs/PIPELINE.md)

### 5. Discrepancias y archivos ausentes

- Faltan las once rutas familiares `master_index.csv` que declara el manifiesto. En su mismo directorio se conservan las once copias `master_index.csv.zst` y sus recibos. Los identificadores de fuente son 0 HLA-A, 1 HLA-B, 2 HLA-C, 3 HLA-DP, 4 HLA-DQ, 5 HLA-DR, 6 H2-D, 7 H2-K, 8 H2-L, 9 H2-IA y 10 H2-IE.
- Los 551 shards NPY históricos referenciados por SQLite faltan en la ruta plana. Están disponibles las 551 copias comprimidas y los recibos. Los manifiestos SecondaryBERT conservan rutas previas al archivo para vectores y arrays de IDs. Las 1.128 dependencias de la firma común de concatenación faltan en su ruta plana. Cada una tiene copia comprimida con tamaño coincidente con el recibo. Los 551 shards citados están incluidos en ese conjunto de dependencias.
- `data/data_intermediate/` existe como directorio vacío. El árbol de origen del TAR está ausente en forma expandida. El log documenta su retirada después de la comparación. Los once `source_csv` de la configuración SecondaryBERT apuntan a CSV `*_ss.csv` de ese árbol, ausentes como archivos planos. Su presencia individual en el TAR queda sin revalidar. El directorio del modelo que indican esas configuraciones está presente.
- El README de concatenación anuncia copia de índices CSV. En el árbol concatenado actual faltan `master_index.csv` y `master_split.csv`, también en su forma `.zst`. Ambos se conservan comprimidos en el árbol reordenado. Los tamaños comprimidos coinciden con sus recibos. El índice de split ocupa 26.558.892.102 B. Las cabeceras conservan las direcciones `source_dataset_id,source_chunk_id,source_row_idx_in_chunk,source_group_id`. El índice de split añade `split_id`. Esta diferencia reduce la autonomía de la copia concatenada para consultar direcciones y splits históricos. [README histórico](../../data/data_input_nn_shuffled_concatenate/README.md) · [Layout](../../data/data_input_nn_shuffled_concatenate/feature_layout.json)
- Los recibos concatenados observados usan lista explícita o digest compacto de dependencias bajo la misma etiqueta de formato. El cotejo de la firma de 1.128 ternas concilia ambas formas en todo el conjunto. La versión exacta del ejecutable queda sin fijar en el recibo.

### 6. Limitaciones de procedencia

| Conjunto | Clasificación de la evidencia |
|---|---|
| TAR de intermedios | Integridad física verificada para el TAR. Procedencia parcialmente documentada por el recibo de copia. |
| ProtT5 familiar e índices | Integridad física verificada para el bloque y el CSV HLA-A de la muestra y el índice H2-L. Integridad documentada, pendiente de verificación de contenido para los demás. Procedencia parcialmente documentada a nivel de fuente. |
| SecondaryBERT histórico | Integridad física verificada en los archivos de control y la muestra citada. El resto conserva evidencia documental. Procedencia parcialmente documentada por fuente. La certificación 3C se limita a la selección original. |
| Vista reordenada | Integridad física verificada para el manifiesto y el bloque de muestra. Integridad documentada, pendiente de verificación para los demás vectores e índices maestros. Procedencia parcialmente documentada por el manifiesto de origen. |
| Vista concatenada | Integridad física verificada para los dos bloques y sus arrays muestreados. Integridad documentada, pendiente de verificación de contenido para el resto. Procedencia parcialmente documentada a nivel de dependencias. |
| SQLite SecondaryBERT | Integridad física verificada en el alcance estructural de `quick_check`. La correspondencia certificada se remite a la evidencia 3C para originales. |
| Rutas históricas expandidas | Archivo ausente en las rutas detalladas en la sección 5. |
| Correspondencia de variantes | Procedencia no acreditada para la correspondencia variante–embedding y para su equivalencia respecto a D1. |

Los SHA-256 válidos acreditan identidad de bytes respecto al recibo comprobado. La correspondencia entre un vector y una entrada biológica requiere evidencia independiente del orden y de la ejecución que produjo ese vector. Para ProtT5 faltan el vínculo de cada lote con una revisión exacta de pesos y tokenizador, el identificador de la ejecución y el anclaje por contenido de su manifiesto de entrada. Para el aumento siguen sin acreditarse la revisión ejecutada, la semilla y los hashes de origen por entrega. La evidencia SecondaryBERT es más específica para las claves C/H/E y para sus bloques canónicos. La correspondencia de un grupo con una estructura medida en una variante individual sigue sin acreditarse.

El reordenamiento conserva direcciones y offsets históricos. La concatenación hereda esa procedencia y acredita dependencias mediante metadatos de archivo. La revisión cubre la conservación de ese conjunto de evidencias. La cobertura, identidad y equivalencia respecto a D1 siguen indeterminadas.

### 7. Comprobaciones adicionales

1. Completar en una ventana de E/S acordada el cotejo de los SHA-256 de los payloads pendientes. Procesar por lotes reanudables y registrar por archivo el algoritmo, el alcance comprimido o expandido, los bytes y el resultado. Los NPY concatenados por sí solos requieren leer ~10,393 TB.
2. Para los NPY.ZST restantes, cotejar al descomprimir tamaño, cabecera y huella original, además de comprobar la huella del flujo comprimido. Completar el cotejo de huellas y dimensiones de los arrays auxiliares y de ambos índices maestros mixtos, que suman ~52,640 GB comprimidos.
3. Verificar una copia restaurada fuera de los árboles de trabajo para confirmar que los lectores resuelven las rutas planas archivadas y que se conservan tamaños, hashes y formatos. Conservar en un registro fechado el vínculo entre ruta histórica y ruta archivada.
4. Recuperar, si existen, manifiestos y logs de ejecución de las generaciones históricas con entrada y salida fijadas por digest, revisión de código, modelo, tokenizador y configuración. La conclusión sobre correspondencia sigue condicionada a esa evidencia. Estas comprobaciones de conservación pueden hacerse a nivel de archivo y de bloque.

### 8. Conclusión

El conjunto histórico conserva archivos, manifiestos y recibos suficientes para identificar sus vistas y comprobar parte de su integridad física. Los manifiestos y las firmas de dependencias enlazan fuentes y generaciones a nivel de archivo. La verificación completa de bytes sigue pendiente para la mayor parte de los vectores e índices. La procedencia histórica es parcial y la correspondencia variante–embedding sigue sin acreditarse. La disponibilidad de las vistas históricas deja indeterminada la cobertura de D1.

---

## 4. NAP-CNB · Organización de artefactos históricos BLOSUM62

**Fecha** 23 de noviembre de 2026 (UTC).

El catálogo organiza D1 y las vistas históricas mediante referencias a sus archivos existentes. E3 y E4 quedan registrados como **no ejecutados**. [Catálogo de artefactos](../../results/nap_cnb_v2_blosum_preparation/organization/artifact_catalog.json) · [Plantilla de comparación](../../results/nap_cnb_v2_blosum_preparation/organization/experiment_comparison.json)

### Ubicación y reutilización

Las rutas del catálogo se resuelven desde la raíz del repositorio. El directorio `results/nap_cnb_v2_blosum_preparation/organization/` contiene dos manifiestos JSON de esquema 1. El catálogo usa `path` como clave de consulta del manifiesto de integridad existente. Allí figuran por archivo el recibo, la huella de cada flujo y su estado. Las dimensiones, los recuentos y la configuración se consultan en el catálogo y sus manifiestos de origen.

| Componente | Ubicación y uso documentado |
|---|---|
| D1 original | `results/nap_cnb_v2_d1_original_manifest/manifest.json` y `original_observations.parquet`. El catálogo SQLite original reside en `results/nap_cnb_v2_blosum_preparation/d1_original_catalog.sqlite`. Estas referencias conservan las claves, etiquetas y splits certificados. |
| Secuencias BLOSUM62 históricas | `data/used_data/data_intermediate.tar.zst` conserva los once CSV inventariados. Su SHA-256 de contenedor coincide con el recibo. La consulta por miembro requiere su nombre interno exacto. |
| ProtT5 familiar | `data/data_input_nn/{especie}/{clase}/{familia}/*_blosum_ProtT5_chunks/`. NPY.ZST de 1.024 float32, con CSV por bloque, índice maestro comprimido y recibos. |
| SecondaryBERT familiar | `data/data_input_nn/{especie}/{clase}/{familia}/*_SecondaryBERT_by_group/`. NPY.ZST canónicos en `chunks/`, dimensión 768 float32 por grupo, con configuración y manifiestos familiares. |
| Reordenado histórico | `data/data_input_nn_shuffled/`. Conserva ProtT5 reordenado, índices maestros mixtos de dirección y split, arrays auxiliares y referencias a SecondaryBERT. |
| Concatenado histórico | `data/data_input_nn_shuffled_concatenate/`. Contiene 14.499 NPY directos de 1.792 float32 con recibos, metadatos y dos manifiestos en la raíz. Es una vista mixta histórica. |
| Procedencia e integridad | El manifiesto familiar de reordenamiento identifica fuentes mediante IDs. Los recibos de archivo `verified_zstd_v1` distinguen la huella de los bytes comprimidos de la del flujo expandido. `feature_layout.json` declara el formato `primary_secondary_float32_v1`. El manifiesto de reordenamiento histórico carece de versión explícita de esquema. |

Los archivos pueden reutilizarse para consultar el material archivado y su trazabilidad a nivel de archivo. Los manifiestos históricos conservan rutas absolutas bajo `/data/nap/lperez_nn` y configuraciones con rutas bajo `/home/nap/lperez_nn`. Las once rutas planas de los índices familiares y las 1.128 dependencias de la firma común de concatenación se resuelven por sus copias `.zst` y recibos en el árbol de origen. El concatenado depende del árbol reordenado para los índices maestros. El directorio expandido de intermedios quedó vacío tras el archivado. [Procedencia](d1_blosum_artifact_provenance.md) · [Manifiesto por archivo](d1_blosum_integrity_manifest.jsonl)

### Disponibilidad por familia

| Familia | BLOSUM62 | ProtT5 | SecondaryBERT | Concatenado | Estado |
|---|---|---:|---:|---|---|
| HLA-A | CSV en TAR¹ | 2.656 bloques | 100 bloques | Vista mixta² | SHA-256 expandido cotejado en 3 ProtT5 y 3 SecondaryBERT |
| HLA-B | CSV en TAR¹ | 2.767 bloques | 104 bloques | Vista mixta² | SHA-256 expandido cotejado en 2 ProtT5 y 2 SecondaryBERT |
| HLA-C | CSV en TAR¹ | 2.025 bloques | 77 bloques | Vista mixta² | SHA-256 expandido cotejado en 2 ProtT5 y 2 SecondaryBERT |
| HLA-DP | CSV en TAR¹ | 1.308 bloques | 50 bloques | Vista mixta² | SHA-256 expandido cotejado en 2 ProtT5 y 2 SecondaryBERT |
| HLA-DQ | CSV en TAR¹ | 622 bloques | 24 bloques | Vista mixta² | SHA-256 expandido cotejado en 2 ProtT5 y 2 SecondaryBERT |
| HLA-DR | CSV en TAR¹ | 1.973 bloques | 75 bloques | Vista mixta² | SHA-256 expandido cotejado en 2 ProtT5 y 2 SecondaryBERT |
| H2-D | CSV en TAR¹ | 1.104 bloques | 42 bloques | Vista mixta² | SHA-256 expandido cotejado en 2 ProtT5 y 2 SecondaryBERT |
| H2-K | CSV en TAR¹ | 1.566 bloques | 59 bloques | Vista mixta² | SHA-256 expandido cotejado en 2 ProtT5 y 2 SecondaryBERT |
| H2-L | CSV en TAR¹ | 2 bloques | 1 bloques | Vista mixta² | SHA-256 expandido cotejado en 1 ProtT5 y 1 SecondaryBERT |
| H2-IA | CSV en TAR¹ | 466 bloques | 18 bloques | Vista mixta² | SHA-256 expandido cotejado en 2 ProtT5 y 2 SecondaryBERT |
| H2-IE | CSV en TAR¹ | 14 bloques | 1 bloques | Vista mixta² | SHA-256 expandido cotejado en 2 ProtT5 y 1 SecondaryBERT |

¹ El inventario acredita once CSV dentro del TAR. Los nombres base del catálogo son pistas derivadas de las rutas familiares. La ruta interna exacta por familia queda pendiente de identificar en el listado del contenedor.

² La vista mixta referencia las once fuentes en el manifiesto de reordenamiento. La tabla carece de recuentos concatenados atribuidos por familia. Los 1.449.852.950 registros históricos declarados mezclan originales y derivados. SecondaryBERT cuenta 55.763.575 entradas de grupo. Esas unidades dejan indeterminada la alineación por fila y la cobertura respecto a D1.

### Integridad y correspondencias pendientes

La revisión previa registró 1.218 coincidencias nuevas y conservó 38 previas. Quedan 44.527 comprobaciones de flujo pendientes en 29.515 archivos. El estado de la verificación se conserva por flujo y por familia. Para una consulta futura están pendientes la verificación de los bytes de los archivos concretos que se requieran, los nombres internos de los CSV y la evidencia de revisión, tokenizador y ejecución de los lotes históricos ProtT5. Sigue sin acreditarse la correspondencia variante–embedding, la alineación individual entre representaciones y la identidad respecto a D1. [Informe de integridad](d1_blosum_integrity_verification.md)

### Comparación experimental

D1 identifica cada observación por primaria exacta y cadena C/H/E. La etiqueta `label_global` expresa evidencia registrada. La clase negativa incluye ventanas sin confirmación experimental. El scaler de E1 se ajustó solo sobre las 12.083.630 filas de TRAIN y E2 reutilizó el mismo archivo. El orden de entrada es ProtT5 (1.024) seguido de SecondaryBERT (768). El scaler está en `results/nap_cnb_v2_training/d1_lr_original_baseline/scaler.npz`. Su SHA-256 publicado es `0a983b6caa8a6674d8732ef238ca5cdc7cc623869b247786c22fcc1682d28048`.

| Partición original | Filas | Positivos |
|---|---:|---:|
| TRAIN | 12.083.630 | 3.076.633 |
| VALIDATION | 1.507.558 | 383.839 |
| TEST | 1.509.404 | 384.156 |

E1 y E2 usaron tres épocas, lotes de hasta 8.192, AdamW con tasa 0,001 y weight decay 0,0001, semilla 42 y prevalencia natural. La MLP empleó capas ocultas de 512 y 128, LayerNorm, ReLU y dropout 0,30. Ambos seleccionaron la época 2 por menor log loss en VALIDATION original. Fijaron el umbral por máximo F1 en VALIDATION, con desempate por el menor logit. Los umbrales fueron −1,29552305 en E1 y −1,09667778 en E2. La clase predicha es positiva si el logit es mayor o igual al umbral. [E1](d1_lr_original_baseline.md) · [E2](d1_mlp_original_baseline.md)

| Métrica de TEST | E1 LR | E2 MLP | E3 LR | E4 MLP |
|---|---:|---:|---|---|
| ROC-AUC | 0.654641 | 0.680107 | Pendiente | Pendiente |
| Average Precision | 0.375738 | 0.412129 | Pendiente | Pendiente |
| Log loss | 0.539791 | 0.527197 | Pendiente | Pendiente |
| Precisión | 0.324342 | 0.341138 | Pendiente | Pendiente |
| Recall | 0.750640 | 0.740288 | Pendiente | Pendiente |
| F1 | 0.452964 | 0.467051 | Pendiente | Pendiente |
| Matriz de confusión | `[[524541,600707],[95793,288363]]` | `[[575995,549253],[99770,284386]]` | Pendiente | Pendiente |

Para una comparación válida, fijar las mismas claves, etiquetas y asignaciones D1, seleccionar checkpoint y umbral solo en VALIDATION original y puntuar el mismo TEST después de la selección. Conservar el scaler común para el contraste de referencia. Registrar por separado cualquier cambio de preprocesamiento, población de ajuste, presupuesto de actualizaciones o hiperparámetros. Usar ROC-AUC y AP globales sobre logits, log loss sobre probabilidades y matrices con filas reales y columnas predichas en orden 0, 1. Calcular diferencias E3 − E1 y E4 − E2 sobre ese TEST. La plantilla conserva métricas de VALIDATION y TEST y deja los campos de E3 y E4 en `null`. Las diferencias E2 − E1 describen las ejecuciones originales y no estiman un efecto del aumento.

---

## 5. NAP-CNB · Verificación de integridad física BLOSUM62

**Fecha de revisión** 23 de noviembre de 2026 (UTC).

Se examinaron **30.141 archivos físicos únicos** en las rutas del inventario y de la firma de dependencias. Esta fase efectuó **1.218 comprobaciones nuevas de SHA-256**, con **1.218 coincidencias** y **0 discrepancias**. Se conservaron **38 coincidencias previas** en 20 archivos. El detalle por ruta y por flujo está en el [manifiesto JSONL](d1_blosum_integrity_manifest.jsonl).

### Alcance y condiciones de lectura

Los 14.503 bloques ProtT5 familiares, 551 SecondaryBERT canónicos y 14.499 concatenados representan tres conjuntos. Las 1.128 dependencias incluyen los 551 bloques SecondaryBERT y se cuentan una sola vez en el total físico. Los once índices familiares se contabilizan aparte. Se conservaron los resultados anteriores para las comprobaciones de contenido que coincidían con el alcance de esta fase. El TAR, el bloque ProtT5 reordenado y otros archivos de control ya comprobados se describen en el informe de procedencia. [Inventario](d1_blosum_existing_inventory.md) · [Procedencia](d1_blosum_artifact_provenance.md)

Los artefactos examinados ocupan **14.140.886.677.116 B**. La estimación previa, a partir del inventario, fue de unos 14,14 TB. Una lectura completa a 55 MB/s sostendría esa carga durante unas **71,4 horas**, antes del coste de la descompresión. El sistema mostraba 20 TiB disponibles en el dataset ZFS y 329 GiB en `/tmp`. Se observó un proceso MLP (PID 3348177) con lecturas acumuladas y uso del árbol compartido. El pool presentó actividad de lectura variable, con una observación de 160 MiB/s y un pico puntual del 92,8 % de utilización en uno de los discos muestreados. El espacio libre permitía guardar el manifiesto. La contención potencial de E/S con el entrenamiento justificó acotar la lectura de payloads.

Se usó un lector secuencial con bloques de 1 MiB, prioridad baja de CPU y E/S, y un límite medio de 55 MB/s para los payloads, reducido a 30 MB/s en la pasada auxiliar. Los Zstandard seleccionados para comprobar ambos flujos se pasaron al decodificador conforme se calculaba el hash del contenedor. La salida expandida se procesó en streaming. El trabajo incluyó los contenedores de los once índices maestros, las dependencias pequeñas de hasta 2.000.000 B y los arrays de IDs globales de familia, bloques de las once familias de cada modalidad y cuatro NPY concatenados repartidos en el intervalo de IDs. En cada familia se seleccionó el bloque elegible más pequeño y una posición central por tamaño cuando había más de dos candidatos. Este muestreo cubre distintas familias y tamaños. Su selección dirigida no permite extrapolar una tasa de fallos al conjunto.

### Resultados por conjunto

Cada celda cuenta comprobaciones de un flujo físico o lógico. Las filas de dependencias se solapan con SecondaryBERT. Una coincidencia del contenedor y otra del flujo expandido son dos comprobaciones en un mismo archivo.

| Conjunto | Flujo | Referencias examinadas | Coincide ahora | Coincidía previamente | Pendiente | Discrepancia | Ausente o ilegible | Solo estructura | Sin referencia |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ProtT5 familiar | contenedor zstd | 14.503 | 21 | 1 | 14.481 | 0 | 0 | 0 | 0 |
| ProtT5 familiar | contenido expandido | 14.503 | 21 | 1 | 14.481 | 0 | 0 | 0 | 0 |
| SecondaryBERT canónico | contenedor zstd | 551 | 20 | 1 | 530 | 0 | 0 | 0 | 0 |
| SecondaryBERT canónico | contenido expandido | 551 | 20 | 1 | 530 | 0 | 0 | 0 | 0 |
| Concatenado | contenido npy | 14.499 | 4 | 2 | 14.493 | 0 | 0 | 0 | 0 |
| Dependencias de concatenación | contenedor zstd | 1.128 | 581 | 16 | 531 | 0 | 0 | 0 | 0 |
| Dependencias de concatenación | contenido expandido | 1.128 | 581 | 16 | 531 | 0 | 0 | 0 | 0 |
| Índices maestros familiares | contenedor zstd | 11 | 10 | 1 | 0 | 0 | 0 | 0 | 0 |
| Índices maestros familiares | contenido expandido | 11 | 0 | 1 | 10 | 0 | 0 | 0 | 0 |

- **Referencias de integridad.** 0 archivos carecen de toda huella utilizable y 0 carecen de al menos una huella esperada. La referencia independiente de la lectura actual es el SHA-256 registrado en el recibo separado. El recibo aporta un valor de comparación histórico, sin autenticación externa de su publicación.
- **Ausencia y legibilidad.** 0 rutas físicas esperadas resultaron ausentes o inaccesibles al consultar sus metadatos. Hubo 0 archivos marcados como ausentes o ilegibles en al menos un flujo. La legibilidad completa de los archivos pendientes queda por verificar.
- **Recibos.** 0 problemas de lectura o coherencia del recibo y 0 discrepancias de tamaño del archivo físico respecto a su recibo. Los once índices y las 1.128 dependencias se identifican por la copia `.zst` y el lateral `.archive.json`. El cotejo de la ruta plana con la archivada procede de la revisión anterior.
- **Volumen.** Se leyeron **11.754.984.920 B** de payload de 616 archivos y **41.512.095 B** de recibos. El decodificador produjo **13.029.026.928 B** para verificar el contenido expandido. Ese último volumen corresponde a datos procesados en memoria en streaming. La cifra de lectura de payload excluye pequeños archivos de control usados para enumerar dependencias y representa bytes entregados al lector, con independencia de la caché.
- **Tiempo.** **3 min 49 s** de ejecución acumulada para la comprobación y escritura del manifiesto. La carga de recibos y metadatos tomó **0 min 13 s**. La lectura de payloads y el cierre del manifiesto tomaron **3 min 35 s**.

### Comprobaciones pendientes y reanudación

Quedan **44.527 flujos con referencia pendientes** en 29.515 archivos. Una pasada que cubriera sus archivos tocaría **14.129.501.541.344 B** contando una sola vez cada ruta. De las 1.128 dependencias, 597 tienen ambos SHA-256 cotejados y 531 quedan pendientes en ambos flujos. Estas últimas son 530 bloques SecondaryBERT canónicos y el índice maestro mixto de 26.080.827.296 B. Los contenedores de los índices maestros familiares se comprobaron contra el digest comprimido. Salvo H2-L, cuyo flujo expandido ya fue verificado, queda pendiente cotejar también sus bytes descomprimidos.

El manifiesto contiene una línea por ruta relativa al repositorio. Cada comprobación tiene el alcance, `sha256_referencia`, tamaño esperado y estado. Los cómputos nuevos incluyen el hash observado y los bytes procesados. `coincide_previo` remite a la evidencia del informe anterior. El tamaño y los metadatos de identidad de archivo permiten detectar cambios antes de reusar un resultado. Para continuar, seleccionar los flujos con `estado == "pendiente"` y agruparlos por ruta. Para `contenedor_zstd` y `contenido_npy`, aplicar SHA-256 a los bytes del archivo. Para `contenido_expandido`, calcularlo sobre la salida de Zstandard y comprobar su código de salida. Cotejar longitud y digest y actualizar únicamente las comprobaciones pendientes. Si faltara una referencia o el archivo cambiara, registrar la incidencia y conservar la evidencia anterior.

### Conclusión

Las verificaciones reproducidas acreditan la identidad física de los bytes cotejados respecto a sus recibos. La verificación integral del corpus sigue pendiente por el volumen de lectura y el uso compartido del almacenamiento. Los tamaños y cabeceras cotejados documentan la conservación estructural de los NPY concatenados. Para los contenedores comprimidos pendientes queda la evidencia de tamaño y recibo. La correspondencia variante–embedding y la cobertura respecto a D1 quedan indeterminadas.

---

## 6. NAP-CNB · Preparación estadística y de metadatos BLOSUM62

Se comprobó la matriz que referencia el repositorio, se censó el alfabeto de las 15.100.592 observaciones originales de D1 y se probó el esquema de metadatos. La preparación se limitó a la matriz, los datos originales y pruebas SQLite en memoria.

### Matriz y compatibilidad con D1

El repositorio carga `BLOSUM62` desde `Bio.Align.substitution_matrices` en `data_pipeline/scripts/data_augmentation/generate_blosum62_variants.py`. Se leyó la misma matriz directamente desde Biopython 1.86. El archivo de datos tiene SHA-256 `85510d3846ee6d5f4778e425cf8daf6e0dbb889b306f2d13434e1254780efb40`.

La matriz es simétrica, de **24 × 24**, con puntuaciones enteras de −4 a 11. El alfabeto es `ARNDCQEGHILKMFPSTWYVBZX*`. Incluye los 20 aminoácidos canónicos, los códigos ambiguos B y Z, el símbolo desconocido X y el símbolo de parada `*`. La diagonal canónica va de 4 a 11. Las entradas diagonales B, Z, X y `*` valen 4, 4, −1 y 1 respectivamente. La diagonal completa está en el registro estadístico.

Biopython ofrece puntuaciones explícitas para X. La consulta con un símbolo ajeno a la matriz produce un error de índice. El helper histórico del repositorio devuelve −4 si falla la consulta. En el manifiesto de D1 se contaron **377.514.800 posiciones** de 25 caracteres por fila. Todas pertenecen al alfabeto canónico, así que el tratamiento de símbolos adicionales no afecta la compatibilidad de estos originales.

### Distribución de puntuaciones

Los **190 pares canónicos distintos y sin orientación** excluyen la diagonal y cuentan una sola vez cada par simétrico.

| Puntuación | −4 | −3 | −2 | −1 | 0 | +1 | +2 | +3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Pares | 8 | 44 | 47 | 45 | 25 | 12 | 7 | 2 |

Hay 21 pares positivos (11,05 %), 25 con cero (13,16 %) y 144 negativos (75,79 %). BLOSUM62 resume frecuencias de sustitución en alineamientos mediante log-odds. Una puntuación positiva indica que el par se observa más a menudo de lo esperado según el modelo de fondo y suele corresponder a una sustitución conservadora. Una negativa indica menor frecuencia relativa y puede reflejar diferencias fisicoquímicas. Cero indica una frecuencia aproximadamente acorde con el fondo a la resolución de la matriz. Estas puntuaciones son propiedades de la matriz y carecen de información sobre la posición concreta o el contexto experimental de D1.

### Esquema y pruebas

El esquema SQLite asocia cada observación mediante su identificador binario y el SHA-256 del Parquet original. Una clave foránea compuesta mantiene la misma revisión de D1 en el experimento y en la observación. El esquema conserva método, versión y huella de matriz, parámetros, semilla, procedencia, referencias a artefactos y estado de validación.

**8 pruebas aprobadas**. Cubren carga, dimensiones, simetría, integridad y diagonal, símbolos desconocidos, compatibilidad con D1 y restricciones SQLite. Se probó una referencia a una observación real del Parquet, el rechazo de huérfanos y revisiones mezcladas, y las restricciones de unicidad, estado y metadatos. La sección siguiente documenta la carga persistente de identificadores originales. La incorporación de registros o artefactos futuros queda pendiente.

- [Esquema SQLite](../../results/nap_cnb_v2_blosum_preparation/schema.sql)
- [Estadísticas completas](../../results/nap_cnb_v2_blosum_preparation/statistics.json)
- [Pruebas](../../results/nap_cnb_v2_blosum_preparation/test_preparation.py) y [registro](../../results/nap_cnb_v2_blosum_preparation/tests.log)
- [Documentación y reproducción](../../results/nap_cnb_v2_blosum_preparation/README.md)

### Catálogo persistente de originales

La base [d1_original_catalog.sqlite](../../results/nap_cnb_v2_blosum_preparation/d1_original_catalog.sqlite) se creó el **23 de noviembre de 2026 a las 10:22:31 UTC** con el esquema base más [catalog_schema.sql](../../results/nap_cnb_v2_blosum_preparation/catalog_schema.sql), versión SQLite **2**. La clave principal conserva el par `(manifest_sha256, observation_id)`. El campo obligatorio `split` conserva la asignación certificada. La columna virtual `original_sequence_id` se obtiene del prefijo de 25 bytes del identificador y evita almacenar una segunda copia de la primaria. La base carece de columnas de embeddings.

| Partición | Observaciones |
|---|---:|
| TRAIN | 12.083.630 |
| VALIDATION | 1.507.558 |
| TEST | 1.509.404 |
| **Total** | **15.100.592** |

**Secuencias primarias únicas** · 14.530.324.

| Artefacto | SHA-256 |
|---|---|
| SQLite publicada | `fca9435fcf6268a404e46e2f4611bd40483d96439ba3ab3b5ce65530eaacfc17` |
| Parquet original | `5c90cddeab32d538e7b6d8ad1b73f7c2fd417f6e0c119660ac23f82b825e6c5f` |
| JSON del manifiesto, identificador de revisión | `2063fa8656d87fa10adcd0f8c5292574ee889950f582246094e2965ca7cf82cf` |

Se verificaron los identificadores no nulos, su unicidad, su correspondencia con la primaria y la consistencia de partición para las representaciones de una misma primaria. Se cotejaron las **15.100.592** filas de SQLite con sus identificadores y particiones en el Parquet. `PRAGMA integrity_check` devolvió `ok` y `PRAGMA foreign_key_check` devolvió cero infracciones. La clave foránea compuesta exige la misma revisión del Parquet en el experimento y la observación.

La carga por bloques de hasta 100.000 filas usó un índice de ordenación compacto, tomó **2 min 12 s**, alcanzó un pico RSS de **1,08 GiB** y produjo una base de **2,1 GiB**. Se publicó tras verificar la base temporal y volver a comprobar las huellas de ambos archivos fuente. Las huellas de E1 y E2, incluido el scaler, coincidieron con las publicadas.

La suite ampliada completó **12 pruebas**. Incluye inserción válida, clave duplicada, referencia inexistente, mezcla de revisiones, integridad referencial, interrupción durante la inserción y reejecución. En la prueba de interrupción, la transacción temporal quedó sin publicar y un intento posterior completó la carga. Una prueba adicional comprobó que una base incompatible preexistente conserva su huella. La carga completa terminó sin errores.

- [Constructor](../../results/nap_cnb_v2_blosum_preparation/build_catalog.py) y [registro de carga](../../results/nap_cnb_v2_blosum_preparation/catalog_build.log).
- [Registro de pruebas ampliadas](../../results/nap_cnb_v2_blosum_preparation/catalog_tests.log).

La reejecución completa verificó la base existente en modo lectura y obtuvo la misma huella SHA-256, metadatos y 15.100.592 filas. El resultado está en el [registro de reejecución](../../results/nap_cnb_v2_blosum_preparation/catalog_reexecution.log). Las huellas del código y de los esquemas están en [catalog_code.sha256](../../results/nap_cnb_v2_blosum_preparation/catalog_code.sha256).

---

## 7. NAP-CNB · Baseline LR original D1

D1 certificado, solo representaciones originales con etiqueta global y sin BLOSUM62. Cada observación se identifica mediante la primaria exacta y la cadena C/H/E. Se usan 1.024 características ProtT5 y 768 SecondaryBERT, en ese orden. Las asignaciones certificadas permanecen fijas.

| Split | Observaciones | Positivos | Prevalencia |
|---|---:|---:|---:|
| TRAIN | 12,083,630 | 3,076,633 | 25.4612% |
| VALIDATION | 1,507,558 | 383,839 | 25.4610% |
| TEST | 1,509,404 | 384,156 | 25.4508% |

### Preparación y protocolo fijado

Los diez SHA-256 de insumos publicados en el manifiesto D1 se cotejan antes de preparar el experimento. La caché compacta local de SecondaryBERT comprueba los recibos de archivos históricos, límites de offsets y hashes por clave y vector nuevo. Los 146 shards ProtT5 se copiaron a disco local y se verificaron cabecera, finitud, cobertura y el digest certificado de cada lote ligado a sus claves.

El ajuste del scaler está configurado para 12.083.630 representaciones TRAIN, lotes de hasta 8.192, momentos poblacionales acumulados de forma estable en float64 y parámetros guardados en float32 según el formato v2. Se usa escala 1 en características constantes o con desviación por debajo del umbral contractual. El mismo archivo se aplica en los tres splits.

Regresión logística afín del motor existente, con el lector explícito D1 y un bucle que conserva prevalencia natural. AdamW, tasa 0,001, weight decay 0,0001, tres épocas fijadas, lotes de hasta 8.192, semilla 42 y sin ponderación de clase ni remuestreo. Menor log loss de VALIDATION para elegir época y máximo F1 en VALIDATION para fijar umbral. Los demás hiperparámetros se fijan de antemano. TEST se puntúa una vez tras registrar la selección.

Ejecución en Intel Xeon Gold 5218R, dos hilos PyTorch y un hilo de BLAS/OpenMP, con prioridad baja de CPU y disco y CUDA oculto al proceso. Al inicio, el host mostraba 170 GiB de RAM disponible y 20 TiB libres en el volumen de trabajo.
Pico RSS del proceso de preparación por bloques y LR: 143.24 GiB.
Scaler publicado en `results/nap_cnb_v2_training/d1_lr_original_baseline/scaler.npz`. SHA-256: `0a983b6caa8a6674d8732ef238ca5cdc7cc623869b247786c22fcc1682d28048`.

### Resultados

Época seleccionada: **2**. Ajuste LR y validaciones por época: **1479.4 s**. Ajuste del scaler: **1394.3 s**. Tiempo del proceso con bloques locales, scaler, LR y evaluación final: **3684.8 s**; excluye la preparación inicial de las modalidades.

| Métrica | VALIDATION | TEST |
|---|---:|---:|
| roc_auc | 0.653706 | 0.654641 |
| average_precision | 0.375348 | 0.375738 |
| log_loss | 0.540307 | 0.539791 |
| precision | 0.324327 | 0.324342 |
| recall | 0.750541 | 0.750640 |
| f1 | 0.452931 | 0.452964 |
| prevalence | 0.254610 | 0.254508 |
| rows | 1507558 | 1509404 |
| confusion_matrix | [[523545, 600174], [95752, 288087]] | [[524541, 600707], [95793, 288363]] |

ROC-AUC y AP calculados globalmente sobre todos los logits, sin histogramas. Matriz con filas de clase real y columnas de clase predicha, en orden 0, 1. Las métricas de VALIDATION corresponden al checkpoint y umbral seleccionados en esa partición.

### Artefactos y comparabilidad

Directorio aislado: `results/nap_cnb_v2_training/d1_lr_original_baseline`. Los logs registran el progreso. Para amortizar el acceso por claves se materializaron bloques locales temporales de TRAIN y VALIDATION, con seis lectores y un cotejo por fila de la ruta original en una muestra. TEST se leyó al final desde los catálogos certificados y las copias verificadas de sus modalidades. La primera preparación en el volumen compartido se estancó durante la sincronización de la caché temporal. La segunda prepara la caché en disco local con hasta seis lectores de archivo por lotes de claves. El resultado completo guarda scaler.npz, config.json, best.pt, last.pt, selection.json, metrics.json y los Parquet de predicciones VALIDATION/TEST con claves, etiquetas, logits y probabilidades.

El estimando es evidencia global registrada para primarias exactas retenidas. Puede haber proteínas compartidas y secuencias similares entre splits. Para comparar con MLP y escenarios posteriores se preservarán las claves y asignaciones originales de TEST y se registrarán población de ajuste, scaler y protocolo de selección por variante experimental. Los derivados futuros deben heredar la partición del original.

### Verificación de cierre

Se cotejaron las claves y etiquetas de todas las filas de ambos Parquet de predicciones contra D1 y se reprodujeron las métricas a partir de los logits guardados, sin volver a puntuar TEST. El digest del manifiesto D1 y el del informe de splits permanecieron iguales. Las huellas de las salidas están en `artifacts.sha256` dentro del directorio del experimento.

El pico RSS incluye páginas de archivos mapeados, además de memoria de trabajo. Las copias en disco local sirvieron de caché de ejecución. Los almacenes certificados siguen siendo la referencia de los embeddings. La MLP histórica permaneció activa durante la ejecución.

---

## 8. NAP-CNB · E3 · LR con aumento BLOSUM62

**Estado de E3.** El entrenamiento y la evaluación de E3 están pendientes. Generar o vincular variantes proteicas para entrenar un predictor de epítopos sobre secuencias mutadas podría facilitar el diseño de cambios que alteren el reconocimiento inmunitario. Esa etapa impide completar el experimento. El coste de cómputo de E3 queda sin medir.

### Referencia verificada

Se cotejaron las huellas SHA-256 de los artefactos publicados de E1 y E2. El registro de comparación verificado documenta coincidencia fila por fila de la secuencia primaria, la estructura secundaria y la etiqueta global entre ambos experimentos en VALIDATION y TEST.

| Partición D1 original | Filas | Positivos | Prevalencia |
|---|---:|---:|---:|
| TRAIN | 12.083.630 | 3.076.633 | 25,4612 % |
| VALIDATION | 1.507.558 | 383.839 | 25,4610 % |
| TEST | 1.509.404 | 384.156 | 25,4508 % |

El scaler de referencia se ajustó sobre TRAIN original, en el orden ProtT5 (1.024 características) y SecondaryBERT (768). Su SHA-256 verificado es `0a983b6caa8a6674d8732ef238ca5cdc7cc623869b247786c22fcc1682d28048`.

### Métricas de referencia en TEST

| Métrica | E1 · LR original | E2 · MLP original |
|---|---:|---:|
| ROC-AUC | 0,654641 | 0,680107 |
| Average Precision | 0,375738 | 0,412129 |
| Log loss | 0,539791 | 0,527197 |
| Precision | 0,324342 | 0,341138 |
| Recall | 0,750640 | 0,740288 |
| F1 | 0,452964 | 0,467051 |
| Falsos positivos | 600.707 | 549.253 |
| Falsos negativos | 95.793 | 99.770 |
| Entrenamiento y validaciones | 1.479,4 s en CPU | 1.898,4 s en RTX 3090 |

La procedencia y el número de variantes de E3, su herencia de etiquetas y particiones, el presupuesto efectivo de actualizaciones y las métricas de VALIDATION y TEST quedan sin verificar. Las cifras de E1 y E2 corresponden a entrenamientos sobre D1 original. La diferencia entre ellas no permite estimar el efecto del aumento BLOSUM62.

### Artefactos de referencia

- [Informe E1](d1_lr_original_baseline.md) y [artefactos E1](../../results/nap_cnb_v2_training/d1_lr_original_baseline).
- [Informe E2](d1_mlp_original_baseline.md) y [comparación pareada E1/E2](../../results/nap_cnb_v2_training/d1_mlp_original_baseline/comparison.json).

---

## 9. NAP-CNB · Baseline MLP original D1

D1 certificado con secuencias originales, etiquetas globales y 1.792 características en el orden ProtT5 (1.024) y SecondaryBERT (768). Se reutilizaron en modo lectura los bloques locales de la LR para TRAIN y VALIDATION. TEST se leyó al final desde el catálogo certificado y las copias verificadas de las dos modalidades.

| Partición | Observaciones | Positivos | Prevalencia |
|---|---:|---:|---:|
| TRAIN | 12,083,630 | 3,076,633 | 25.461165% |
| VALIDATION | 1,507,558 | 383,839 | 25.460977% |
| TEST | 1,509,404 | 384,156 | 25.450840% |

### Configuración y selección

Se reutilizó el scaler TRAIN de la LR en `results/nap_cnb_v2_training/d1_lr_original_baseline/scaler.npz`. Se comprobó su contrato de procedencia y el SHA-256 `0a983b6caa8a6674d8732ef238ca5cdc7cc623869b247786c22fcc1682d28048` antes de entrenar.

MLP histórica 1.792 → 512 → 128 → 1, con LayerNorm, ReLU y dropout 0,30 en cada capa oculta. BCEWithLogitsLoss y AdamW con tasa 0,001 y weight decay 0,0001. Tres épocas y lotes de hasta 8.192 filas, en prevalencia natural, sin BLOSUM62, remuestreo ni ponderación de clases. Semilla 42 y aleatorización por bloques igual a la LR, con semillas 42, 43 y 44 por época. PyTorch 2.14.0+cu130 en float32 con algoritmos deterministas habilitados. El SHA-256 del manifiesto D1 fue `eb55979937a89721eb3dfbd703ba4efe40ffc8e76487ce61fb366936ff47b0a6`.

VALIDATION seleccionó la época **2** por menor log loss. El umbral de logit **-1.09667778** maximizó F1 en VALIDATION, con desempate por el menor logit. TEST se puntuó después de registrar la selección.

| Época | Log loss TRAIN | Log loss VALIDATION |
|---:|---:|---:|
| 1 | 0.538539 | 0.536629 |
| 2 | 0.533632 | 0.527658 |
| 3 | 0.526445 | 0.542042 |

### Métricas y comparación

| Métrica | MLP VALIDATION | MLP TEST | LR TEST | Δ TEST (MLP − LR) |
|---|---:|---:|---:|---:|
| ROC-AUC | 0.679222 | 0.680107 | 0.654641 | +0.025466 |
| Average Precision | 0.411580 | 0.412129 | 0.375738 | +0.036391 |
| Log loss | 0.527658 | 0.527197 | 0.539791 | -0.012594 |
| Precision | 0.341075 | 0.341138 | 0.324342 | +0.016796 |
| Recall | 0.739380 | 0.740288 | 0.750640 | -0.010353 |
| F1 | 0.466811 | 0.467051 | 0.452964 | +0.014086 |
| Prevalencia | 0.254610 | 0.254508 | 0.254508 | +0.000000 |
| Observaciones | 1,507,558 | 1,509,404 | 1,509,404 | 0 |

ROC-AUC y AP se calcularon globalmente sobre todos los logits guardados, sin histogramas. Las matrices tienen filas de clase real y columnas de clase predicha, en orden 0, 1.

- MLP VALIDATION `[[575438, 548281], [100036, 283803]]`.
- MLP TEST `[[575995, 549253], [99770, 284386]]`.
- LR TEST `[[524541, 600707], [95793, 288363]]`.
- Diferencia TEST (MLP − LR) `[[51454, -51454], [3977, -3977]]`.

#### Predicciones discrepantes en TEST

Se cotejaron fila por fila la secuencia primaria, la estructura secundaria y la etiqueta global de ambos modelos en VALIDATION y TEST. Se reprodujeron las métricas sobre los logits guardados.

Con los umbrales escogidos en VALIDATION, los modelos discrepan en 262,097 filas de TEST (17.36%), que corresponden a 254,243 de 1,452,793 secuencias primarias distintas.

| Etiqueta real | LR negativa → MLP positiva | LR positiva → MLP negativa |
|---:|---:|---:|
| 0 | 75,338 | 126,792 |
| 1 | 27,995 | 31,972 |

En esas filas, la MLP corrige 154,787 errores de la LR e introduce 107,310 errores donde la LR acertaba.

Las diferencias son descriptivas para este TEST y esta semilla. Las representaciones que comparten secuencia primaria, las ventanas solapadas y las secuencias similares pueden estar correlacionadas. El número de filas no equivale al número de observaciones independientes. La etiqueta global representa evidencia registrada y la clase negativa incluye ventanas sin confirmación experimental. La evaluación no estima incertidumbre fuera de D1. Como ambos modelos comparten una configuración inicial fija y solo se entrenaron durante tres épocas, el resultado corresponde a estas ejecuciones concretas.

### Tiempo y recursos

- MLP en NVIDIA GeForce RTX 3090 (GPU física 2), con dos hilos de PyTorch y un hilo BLAS/OpenMP. Entrenamiento más validación por época 1898.4 s. Tiempo interno total con la caché local 2207.3 s.
- Pico de memoria GPU de PyTorch 223.1 MiB asignados y 310.0 MiB reservados. Pico RSS 84.08 GiB, incluidas páginas de archivos mapeados.
- La LR tardó 1479.4 s en CPU incluyendo validaciones por época. La MLP tiene 985,089 parámetros entrenables y la LR tiene 1.793. El tiempo de pared refleja también el hardware y el acceso a los datos.

### Artefactos

El directorio `results/nap_cnb_v2_training/d1_mlp_original_baseline/` guarda la configuración, los checkpoints mejor y final, la selección, los logs, las métricas, los Parquet de VALIDATION y TEST con identificadores, etiquetas, logits y probabilidades, y la comparación pareada. `artifacts.sha256` registra las huellas de las salidas.

---

## 10. NAP-CNB · Ablación por modalidad sobre D1

Mismo protocolo que E1/E2: D1 certificado con representaciones originales y
etiqueta global, partición por **primaria exacta** con semilla 42
(TRAIN 12.083.630 / VALIDATION 1.507.558 / TEST 1.509.404, prevalencia 25,46 %),
manifiesto D1 `eb559799…`, scaler de E1 `0a983b6c…` **sin reajustar**, 3 épocas,
AdamW 1e-3 / 1e-4, lotes de 8.192, prevalencia natural, selección de época por
mínima log loss de VALIDATION, umbral por F1 máximo en VALIDATION y TEST puntuado
una sola vez. Entre las tres filas cambia **únicamente el subconjunto de columnas**.

| Modelo | Características | Época | TEST ROC-AUC | TEST AP | TEST log loss |
|---|---:|---:|---:|---:|---:|
| **Solo ProtT5** | 1.024 (cols 0–1024) | 2 | **0,682302** | **0,415255** | **0,526036** |
| E2 · ProtT5 + SecondaryBERT | 1.792 | 2 | 0,680107 | 0,412129 | 0,527197 |
| Solo SecondaryBERT | 768 (cols 1024–1792) | 2 | 0,601431 | 0,316272 | 0,555252 |

Δ de quitar SecondaryBERT a E2: **+0,002195 ROC-AUC**, +0,003126 AP, −0,001161
log loss.

Matrices de confusión en TEST, con filas de clase real y columnas de clase
predicha en orden 0, 1:

- Solo ProtT5 `[[577633, 547615], [98826, 285330]]`
- E2 `[[575995, 549253], [99770, 284386]]`
- Solo SecondaryBERT `[[386989, 738259], [78139, 306017]]`

### Contexto de información

Referencias medidas sobre las mismas particiones, para situar el 0,601 de la
modalidad secundaria:

| Representación | Características | VALIDATION ROC-AUC |
|---|---:|---:|
| Composición C/H/E, regresión logística | 3 | 0,592364 |
| C/H/E posicional one-hot, regresión logística | 75 | 0,594317 |
| SecondaryBERT promediado, MLP | 768 | 0,601155 |
| ProtT5 promediado, MLP | 1.024 | 0,681629 |

El recuento de C, H y E en la ventana alcanza 0,592364. El aporte de SecondaryBERT
sobre esos tres enteros es de +0,0088 ROC-AUC, y su aporte sobre ProtT5 es
negativo. Detalle y cotas de información en
[la auditoría consolidada](../auditoria_consolidada.md), sección 8.4.

### Alcance

Una sola semilla y una sola ejecución por modalidad. La diferencia de +0,0022
entre ProtT5 solo y las 1.792 características es pequeña; lo que estos resultados
sostienen no es que ProtT5 solo sea mejor, sino que **añadir SecondaryBERT no
mejora de forma medible**. Para afirmar el signo del efecto harían falta varias
semillas. La partición por primaria exacta deja vecinos inmediatos entre
particiones, de modo que los tres niveles absolutos están afectados en la misma
dirección; la comparación entre modalidades no lo está.

Artefactos en `results/nap_cnb_v2_training/d1_mlp_ablation/{primary,secondary}/`
con configuración, checkpoints, selección, métricas y los Parquet de predicciones.

---

## 11. NAP-CNB · Partición por componentes de proteína sobre D1

Mide cuánto del rendimiento de E1 y E2 depende de que ventanas de la misma
proteína aparezcan en varias particiones. **Resultado: prácticamente nada.**

### Unidad de partición

Una misma ventana de 25 aa aparece en varias proteínas, de modo que repartir por
`parent_accession` seguiría colocando la misma primaria en dos particiones. Se
construyeron las componentes conexas del grafo bipartito (primaria, proteína), que
son la unidad indivisible del reparto.

| Medida | Valor |
|---|---:|
| Ventanas de las once familias | 49.205.104 |
| Primarias distintas | 14.554.919 |
| Proteínas distintas (`parent_accession`) | 28.872 |
| Fusiones por primaria compartida | 12.523 |
| **Componentes independientes** | **16.349** |
| Componentes con una sola proteína | 8.265 (50,6 %) |
| Proteínas en componentes multiproteína | 20.607 (71,4 %) |
| Componente mayor | 73 proteínas |

Los 16.349 componentes son el número de unidades independientes del estudio, no
los 49,1 millones de ventanas. Reparto con semilla 42 y objetivo 80/10/10 por
filas, colocando cada componente en la partición con mayor déficit relativo:

| Partición | Componentes | Filas | Positivos | Prevalencia |
|---|---:|---:|---:|---:|
| TRAIN | 13.105 | 12.079.478 | 3.111.466 | 25,7583 % |
| VALIDATION | 1.504 | 1.510.799 | 364.872 | 24,1509 % |
| TEST | 1.701 | 1.510.315 | 368.290 | 24,3850 % |

Las 15.100.592 filas de D1 se asignaron sin ninguna sin componente. Los tamaños
son casi idénticos a los de D1 (12.083.630 / 1.507.558 / 1.509.404), de modo que la
diferencia de métricas no se debe al volumen de entrenamiento. El componente es
indivisible, así que la prevalencia no puede igualarse exactamente.

### Protocolo

Idéntico a E1 y E2 salvo la partición: 1.792 características en orden
ProtT5 (1.024) + SecondaryBERT (768), 3 épocas, AdamW 1e-3 / 1e-4, lotes de 8.192,
prevalencia natural, semilla 42, selección de época por mínima log loss de
VALIDATION, umbral por F1 máximo en VALIDATION y TEST puntuado una sola vez.

El scaler **se reajustó sobre el nuevo TRAIN**, con momentos poblacionales en
float64 sobre las 12.079.478 filas y SHA-256
`2470f082007368ca00de8d8b5d799b3984558747f5d60a735b50b1684060e7d7`. Reutilizar el
de E1 habría filtrado las proteínas de TEST a través de la normalización.

Lectura secuencial de los 61 bloques materializados de D1, con VALIDATION y TEST
en caché local. El acceso disperso a ese volumen rinde 2 MiB/s, frente a
155–514 MiB/s en secuencial, de ahí la lectura por bloques completos.

### Resultados en TEST

| Modelo | Partición | ROC-AUC | AP | Prevalencia | AP / prevalencia | Log loss |
|---|---|---:|---:|---:|---:|---:|
| LR | primaria exacta | 0,654641 | 0,375738 | 0,25451 | 1,4763 | 0,539791 |
| **LR** | **componentes** | **0,662294** | 0,379399 | 0,24385 | **1,5559** | **0,523927** |
| MLP | primaria exacta | 0,680107 | 0,412129 | 0,25451 | 1,6193 | 0,527197 |
| **MLP** | **componentes** | **0,674668** | 0,395093 | 0,24385 | **1,6202** | **0,522958** |

- Δ MLP (componentes − primaria): ROC-AUC **−0,005438**, AP −0,017036.
- Δ LR (componentes − primaria): ROC-AUC **+0,007653**, AP +0,003661.

La caída de AP de la MLP se explica por la prevalencia, no por el modelo: la AP
normalizada por la prevalencia es **1,6193 frente a 1,6202**, es decir, igual. La
capacidad de ordenación no cambia al eliminar la fuga.

Matrices de confusión en TEST, filas de clase real y columnas de predicha:

- LR componentes `[[581295, 560730], [103729, 264561]]`
- MLP componentes `[[617510, 524515], [108312, 259978]]`

### Conclusión: la fuga por proteína no inflaba las métricas

Eliminar por completo el solapamiento de proteínas entre particiones cuesta
0,0054 de ROC-AUC en la MLP y **mejora** 0,0077 en la LR. **El nivel de 0,66–0,68
es generalización real a proteínas no vistas**, no un artefacto.

Esto refuta la hipótesis de que el 0,680 de E2 estuviera inflado por los vecinos
inmediatos en TRAIN. La explicación del 0,7955 histórico sigue siendo su
partición **por fila**, que es una fuga mucho más severa: con 26 variantes
BLOSUM62 de la misma ventana repartidas por fila, TEST contenía casi duplicados
exactos de filas de TRAIN. La partición por primaria exacta ya eliminaba eso.

Por tanto el techo de rendimiento no se explica por fuga, ni por ruido de etiqueta
—D1 no tiene ni un grupo mixto por primaria—, ni por corrupción de embeddings.
Queda atribuido a la **representación y la formulación de la tarea**: la media
sobre 25 posiciones para una etiqueta que depende de un 8–11mero, y la ausencia
del alelo en la entrada.

### Las dos ejecuciones no habían convergido

| Época | LR componentes | MLP componentes | MLP primaria exacta (E2) |
|---:|---:|---:|---:|
| 1 | 0,534774 | 0,551828 | 0,536629 |
| 2 | 0,533056 | 0,541125 | **0,527658** |
| 3 | **0,520353** | **0,517833** | 0,542042 |

Log loss de VALIDATION. E2 toca su mínimo en la época 2 y empeora en la 3: se
sobreajusta. **Los dos modelos con partición por componentes descienden de forma
monótona y seguían mejorando al terminar la época 3.** Es coherente con que la
partición por componentes sea más difícil de sobreajustar, al no haber vecinos
casi idénticos que memorizar.

En consecuencia, 0,674668 es una **cota inferior** del rendimiento alcanzable con
este protocolo, y tres épocas son insuficientes. Repetir con 10 épocas es el
siguiente experimento de mayor valor por coste: unas tres horas por modelo.

### Artefactos

`results/nap_cnb_v2_protein_split/` contiene `build_components.py`,
`assign_splits.py`, `experiment.py`, el mapa `primary_components.npz`, las
asignaciones `row_splits.npz` y `component_assignment.npz`, los tamaños en
`component_sizes.json`, el resumen `split_summary.json`, el recibo `prepare.json`
y los subdirectorios `lr/` y `mlp/` con configuración, checkpoints, selección y
métricas.

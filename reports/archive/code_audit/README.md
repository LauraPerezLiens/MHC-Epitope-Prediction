# Auditoría de código NAP-CNB — informes originales

Los seis informes de la auditoría de código, unidos el 15 de diciembre de 2026
tal como se escribieron. Inicio en `ml_model_comparison`, commit `49c343b`, con
árbol limpio: 144 ficheros, 47.121 líneas y 510.113 rutas ignoradas enumeradas.

> ⚠️ **Describe el repositorio de aquel día, no el de hoy.** El commit `e7c2f2a`
> retiró 37 scripts de la cadena antigua y las sesiones del 27 nov y el 15 dic
> retiraron bastantes más, de modo que casi ningún enlace a código resuelve ya.
> **Se dejan como están a propósito:** reapuntarlos falsearía la auditoría. Para
> ver el código auditado, `git show 49c343b:<ruta>`.

El inventario del snapshot sigue al lado, en
[`file_inventory.csv`](file_inventory.csv).

1. [Cobertura de la auditoría](#1-cobertura-de-la-auditoría) — `coverage.md`
2. [Hallazgos de auditoría](#2-hallazgos-de-auditoría) — `findings.md`
3. [Cambios y compatibilidad](#3-cambios-y-compatibilidad) — `refactoring_changes.md`
4. [Validación](#4-validación) — `validation.md`
5. [Trabajo pendiente](#5-trabajo-pendiente) — `pending.md`
6. [Evaluación final de NAP-CNB](#6-evaluación-final-de-nap-cnb) — `final_assessment.md`

---

## 1. Cobertura de la auditoría

**Estado de cierre: 144/144 archivos originales revisados semánticamente y 1 archivo local adicional.** Las secciones intermedias conservan los puntos de continuación de cada sesión.

Snapshot inicial de `ml_model_comparison` en `49c343b`, árbol limpio al iniciar.

- **144 archivos y 47.121 líneas** leídos en su totalidad por el análisis automatizado. Se registraron tamaño y SHA-256, se analizó el AST de todos los Python, se resolvieron enlaces Markdown locales y se buscaron dependencias y candidatos a duplicación.
- **510.113 rutas ignoradas** enumeradas por Git y agregadas por raíz y extensión. El CSV agrega esas rutas para evitar versionar un listado de medio millón de artefactos. No se leyó su contenido ni se calculó su tamaño individual.
- La lectura automatizada no certifica el comportamiento de cada archivo línea a línea. El CSV identifica cada ruta incluida. Para revisión semántica completa siguen pendientes todas las rutas versionadas del CSV salvo `data_pipeline/block_reader.py`, `tests/test_block_reader.py` y `data_pipeline/nap_cnb_v2_batches.py`. Del resto se inspeccionaron contratos y secciones específicas cuando figuran en los hallazgos.
- El recuento y los hashes describen el estado anterior a las correcciones y a la creación de estos entregables.

### Continuación del bloque A

Árbol inicial con la corrección NPY y los informes previos sin commit, sobre `49c343b`. Se completó la revisión semántica de los siguientes seis archivos, **1.107 líneas en las versiones revisadas**.

| Archivo | Entradas, salidas y consumidores | Casos límite y cobertura |
|---|---|---|
| `rebuild_iedb/structures.py` | Indexa CSV por organismo e identificador normalizado, exige primaria exacta y referencia fijada, devuelve estado, predicción e identidad. `rebuild.py` consume la resolución y usa la codificación para contar pares. | La fixture de reconstrucción cubre ausencia, desajuste, ambigüedad, referencia sin verificar y recorte. La codificación depende de longitud fija en su consumidor. Conservar ubicación y contrato. |
| `rebuild_iedb/phase1_report.py` | Lee un resumen validado y tablas Parquet de evidencia, proteínas, holdouts y procedencia. Publica TSV, métricas JSON e informe Markdown. El README de reconstrucción documenta su CLI. | Verifica cardinalidades por posición, gaps, holdouts y footers. Falta fixture integral para el informe. Se identificó una escritura parcial posible y un caso límite de procedencia vacía. |
| `global_epitope_labels/build.py` | Compara cabeceras y manifiesto, lee CSV en lotes, actualiza conteos SQLite y su registro de lotes en la misma transacción, exporta Parquet y llama al validador. | Cubierto por fixtures de reconciliación, reinicio transaccional, respaldo desde RAM, alcance y protección de entradas. Revisar identificación de cambios de contenido en futuras versiones del manifiesto. |
| `global_epitope_labels/validate.py` | Reconstruye conteos en un índice independiente, coteja cada grupo Parquet, compara totales familiares y únicos y publica informes. CLI y constructor comparten `validate_locked`. | Las fixtures verifican evidencia exacta y detección de modificaciones del export. La comprobación independiente vuelve a recorrer las fuentes utilizadas. Su ubicación distingue validación de construcción. |
| `data_archiving/archive_inputs.py` | Comprime y verifica con Zstd, publica un recibo y solo entonces elimina el original. Consumido por el CLI propio y el concatenador rápido. | Revisados firma, fsync, recibos y reanudación. La corrección cubre edición de igual tamaño con fecha restaurada. Se conserva el formato del recibo y la ruta del módulo. |
| `tests/test_archiving.py` | Fixture temporal con Zstd, interrupciones simuladas y verificación de archivos antes y después. | Cubre corrupción, poco espacio, symlinks, límites de publicación y la nueva regresión de edición concurrente. Los mocks se limitan al punto de fallo. |

`rebuild_iedb/rebuild.py` tiene revisión parcial de configuración, recuperación por familia y publicación final. La siguiente lectura debe comenzar por sus líneas 1–599, que contienen normalización, adquisición, cachés, evidencia y extracción. Después revisar íntegramente el resto, `dataset_views.py`, `final_selection.py` y `recover_structures.py`, antes de dar por cerrado el bloque A.

### Constructor, módulos relacionados y comienzo de splits

Se completó el recorrido semántico de cinco archivos que sumaban **2.214 líneas** en la lectura inicial de esta tanda. Se conservan los registros de las tandas anteriores.

| Archivo | Responsabilidad, entradas y consumidores | Casos límite y cobertura |
|---|---|---|
| `rebuild_iedb/rebuild.py` | CLI de reconstrucción. Filtra exportaciones archivadas, resuelve referencias y evidencia, produce tablas por familia y reconcilia ventanas y procedencia. Agrega por primaria mediante SQLite. Sus firmas se consumen en recuperación y selección. | Fixtures de referencias y estructuras, elegibilidad, coordenadas, holdouts y reconciliación. El guardado transaccional del agregado acopla conteos y lotes completados. El directorio de trabajo y sus checkpoints presuponen entradas estables. A11 queda abierto. |
| `rebuild_iedb/final_selection.py` | Valida exclusiones y recuperaciones por ID, revisa C/H/E y recuentos, y publica el manifiesto y el informe por renombrado. El constructor de vistas consume el manifiesto. | Detecta suplementos superpuestos, sobrantes y cambios de recuento. Añadida prueba de informe con una familia sin positivos. La certificación real utiliza cardinalidades fijadas. |
| `rebuild_iedb/dataset_views.py` | Valida firmas de selección, une metadatos Arrow, conserva enlaces de procedencia, calcula vistas base y global y publica el conjunto desde un directorio temporal. El generador de splits reutiliza `load_manifest` y `require`. | Los chequeos rápidos cubren el contrato de lectura de las vistas. La prueba completa del constructor requiere insumos de producción o desacoplar cardinalidades y rutas en una fixture. La carga de familias y catálogos completos merece medición aislada. |
| `rebuild_iedb/recover_structures.py` | Lee gaps y referencias Parquet, poda grupos por estadísticas, cruza archivos de predicciones y escribe un overlay y su evidencia. La selección definitiva consume ese overlay. | `test_recover_structures` cubre la resolución y los recortes, con cobertura parcial de la publicación. Se deja pendiente la fixture de recuperación con inventario vacío. |
| `data_splitting/check_master_split.py` | Valida CSV históricos fila a fila en lotes, compara proporciones por clase y chunk y coteja metadatos NPY con mmap. Lo usa `neural_network/MLP/check_preparation.py` y puede invocarse desde shell. | Su contrato permite solapamiento histórico por grupo. La nueva prueba cubre arranque por ruta y por módulo. No se ejecutó contra CSV históricos. |

Siguiente archivo pendiente del bloque A: `data_pipeline/scripts/data_splitting/split_nap_cnb_v2.py`, desde la línea 1. Quedan los demás scripts de particionado y los subdirectorios pendientes del bloque A.

### Particionado, metadatos históricos y descarga

Se revisaron semánticamente cuatro archivos, **1.113 líneas** del snapshot al iniciar la tanda. Cobertura acumulada: **18 archivos**.

| Archivo | Contrato, dependencias y consumidores | Cobertura y decisión |
|---|---|---|
| `data_splitting/split_nap_cnb_v2.py` | Asigna por primaria exacta con BLAKE2b, semilla de 64 bits y módulo 10. Asocia representaciones y vistas por catálogo, valida cardinalidades y coteja procedencia histórica. Publica Parquet y JSON tras reabrir y reproducir asignaciones. | La prueba compara con un cálculo independiente, reordena, usa un slice Arrow y repite una clave. Conserva semilla, hash, buckets, dtypes de salida y ruta. Los diagnósticos de solapamiento por proteína son distintos de la exclusividad por primaria. |
| `data_splitting/split_data.py` | Lee chunks consecutivos del CSV, asigna por clase con generador inicializado por semilla y chunk, y reemplaza el CSV al completar. Provee funciones al validador histórico. | Las fixtures cubren redondeo, lotes, orden, contigüidad y semilla. Se añadió rechazo de etiquetas matriciales. Mantener separado del contrato D1. |
| `data_splitting/prepare_chunk_metadata.py` | Proyecta cinco columnas de CSV, recompone chunks físicos y publica tres NPY consumidos por el lector histórico. Valida códigos, offsets y longitud antes de compactar. | Nueva fixture de códigos que desbordan `uint8`. La agrupación comparte intención con `iter_physical_chunks`, pero hoy difiere en proyección, dtypes y diagnósticos. Posponer la extracción hasta probar equivalencia y recuperación. |
| `data_download/build_iedb_dataset.py` | Usa requests con reintentos y offset, acumula páginas por familia, escribe los CSV completos y deduplica eventos para el flujo histórico. Auditores de descarga importan los helpers de normalización. | Se conserva la normalización histórica y su ruta. No se ejecutaron consultas remotas. Los tests de auditoría cubren consumidores parciales, no la descarga y publicación de extremo a extremo. |

Siguiente archivo pendiente: `data_pipeline/scripts/data_classification/fetch_parent_proteins_fastas.py`, línea 1. Después seguir con `epitope_classification.py`, aumento y reordenación. No se reabrieron como lecturas completas los archivos ya registrados.

### Clasificación, aumento y reordenación históricos

Cinco scripts revisados íntegramente, **1.898 líneas** antes de los cambios. Cobertura acumulada del snapshot: **23 de 144 archivos**. Se volvieron a examinar únicamente las secciones de firma y recuperación del constructor ya registrado.

| Archivo | Responsabilidad y consumidores | Casos límite y decisión |
|---|---|---|
| `data_classification/fetch_parent_proteins_fastas.py` | Recoge URLs únicas de CSV históricos, prepara una sesión con retries y timeouts, consulta proveedores y registra accesión solicitada y resuelta antes de exportar FASTA por especie. Lo consumen la clasificación y el registro de referencias archivadas. | Validación HTTP y de prefijo insuficiente para acreditar identidad, según A28. Escritura parcial reproducida y corregida con fixture. No se contactaron proveedores. |
| `data_classification/epitope_classification.py` | Carga el mapa de FASTA, verifica coordenadas, genera filas por ventana y evidencia, y asigna IDs dentro del archivo. Consumen sus resultados los flujos históricos de estructuras, etiquetas y aumento. | Hay pruebas de coordenadas y puntuación. El procesamiento acumula filas en memoria y la normalización URL coincide con el descargador. Se preserva el comportamiento histórico. |
| `data_augmentation/generate_blosum62_variants.py` | Lee CSV históricos, conserva IDs y etiqueta original, y exporta original y derivados con búfer. Su salida alimentó la preparación histórica de bloques. | Las pruebas existentes comprueban cardinalidad y orden de variantes. Escribe CSV por segmentos sin marcador de publicación. Se conservó la metodología y no se generó ningún dataset. |
| `data_shuffling/reorder_chunks.py` | Particiona filas y vectores por bucket, conserva direcciones de origen, asigna IDs de grupo sin solapamiento y publica chunks y un catálogo de referencias SecondaryBERT. Los splits históricos consumen el CSV mezclado. | El marcador `INCOMPLETE` protege el flujo normal. La RAM depende de un chunk fuente y de los metadatos de un bucket, además de la salida pendiente. El script de recuperación comparte formato y log. |
| `data_shuffling/resume_reorder_chunks.py` | Reconstruye un prefijo desde log, comprueba direcciones, unicidad, formas y muestras de embedding, y publica checkpoints de offsets CSV. El reordenador lo invoca con `--resume`. | Separación entre auditoría inicial y reuso de checkpoint. La regresión cubre un hueco entre bloques comprometidos y recuperación normal de una cola. La manipulación de los archivos se probó solo en fixtures temporales. |

Siguiente archivo pendiente del bloque B: `data_pipeline/scripts/embeddings/primary_structure/generate_prott5_embeddings.py`, línea 1.

### Generadores e índices de embeddings

Cuatro scripts revisados íntegramente, **2.502 líneas** antes de los cambios. Cobertura acumulada **27 de 144**.

| Archivo | Contrato, consumidores y decisión |
|---|---|
| `primary_structure/generate_prott5_embeddings.py` | Generador histórico por CSV, deduplica claves preprocesadas solo dentro del chunk y expande vectores en el orden de las filas válidas. El índice maestro enlaza los arrays de características y metadatos. Tokeniza con padding y truncamiento y promedia posiciones activas en la precisión del encoder. Se eliminó el reuso inseguro de directorios, conservando el esquema para destinos nuevos. |
| `primary_structure/prott5_v2.py` | Generador offline con pesos firmados, inventario por clave original, precisión y runtime registrados, 26 tokens activos con EOS y media en float32. Los shards preceden a la confirmación transaccional SQLite con checksum combinado de claves y vectores. El adaptador v2 usa ordinales. Se verificaron en fixtures corrupción de vector, shard ausente y reanudación. |
| `secondary_structure/generate_secondary_bert_embeddings.py` | Generador histórico por grupo, IDs directos C/H/E, CLS/SEP excluidos del pooling, salida de 768 dimensiones. Cada rank relee CSV, trabaja sobre sus chunks y publica tres NPY independientes. El rango cero crea manifiesto e índices. Se conservan limpieza, precisión, partición por rank y huella de pesos. |
| `secondary_structure/secondarybert_v2.py` | Indexa referencias históricas por C/H/E exacta con cotejo CSV e índice. Conserva vectores nuevos y SHA-256 asociado a clave en SQLite. Reutiliza el encoder histórico con el contrato numérico del piloto. Su lector propio descomprime por shard solicitado y no mantiene caché entre llamadas. Se reprodujo un offset negativo en fixture. |

Siguiente archivo pendiente: `data_pipeline/scripts/embeddings/secondary_structure/check_secondary_embeddings.py`, línea 1. Quedan predicción estructural, concatenación y entrenamiento/validación del encoder. Las pruebas existentes de concatenación se ejecutaron como regresión, sin marcar su código como revisado semánticamente.

### Validación y predicción estructural

Tres archivos revisados completos, **2.237 líneas** antes del cambio. Cobertura semántica acumulada **30 de 144 archivos**.

| Archivo | Contrato y alcance |
|---|---|
| `embeddings/secondary_structure/check_secondary_embeddings.py` | Auditor histórico de NPY directos. Valida formas, recuentos, continuidad, IDs globales y de chunk, orden y unicidad. Mapea archivos y muestrea hasta 512 vectores por chunk. La prueba de finitud es muestral. Los CSV de índice y metadatos se comprueban por presencia, por lo que el checker no acredita correspondencia C/H/E por fila. El cambio impide convertir offsets fraccionarios de forma silenciosa. |
| `secondary_structure_prediction/add_secondary_structure.py` | Cruza URLs con predicciones completas y comprueba igualdad de la primaria en la ventana antes de anexar C/H/E. Produce CSV históricos, consumidos después por el generador. El último duplicado de URL domina en el mapa. Carga tablas completas y publica CSV directamente. |
| `secondary_structure_prediction/predict_secondary_structure.py` | Carga ProteinUnet, codifica secuencias completas en ventanas acolchadas y recompone probabilidades en solapamientos. Publica CSV que consume el paso de recorte. Verifica residuos y longitud del resultado. La forma y finitud del tensor devuelto por el modelo no tienen pruebas específicas. Se preserva el cálculo histórico. |

Se revisaron puntualmente el lector v2 y sus firmas para habilitar una ruta segura. El archivo protegido y el generador firmado conservan sus hashes. Siguiente archivo pendiente: `data_pipeline/scripts/embedding_concatenation/concatenate_primary_secondary.py`, línea 1.

### Concatenación y preparación del encoder

Tres archivos revisados íntegramente, **1.334 líneas** en las versiones de entrada. Cobertura acumulada: **33 de 144 archivos**.

| Archivo | Contrato y alcance |
|---|---|
| `embedding_concatenation/concatenate_primary_secondary.py` | El modo rápido lee ProtT5 por posición dentro del chunk y SecondaryBERT por ID de grupo. Contrasta referencias secundarias con manifiestos originales, escribe NPY por bloques y coteja todos los valores serializados. Publica recibos y retira `INCOMPLETE` al finalizar. Incluye modo histórico in-place, verificación solo lectura, caché SSD y archivo posterior. Se corrigió la falta de cotejo entre metadatos preparados e índices de origen. |
| `secondaryBERT/build_secondary_mlm_dataset.py` | Lee CSV de ProteinUnet, conserva C/H/E válido de longitud compatible, escribe representaciones tokenizadas y tres splits Parquet por fila con semilla. El entrenador y el validador consumen estos archivos. Retiene tablas completas, no impone exclusividad por proteína y publica cada archivo por separado. Preservado por compatibilidad. |
| `secondaryBERT/validate_secondary_mlm.py` | Planifica unidades Parquet, distribuye ventanas entre ranks, aplica máscara seudorrandómica y reduce pérdida, precisión y confusión C/H/E. Usa `val.parquet` y comprueba el número de ventanas. Se identificó el caso de cero posiciones enmascaradas y su dependencia de la partición por rank. No se cargó el modelo. |

Siguiente archivo: `data_pipeline/scripts/secondaryBERT/train_secondary_mlm.py`, línea 1.

### Entrenamiento MLM y auditoría de predicciones UniRef30

Dos archivos nuevos en cobertura, **1.652 líneas** en las versiones de entrada. Cobertura acumulada **35 de 144 archivos**. Se revisaron además los puntos de publicación y reducción de dos módulos ya registrados.

| Archivo | Contrato y alcance |
|---|---|
| `secondaryBERT/train_secondary_mlm.py` | Lee Parquet por unidades, elige hasta tres ventanas de 25 posiciones por registro, usa 27 tokens sin padding y forma etiquetas dinámicas con `-100` para posiciones ignoradas. Distribuye unidades y usa AdamW, clipping y GradScaler opcional. Construye un flujo VALIDATION para sanidad inicial, sin evaluación durante las épocas. Exporta pesos y tokenizer al final. Se añadió un rechazo coordinado de batches sin objetivos. |
| `secondaryBERT/audit_uniref30_secondary_structure_predictions.py` | Cruza FASTA con CSV por ID y clasifica ausencias por archivo faltante, residuo no estándar u otro motivo. Trabaja por chunk en RAM. Registra presencia de IDs, sin acreditar igualdad de secuencia ni validez de la predicción. Un ID FASTA repetido sobrescribe el previo en el diccionario y la auditoría publica el CSV directamente. Sin cambios de comportamiento. |

Siguiente archivo: `data_pipeline/scripts/secondaryBERT/predict_uniref30_secondary_structure.py`, línea 1.

### UniRef30 y verificación distribuida

Tres archivos revisados íntegramente, **842 líneas** en sus versiones de entrada. Cobertura acumulada **38 de 144**.

| Archivo | Contrato y alcance |
|---|---|
| `secondaryBERT/predict_uniref30_secondary_structure.py` | Lee FASTA en orden, conserva ID y secuencia con cada predicción, codifica un ejemplo por llamada y combina ventanas de 1.024 posiciones con solapamiento. La memoria depende de un registro, buffers de probabilidades y del conjunto de IDs del chunk. Publica dos CSV que consumen el constructor MLM y la auditoría. Se añadieron validaciones de IDs y tensores y staging. No lleva manifiesto de modelo, recibos de contenido ni reanudación. |
| `secondaryBERT/create_uniref30_fasta_chunks.py` | Reparte el FASTA representante por número de encabezados y conserva su orden literal. El predictor consume los chunks. Escribe directamente y un relanzamiento con menos registros puede dejar chunks viejos. Falta una prueba de publicación y retiro de residuos. Se conserva el formato. |
| `secondaryBERT/cluster_uniref50_to_uniref30_mmseqs.py` | Valida ejecutable e insumo, invoca MMseqs2 y comprueba presencia de dos resultados. El splitter usa el FASTA de representantes. No fija versión del binario, firma los insumos ni comprueba que los resultados correspondan a esta invocación. Sin cambios; no se ejecutó MMseqs2. |

Siguiente archivo del bloque C: `neural_network/MLP/dataset.py`, línea 1. Revisar en modo lectura mientras el motor histórico esté activo.

### Cargador, escalado y preflight histórico

Tres archivos revisados íntegramente, **1.845 líneas** de entrada. Cobertura acumulada **41 de 144**.

| Archivo | Contrato y alcance |
|---|---|
| `neural_network/MLP/dataset.py` | Descubre la disposición de características, lee metadatos por offset, accede a ProtT5 por posición y SecondaryBERT por grupo mediante LRU de mmap, restaura orden tras ordenar lecturas, selecciona batches 50/50 o naturales y calcula momentos por modalidad. El diagnóstico verifica cobertura por fila y finitud de batches, con limitaciones para árboles concatenados. El motor activo importa el módulo directamente, por lo que quedó en solo lectura. |
| `neural_network/MLP/fit_shuffled_scaler.py` | Ajuste TRAIN exhaustivo secuencial en modalidad separada. Usa contadores uint32 en disco y acumula por multiplicidad de grupo. Valida cobertura y publica un NPZ provisional mediante reemplazo. La preparación histórica invoca el script, pero no se ejecutó el CLI sobre datos reales. |
| `neural_network/MLP/check_preparation.py` | Preflight histórico de features, metadatos, scaler y comparación CSV opcional. Revisa dimensión, dominio de metadatos y concordancia del conjunto de chunks del scaler. No puede acreditar la población usada para ajustar el NPZ. Se mantuvo intacto por compatibilidad con el lanzador. |

Se inspeccionaron puntualmente imports, acumulación de métricas y ramas histórica/v2 de evaluación. El motor completo queda pendiente desde `neural_network/MLP/mlp_layernorm_shuffled_ladder100_dualeval.py`, línea 1.

### Motor compartido y ejecutables LR

Tres archivos revisados íntegramente, **2.332 líneas**. Cobertura semántica acumulada **44 de 144**.

| Archivo | Contrato y alcance |
|---|---|
| `neural_network/MLP/mlp_layernorm_shuffled_ladder100_dualeval.py` | Define LR afín y MLP 1792–512–128–1 para ambas modalidades, LayerNorm, ReLU y dropout. Usa BCE con logits sin pesos, AdamW y coseno con reinicios por época; el bucle no aplica AMP, clipping ni acumulación. Baraja chunks por época y balancea TRAIN por reciclaje y donantes TRAIN. Prefetch de un batch para CUDA histórico, SQLite v2 síncrono. El CLI vigente rechaza ejecución distribuida. Se revisaron ambas ramas de evaluación, cachés, acumuladores y recuperación. Sin cambios por ejecución activa. |
| `neural_network/logistic_regression/train.py` | Envoltorio LR balanceado, preflight, bloqueo, configuración y hash de scaler. Delega al motor compartido con monitor por chunk y dropout cero. La frecuencia de evaluación difiere de la MLP activa. |
| `neural_network/logistic_regression/train_natural.py` | Entrenamiento natural con una capa lineal, Adam y penalización L2 explícita, todos los TRAIN una vez por época. Selecciona por BCE de VALIDATION y evalúa TEST al final. ROC-AUC trapezoidal y average precision aproximados con 10.000 bins. Guarda estado de optimizador/cursor y exporta coeficientes. Sin cambios. |

Se revisó puntualmente la frontera de tipos del adaptador v2 ya cubierto. Siguiente punto: `neural_network/MLP/run_shuffled_pipeline.sh`, línea 1.

### Lanzadores históricos

Tres archivos revisados completos, **126 líneas** en las versiones de entrada. Cobertura acumulada **47 de 144**.

| Archivo | Contrato y alcance |
|---|---|
| `neural_network/MLP/run_shuffled_pipeline.sh` | Valida preparación existente y genera scaler TRAIN solo si falta. Bloquea el inode del propio script, configura hilos y reporta fase al fallar. No reconstituye splits ni inicia entrenamiento. |
| `neural_network/MLP/run_chunk_ladder100_dualeval.sh` | Valida layout y cantidad de chunks, fija un rank y defaults de GPU y semilla. Bloquea por directorio, lanza etapas en secuencia, prioriza recuperación sobre LAST y, para otra etapa nueva, inicializa con BEST anterior. Usa `tee` y marcadores por época. Protocolo histórico con selección TEST STAGE; preservado. |
| `neural_network/logistic_regression/run.sh` | Establece defaults de hilos y argumentos, delega a `train.py` y registra con `tee`. Python aplica el bloqueo del destino, mide hash del scaler y valida configuración al reanudar. Corregida la ruta del log al pasar `--output`. |

Se revisaron puntualmente los contratos de monitor y recuperación del motor ya inventariado. Siguiente punto: `data_pipeline/nap_cnb_v2.py`, línea 1, para auditar íntegramente la interfaz de contratos y planificación.


### Orquestación y preparación D1/v2

Cuatro archivos revisados íntegramente, **1.558 líneas de entrada**. Cobertura acumulada **51 de 144**.

| Archivo | Contrato y alcance |
|---|---|
| `data_pipeline/nap_cnb_v2.py` | CLI de lectura y planificación. Coteja manifiestos, sumas, nombres y tipos, footers, cabeceras NPY y consultas SQLite acotadas. Comprueba la clave y etiqueta declaradas de D1, dimensiones 1024 y 768, y el contrato publicado del split. Rechaza D2 por ausencia de un contrato actual. La comprobación de 25 caracteres en el catálogo secundario es puntual. No recorre filas para comprobar secuencias, etiquetas binarias, correspondencia por clave, variantes ni el determinismo de las asignaciones. |
| `data_pipeline/nap_cnb_v2_training_profiles.json` | Dos perfiles balanceados, semillas e hiperparámetros comunes y parámetros MLP de dropout y scheduler. Referencias relativas para scripts y evidencias. El JSON describe el preflight y carece de efectos operativos. Mantenerlo junto a su consumidor evita duplicar defaults del plan. |
| `docs/HISTORIAL.md` | Se cotejaron la unidad de observación de la base y de D1, el uso de TRAIN para el scaler, la ruta de datos común a LR/MLP y las políticas de evaluación. Los estados y medidas de recursos de la guía son observaciones fechadas. La guía documenta más garantías que las aplicadas por la CLI de metadatos. |
| `tests/test_nap_cnb_v2_training.py` | Fixtures de manifiestos, precedencia de perfiles y overrides, rechazo de combinaciones, aislamiento del preflight y cotejo de procedencia del scaler. El payload deliberadamente inválido en la prueba de procedencia fija el alcance de `METADATA_MATCH`. |

La CLI concentra presentación, consultas y planificación. Separar validadores especializados requeriría conservar los imports que usa el adaptador y las interfaces que usan las pruebas. Se conservó esa frontera. Siguiente archivo pendiente `tests/test_nap_cnb_v2_validation.py`, línea 1. Se añadió una prueba puntual sin contabilizar el resto del archivo.


### Pruebas de validación D1/v2

Tres archivos revisados por completo, **549 líneas de entrada**. Cobertura acumulada **54 de 144**.

| Archivo | Alcance y calidad de las pruebas |
|---|---|
| `tests/test_nap_cnb_v2_validation.py` | Fixtures de aritmética y referencias, códigos de salida, presupuesto de lectura Parquet, esquema y recuentos. Los catálogos usan claves repetidas y etiquetas de relleno; los NPY y SQLite simulados del manifiesto D1 son marcadores. Son fixtures estructurales, no evidencia de correspondencia científica. Se amplió la cobertura de esquemas, mutaciones de filas y corrupción de cabecera. |
| `tests/test_nap_cnb_v2_specialized_validation.py` | Usa NPY con cabecera real, SQLite real y Parquet de prueba; intercepta la apertura SQLite para verificar modo inmutable y rechazo de escritura. Cubre ausencia de archivos, formatos, recuentos y evidencia. Los bloques históricos y varios valores de blobs son marcadores. Se aisló cada causa de fallo del certificado SecondaryBERT y se probó pérdida de un recibo. |
| `tests/test_nap_cnb_v2_status.py` | Cubre enrutamiento de CLI, estados y restricciones de efectos secundarios mediante audit hook en subproceso. Los marcadores de texto evidencian que el estado rápido no lee payloads. Se contrastaron firma estadística, mutación y reemplazo por inode. |

Se mantuvo la reutilización de fixtures por composición entre módulos. La fragilidad principal es que varios casos solo cotejaban el estado global con múltiples causas de fallo. Se arregló un caso concreto. Se añadió una prueba puntual en `tests/test_nap_cnb_v2_batches.py`; la revisión integral de ese archivo sigue pendiente desde la línea 1.


### Batches y pruebas de preparación

Dos archivos revisados íntegramente, **506 líneas de entrada**. Cobertura acumulada **56 de 144**.

- `tests/test_nap_cnb_v2_batches.py`, líneas 1–387. Las fixtures pequeñas sustituyen solo el contrato de lanzamiento; el lector abre Parquet, NPY, SQLite y Zstd reales. Las pruebas verifican ordinals deliberadamente desordenados, concatenación, lotes cortos, almacenamiento retenido, TRAIN para escalado y ambas rutas CPU de integración. La fixture de release ejercita la fuente explícita con selección VALIDATION y TEST final. La prueba de barrera de checkpoints ya documentada no se amplió.
- `tests/test_preparation_validation.py`, líneas 1–119. La fixture compartida comprueba momentos TRAIN con multiplicidad secundaria, constantes y exclusión de filas retenidas; los mocks verifican cuándo se exige comparación CSV completa. Los casos negativos cubren ausencia, columnas, metadatos inválidos e inventario del scaler. Las dos rutas de ajuste tienen una cobertura complementaria y la preparación histórica quedó intacta.

Continuar en `tests/helpers.py`, línea 1. Es la fixture compartida de preparación que figura en el inventario.


### Fixtures compartidas y lanzadores de preparación

Dos archivos revisados íntegramente, **179 líneas**, para **58 de 144** acumulados.

- `tests/helpers.py`, líneas 1–59. Genera seis filas deterministas en un directorio temporal por prueba, con limpieza registrada antes de escribir. Emite CSV y NPY con grupo int64 en orden distinto del catálogo secundario, etiqueta int8, split uint8 y matrices float32 de 1024 y 768 columnas. El oráculo concatena mediante un orden explícito. El split sintético cruza grupos entre particiones para ejercitar el layout histórico. Parquet, NPZ y manifiestos D1 se crean en otras fixtures. El import de compatibilidad antepone una ruta a sys.path del proceso y puede influir en el orden de imports. Se conservó por sus consumidores del alias histórico.
- `tests/test_preparation_launcher.py`, líneas 1–120. Cubre ausencia, formato y conservación de fuentes con rutas temporales y Bash real. El stub de LR verifica destino de log y código de salida sin ejecutar el entrenador. Las instantáneas comparan bytes y excluyen locks. La ruta MLP prueba preparación y ajuste diminuto con la fixture, con exclusión del bloqueo concurrente como caso independiente.

El lector Zstd recibió pruebas puntuales en el archivo de batches ya revisado. Continuar en `tests/test_dataset_and_mlp.py`, línea 1.


### Pruebas de entrenamiento y evaluación LR/MLP

Tres archivos revisados íntegramente, **394 líneas de entrada**. Cobertura acumulada **61 de 144**.

- `tests/test_dataset_and_mlp.py`, líneas 1–94. Oráculo de embeddings exactos con orden arbitrario y petición duplicada, modalidades separadas/concatenadas, momentos TRAIN ponderados por ocurrencia, marcador incompleto y paso CPU de MLP. El roundtrip manual coteja modelo, RNG y scheduler. Se añadió cotejo de cursor y momentos AdamW y comprobación de gradientes presentes.
- `tests/test_logistic_regression.py`, líneas 1–108. CLI natural temporal con batch final incompleto de TRAIN, VALIDATION por época, TEST al final, extensión de corrida y rechazo al cambiar tasa de aprendizaje. El oráculo de métricas calcula confusión, ROC-AUC y average precision de histograma. El caso multi-GPU usa un checkpoint temporal portable.
- `tests/test_logistic_regression_balanced.py`, líneas 1–192. Verifica métricas compartidas, agregación exacta ROC-AUC con empate, sampler y donante, monitor TEST estratificado, launcher y extensión de corrida. Se incorporó conservación de etiqueta por fila y rechazo implícito de filas ajenas a TRAIN para la fixture de un chunk.

Los tests de paso elemental no recorren las ramas de AMP, clipping ni reanudación completa. El motor histórico revisado previamente no aplica AMP ni clipping en esta ruta. Se dejó la selección histórica y el hook v2 bajo sus tests existentes. Siguiente punto `tests/test_data_preparation.py`, línea 1.


### Pruebas de preparación y seguimiento

Dos archivos revisados completos, **214 líneas de entrada**. Cobertura acumulada **63 de 144**.

- `tests/test_data_preparation.py`, líneas 1–176. Revisa restauración CSV/chunks, publicación interrumpida con fallo inyectado, fixtures de aumento, asignación por primaria y reparto histórico por fila, tipos de metadatos y coordenadas inclusivas. Las pruebas usan datos temporales y oráculos explícitos. No recorren datasets certificados. Se reforzaron el tamaño de lote y los códigos uint8 fuera de dominio.
- `tests/test_audit_followup.py`, líneas 1–38. Verifica solapamiento y coordenadas, ausencia parcial, límite de igualdad de vectores, distancias y coseno indefinido. Sus fixtures comprueban cálculos locales sin depender de artefactos externos. No se detectó duplicación que justificara extraer utilidades.

Se añadió una prueba puntual de average precision al archivo de LR natural previamente contabilizado. Siguiente archivo pendiente `tests/test_embedding_concatenation.py`, línea 1.


### Concatenación y almacenamiento ProtT5

Dos archivos revisados íntegramente, **437 líneas de entrada**. Cobertura acumulada **65 de 144**.

- `tests/test_embedding_concatenation.py`, líneas 1–338. Compara matrices completas con oráculo independiente, grupos no consecutivos, metadatos intercambiados, formas y finitud. Las pruebas de publicación cubren interrupción, reanudación, bloqueo y verificación rápida frente a SHA-256 completo, con comprobantes nuevos y antiguos. Las fixtures ejercitan archivos reales temporales y los mocks limitan fallos, argumento CLI o instrumentación de hash. Se añadieron distintas longitudes de lote con NPY Fortran y un intercambio que aísla el payload.
- `tests/test_prott5_v2.py`, líneas 1–99. El encoder simulado registra claves y produce matrices deterministas. Se comprueban reanudación por lote, corrupción posterior, shard ausente, direcciones fraccionarias, preservación del índice histórico y diferencia entre entrada normalizada e identidad original. No cubre inferencia del modelo ni su procedencia científica.

Continuar en `tests/test_source_audits.py`, línea 1.


### Pruebas de fuentes y observaciones modificadas

Dos archivos revisados íntegramente, **206 líneas de entrada**. Cobertura acumulada **67 de 144**.

- `tests/test_source_audits.py`, líneas 1–167. Las fixtures CSV/FASTA/Parquet verifican isoformas, versiones y ausencia de transferencia entre padres. NPY, pandas y SQLite verifican colisión de digest, distinción por modalidad y etiqueta, filtro de originales y comparación por dirección. Se añadió rechazo de posición destino inválida. No se ejecutaron auditorías sobre datos reales.
- `tests/test_iedb_modified_audit.py`, líneas 1–39. Cubre clasificación de anotación modificada, clave con referencia/versiones y coordenadas, y distinción de ensayos repetidos y entidades distintas. La fixture SQLite evita dependencias remotas. Los recuentos de clases tienen oráculo explícito.

Siguiente ruta `tests/test_iedb_download_audit.py`, línea 1.


### Descarga y evidencia pendiente IEDB

Dos archivos revisados íntegramente, **123 líneas de entrada**. Cobertura acumulada **69 de 144**.

- `tests/test_iedb_download_audit.py`, líneas 1–65. Fixtures en memoria para preservación de versión de fuente, coordenadas ausentes, nombre ambiguo, diferencia de filtro, límites de ventana y paginación. Se comprueba orden, identidad y manifiesto de páginas, además de rechazo de objetos que no son registros. El callable local simula el límite de transporte. No prueba la red ni escribe datos.
- `tests/test_iedb_pending_evidence.py`, líneas 1–58. Referencias y consultas representadas por diccionarios y objetos `Reference`. Oráculos explícitos de posición, falta de referencia, contexto incompatible y alcance familiar de claves. La fixture no valida formatos HTTP, la completitud del corpus ni la identidad de vectores. Mantener independientes los casos evita acoplar sus mutaciones.

Siguiente ruta `tests/test_global_epitope_labels.py`, línea 1, según el inventario.


### Etiquetas globales y reconciliación estructural

Dos archivos revisados íntegramente, **192 líneas de entrada**. Cobertura acumulada **71 de 144**.

- `tests/test_global_epitope_labels.py`, líneas 1–143. CSV temporal para todas las familias, preservación de texto, agrupación exacta, conflictos y evidencia agregada. Prueba recuperación de exportación y del índice SQLite en disco/RAM, manipulación de Parquet, límites por fuente y separación de directorios. Las nuevas aserciones comparan pares de etiquetas por fila y tipos físicos; se añadió cobertura de CSV vacío y tokens inválidos.
- `tests/test_rebuild_iedb_structures.py`, líneas 1–49. Gzip, CSV y Parquet temporales con un registro local simulado. Verifica ambigüedad, incompatibilidad, ausencia y requisito de referencia verificada. La reconciliación coteja recorte, etiqueta y cardinalidad de pares. No verifica valores de embeddings.

Siguiente ruta `tests/test_recover_structures.py`, línea 1.


### Recuperación estructural e integridad de SecondaryBERT

Dos archivos revisados íntegramente, **177 líneas de entrada**. Cobertura **72 de 144** del inventario base, más un archivo local fuera del inventario.

- `tests/test_recover_structures.py`, líneas 1–38. Cubre alias por identidad completa, conflicto de estructuras, longitud, coordenadas y rechazo de sobreescritura de una predicción. Las nuevas fixtures prueban publicación sin pendientes y Parquet de posiciones dispersas con recuento esperado.
- `tests/test_secondary_mlm_integrity.py`, líneas 1–139. Archivo local fuera del inventario. Cubre máscaras vacías, pérdida y perplejidad de logits simulados, interrupción y repetición del constructor, predicciones malformadas e IDs duplicados. Se ejecutan operaciones CPU, ramas de publicación y mocks de transporte al modelo. Las pruebas no cargan pesos ni comprueban DDP real, identidad de vectores o recuperación de checkpoints.

Siguiente ruta del inventario `tests/test_rebuild_iedb.py`, línea 1.


### Reconstrucción y documentación de pruebas

Dos archivos del inventario revisados íntegramente, **273 líneas de entrada**. Cobertura **74 de 144**, más un archivo local adicional revisado anteriormente.

- `tests/test_rebuild_iedb.py`, líneas 1–242. Las fixtures locales cubren referencias exactas, proyección, evidencia ambigua, límites de ventanas, duplicados de evidencia, holdouts, agrupación global, configuración de reanudación y separación de entradas y salidas. El stub de registro mantiene fuera la red y deja reales JSONL gzip, Parquet y reconciliación. El oráculo recorre ahora todas las ventanas del caso simple.
- `tests/README.md`, líneas 1–31. Documenta dependencias, tests sintéticos, checksums rápidos frente a completos, preparación y checkpoints. Se añadió el alcance de las pruebas de reconstrucción y staging.

Se amplió puntualmente `tests/test_recover_structures.py`, ya contabilizado. Siguiente ruta `data_pipeline/docs/data_and_models.md`, línea 1.


### Inventario de datos y entrada del pipeline

Dos documentos revisados íntegramente, **176 líneas de entrada**. Cobertura **76 de 144** del inventario, más un archivo local revisado anteriormente.

- `data_pipeline/docs/data_and_models.md`, líneas 1–123. Revisadas procedencia, formatos, rutas, ventanas, splits, embeddings, integridad, modelos y métricas de validación. Contraste con reconstrucción, vistas D1, motor, lectores y tests previos. No se recertificaron cifras de logs históricos.
- `data_pipeline/README.md`, líneas 1–53. Revisado diagrama, rutas de módulos, entorno, interpretación de datos y alcances de partición.

Siguiente ruta `data_pipeline/scripts/README.md`, línea 1.


### Guías de ejecución y particionado

Dos archivos revisados íntegramente, **119 líneas de entrada**. Cobertura **78 de 144** del inventario, más un archivo local revisado en tandas anteriores.

- `data_pipeline/scripts/README.md`, líneas 1–83. Contraste de secuencia de módulos, prerrequisitos, rutas y argumentos de los cuatro diagnósticos con los parsers y rutas de salida. Las referencias de entrenamiento y embeddings se cotejaron con el inventario técnico existente.
- `data_pipeline/scripts/data_splitting/README.md`, líneas 1–36. Contraste de las tres CLI, ratios y semilla, escritura del CSV y arrays, chequeo posterior y escalado ajustado a TRAIN. Fixtures existentes de preparación cubren estas fronteras.

Siguiente ruta `data_pipeline/scripts/data_archiving/README.md`, línea 1.


### Archivado y restauración

Dos documentos revisados íntegramente, **47 líneas de entrada**. Cobertura **80 de 144** del inventario, más un archivo local revisado anteriormente.

- `data_pipeline/scripts/data_archiving/README.md`, líneas 1–28. Contraste con CLI, selección, compresión, recibos, retirada y restauración histórica.
- `data/used_data/README.md`, líneas 1–19. Contraste de checksum y extracción GNU tar con el flujo de archivos históricos y alcance de publicación.

Se inspeccionaron puntualmente archivador y tests ya contabilizados. Siguiente ruta `data/README.md`, línea 1.


### Inventarios de datos y pesos locales

Dos archivos revisados íntegramente, **32 líneas de entrada**. Cobertura **82 de 144**, más un archivo local revisado anteriormente.

- `data/README.md`, líneas 1–18. Cotejados árboles, exclusión Git, procedencia documental, metadatos, marcadores, archivos históricos y consumo de la MLP. Se enlazó el contrato D1 y se separó del histórico y de D2.
- `model/README.md`, líneas 1–14. Cotejados formatos, entornos, rutas, exclusión Git y carga de checkpoints. Se distinguió la ruta local y verificada de ProtT5 v2 de la ruta histórica.

Siguiente archivo `reports/README.md`, línea 1.


### Inventario de informes y resultados

Dos archivos revisados íntegramente, **29 líneas de entrada**. Cobertura **84 de 144**, más un archivo local revisado anteriormente.

- `reports/README.md`, líneas 1–12. Cotejados columnas, cardinalidades y alcance del CSV histórico agregado. Se enlazaron procedencia e interpretación de resultados.
- `results/README.md`, líneas 1–17. Cotejados rutas y artefactos de la MLP histórica con las auditorías del motor y lanzadores, y contraste con v2 y LR natural. Se documentaron selección, solapamiento y requisitos de trazabilidad.

Siguiente ruta `docs/HISTORIAL.md`, línea 1.


### Historial experimental y ejemplo sintético

Dos archivos revisados, **992 líneas de entrada**. Cobertura **86 de 144**, más un archivo local revisado anteriormente.

- `docs/HISTORIAL.md`, líneas 1–968. Revisados cronología, tablas, definiciones de poblaciones, decisiones, comandos históricos y disponibilidad de fuentes. Se cotejaron mediante lectura y comprobación numérica las tres trayectorias TEST de la sección 17 y la suma de las matrices de confusión Best/Last.
- `examples/README.md`, líneas 1–24. Revisados requisitos, opciones y distinción de inferencia CPU sintética, entrenamiento y prueba de recuperación. No hubo cambios en este documento.

Siguiente ruta `examples/synthetic_mlp.py`, línea 1.


### Ejemplo sintético y CI CPU

Dos archivos revisados íntegramente, **198 líneas de entrada**. Cobertura **88 de 144**, más un archivo local revisado anteriormente.

- `examples/synthetic_mlp.py`, líneas 1–145. Generación sintética en dos chunks, loader por filas, alineamiento, scaler TRAIN, inferencia CPU, semillas, argumentos y temporales. Se añadió la comprobación de split por ID al oráculo.
- `.github/workflows/cpu-checks.yml`, líneas 1–53. Revisados disparadores, permisos, cancelación, dependencias instaladas, pruebas CPU, sintaxis e inferencia. La lectura estática no acredita ejecución en GitHub. No se modificó CI.

Siguiente ruta `env/README.md`, línea 1.

### Entornos, contratos operativos y diagnósticos


#### Entorno, formato y ejemplo

- `env/README.md` — líneas 1–52
- `env/nap_env.yml` — líneas 1–237
- `env/proteinunet_env.yml` — líneas 1–11
- `env/requirements-ci.txt` — líneas 1–8
- `.gitignore` — líneas 1–62
- `pyproject.toml` — líneas 1–7
- `examples/benchmark_block_reader.py` — líneas 1–72
- `tests/__init__.py` — archivo vacío, marcador de paquete

#### Guías de modelos y preparación histórica

- `neural_network/README.md` — líneas 1–7
- `neural_network/logistic_regression/README.md` — líneas 1–31
- `neural_network/MLP/README.md` — líneas 1–69
- `data_pipeline/scripts/data_download/README.md` — líneas 1–23
- `data_pipeline/scripts/embedding_concatenation/README.md` — líneas 1–56
- `data_pipeline/scripts/data_shuffling/README.md` — líneas 1–32
- `data_pipeline/scripts/data_augmentation/README.md` — líneas 1–31
- `data_pipeline/scripts/data_classification/README.md` — líneas 1–38
- `data_pipeline/scripts/secondary_structure_prediction/README.md` — líneas 1–36
- `data_pipeline/scripts/embeddings/README.md` — líneas 1–88
- `data_pipeline/scripts/secondaryBERT/README.md` — líneas 1–89

#### Fuentes y reconstrucción

- `data_pipeline/scripts/global_epitope_labels/README.md` — líneas 1–66
- `data_pipeline/scripts/source_audits/README.md` — líneas 1–60
- `data_pipeline/scripts/rebuild_iedb/README.md` — líneas 1–67
- `data_pipeline/scripts/rebuild_iedb/pilot_selection.json` — líneas 1–41
- `docs/PIPELINE.md` — líneas 1–34

#### Evidencia y diagnósticos

- `reports/reorder_chunk_label_counts_20261110.csv` — líneas 1–14500
- `data_pipeline/scripts/check_group_splits.py` — líneas 1–134
- `data_pipeline/scripts/check_sampled_modalities.py` — líneas 1–195

Se contrastaron formato de snapshots, paquetes directos, exclusiones de artefactos, opciones CLI y límites de publicación. El benchmark lee únicamente NPY sintéticos temporales, informa medianas y RSS de proceso y no acredita rendimiento en producción. Se revisaron fases históricas, correspondencia de claves, muestras, reanudación y relación con D1 y D2. El CSV se verificó registro por registro, incluidos orden, consistencia, porcentaje y chunk final. Los diagnósticos comparan grupos o vectores muestreados mediante referencias locales y escriben informes por archivo.

#### Diagnósticos históricos adicionales

- `data_pipeline/scripts/find_label_contradictions.py` — líneas 1–191. Extracción de CSV, firmas de reanudación, acumulación transaccional SQLite, exportación de filas y procedencia.
- `data_pipeline/scripts/measure_primary_mutations.py` — líneas 1–160. Muestreo fijo, chequeo de direcciones, comparación descriptiva, escalado e informes. Reutiliza el orden histórico y depende de la correspondencia declarada.

Total de esta tanda **29 archivos y 16.397 líneas de entrada**. Cobertura **117 de 144**, más un archivo local previo. Continuar en `data_pipeline/scripts/iedb_download_audit/audit.py`, línea 1.


### Auditoría de descarga IEDB y diagnósticos

Revisados íntegramente cinco archivos del inventario. Cobertura acumulada **122 de 144**, con un archivo local contabilizado por separado.

- `data_pipeline/scripts/iedb_download_audit/audit.py` — líneas 1–327. Relectura del tar, preservación de claves y procedencia, filtros comparativos, recuentos y publicación.
- `data_pipeline/scripts/iedb_download_audit/impact.py` — líneas 1–96. Agrupación de ventanas por padre y estado, consulta de referencias locales y salida JSON.
- `data_pipeline/scripts/iedb_download_audit/supplement.py` — líneas 1–113. Continuidad de índices por origen, vínculos y transformación de archivos de resultados.
- `data_pipeline/scripts/iedb_download_audit/live.py` — líneas 1–150. Parámetros, transporte con timeout y reintento acotado, verificación de rangos y recibos JSON.
- `data_pipeline/scripts/iedb_download_audit/report.py` — líneas 1–112. Uniones de resúmenes, comprobaciones de recuentos y texto de una campaña histórica.

Se revisaron puntualmente dos diagnósticos ya contabilizados para reproducir y corregir C28 y C29. Continuar en `data_pipeline/scripts/iedb_modified_audit/audit.py`, línea 1.


### Auditoría IEDB modificada

Cuatro archivos revisados íntegramente, **843 líneas de entrada**. Cobertura acumulada **126 de 144**, más un archivo local previo.

- `data_pipeline/scripts/iedb_modified_audit/audit.py` — líneas 1–320. Ingesta SQLite, marcadores, caché HTTP, unión de evidencias, intervalos y exportación. Se corrigió el orden de validación del marcador.
- `data_pipeline/scripts/iedb_modified_audit/blosum.py` — líneas 1–49. Selección por familia y motivo; cotejo de direcciones históricas y de metadatos por bloque.
- `data_pipeline/scripts/iedb_modified_audit/impact.py` — líneas 1–219. Consulta de Parquet, agregados por posición y clave, contrafactual y huella estimada del layout.
- `data_pipeline/scripts/iedb_modified_audit/report.py` — líneas 1–255. Agregados, tablas y relato de la campaña histórica, con comprobaciones de recuento y publicaciones individuales.

Se retomó puntualmente `iedb_download_audit/audit.py` para los dos riesgos solicitados. Continuar en `data_pipeline/scripts/iedb_pending_audit/audit.py`, línea 1.


### Evidencia pendiente y contratos publicados

Siete archivos revisados íntegramente, **1.120 líneas de entrada**. Cobertura acumulada **133 de 144**. El archivo local previo sigue separado.

- `data_pipeline/scripts/iedb_pending_audit/audit.py`, 1–413. Claves, caché, reintentos, enlaces, evidencia por coordenadas y publicación por archivo.
- `data_pipeline/scripts/iedb_pending_audit/impact.py`, 1–202. Reconciliación por posición, contrafactual, apoyo independiente y agregación por clave.
- `data_pipeline/scripts/iedb_pending_audit/report.py`, 1–139. Coherencia del resumen, tablas y límites de la campaña.
- `README.md`, 1–139 de entrada. Comandos de metadatos, estados, preflight, setup y evaluación histórica/v2.
- `docs/PIPELINE.md`, 1–97. Identidad por clave, hashes y ordinals, recibos, comandos históricos y dependencias locales.
- `docs/PIPELINE.md`, 1–60. Evidencia limitada a la muestra, recortes e identidad de predicciones frente a vectores.
- `docs/PIPELINE.md`, 1–70. Inventario, trazabilidad, límites de reutilización y distinción explícita entre estimaciones, observaciones y escenario planificado.

Siguiente ruta `data_pipeline/scripts/source_audits/exact_embeddings.py`, línea 1.

### Auditorías de fuentes

Cuatro archivos revisados íntegramente, 1.125 líneas de entrada. Cobertura acumulada **137 de 144**.

- `data_pipeline/scripts/source_audits/exact_embeddings.py`, 1–428. Direcciones originales, igualdad exacta, metadatos de barajado y almacenamiento intermedio.
- `data_pipeline/scripts/source_audits/investigate_embedding_cases.py`, 1–193. Correspondencia estructural, clases de representación, métricas y resultados vacíos.
- `data_pipeline/scripts/source_audits/omitted_epitopes.py`, 1–286. Desambiguación de FASTA, límites de intervalo, evidencia y deduplicación de ventanas.
- `data_pipeline/scripts/source_audits/recover_epitope_coordinates.py`, 1–218. Ocurrencias solapadas, conciliación de categorías y agrupación de candidatos.

Siguiente ruta `docs/HISTORIAL.md`, línea 1.

### Cierre del inventario original

Siete archivos documentales revisados íntegramente, 1.240 líneas de entrada.

- `docs/HISTORIAL.md`, 1–232. Dependencias, etapas de migración y alcance de los validadores propuestos.
- `docs/HISTORIAL.md`, 1–156. Cronología, definiciones de evidencia, comparabilidad de métricas y límites de D1.
- `docs/PIPELINE.md`, 1–112. Formatos, unidades, estimaciones, mediciones y límites de caché.
- `docs/PIPELINE.md`, 1–265. Claves, procedencia, cardinalidades, asignación y contrato D1.
- `docs/PIPELINE.md`, 1–112. Inventario de fase 3B, clasificación y dependencias de conservación.
- `docs/HISTORIAL.md`, 1–90. Alcance histórico de costes, mediciones y propuestas previas a la certificación.
- `reports/NAP_CNB_repository_audit.md`, 1–273. Alcance de la medición, dependencias, huellas y escenarios de recuperación.

Cobertura acumulada **144 de 144**. El archivo local adicional se contabiliza por separado. No queda una ruta de continuación en el inventario original.

---

## 2. Hallazgos de auditoría

Las líneas corresponden al snapshot inicial salvo indicación. Los indicios estáticos necesitan verificar el contrato de cada entrada antes de modificarlo.

| ID y tipo | Evidencia | Impacto y severidad | Solución, riesgo y prueba | Estado |
|---|---|---|---|---|
| A1 · BUG | `data_pipeline/block_reader.py:108`. Una solicitud por encima de `max_bytes` abría el archivo y expulsaba un bloque de una caché llena antes de rechazarla. La fixture registró aperturas `[10, 20, 10]` en vez de `[10]`. | Baja. E/S y pérdida de localidad por una solicitud inválida. | Comprobar el tamaño antes de abrir o alterar LRU. Riesgo bajo, cubierto con fixture y suite. | Corregido |
| A2 · DEUDA TÉCNICA | `setup_logging` tiene cuerpo AST idéntico en `epitope_classification.py:42`, `fetch_parent_proteins_fastas.py:60`, `generate_prott5_embeddings.py:64` y `predict_secondary_structure.py:64`. `fasta_to_sequence` coincide en `epitope_classification.py:77` y `predict_secondary_structure.py:105`. | Baja. Cambios de logging o parseo podrían divergir. | Comprobar globals, firmas, imports y ejecución directa de los cuatro consumidores antes de una extracción. Mantener wrappers si el CLI depende de las rutas. | Pendiente |
| A3 · DEUDA TÉCNICA | `check_secondary_embeddings.py:182` contiene una función de 1.101 líneas. El `main` del motor histórico en `mlp_layernorm_shuffled_ladder100_dualeval.py:1428` ocupa 560 líneas. | Media. Es difícil aislar cobertura, evaluación y recuperación. | Separar responsabilidades únicamente con pruebas de equivalencia, especialmente de informes, checkpoints y reanudación. El motor activo conserva su código. | Pendiente |
| A4 · RIESGO | `nap_cnb_v2_batches.py:74` carga columnas completas de inventario y splits, ordena y conserva índices compactos. En `:141` el acceso a archivo histórico decodifica una matriz por fallo de caché con un tope de 320 MiB por archivo. | Media. Pico de RAM y lecturas repetidas pueden dominar coste en producción. | Medir RSS y fallos de caché con un piloto acotado. Las tasas de NPY directo no representan Zstd. | Pendiente |
| A5 · RIESGO | `nap_cnb_v2_batches.py:91` comprueba el límite superior de códigos. La certificación usa códigos 0–2. Una entrada de tipo firmado debe rechazarse o validar también el límite inferior si se admite fuera del esquema certificado. | Media. Una entrada externa malformada podría quedar excluida de todos los splits. | Reproducir con un footer y asignaciones inconsistentes en fixture. Confirmar el guardado por contrato antes de añadir defensa redundante. | Pendiente |
| A6 · DEUDA TÉCNICA | `StreamingBinaryMetrics` exporta ROC-AUC, pérdida y recuentos de confusión. La guía v2 documenta que PR-AUC no aparece en la salida actual. | Media. PR-AUC y average precision serían útiles para prevalencia natural y requieren definición explícita. | Definir una salida versionada, método exacto o aproximado y casos de clase ausente. Conservar métricas históricas publicadas. | Pendiente |
| A7 · RIESGO | La prueba integral del hook v2 en `tests/test_nap_cnb_v2_batches.py:188` comprueba checkpoint seleccionado y TEST único. La restauración aislada de estados no demuestra equivalencia de una corrida v2 interrumpida. | Media. Falta evidencia de continuidad y granularidad de recuperación. | Comparar una corrida planificada con otra reanudada desde el último chunk confirmado, con fixture de CPU. | Pendiente |
| A8 · RIESGO CIENTÍFICO | La unidad de partición D1 es la primaria exacta. La certificación no exige independencia por proteína o familia homóloga. BLOSUM62 histórico conserva etiquetas heredadas y una asignación heredada distinta. | Media. La interpretación de generalización depende de la similitud entre splits y del origen de las etiquetas. | Auditar similitud de forma independiente cuando exista presupuesto y autorización. Conservar D1 y su política de etiquetas. | Pendiente |
| A9 · DEUDA TÉCNICA | Los documentos de organización inicial, reutilización y plan de refactorización conservan decisiones de fases anteriores. Los contratos actuales aparecen en la guía de datasets y la de entrenamiento. | Baja. El lector puede orientarse mediante un documento que corresponde a una fase anterior. | Índice documental con enlaces vigentes y referencias históricas. Conservar archivos y rutas. | Corregido para navegación |

### Continuación del bloque A

| ID y tipo | Evidencia | Impacto, solución y estado |
|---|---|---|
| A10 · BUG | `data_archiving/archive_inputs.py:21` y comprobación previa a `unlink`. Una fixture modificó el original justo después de publicar el recibo, conservando tamaño y restaurando `mtime`. La versión anterior eliminó el original editado. | Alta para integridad de fuentes. Se añadió `ctime_ns` a la comparación en vivo. El recibo conserva sus cuatro campos. La fixture prueba que el original editado sobrevive y que el reintento rechaza el comprimido de contenido anterior. Corregido. |
| A11 · RIESGO | `rebuild_iedb/rebuild.py:1009` usa ruta, tamaño y `mtime`; los checkpoints familiares se aceptan en `:637`. `global_epitope_labels/build.py:75` usa tamaño y `mtime`; en `:152` omite familias completadas. | Media. Los metadatos no prueban identidad de contenido. El validador de etiquetas relee las fuentes antes de publicar su resultado y puede detectar discrepancias en las filas exportadas o el índice. Falta probar en fixtures una edición de igual tamaño con fecha restaurada al reanudar ambos constructores. Cualquier cambio de firma debe respetar manifiestos anteriores. Pendiente. |
| A12 · RIESGO | `rebuild_iedb/phase1_report.py:29` usa `all()` sobre IDs de evidencia de filas positivas; una lista vacía se evaluaría como soporte exclusivamente desplazado. En `:202` el Markdown se escribe directamente tras publicar JSON y TSV. | Baja. La primera condición requiere comprobar si puede llegar una fila positiva sin procedencia desde un build validado. Una interrupción puede dejar solo el Markdown incompleto. Probar una fixture de informe antes de tocar reglas de validación o publicación. Pendiente. |

### Reconstrucción y primera validación histórica de splits

| ID y tipo | Evidencia e impacto | Estado |
|---|---|---|
| A13 · BUG | `rebuild.py:1017`. La protección de rutas omitía la carpeta de estructuras y las cachés de referencia opcionales. Una salida dentro de cualquiera de ellas superaba la primera barrera. Impacto medio por mezcla de entradas y resultados. | Corregido. Una fixture verifica rechazo temprano y ausencia de salida para ambos directorios. |
| A14 · BUG | `final_selection.py:200`. Ordenar pérdidas relativas dividía entre cero para una familia sin positivos. El resto del informe ya admite ese denominador al formatear porcentajes. Impacto bajo en variantes del informe. | Corregido. Las familias sin denominador conservan su fila y quedan fuera del ranking. |
| A15 · BUG | `check_master_split.py:16`. El import de un hermano solo resolvía como script directo o con la ruta modificada. Fallaba `python -m …check_master_split --help`. Impacto bajo, limita el uso como módulo. | Corregido. Se verificaron ambas invocaciones. |
| A16 · RIESGO | `recover_structures.py` publica `proteins.tsv` a partir de `proteins[0]`. Si un build validado no tiene gaps, el camino llega a una lista vacía. La entrega histórica reportó gaps. | Pendiente. Definir si un overlay vacío se publica o se omite y probar el consumidor de la selección. |
| A17 · RIESGO | `dataset_views.py` lee familias completas y luego la vista base entera para resolver máximos y estadísticas; las rutas de catálogos son relativas al directorio de trabajo. | Pendiente. Medir RSS con muestra y verificar el contrato de invocación antes de cambiar el procesamiento o rutas. |

### Particionado y metadatos

| ID y tipo | Evidencia | Impacto y estado |
|---|---|---|
| A18 · BUG | `split_nap_cnb_v2.py:43`. Arrow omite los nulos en `all` por defecto. Una clave nula interior pasaba al recorrido del buffer de longitud fija. | Medio en entradas malformadas. El catálogo certificado ya comprueba cardinalidad y unicidad antes de llamar. El helper rechaza nulos explícitamente. Corregido. |
| A19 · BUG | `split_nap_cnb_v2.py:56`. Una etiqueta 2 con código 0 se contaba en la celda negativa de VALIDATION. | Medio. Podía producir un informe de distribución incorrecto sin error. Se validan etiquetas binarias antes de combinarlas con el split. Corregido. |
| A20 · BUG | `split_data.py:74`. Un array bidimensional con etiquetas binarias pasaba la validación y se aplanaba implícitamente al calcular posiciones. | Bajo. Se rechaza antes de generar splits. Corregido. |
| A21 · BUG | `prepare_chunk_metadata.py:180`. Pandas convertía etiquetas y splits a `uint8` antes de validarlos. Una fixture con 256 publicó NPY cuyo código era 0 en ambas columnas ensayadas. | Alto para integridad de metadatos históricos nuevos. La conversión compacta se mantiene después de validar. Corregido. |
| A22 · RIESGO | `prepare_chunk_metadata.py:154` escribe tres NPY por separado. Una interrupción puede dejar un conjunto parcial o mezclado si se usó `--force`. `build_iedb_dataset.py` también publica archivos de una familia por separado. | Pendiente. Probar interrupción en las fases de publicación y definir un protocolo compatible con lectores históricos. |
| A23 · RIESGO | `split_nap_cnb_v2.py:144` carga catálogos y arrays de diagnóstico completos. Los dos arrays `int32` y el contador `int64` del bucle ocupan por sí solos unos 232 MB para 14.530.324 primarias. Se retienen coordenadas por familia y se concatenan y ordenan para medir solapamientos. | Pendiente. Las cifras son de buffers explícitos, el pico requiere medición con muestra. El constructor de vistas también carga la vista base completa (A17). |
| A24 · RIESGO | La publicación de splits se prepara en un directorio temporal y se renombra después de verificar. Los cinco Parquet raíz se hashean dos veces. El manifiesto de selección protege los suplementos con hash y otros archivos con tamaño y fecha. | Pendiente. Verificar una interrupción cerca del renombrado y cambios posteriores a la última verificación. El builder reinicia desde cero y no reanuda una staging parcial. |

**A11 reproducido en el constructor de reconstrucción.** Una fixture interrumpió `run` al alcanzar `extract`, reescribió un archivo de entrada con los mismos bytes de longitud y restauró su `mtime`. La segunda llamada atravesó la comprobación de `config.json` y volvió a invocar `extract`. Esto confirma el fallo de detección en esa barrera. La fixture no produjo ni reutilizó datos de una familia. Sigue pendiente decidir una firma versionada que preserve la lectura de manifiestos históricos.

### Firmas, descarga y recuperación histórica

| ID y tipo | Evidencia, impacto y estado |
|---|---|
| A11 · BUG, corrección parcial compatible | `rebuild.py:1013` conserva firmas de ruta, tamaño y fecha por compatibilidad con la validación de estructuras y selección. La nueva modalidad guarda SHA-256 completos para archivo crudo, FASTA y CSV de estructuras. Una modificación de igual tamaño con fecha restaurada se rechaza en fixtures. Las cachés curadas, el directorio previo y el dataset histórico de comparación mantienen sus garantías anteriores. |
| A25 · BUG | `fetch_parent_proteins_fastas.py` escribía el CSV definitivo directamente. Una interrupción simulada reemplazó el contenido anterior por bytes parciales. Se corrigió mediante staging en el mismo directorio y reemplazo tras una escritura completa. |
| A26 · BUG | `resume_reorder_chunks.py:99` truncaba el CSV y eliminaba la cola sin comprobar que el prefijo comprometido contuviera todos sus nombres NPY. Una fixture con chunk cero ausente y chunk uno presente reprodujo el fallo. Corregido con verificación anterior a la primera mutación. La prueba también cubre el caso sano. |
| A27 · RIESGO | El log histórico se interpreta mediante IDs y acumulados, pero la recuperación con checkpoint ya emitido no vuelve a comparar el contenido de todos los NPY comprometidos. Se detectan archivos ausentes con A26. Duplicados o desorden de direcciones en el prefijo tienen controles en la auditoría inicial. Quedan firmas de contenido y pruebas para log corrupto. |
| A28 · RIESGO | El descargador considera candidata una respuesta HTTP 200 que comienza con `>`. No coteja la accesión del encabezado, admite varios registros en el parser y no descarta explícitamente una secuencia vacía en el flujo histórico. El fallback cambia `resolved_id`. Cambiar la aceptación de referencias científicas requiere fixtures de proveedores y comprobar reproducción histórica. |
| A29 · DEUDA TÉCNICA | La normalización de URL es idéntica en descarga y clasificación. La conversión FASTA difiere en tratamiento de nulos y no debe unificarse sin definir el contrato. Los scripts mantienen responsabilidades separadas, pero se acumulan FASTA por especie y ventanas por familia, respectivamente. |
| A30 · RIESGO | `build.py` de etiquetas globales mantiene tamaño y `mtime_ns` en `input_config`. Su validador relee fuentes y recompone el índice, a diferencia de la barrera de reanudación del constructor. `dataset_views.load_manifest` distingue tamaño/fecha para base y SHA-256 para suplementos. No se amplió el formato de esas entregas. |

### Embeddings

| ID y tipo | Evidencia, impacto y estado |
|---|---|
| B1 · BUG | El generador histórico ProtT5 borraba `master_index.csv` antes de recorrer el CSV y saltaba cualquier chunk con X presente. Una fixture reprodujo la pérdida del índice previo sin inferencia. Corregido al requerir un destino nuevo. Se conserva el índice previo y los artefactos existentes. |
| B2 · BUG | `secondarybert_v2.read_embeddings` usa directamente el offset SQLite. Una fixture con `-1` devolvió el último vector del archivo. El adaptador de lotes sí valida límites de offset. Pendiente en el lector autónomo, cuya huella de código se compara con la del piloto publicado. Hace falta versionar esa compatibilidad antes de cambiar el archivo. |
| B3 · RIESGO | SecondaryBERT histórico comprueba forma y dtype principal al reusar chunks. La configuración comprueba ruta y cardinalidad de CSV, y parte de la huella de pesos solo usa tamaño y fecha. Los tres renombrados por chunk no constituyen una transacción. Una entrada editada o una interrupción durante una reescritura podría dejar tensores e IDs de distintas ejecuciones con formas válidas. Pendiente de fixture que reproduzca el caso y diseño compatible con recibos previos. |
| B4 · RIESGO | ProtT5 v2 configura inventario, selección, código y runtime por hashes. Verificar arranca un Store que puede crear el SQLite y su tabla si faltan. Verifica las filas comprometidas presentes, y el número verificado es necesario para interpretar cobertura. Queda pendiente separar apertura solo lectura y política de progreso parcial. |
| B5 · RIESGO | El constructor histórico ProtT5 publica archivos compañeros por separado. El destino nuevo evita reusar una publicación parcial, pero una interrupción todavía puede dejar un directorio incompleto. Queda pendiente un protocolo de publicación con marcador y consumidores probados. |
| B6 · DEUDA TÉCNICA | El generador histórico SecondaryBERT reúne monitorización, CSV, deduplicación, codificación y publicación; la fase cooperativa hace múltiples pasadas por rank. V2 reutiliza su encoder y añade contrato exacto. El pooling y el manejo de desconocidos de ProtT5 histórico/v2 difieren, por lo que no se fusionaron. |
| B7 · RIESGO | El modo SHA-256 del constructor no cubre `reference_cache`, el directorio previo ni las cachés curadas. `Registry.request` devuelve la respuesta en caché sobre la misma clave de consulta; la importación curada y los loci previos pueden participar en la resolución de evidencia. Su contenido puede influir en una familia que se vuelve a procesar tras un reinicio. Propuesta pendiente para futuras corridas: fijar un inventario de cachés auxiliares con hash y distinguir entradas preexistentes de respuestas nuevas confirmadas. No invalidar ni reconstruir las históricas automáticamente. |

### Validador, offsets y cachés

- **B2 · Corregido para la ruta documentada.** El único consumidor dentro del módulo protegido es la comprobación del piloto. `pilot.json:config.workflow` fija el SHA-256 de `secondarybert_v2.py`; `config.generator` fija el del generador histórico. `run(generate)` compara el diccionario completo de configuración. La nueva función `nap_cnb_v2_batches.read_secondary_embeddings` comparte la comprobación del adaptador de entrenamiento y conserva el orden y duplicados de solicitud. Rechaza offsets negativos, fuera de rango y shards ausentes. El camino interno del piloto firmado queda con su comportamiento histórico. No se auditó el contenido de offsets certificados.
- **B8 · BUG, corregido.** `check_secondary_embeddings.load_manifest` aceptaba valores fraccionarios en las cuatro columnas de dirección y cardinalidad. Más adelante, `to_numpy(dtype=int64)` y `int()` podían presentarlos como enteros válidos. La fixture reproduce el fallo de aceptación y el cambio rechaza dominios fraccionarios, negativos o nulos.
- **B9 · RIESGO.** El auditor acepta el marcador `done.flag` por existencia. Tampoco coteja contenido de CSV opcionales ni firma de vectores. Su resultado no sustituye el contrato v2. Falta caracterizar marcadores históricos antes de endurecerlos.
- **B10 · RIESGO.** Los scripts de predicción y recorte conservan CSV completos en memoria y publican directamente. La duplicación de URL puede sobreescribir entradas del mapa. Cambiar la política de resolución o el tratamiento de probabilidades requiere fixtures y revisión de compatibilidad.

#### Cachés auxiliares del constructor

| Insumo | Productor y consumidor | Naturaleza e integridad propuesta |
|---|---|---|
| `output/reference_cache` | `Registry.request` produce respuestas por hash de URL y parámetros. El mismo método las devuelve a las resoluciones posteriores y a reanudaciones. | Regenerable por consulta, con posible contenido distinto si cambió el proveedor. La clave identifica la solicitud y no el contenido. Conservar respuesta con un SHA-256 de contenido y un recibo de procedencia, y comparar al reabrir una ejecución. |
| `prior/source_batches/*.fasta`, `source_uniprot_sequences.json`, `iedb_records.json` | La auditoría contrafactual previa genera el material. `Registry.__init__` lo importa como referencias y registros. | Insumos de evidencia con significado científico, no descartables por coste. Pueden condicionar referencias y adjudicación. Fijar el conjunto de archivos y sus digest al iniciar una ejecución nueva. |
| `prior/event_resolution.csv` | La auditoría previa produce los loci, y `Registry` importa coincidencias verificadas. El resolvedor comprueba además IDs, hash de proteína y coincidencia exacta. | Evidencia auxiliar seleccionada por versión. Cambiar el archivo puede alterar los loci aceptados. Conservar una copia identificada o hash de contenido ligado al proyecto. |
| Directorios `--curated-cache` | Ficheros externos curados. `import_curated_caches` añade FASTA y fusiona entradas IEDB. | Pueden influir incluso en una reanudación con las mismas rutas, dado que el manifiesto registra las rutas y no los archivos. La invalidación automática perdería evidencia. Preferir inventario firmado de nombres y hashes y rechazar cambios en la modalidad estricta futura. |
| LRU de matrices SecondaryBERT | `OriginalBatches` conserva matrices ya decodificadas; una expulsión repite la lectura con comprobación de recibo. | Caché efímera de rendimiento. Con archivos inmutables la capacidad solo cambia el coste. El lector asume que las fuentes permanecen inmutables durante la sesión. |

Estas garantías auxiliares quedan como diseño pendiente, sin invalidación ni hashes de cachés reales. Los recibos por respuesta deben contemplar creación progresiva y evitar que una caché regenerada se confunda con una evidencia previamente fijada.

### Concatenación y encoder

| ID y clasificación | Evidencia y estado |
|---|---|
| B11 · BUG, corregido | El modo rápido aceptaba arrays de grupo, etiqueta o split de tamaño y dominio válidos aunque estuvieran permutados. En fixtures se publicaron representaciones con SecondaryBERT asociado al grupo incorrecto y metadatos permutados. Ahora los chunks y filas se cotejan con los índices disponibles antes de pasar el trabajo al escritor. |
| B12 · LÍMITE DE EVIDENCIA | ProtT5 histórico se toma por posición del NPY y SecondaryBERT por ID y offset del índice. Sin una firma independiente que asocie bytes a la clave, intercambiar filas dentro de uno de los NPY y conservar índice, tamaño y forma es indistinguible de una entrada válida para una conversión nueva. Verificar el NPY de salida coteja lo recibido; no acredita la identidad de los vectores fuente. En v2, las claves exactas primaria/CHE y los recibos incorporan comprobaciones distintas. Los dos caminos no son intercambiables. |
| B13 · RIESGO | `inputs_sha256` del recibo rápido firma la representación JSON de metadatos de archivo, no el contenido de cada tensor de origen. La opción de caché SSD verifica el cacheado contra su recibo y comprueba el original por tamaño/fecha al reusar. La verificación completa del resultado sí hashea características y metadatos, pero no reconstruye su identidad científica. |
| B14 · RIESGO | La publicación del generador MLM escribe cinco archivos secuencialmente en un destino existente. Si se interrumpe, pueden coexistir splits de corridas distintas. También carga los DataFrames de todos los CSV y vuelve a concatenarlos. Queda pendiente definir staging y presupuestar memoria con una muestra representativa. |
| B15 · RIESGO | El validador MLM usa `max(n,1)` en pérdida y exactitud y verifica ventanas, no que haya al menos un token enmascarado. Un lote pequeño o una probabilidad de cero puede producir métricas vacías que parecen válidas. Las ventanas se siembran por proteína, las máscaras por rank. No se cambió el contrato de evaluación. |
| B16 · RIESGO | El modo in-place y el rápido comparten publicación de matrices pero tienen distintas rutas de evidencia e I/O. El rápido materializa la matriz secundaria de un chunk por trabajador. Para 100.000 filas son 307,2 MB, más un bloque combinado de 117,44 MB con 16.384 filas, mmap e índices. El in-place usa staging secundario en disco y ordenación de grupos únicos. No se unificaron por sus contratos de escritura diferentes. |

### Entrenamiento y publicación MLM

- **B14 · BUG de publicación reproducido y corregido.** Una interrupción tras escribir `all_cleaned.parquet` dejaba visible un destino parcial. Los cinco archivos se preparan ahora en un directorio hermano y se publican juntos. El constructor requiere destino nuevo y conserva el algoritmo de split y su semilla. Quedan pendientes memoria y auditoría de grupos repetidos.
- **B15 · BUG de métricas reproducido y corregido.** La validación agregaba correctamente pérdida por token, pero en ausencia de objetivos podía escribir pérdida 0, accuracy 0 y perplexity 1. Ahora falla después de agregar los ranks si el total enmascarado es cero y no publica esas cifras. Una fixture válida con logits uniformes conserva pérdida `log(8)` y perplexity 8.
- **B17 · BUG de pérdida reproducido y corregido.** Con etiquetas todas `-100`, cross-entropy con reducción mean devuelve NaN. El entrenador comprueba objetivos antes de forward, gradientes, optimizador o registro. En DDP hace MIN sobre un indicador por rank y aborta en todos si uno no tiene objetivos. Conserva la máscara generada y añade una reducción por batch, sin benchmark distribuido.
- **B18 · RIESGO de cobertura.** El entrenamiento usa `drop_last=True` por worker y reinicia el iterador al agotarse. Los restos descartados pueden quedar fuera aun cuando el resumen afirme cobertura del 100 %. `rank_full_batch_capacity` existe pero no participa en ese flujo. Se requiere fixture de distribución por ranks/workers antes de corregir el plan de batches.
- **B19 · LÍMITE de checkpoints.** El entrenador crea el modelo desde configuración, entrena con AdamW y scheduler lineal, y exporta pesos y tokenizer directamente en el destino. Reabre el tokenizer para comprobar una codificación. No hay checkpoints de época ni estado de optimizador, scheduler, GradScaler, RNG o posición del iterador. Tampoco una ruta de reanudación, early stopping, un hash de pesos final ni publicación transaccional del modelo. El nombre `checkpoint` del encoder publicado describe un artefacto de inferencia. Una futura reanudación necesita un contrato versionado y fixtures de interrupción.
- **B20 · RIESGO de evidencia de datos.** El caché MLM de unidades usa tamaño y fecha del Parquet, más límites de filas. El caché puede afectar el plan DDP y no incluye `parquet_batch_rows` en su clave. El auditor de predicciones UniRef compara IDs, y contar IDs no prueba integridad de los CSV originales. Falta reproducir incompatibilidades y separar recibos de ejecución de estadísticas regenerables.

#### Identidad de embeddings históricos

ProtT5 histórico conserva secuencia BLOSUM y IDs en metadatos, y un índice que apunta por chunk y fila. El código explicita modelo y pooling, pero la asociación índice–vector no lleva digest de clave y vector ni fija una revisión de pesos/tokenizer en cada recibo histórico. SecondaryBERT histórico conserva IDs locales/globales, `clean_ss`, offsets y manifiesto, y una huella que incluye contenido de configuración y vocabulario cuando están presentes, con tamaño/fecha para archivos de pesos. Los recibos de archivado prueban integridad del archivo archivado, no la asociación previa de cada fila. Una firma publicada que ate un índice inmutable a un binario permite detectar cambios posteriores de esos archivos, no descartar intercambios ya presentes cuando se emitió. ProtT5 v2 registra pesos y configuración y firma juntos claves y bytes por lote. SecondaryBERT v2 liga los vectores nuevos a C/H/E mediante SHA-256 y conserva referencias auditadas y recibos de bloque para los históricos. No se reabrieron embeddings ni pesos reales.

### Predicción y reanudación UniRef

- **B21 · BUG, corregido.** El predictor admitía IDs duplicados, aunque consumidores como la auditoría posterior colapsan IDs en un conjunto. Una fixture con dos secuencias para el mismo ID reprodujo la aceptación. Ahora rechaza IDs vacíos o repetidos dentro del chunk antes de publicar; preserva el orden y la secuencia de cada fila válida.
- **B22 · BUG, corregido.** El predictor aceptaba tensores con NaN y dimensiones incompatibles, incluida una salida con más de un ejemplo que reducía a la primera fila. Las fixtures reprodujeron NaN, tamaño de batch incorrecto, longitud corta y ancho distinto de tres. Ahora valida el tensor antes de argmax y conserva normalización, pooling y recorte de salidas válidas.
- **B23 · RIESGO.** Los dos CSV se preparan en staging, se cierran y luego se renombran, primero skipped y después predicciones. Cada reemplazo es atómico por archivo. Una caída entre renombrados aún puede dejar dos versiones distintas. El predictor carece de recibo de par, identidad de bloque y modelo, y no decide automáticamente qué chunks reanudar. El splitter y MMseqs2 tampoco producen una firma de corpus. Propuesta futura: manifiesto firmado con índices únicos de chunks, hashes de entrada, modelo/configuración y recibos de ambos CSV. Consumidores deben distinguir explícitamente entregas históricas y versionadas.
- **B24 · LÍMITE DE TRAZABILIDAD.** El CSV de predicción contiene ID, secuencia y C/H/E, pero carece de bytes de embedding. Los pasos de FASTA y clustering no emiten recibos que vinculen esas claves a vectores posteriores. Los límites de B12 sobre integridad de archivo, dirección y asociación clave–vector siguen vigentes.
- **B17 · Gloo verificado.** Dos ranks CPU testearon una máscara vacía en un solo rank. Ambos rechazaron antes de forward. Ambos aceptaron la guarda con objetivos presentes. La validación redujo el conteo correctamente cuando solo un rank tenía máscaras. La prueba no ejecutó el bucle de optimizador, AMP o scheduler. El entrenamiento registra promedios locales de batches en rank 0. La validación agrega sumas globales y usa el número real de tokens.
- **B19 · Diseño pendiente.** Conservar la exportación actual de inferencia. Añadir por separado un formato de checkpoint reanudable con pesos, tokenizer y vocabulario, optimizador, scheduler, scaler AMP, RNG por rank (Python, NumPy, PyTorch y CUDA cuando corresponda), época y cursor de trabajo, firma de entradas, configuración, topología y versión del código. Un checkpoint de mitad de época requiere reconstruir el orden de ventanas y DataLoader, incluido prefetch y colas por worker. Verificar completitud antes de publicar y probar equivalencia con una ejecución continua. Nada de esto se añadió a la exportación histórica.

### Cargador histórico y separación de evaluación

- **C1 · BUG reproducido, pendiente.** `dataset.load_rows` y `SecondaryBERTStore.get` convierten entradas a int64 antes de validar. En una fixture `0.75` seleccionó la fila 0 y `20.9` resolvió el grupo 20. Propuesta: exigir vectores enteros antes de convertir y verificar rango antes de indexar; preservar llamadas actualmente válidas. El motor activo importa este módulo.
- **C2 · BUG reproducido, pendiente.** Cargar directamente un NPZ histórico con escala cero fue aceptado y `transform` produjo Inf. El preflight comprueba finitud y escala positiva, pero el cargador por sí solo no da esa garantía. Propuesta: validar estadísticas al cargar bajo fixtures de formatos anteriores, sin reescribir NPZ.
- **C3 · BUG reproducido, pendiente.** `WeightedMoments.update_weighted` trunca `weights.sum()` a entero. Con valores 0 y 3 y pesos 0,5 y 1 devolvió media 3 en lugar de 2. Su único consumidor actual pasa multiplicidades enteras, por lo que la fixture no acredita impacto en scalers históricos. Propuesta: exigir multiplicidades enteras y vector unidimensional, o definir otro tipo de estimador si hicieran falta pesos fraccionarios.
- **C4 · RIESGO.** El loader valida longitudes y formas de metadatos. No autentica sus filas contra cada vector. La rama concatenada comprueba forma, dtype y offsets, mientras el preflight valida dominio de metadatos. La prueba de alineación independiente del concatenador protege conversiones nuevas, no las asociaciones ya materializadas sin evidencia de origen.
- **C5 · ALCANCE DE MÉTRICAS.** El acumulador exacto cuenta observaciones, aplica umbral logit cero y calcula ROC-AUC con los logits completos. No expone PR-AUC. En clase única se verificó ROC-AUC indefinido. La selección histórica usa pérdida de TEST STAGE sobre una muestra fija 50/50 y reporta TEST ALL como diagnóstico. Es una limitación de selección, aunque los pesos se ajustan en TRAIN. En el hook v2 se selecciona por pérdida de VALIDATION en prevalencia natural y TEST se evalúa al final. Los resultados de ambos protocolos no son directamente comparables.
- **C6 · ESCALADO.** Ambos ajustes examinados eligen exclusivamente filas con código TRAIN y acumulan varianza poblacional float64 por modalidad. En fixtures, NaN fuera de TRAIN no cambia estadísticas, una característica constante recibe escala 1 y las apariciones repetidas cuentan. Un scaler histórico carece de hash completo de población/partición, por lo que la lista de chunks no prueba por sí sola la procedencia estadística de un NPZ existente.

#### Contratos de partición y límites científicos

| Riesgo | Histórico aumentado | D1 |
|---|---|---|
| Duplicado exacto entre particiones | La asignación por fila no lo impide. Los metadatos de chunk no contienen secuencia. | La primaria exacta determina el split para todas sus representaciones. Se consultó evidencia publicada, sin recalcular el corpus. |
| Variantes, grupos y etiquetas | El generador conserva la etiqueta original en las variantes. El split posterior no se hereda. La auditoría publicada contó 55.595.967 grupos fragmentados de 55.763.575. | D1 usa originales con etiqueta global. D2 no está certificado. |
| Proteínas compartidas | El split por fila no las excluye. | El diagnóstico publicado registra 28.475 hashes de proteína con presencia en varios splits de 28.485. |
| Ventanas solapadas | El split por fila no controla coordenadas. | El diagnóstico publicado registra 4.912.033 ventanas originales TEST que se solapan con otra partición. Ese contador es de ventanas originales antes de deduplicar a la vista D1, no un recuento directo de filas TEST de D1. |
| Homología | El split no la comprueba. | Igualdad exacta y homología son criterios distintos. No se midió homología en esta auditoría. |
| Preprocesamiento | La fixture acredita ajuste TRAIN de los métodos, no la procedencia de cualquier NPZ histórico. | La ruta v2 declara scaler TRAIN y valida procedencia. No se recalculó. |
| Selección | TEST STAGE se usa para BEST. | El contrato v2 mantiene VALIDATION para selección y TEST para evaluación final. |

La MLP activa se inspeccionó mediante el comando y el árbol de procesos: no se observaron procesos hijos en la captura. El código visible usa un `ThreadPoolExecutor` y el import estático de `dataset`; este último solo invoca `nvidia-smi` en su diagnóstico independiente. La captura no garantiza que nunca exista un hijo. Se preservaron fuentes de ejecución, logs, scaler y directorio de recuperación.

### Motor, evaluación y recuperación

| Tema | Evidencia |
|---|---|
| Ajuste histórico | La clase minoritaria se recicla y los chunks monoclase reciben un donante TRAIN. La cobertura se refiere a filas fuente y los agregados online cuentan draws, con repeticiones deliberadas. La ruta en uso no acepta DDP. El modelo parte de inicialización estándar PyTorch salvo pesos de arranque o reanudación. |
| Monitor histórico | `TEST STAGE` filtra código TEST dentro de los chunks seleccionados para TRAIN. Reparte cuotas por chunk, usa semillas fijas y selecciona por clase sin reemplazo dentro de un manifiesto. Compensa déficits entre chunks y equilibra a 50/50. La muestra se reutiliza en evaluaciones intermedias y por época. Puede solaparse con TEST ALL y con la procedencia biológica de TRAIN. |
| BEST histórico | Usa exclusivamente la mejora estricta de BCE media finita en TEST STAGE al cierre de época. VALIDATION no interviene. No hay selección explícita de umbral, cuyo corte es logit 0. No hay salida final independiente. TEST ALL es diagnóstico, no es la métrica nominada para seleccionar BEST. En estas dos corridas concretas se verificó que los manifiestos TEST STAGE tienen bytes idénticos entre modelos y que los TEST ALL también coinciden entre modelos. STAGE y ALL son dos manifiestos distintos. |
| Comparación histórica | LR balanceada y MLP activa apuntan a los mismos splits, etiquetas, features y ruta de scaler, con semilla 42 y batch 8192. La coincidencia de manifiestos se comprobó por SHA-256 de cuatro JSON existentes de ~1,08 MB. Las épocas comparadas deben alinearse; la LR reporta por chunk y la MLP por época. La similitud de protocolo permite comparar métricas descriptivas bajo la muestra fija, pero seleccionar con TEST introduce sesgo y limita la interpretación. LR natural es otro protocolo, con prevalencia natural y AP/ROC aproximados. |
| v2 | Usa el adaptador validado, balancea solo TRAIN, evalúa todas las filas de VALIDATION por época, selecciona BEST por su pérdida y carga esos pesos antes de un único TEST final natural. No se observaron decisiones automáticas de hiperparámetros o de umbral con TEST. CLI de lanzamiento permanece deshabilitada y el hook v2 rechaza reanudar. |
| Métricas | ROC exacto en memoria o en disco con empates; pérdida sumada por observación. Accuracy, precisión, sensibilidad, especificidad, F1/F2, MCC y conteos usan logit 0. En clase única o divisor vacío se reporta indefinido donde corresponde. El epoch TRAIN agrega escalares y no conserva AUC. La prueba obtuvo AUC 1 en cada chunk pero 0,875 global, por los pares entre chunks y un empate. La ruta balanceada no calcula PR-AUC. |
| Checkpoints | Guarda pesos, AdamW, scheduler, RNG Torch CPU/CUDA, época, offset de chunk, semilla, argumentos y métricas escalares mediante reemplazo atómico por archivo. No guarda estado AMP porque no se usa, ni RNG Python/NumPy global. El orden actual reconstruye generadores locales por semilla y época. BEST/LAST, JSONL y recuperación no se publican como una transacción. Conserva un cursor de chunk, no de batch. La ruta histórica coteja tipo, features, dimensión, dropout, semilla y algoritmo de orden, pero no prueba identidad del contenido, hash de código, scaler ni que lote/ruta/plan sean los mismos. El envoltorio LR añade config y SHA del scaler. No se verificó reanudación bit a bit. |

- **C7 · BUG, corregido en adaptador v2.** La comprobación anterior solo exigía `split <= TEST`, y la ruta de cargas podía abrir un Parquet con tipo firmado o flotante aun cuando el verificador especializado exige `uint8`. La fixture reprodujo aceptación de −1, que no pertenece a ningún split, y de `float64`. El lector ahora exige el tipo contractual. No se cambian las asignaciones.
- **C8 · BUG reproducido, pendiente histórico.** Un cambio in situ en el NPY de split no cambió la identidad de la caché, que usa mtime del directorio. Si se incumple la inmutabilidad, el motor puede reutilizar una muestra obsoleta. Propuesta: ligar manifest/escala/versión y recibos de metadatos y caché a hashes explícitos, con versión nueva y sin invalidar automáticamente las cachés activas.
- **C9 · BUG de interfaz reproducido, pendiente histórico.** Al materializar el iterador CPU de monitor, sus tensores comparten el búfer que se sobrescribe al avanzar. El consumidor CPU actual evalúa inmediatamente, y el camino de caché GPU copia al dispositivo. Queda fuera de la garantía cualquier consumidor que retenga referencias. Propuesta: documentar el préstamo de búfer o devolver lotes independientes según el contrato que se elija.
- **C1–C3 en v2.** `features` exige posiciones enteras, unidimensionales y en rango. El adaptador no convierte fracciones a entero. `load_train_scaler` exige escalas finitas y positivas y comprueba procedencia. El ajuste v2 consume TRAIN sin pesos explícitos y no usa `WeightedMoments`; su defecto fraccionario no se traslada.

Para una futura auditoría de homología, separar conteos ya publicados de proteína/coordenadas de una muestra estratificada por split y proteína. Conservar semilla, criterios de identidad y cobertura y tamaños de referencia. Comparar cercanía entre particiones sobre la muestra y reportar incertidumbre y sesgo de búsqueda limitada. Esa prueba no sustituiría la comprobación de identidad exacta del split ni certificaría independencia biológica.

### Orquestación, caché y reanudación

- **C10 · BUG corregido.** `logistic_regression/run.sh` pasaba un destino predeterminado y luego los argumentos del usuario. Python conservaba el último `--output`, pero `tee` seguía escribiendo en `RESULTS`. Las fixtures reproducen la forma separada y la abreviada con igual. La selección del log respeta las variantes de argparse y la última ocurrencia. Se mantiene la propagación de errores por `pipefail`.
- **C11 · BUG reproducido, pendiente histórico.** El marcador `completed_N_epochs.ok` del ladder autoriza saltar una etapa comprobando únicamente BEST/LAST no vacíos. La fixture salió con éxito tras variar el dataset y apuntar a un scaler inexistente. El bloque también admite como completado un checkpoint que solo acredita el contador, si están los dos archivos. Propuesta: recibo versionado por etapa con identidades de dataset, splits, scaler, argumentos, código y hashes/checkpoint, escrito únicamente al finalizar. Los marcadores antiguos necesitan una política explícita de compatibilidad. No se aplicó al lanzador MLP.
- **C12 · BUG reproducido, pendiente histórico.** La entrada directa de la MLP aceptó reanudar una fixture con batch 4 tras guardar con batch 2. El checkpoint incluye argumentos, pero la validación de recuperación no coteja ese parámetro. No se afirma divergencia específica de una corrida real. Propuesta: comprobar la configuración relevante, la identidad del plan de chunks y scaler/dataset antes de cargar el cursor. La envoltura LR comprueba argumentos y SHA del scaler; eso aún no fija el contenido de la entrada.
- **C8 ampliado.** La clave de monitor serializa rutas/datasets, mtime del directorio de metadatos, jobs, semilla, split y, cuando procede, features y SHA-256 del scaler. En fixtures fue estable sin cambios y ante ediciones in situ de igual y distinto tamaño, con fecha alterada o restaurada. El reemplazo por renombrado cambió la clave. Una caché faltante o de menor tamaño se reconstruyó. La corrupción de igual tamaño pasó el control de reuso. La caché aporta evaluación y puede afectar BEST, no genera los batches TRAIN. Propuesta: recibos de contenido del plan, índices y caché, y comprobación explícita antes de lectura.
- **C9 ampliado.** `torch.from_numpy` comparte el almacenamiento del búfer. Retener varios lotes CPU mantuvo un único puntero y permitió que el siguiente sobrescribiera el anterior. Clonar produjo almacenamiento distinto. El consumidor CPU actual calcula métricas antes de pedir otro lote y CUDA copia al dispositivo. Propuesta para consumidores que retienen lotes: copia explícita o interfaz con propiedad documentada. No se cambió el monitor.
- **C13 · RIESGOS de orquestación.** El bloqueo del script de preparación es global a ese inode, incluso para datasets independientes, y el preflight comprueba algunas firmas por metadatos. El ladder bloquea un único directorio de salida, no los distintos launchers que puedan compartir sus caches, y no controla señales más allá del comportamiento de Bash y los recibos existentes. El log LR se abre en Bash antes de adquirir el bloqueo Python. Dos launchers pueden escribir mensajes en él aun cuando solo uno entrenará. La refactorización futura debe distinguir coordinación de artefactos y de logs.
- **Reanudación y métricas.** Una fixture CPU de dos chunks y dos épocas, con corte tras el primer checkpoint intraépoca, dio igualdad exacta de pesos, estado AdamW, scheduler y RNG Torch frente a la ejecución continua. No cubre CUDA, hardware, planes grandes ni ejecución activa. El protocolo continúa guardando cursor por chunk, no AMP ni RNG Python/NumPy global; utiliza generadores locales para ordenar. Ningún lanzador promedia ROC-AUC de chunks. Delegan las métricas al motor. PR-AUC no aparece en la ruta balanceada. La auditoría del hook v2 sigue documentando VALIDATION para selección y TEST final natural. Los scripts históricos no cambian ese protocolo.
- **Solapamiento medido.** Los dos manifiestos TEST históricos de la MLP contienen 58.012 direcciones únicas cada uno y comparten 36. La igualdad de cada manifiesto con el correspondiente de LR balanceada permite comparaciones descriptivas a igual avance. El solapamiento impide tratar ALL como evaluación totalmente independiente de STAGE, además del sesgo por elegir BEST con TEST STAGE.


### Fronteras del preflight D1/v2

- **C14 · BUG corregido.** El mapa de columnas del footer Parquet colapsaba nombres repetidos. Un Parquet temporal con dos campos homónimos satisfizo el contrato de uno solo. La lectura compartida verifica ahora que el mapa represente todos los campos.
- **C15 · BUG corregido.** La igualdad de Python aceptaba `true` y `1.0` como versión 1. Los overrides del CLI reprodujeron ambos casos. La comprobación ahora exige el entero 1 en perfiles y overrides.
- **Alcance metodológico.** Los hashes declarados de Parquet y SQLite no equivalen a rehash de payload. La certificación consultada no mide homología ni vuelve a calcular etiquetas, exclusividad, asignaciones o cobertura por fila. `METADATA_MATCH` acredita la procedencia declarada del scaler. El adaptador comprueba sus arrays antes de usarlos.
- **Reanudación y cachés.** El planificador solo lee. La rama v2 del motor rechaza la reanudación e inicialización desde checkpoint. Las diez combinaciones solicitadas de reanudación no se ejecutaron en esta tanda. La CLI carece de caché persistente propia y el alcance del lector incluye mmap y caché por bloque. Quedan abiertas las pruebas de identidad frente a mutación del payload y las limitaciones históricas documentadas.


### Mutaciones y reanudación D1/v2

- **C16 · BUG corregido.** Un Parquet con los primeros cuatro bytes sustituidos, mismo tamaño y footer intacto pasaba el lector de metadatos. Se reprodujo y se añadió la lectura de la cabecera original antes de analizar el footer sintético. El truncamiento final se detecta por el tráiler.
- **C17 · BUG corregido.** Selección y D1 aceptaban `true` o `1.0` como versión entera. Los comandos CLI reprodujeron la aceptación. Los dos puntos usan ahora el control de enteros existente.
- **Prueba reforzada.** El certificado SecondaryBERT se cambiaba después de dejar ausente el embedding de muestra. Esa ausencia bastaba para devolver FAIL con o sin mutación. Las mutaciones de dimensión y recuento parten ahora de una fixture que pasa.
- **Nivel A · Metadatos.** El footer rechaza campos ausentes, extra, duplicados o de tipo incorrecto y detecta menos filas declaradas. Acepta columnas permutadas, varios row groups y tablas con el mismo esquema y recuento tras permutar o duplicar filas, cambiar ID, introducir nulos o insertar códigos fuera de dominio. En los ensayos de tablas reescritas se actualizó el tamaño esperado para aislar esquema y recuento. La firma stat de selección detectó cambio de mtime, pero aceptó contenido distinto con tamaño/mtime restaurados y también reemplazo por renombrado con inode distinto.
- **Nivel B · Contenido.** Una sustitución finita del payload NPY de la fixture conservó forma, tamaño y recibos y pasó la comprobación acotada. Quitar el recibo de la última fila produjo FAIL. El adaptador revisa tipos y dominio de splits, nulos, etiquetas binarias, dimensiones, finitud y checksums de blobs nuevos; el digest original de ProtT5 y la correspondencia completa histórico/clave quedan fuera del alcance. Un cambio semánticamente válido de etiqueta, ID, código de split o vector puede alterar pertenencia, prevalencia, trazabilidad o predicciones si la capa de consumo carece de evidencia de identidad independiente. Los cambios de manifiesto de versión, dimensión, recuento y semilla se ensayaron por separado. No se ensayaron todas las mutaciones sobre el lector de contenido en esta tanda.
- **Nivel C · Independencia.** El informe de split aporta evidencia previa de separación por primaria exacta. Las fixtures de esquema no comparan proteínas, ventanas, homología ni variantes. D2 sigue fuera del contrato D1. Las referencias de catálogo y las claves por fila sustentan trazabilidad documental y estructural, con evidencia incompleta para vincular todos los vectores históricos por contenido.
- **Matriz de reanudación.** Las opciones explícitas se rechazan antes de leer fuente o checkpoint, incluso si el archivo falta, es corrupto o está incompleto, con ambas arquitecturas y dos batch sizes. Con un directorio existente y sin opciones, la salida se rechaza y se conserva el checkpoint. La ejecución nueva se cubre en la fixture existente de extremo a extremo. Dataset, scaler, split y configuración de un checkpoint previo son ejes inaplicables a una comparación de compatibilidad mientras la barrera impida cargarlo.


### Integridad del lector de batches

- **C18 · BUG corregido.** El lector aceptaba columnas de etiqueta float64 o int64 con valores 0/1; booleano fallaba incidentalmente en la conversión Arrow. Se exige int8 antes de convertir, igual que el esquema D1. Se corrigió la inferencia int64 accidental de la fixture integral.
- Las fixtures muestran que el lector sigue el orden Parquet y acepta cambios válidos de valor binario e ID y duplicados con cardinalidad intacta. Rechaza una fila eliminada con recuento declarado fijo. Rechaza posiciones negativas, fraccionarias, booleanas o fuera de rango, dimensión incorrecta, offset fuera de rango, NaN, Inf y truncamiento al reabrir. El rechazo de códigos signed o float ya estaba cubierto. Una prueba puntual cambió un código uint8 válido. Un lector abierto mantuvo la asignación cargada y el siguiente incorporó el cambio. Queda pendiente la matriz de nulos y corrupción de caché Zstd.
- La primaria enlaza clave exacta e inventario ordinal y usa posición en shard; la secundaria usa clave SQLite con checksum clave+blob para vectores nuevos; en histórico el recibo verifica el archivo y se comprueba el offset. Ninguno de esos offsets prueba por sí solo la correspondencia biológica. Etiqueta e ID salen de la fila Parquet, el split se resuelve por primaria y el grupo deriva del ordinal. Proteína y fila fuente requieren procedencia externa al batch. La fixture comprueba alineamiento de valores conocidos, no certifica el corpus.
- La caché primaria usa ordinal de shard y mmap; la secundaria usa ruta y una matriz decodificada, con recibo en la apertura y evicción LRU. Ninguna sirve de firma del dataset. En la fixture una escritura in situ fue visible con mtime restaurado; el reemplazo por otro inode de igual tamaño y fecha dejó al lector abierto con el mmap previo y el lector nuevo leyó la fila sustituida. Se conserva la premisa de entradas inmutables. Detectar identidad exigiría recibos confiables, con coste de lectura proporcional al payload si se recalculan. Queda pendiente medirlo.
- Los batches NumPy retenidos conservaron X e y independientes en CPU al avanzar por varios grupos. El camino Torch/GPU y los búferes históricos quedan en sus auditorías previas.
- La comparación CSV histórica emitió ResourceWarning de archivos abiertos en un caso negativo de preparación. Queda registrado para reproducción focalizada sin modificar módulos históricos.


### Identidad y evicción de caché comprimida

- **C19 · BUG corregido.** La capacidad admitía floats fraccionarios y booleanos. Con capacidad fraccionaria, la igualdad entre el número entero de entradas y el límite no podía activar la evicción. Ambos límites exigen ahora enteros dentro del rango existente.
- El hit repitió el bloque decodificado sin releer el disco, incluso después de truncar el archivo subyacente. Alternar dos rutas con capacidad uno produjo evicción. El miss posterior rechazó datos truncados, formato inválido, tamaños declarados discrepantes y metadato de tamaño booleano. Un Zstd válido de otro archivo, de igual tamaño al descomprimir, falló por SHA-256. Restaurar archivo y recibo permitió recargar. La prueba ya existente verifica dimensiones/offsets junto con las pruebas del lector; el nuevo ensayo no mide RSS en producción.
- La caché secundaria es local al lector y usa ruta. Un hit conserva bytes verificados al cargar. La caché primaria conserva mmap por shard: un rename mantiene el inode abierto; una edición en sitio cambia lo visible. Propuesta de contrato: mantener entradas inmutables durante la vida del lector y abrir uno nuevo para una publicación distinta. Reapertura por archivo puede combinar generaciones de inventario, splits y vectores; una política de detección necesitaría coordinar el snapshot completo.
- El recibo prueba identidad de bytes del bloque con respecto al digest declarado. Clave y offset localizan la fila. Para vincular inequívocamente el vector histórico a la entrada de inferencia hace falta evidencia independiente de clave a fila, versión y generación. Permanece abierta la validación científica de procedencia y homología. Rehashear cada hit encarecería E/S y descompresión sin resolver por sí solo esa relación.


### Calidad de pruebas y evaluación LR/MLP

- **Carencias de pruebas corregidas.** La prueba de aislamiento LR anunciaba una mutación de etiquetas y solo mutaba características. Añadió el cambio de etiqueta TEST. El test MLP daba el paso directo con las seis filas, verificaba finitud solo en gradientes presentes y no cotejaba los momentos AdamW. Ahora usa las cuatro filas TRAIN, requiere gradientes para los parámetros y verifica el estado restaurado. El sampler podía pasar con etiquetas permutadas si el balance total se mantenía. Ahora compara cada par mediante un marcador de fila único.
- **Métricas.** Las pruebas existentes ejercitan pérdida por número de observaciones, umbral en logit cero, conteos, accuracy, precision, recall, F1 y clase ausente. El ejemplo manual comparte ROC-AUC 0,875 global frente a 1,0 como media de dos chunks. La LR natural prueba average precision por histograma 5/6 en una muestra de cuatro filas; sigue abierta la cobertura de AP agregada sobre varios chunks y la ruta balanceada carece de AP. Los pesos fraccionarios del acumulador histórico quedan pendientes.
- **Protocolos.** La prueba del sampler verifica TRAIN balanceado. El motor histórico utiliza TEST STAGE para seleccionar BEST y su TEST ALL comparte algunas filas con STAGE. La evaluación v2 selecciona por pérdida en VALIDATION natural y lee TEST al final. La LR natural prueba el aislamiento de coeficientes frente a una mutación TEST. No se certifican ajustes externos de hiperparámetros.
- **Reproducibilidad.** La restauración manual CPU compara el siguiente paso de entrenamiento con el mismo RNG, cursor guardado, pesos, AdamW y scheduler. La CLI prueba extensión y una incompatibilidad concreta de configuración. La equivalencia CUDA, la correspondencia de contenido de dataset/scaler y los defectos históricos de índices, escalado, caché, propiedad de búfer y reanudación conservan los pendientes previos.


### Preparación, separación y métricas agregadas

- **C20 · BUG corregido.** En el recuento D1, un código uint8 128 se multiplicaba por dos antes de validar el dominio y se convertía en cero. La fixture lo reprodujo como recuento TRAIN. Los códigos 3 y 255 fallaban indirectamente por forma. Se valida el dominio 0–2 antes de indexar el histograma.
- **Separación.** La fixture sintética verifica una misma clave repetida, inversión de orden, offsets Arrow y tamaños de lote 1 y 7. La asignación devuelve uint8. La ruta histórica estratifica filas por chunk y la exclusividad por primaria de D1 no se extiende a ella. El split por clave exacta no certifica independencia entre proteínas o regiones relacionadas. La separación de variantes y su herencia deben acreditarse en la ruta que conserva el vínculo con el original; la prueba de construcción de variantes aislada no comprueba ese vínculo ni el split. D1 no incorpora D2.
- **Etiquetas y escalado.** Los tests rechazan etiquetas no binarias y valores que se desbordarían al convertir los metadatos a uint8. Los contratos Parquet de v2 y su lector exigen int8. Las pruebas previas de preparación verifican ajuste con TRAIN, multiplicidad, constantes y exclusión de retenidos; esta tanda no recalculó scalers. Los riesgos históricos de escala cero, pesos fraccionarios y reanudación siguen abiertos. BEST histórico por TEST STAGE es una limitación de selección diferenciada de la dependencia biológica.
- **Average precision.** En LR natural, los histogramas se acumulan por observación. Con un positivo de logit 0,0002 y un negativo de 0,0001 en actualizaciones distintas, AP exacta es 1 y AP por histograma es 0,5 por colisión de bin. La fixture incluye actualización vacía, pérdida agregada y ROC-AUC indefinida con una sola clase. El error de 0,5 corresponde solo a esta fixture.
- **Límites.** La restauración sintética coteja truncado de CSV y retirada de cola tras validar los chunks confirmados. Quedan ampliaciones de nulos, IDs duplicados y procedencia real. Determinismo por clave y lote, equivalencia CPU previa y equivalencia CUDA son garantías distintas.


### Integridad de concatenación y procedencia

- **Limitación reproducida.** Intercambiar dos filas ProtT5 en el NPY de origen sin tocar los CSV ni metadatos produjo una concatenación válida para el verificador SHA-256. El oráculo confirma que la primaria sigue la posición, la secundaria sigue el ID de grupo y la etiqueta permanece en su fila de metadatos. Los recibos de salida acreditan los bytes publicados, y la correspondencia inicial requiere un recibo independiente de vector por clave o posición. Una duplicación de payload compatible presenta el mismo riesgo potencial; no se afirma reproducción independiente.
- **Tipos y orden.** La ruta rápida conservó exactamente ambos segmentos de 1024 y 768 columnas y el dtype little-endian float32 para tamaños 1, 4 y 10 con fuente Fortran. Se mantuvieron los rechazos existentes de NaN/Inf, forma y longitudes incompatibles, grupo ausente y cambios de etiquetas/split frente al CSV. No se midió el pico de RAM ni se introdujeron copias en producción.
- **Herencia BLOSUM62.** D1 certificado usa originales. D2 está pendiente y la herencia padre–variante es un requisito propuesto. El reparto legado por fila puede separar el mismo grupo según el contrato de split_data.py. No hay una ruta D1 donde una fixture pueda demostrar herencia de split para derivados sin inventar comportamiento. La exclusividad por primaria no certifica homología o independencia de proteínas.
- La AP por histograma conserva la limitación documentada: un caso de colisión produjo 0,5 frente a AP exacta 1,0.


### Correspondencia de fuentes y comparación por posición

- **C21 · BUG corregido.** El comparador aceptaba destino -1 y NumPy leía la última fila. Un índice mayor o igual que la longitud provocaba IndexError después de registrar la cobertura. La guarda rechaza posiciones no enteras o fuera del rango antes de registrar o leer filas.
- **Evidencia histórica acotada.** El generador guarda NPY y metadatos de chunk con secuencia, grupo, proteína y etiqueta, y construye el índice maestro por posición. Los archivos y las referencias de archivado permiten cotejar direcciones y bytes, con el orden del generador como supuesto. La revisión acotada no encontró un recibo histórico independiente por clave que detecte un intercambio previo al primer hash. El almacenamiento v2 documenta hash del inventario, selección, código y checkpoint, más recibos de lotes en SQLite. Es evidencia de la ejecución registrada y de sus bytes. Para futuras publicaciones, registrar un manifiesto de origen con digest de entrada, identidad original, ordinal, digest de vector/lote, versión del modelo y parámetros de generación.
- **Cobertura de integridad.** Las pruebas cotejan estructura y direcciones, contenido sintético, grupos, proteínas y etiquetas de procedencia. Preservan observaciones con distinta etiqueta global y distinguen observaciones de padres distintos aun cuando coincida la secuencia. El comparador registra cobertura por ID de origen; quedan pendientes destinos duplicados, nulos y recuentos inconsistentes en fixtures independientes. No se certifica homología ni identidad biológica vector–secuencia.
- **Contratos.** D1 certificado contiene originales y parte de claves primarias exactas. El reparto histórico puede dividir grupos, con la selección BEST histórica por TEST STAGE. D2 permanece pendiente de un vínculo original–variante versionado y de su política de herencia. La AP por histograma mantiene el caso documentado de 0,5 frente a 1,0 exacta.


### Paginación e integridad IEDB

- **C22 · BUG corregido.** Con un Content-Range válido, una página JSON con un objeto de error, una lista de cadenas o una lista con null podía pasar como un registro. Se reprodujeron los tres casos offline. El auditor exige una lista de objetos JSON antes del cálculo de rangos y duplicados.
- El auditor de sondeo registra parámetros, fecha, recuento y rangos; comprueba continuidad, desbordamiento, recuento cambiante y payloads repetidos. Esto no acredita identidad única de campo si dos registros difieren en otros campos, ni valida el conjunto de columnas o su tipo. El descargador histórico tiene otra ruta por offset, logging y manejo de errores, y escribe CSV UTF-8 directamente. Quedan pendientes fixtures de fallo de red, publicación interrumpida y normalización de esquema. No hubo descargas.
- Las pruebas de evidencia pendiente conservan clave familiar y versión y distinguen contextos con evidencia insuficiente. Las pruebas de descarga no usan direcciones NPY. Mantener separados destinos técnicos duplicados, observaciones distintas con primaria común y conflictos de etiqueta. La validación exhaustiva de offsets, duplicados y nulos de procedencia queda pendiente.
- D1 está certificado para originales y partición por primaria exacta. El reparto histórico opera por fila. D2 depende del futuro vínculo original–variante. Se mantiene abierta la identidad biológica vector–secuencia con independencia de los hashes de bytes y de los índices.


### Semántica e integridad de etiquetas

- **C23 · BUG corregido.** Un CSV vacío escapaba de la lectura de cabecera con StopIteration. La fixture lo reprodujo. Se informa como falta de columnas con la ruta del archivo. Se preservaron las comprobaciones existentes de duplicados de columna y registros malformados.
- **Regla histórica.** El índice agrupa por cadena primaria exacta y sensible a mayúsculas, con independencia de familia, especie y grupo. Una observación positiva aporta evidencia global positiva; cero positivas produce valor numérico 0 con estado unlabeled. Se conserva el valor local y los recuentos de evidencia. El par mixto local/global y el int8 se verificaron por fila. Los ensayos con tokens vacíos, negativos, 256, decimal, booleano, NaN e Inf comprobaron rechazo antes del conteo.
- **D1 y vectores.** La vista D1 calcula el máximo de etiqueta original por primaria y lo une a representaciones por dicha clave. Una primaria puede compartir etiqueta global entre estructuras distintas. La igualdad de clave, vector y etiqueta son propiedades independientes. Las fixtures de etiquetas no acreditan identidad de vectores, y las estructurales solo comprueban recorte y correspondencia de claves.
- **Particiones.** D1 consolida etiquetas antes de asignar por primaria exacta. Las observaciones de esa primaria no cruzan TRAIN/TEST por diseño; la consolidación sí define el objetivo común a sus contextos. En una ruta histórica que combinara etiquetas globales con splits por fila podría compartirse evidencia de una primaria repartida. Esta tanda no constató que la MLP histórica consuma esa combinación. Homología, contaminación por selección de checkpoints y herencia D2 conservan sus pendientes separados.


### Recuperación vacía y huecos de coordenadas

- **C24 · BUG corregido.** Una recuperación sin pendientes alcanzaba la publicación y fallaba al inferir columnas de proteins.tsv desde la primera fila inexistente. Se fija la cabecera explícita con el mismo orden para casos vacíos y no vacíos. La fixture conserva el flujo real de metadatos, staging, Parquet y resumen con búsqueda de archivos de predicción simulada.
- **Discontinuidades.** La fixture publica posiciones originales 3 y 1 en el orden leído, con recortes C/H/E correctos, cuando el inventario espera dos ventanas binarias. Omitir una fila esperada produce error. La contigüidad de posiciones no es requisito; el recuento y la unicidad se controlan por proteína. La igualdad de cardinalidad no certifica por sí sola el conjunto exacto de posiciones frente a una sustitución válida.
- **Publicación y reanudación.** El comando construye en staging y renombra al final; exige una salida nueva y no usa cursor de reanudación. El helper directo escribe dentro del staging y puede dejar un Parquet parcial si se invoca fuera de ese contrato. Quedan fixtures de interrupción completa y sustituciones de igual recuento.
- **Relación con embeddings.** La recuperación valida primaria y referencia, coordenadas y recorte de 25 caracteres C/H/E. Una clave estructural válida permite localizar vectores en una etapa posterior. Las fixtures no demuestran identidad de embeddings históricos.


### Posiciones y publicación de reconstrucción

- **Limitación reproducida.** La recuperación recibe cardinalidades por proteína, no un manifiesto independiente de posiciones. Sustituir la posición 1 por la 2 en una fixture válida conservó el recuento y produjo overlay con el nuevo ID. La coincidencia local de ID, coordenadas y recorte sí se verifica. Detectar la sustitución frente a una versión anterior requiere evidencia independiente de identidad del catálogo o de sus filas. Se conserva la admisión de posiciones dispersas y no se cambia el contrato ni se presenta la aceptación como bug de lectura.
- **Interrupción verificada.** Se inyectó un fallo durante el informe después de crear artefactos de staging. No se publicó el directorio de destino y se eliminaron los temporales. Una ejecución nueva publicó al retirar el fallo. Es una interrupción controlada de software y no acredita recuperación de apagado o concurrencia.
- **Reconstrucción.** El oráculo ahora coteja todas las ventanas del caso simple mediante posición inicial/final inclusivas, secuencia de 25 caracteres y etiqueta. Las dos observaciones de un locus comparten ventanas y conservan los dos identificadores en procedencia. Los casos existentes diferencian evidencia retenida y conflictos de referencia. No se halló un defecto nuevo que justificara cambiar producción.
- D1, reparto histórico y futuro D2 conservan sus contratos separados. La trazabilidad independiente de vectores y la equivalencia CUDA permanecen abiertas.


### Contratos documentales

- El inventario y README calificaban el reparto por fila como actual sin distinguir la ruta. Ahora se identifica como histórico. D1 usa originales, coordenadas inclusivas, agrupación y reparto por primaria exacta; D2 permanece planificado con vínculo e herencia por definir.
- La documentación incorpora dimensiones 1024, 768 y 1792, orden de modalidades, claves D1 y límites de checksums históricos. La concatenación comprobada valor por valor no acredita identidad histórica independiente.
- La documentación distingue BEST histórico por TEST STAGE del hook v2 con VALIDATION y TEST final. La CLI v2 es dry-run y el hook rechaza reanudación e inicialización por checkpoint. La AP de LR natural depende del histograma; el contraste 1,0 y 0,5 se identifica como fixture.
- Se documentaron staging, necesidad de destino nuevo, alcance de recuperación controlada y pendiente de caída abrupta. Ninguna inconsistencia documental requirió una corrección de producción.


### Efectos operativos de comandos documentados

- **Documentación corregida.** El orden por etapas y los comandos de particionado corresponden al histórico. D1 usa originales con partición por primaria exacta y D2 permanece planificado. Los scripts y opciones de los ejemplos existen.
- **Escrituras.** split_data reemplaza master_split.csv mediante temporal; la regeneración de metadatos reemplaza arrays. El archivo fuente se elimina en modo de archivado después de su verificación. Los diagnósticos leen datasets pero pueden reemplazar informes. La extracción de fuentes faltantes para contradicciones escribe el árbol auxiliar. La publicación de CSV y JSON es por archivo y no una transacción de conjunto.
- **Reproducibilidad e integridad.** Semillas y orden de procesamiento son parámetros de determinismo. Mantener el manifiesto, entradas y configuración sigue siendo necesario para interpretar una ejecución. El escaneo de grupos no prueba independencia por proteína o secuencia. Las garantías biológicas y la correspondencia histórica independiente siguen pendientes.


### Identidad del comprimido antes de retirar el original

- **C25 · BUG corregido.** Si se reemplazaba el comprimido después de guardar el recibo, se retiraba el original aunque el reemplazo fuese irrecuperable. La fixture temporal reprodujo esa ruta. Se conserva la identidad observada durante verificación y publicación y se vuelve a comprobar antes de retirar el original. Cambio, desaparición o reemplazo detectado abortan la retirada.
- Con el original presente se comprueba descompresión y SHA-256 del contenido. Se registra tamaño y digest comprimidos y se verifica que la firma del original no cambió. Si el original ya falta, la reejecución coteja tamaño y digest del comprimido con el recibo; no repite la descompresión por esa rama. Los recuentos del árbol son de esta ejecución y no sustituyen la verificación individual.
- La publicación del comprimido y del recibo usa renombrados separados y sincronización en las rutas correspondientes. Las pruebas cubren excepciones controladas, reintento y corrupción. No demuestran durabilidad ante caída abrupta ni exclusión frente a un escritor concurrente entre la comprobación final y unlink. El contrato sigue exigiendo fuentes inactivas.
- La restauración por archivo conserva la copia comprimida y se puede verificar por digest original. La restauración tar escribe directamente, con riesgo de extracción parcial ante error. No se archivaron ni restauraron datos reales. D1 y D2 conservan sus contratos previos.


### Alcance de inventarios locales

- El inventario de datos describía la preparación histórica sin indicar su alcance. Se aclara el reparto por fila y se enlazan D1, etiquetas int8 y partición por primaria exacta, con homología pendiente. D2 conserva carácter planificado. Ventanas, reglas de etiquetado, conflictos y dimensiones permanecen en el contrato enlazado.
- La descripción genérica de ProtT5 omitía la ruta v2 con checkpoint local y hashes. Se documentaron las opciones y el límite del hash de checkpoint. Procedencia de vectores históricos y fechas/versiones de fuentes no registradas quedan pendientes.
- Se aclaró el alcance de ARCHIVED.json y la comprobación del digest al restaurar. La extracción tar puede dejar resultados parciales. Los límites de durabilidad y concurrencia se conservan. No se identificaron fallos de implementación nuevos.


### Comparabilidad y trazabilidad de informes

- El CSV de recuentos identifica chunk físico y prevalencia previa al balanceo. Se comprobaron 14.499 IDs consecutivos y 1.449.852.950 filas con sumas coherentes. El nombre fechado identifica el informe; la vinculación con el dataset depende de evidencia externa como su manifiesto. El CSV carece de métricas y configuración de entrenamiento.
- Se documentó el solapamiento previamente medido de 36 filas entre TEST STAGE y TEST ALL, ambos de 58.012 filas únicas en la comparación auditada. No se recomputaron conjuntos. BEST histórico por TEST STAGE limita la independencia; v2 elige por VALIDATION y reserva TEST final. D1 usa originales y D2 sigue planificado.
- Checkpoints registran estado de entrenamiento. La reproducción requiere identidad del dataset, split, scaler, configuración, código y muestra de evaluación. El README separa la AP por histogramas de LR natural de la exacta y el ROC-AUC global del promedio por chunk. Otros indicadores requieren la métrica y alcance específicos de cada archivo de resultados.
- Reemplazo individual de CSV/JSON puede conservar generaciones distintas en un mismo destino tras un fallo. La publicación como conjunto sigue pendiente. No se identificó fallo nuevo de implementación.


### Evidencia del historial MLP

- La comparación del scaler en 10 chunks repetía 0,003005 mientras la tabla correspondiente registraba 0,003006. Se armonizó la cifra con la tabla. La concordancia interna no recupera el JSONL eliminado.
- En los ensayos de 10/50/100 chunks concatenados, los mínimos de TEST STAGE correspondieron a épocas 5/15/10 sobre series de 71/20/10 épocas. La trayectoria de 10 chunks es compatible con sobreajuste, pero no aísla conflictos de etiqueta, composición, normalización ni otra causa. Cambios de poblaciones, presupuesto y parámetros limitan comparaciones entre fases.
- Se acotó el solapamiento de 36 entre dos muestras de 58.012 al MLP/LR posterior auditado. No se imputó a los runs eliminados. Los hashes retenidos identifican fuentes; no reemplazan checkpoints, pertenencia a muestras, logits ni procedencia independiente de vectores.
- Se aclaró la evolución de la selección desde TEST STAGE histórico hacia el hook v2, y la inexistencia de reanudación v2. Se conservan límites CPU/CUDA, métricas aproximadas y separación entre observaciones históricas, D1 original y D2 planificado.


### Alineamiento sintético de splits

- **C26 · BUG corregido.** Intercambiar una fila de VALIDATION por otra de TEST de la misma clase conservó recuentos, balance y estadísticas de TRAIN. El ejemplo imprimía PASS. Ahora el split leído se compara con la asignación esperada por ID antes del escalado.
- El caso sintético genera 100 vectores float32 de ancho 1792, 80/10/10 filas y grupos únicos, con etiqueta por paridad. NumPy usa semilla explícita y PyTorch inicializa en CPU. Dos generaciones con semilla 42 produjeron NPY idénticos. La prueba no respalda equivalencia CUDA ni independencia biológica.
- Se realiza una inferencia con pesos aleatorios y eval/inference_mode; no hay entrenamiento, pérdida, optimizador, métricas de calidad ni checkpoints. El NPZ es un scaler temporal ajustado solo con TRAIN. El marcador de fila comprueba alineamiento sintético, no identidad de embeddings reales.


### Contratos operativos y recuento de grupos

- **C27 · BUG corregido.** El diagnóstico de grupos aceptaba tipos enteros, pero sumar códigos uint64 a direcciones int64 promovía a float y fallaba al indexar. Se reprodujo y se convirtió a int64 después de validar pertenencia a 0–2. La regresión verifica cada contador con una fixture pequeña.
- Los diagnósticos leen datos compactos o bloques seleccionados y dejan CSV/JSON con publicaciones separadas. El solapamiento de grupos y la comparación de vectores son alcances distintos y no validan independencia biológica ni la identidad de vectores anterior a la primera referencia. Se conserva el riesgo de direcciones de origen inconsistentes y de picos de memoria en descompresión.
- Corregidas guías que omitían sobrescrituras, confundían el estado de selección v2 o no especificaban el nuevo destino de MLM. La guía de reconstrucción registra la verificación de contenido opcional y el índice histórico de etiquetas mantiene la limitación tamaño/mtime. No se recrearon entornos ni se iniciaron operaciones de datos.

Los diagnósticos históricos adicionales presentan riesgos de publicación a caracterizar con fixtures. Contradicciones renombra el CSV antes de comparar su cardinalidad y puede reutilizar un árbol extraído parcialmente. El diagnóstico descriptivo de distancias verifica finitud de la escala y puede aceptar media no finita; publica el resumen antes del gráfico. Son observaciones por lectura estática.


### Validación previa a publicar diagnósticos

- **C28 · BUG corregido.** Con dos registros contradictorios y una exportación simulada sin coincidencias, la ruta definitiva se sustituía antes de detectar el recuento incorrecto. El diagnóstico valida el recuento antes del renombrado. Se reproduce la discrepancia con SQLite y CSV temporales y se comprueba la conservación del informe anterior.
- **C29 · BUG corregido.** El diagnóstico de distancias comprobaba la escala y omitía verificar la finitud de la media. Fixtures NPZ con NaN, +Inf y -Inf pasaban esa comprobación. Ahora se rechazan antes de procesar los vectores.
- **Riesgos observados estáticamente en IEDB.** La auditoría de archivo puede dejar Gzip publicados si falla el cotejo final y solo verifica mtime del tar. Un miembro ausente puede quedar sin detectar si ambos conjuntos comparados están vacíos. El generador de informes publica CSV antes de comprobaciones realizadas con assert; la prosa incluye cifras fijas de una campaña concreta. El suplemento renombra su entrada inicial y reescribe el Gzip de salida directamente. No se reprodujeron estas rutas ni se ejecutó la API.


### Miembros y publicación IEDB

- **C30 · BUG corregido.** Un tar sin exportación esperada podía pasar cuando los conjuntos de comparación estaban vacíos. Ahora se comprueba el conjunto de miembros de exportaciones y fusiones, incluyendo tipo y duplicados.
- **C31 · BUG corregido.** Los CSV/Gzip podían quedar en el destino definitivo tras fallar la validación o la escritura del resumen. La auditoría de descarga publica por un solo renombrado desde un directorio hermano temporal. Las fixtures verifican ausencia del destino y limpieza de staging ante un fallo de validación o escritura, y que una salida ya existente se rechaza y conserva.
- **C32 · BUG corregido.** La ingesta modificada comprometía el marcador ingested antes de cotejar el recuento. La validación ahora produce un error explícito y precede al marcador dentro de la misma transacción final. Los lotes anteriores siguen siendo persistentes según el diseño. Los marcadores previos no se migraron.
- Las rutas de impacto y reporte todavía escriben varios archivos por separado. Validaciones basadas en assert, campos malformados en CSV y la identidad de entradas del caché requieren cobertura adicional. Ninguna prueba se ejecutó contra la API ni contra datos operativos.


### Coordenadas de evidencia pendiente

- **C33 · BUG corregido.** Se aceptaba true como coordenada 1 por ser bool una subclase de int. Se reprodujo en ambos extremos. La guarda exige enteros y conserva la convención inclusiva.
- Persisten riesgos de caché insuficientemente identificada, escrituración separada de salidas, comprobaciones mediante assert y supuestos específicos de la campaña. Se distinguió documentación contemporánea de instantáneas históricas. No se ejecutaron consultas remotas ni se generaron resultados biológicos.

### C34. Investigación de embeddings sin casos distintos

Una muestra vacía válida llegó a la exportación y falló con IndexError al deducir la cabecera de la primera fila. La regresión usa Parquet temporal sin observaciones. Las cabeceras se obtienen del esquema de procedencia y de las columnas de comparación, y la salida incluye un resumen vacío.

### Coherencia documental al cierre

La tabla del inventario de fase 3B tenía una línea vacía entre el encabezado y las filas. La propuesta 4A y el estudio inicial de reutilización todavía presentaban estados provisionales junto a contratos posteriores. Se delimitó el alcance temporal y se conservó el registro histórico.

---

## 3. Cambios y compatibilidad

| Archivos | Antes | Después | Pruebas y alcance |
|---|---|---|---|
| `data_pipeline/block_reader.py`, `tests/test_block_reader.py` | Una solicitud fuera del presupuesto de bytes abría un archivo nuevo y alteraba la LRU antes de fallar. El cálculo de tamaño de fila estaba duplicado. | La solicitud falla antes de tocar la caché o el disco. El cálculo de bytes de fila se comparte entre apertura, lectura y planificación de lotes. | Fixture con caché de un descriptor y fixture de lotes existentes. Los rangos válidos, el formato NPY y la API pública conservan su contrato. |
| `docs/README.md`, `docs/README.md`, `README.md` | Las rutas y los puntos de entrada estaban dispersos. | Índice y mapa de dependencias con las rutas históricas intactas. | Verificación de enlaces locales. |
| `reports/code_audit/` | Sin inventario de cobertura de este snapshot. | Inventario, hallazgos, validación y límites de revisión. | Comprobación de filas y referencias de los informes. |

Se mantienen las rutas de todos los scripts. Durante este trabajo no se modificaron el motor histórico, sus configuraciones, checkpoints ni artefactos certificados. Los cambios quedan en el árbol local.

### Continuación del bloque A

`data_pipeline/scripts/data_archiving/archive_inputs.py` compara también `ctime_ns` durante la compresión y antes de eliminar el original. El cambio evita borrar una fuente con edición del mismo tamaño y fecha de modificación restaurada. `source_signature` en los recibos mantiene sus cuatro valores previos y los reintentos mantienen la comprobación SHA-256 del comprimido. El contrato de árbol inactivo sigue vigente: comprobar y eliminar son operaciones separadas y no ofrecen exclusión frente a un escritor externo.

`tests/test_archiving.py` simula la edición tras publicar el recibo, comprueba la conservación del original y rechaza reusar el comprimido obsoleto en un reintento.

### Reconstrucción y validador de splits

- `rebuild.py` extiende la barrera de separación de entrada y salida a los directorios opcionales. Conserva firmas y formatos de manifiestos existentes.
- `final_selection.py` omite denominadores cero en el ranking del informe. Conserva las filas y cálculos de selección.
- `check_master_split.py` admite import por paquete y mantiene el import que usa la invocación como script. Conserva la lógica y el contrato histórico de los splits.
- `tests/test_rebuild_iedb.py` y `tests/test_data_preparation.py` reproducen los tres fallos con fixtures temporales y `--help`.

### Particionado y metadatos

- `split_nap_cnb_v2.py` rechaza claves nulas y etiquetas fuera del dominio binario. El histograma no necesita materializar pesos unitarios en el caso no ponderado. Una prueba de referencia verifica la asignación histórica de las claves válidas.
- `split_data.py` exige un vector de etiquetas. El generador histórico, sus semillas y el redondeo siguen iguales.
- `prepare_chunk_metadata.py` lee valores de etiqueta y split en `int64` para poder validar antes de convertir a `uint8`. Se conservan los nombres y dtypes de los NPY válidos.
- `tests/test_data_preparation.py` incluye el oráculo de hash y las cuatro regresiones. No se movieron scripts.

### Firmas y publicaciones

- `rebuild.py` añade `--verify-input-content`. Si se usa en un destino nuevo, el manifiesto v2 recibe una sección opcional `input_sha256` asociada a las rutas resueltas. Las listas históricas `[ruta, tamaño, mtime_ns]` conservan su forma y los consumidores `recover_structures` y `final_selection` mantienen sus contratos. Una reanudación debe conservar la modalidad original. En modalidad de metadatos se acepta el manifiesto histórico y se emite un aviso. Pasar de metadatos a contenido exige un destino nuevo porque los hashes leídos hoy no acreditan la entrada anterior.
- El CLI lee los archivos seleccionados en bloques de 1 MiB y repite la verificación antes de la finalización. El presupuesto de I/O es dos pasadas completas en una ejecución que llega a finalizar. El archivo crudo local mide 110.874.377 bytes según `stat`, lo que implica unos 222 MB decimales de lectura adicional por ese archivo, más FASTA y estructuras. El coste en otros proyectos depende del tamaño. No se leyó el contenido del archivo crudo real ni se generaron hashes de producción.
- `fetch_parent_proteins_fastas.py` crea el directorio en el punto de publicación, escribe un CSV temporal contiguo y lo renombra al final. Una excepción limpia el temporal y conserva un CSV previo. Una terminación abrupta puede dejar un temporal sin publicar. No se añadió fsync ni se promete durabilidad frente a pérdida de energía.
- `resume_reorder_chunks.py` comprueba todos los nombres canónicos comprometidos antes de truncar o limpiar. No se cambiaron formatos, algoritmo de mezcla ni configuraciones científicas.

### Generador ProtT5 histórico

`generate_prott5_embeddings.py` reserva su directorio de salida con creación exclusiva. Se eliminan el borrado del índice maestro y el salto de chunks por mera presencia del NPY. El cambio exige un destino nuevo incluso si el directorio preexistente está vacío. Las ejecuciones válidas conservan cálculo, formatos, nombres y jerarquía de salida. La prueba de regresión ejecuta el rechazo antes de cualquier tokenización o inferencia. Los módulos v2 y SecondaryBERT mantienen su código y sus huellas.

La importación de Transformers se trasladó a `load_model_and_tokenizer`. La API y los argumentos del modelo se conservan. Importar el módulo histórico para preparar una fixture o validar rutas ya no activa módulos opcionales de Transformers.

### Lector SecondaryBERT y validador histórico

Se extrajeron las operaciones ya usadas por el adaptador de lotes para resolver claves y cargar archivos comprimidos. `read_secondary_embeddings` las expone para lectura autónoma validada. Se mantiene una sola descompresión por archivo solicitado en una llamada y se reutiliza la LRU del adaptador cuando corresponde. El adaptador conserva la configuración predeterminada y la comprobación de finitud de las características concatenadas. Se distingue un shard inexistente de una clave sin vector nuevo.

El validador histórico comprueba que `chunk_id/start/end/n_rows` sean enteros no negativos antes de ordenarlos o convertirlos. La documentación dirige las lecturas autónomas al lector nuevo. Los módulos firmados y sus consumidores de generación se preservan.

### Cotejo de metadatos del concatenador

Se añadió `source_metadata_rows` para recorrer los índices por chunk y cotejar posiciones, grupos y etiquetas. En conversiones rápidas nuevas o incompletas se compara cada NPY preparado con `master_index.csv`, y el split se coteja contra `master_split.csv` cuando está disponible. Si falta el CSV de splits se conserva la validación histórica de dominio sin atribuirle una comprobación de identidad. Se detectan faltantes y sobrantes de chunks preparados en conversiones completas. Se conservan los formatos, el modo in-place, las huellas y la ruta de verificación de entregas completas. Se añade una pasada de CSV por conversión en curso, con memoria acotada por el tamaño de los chunks y bloques CSV.

Las regresiones permutan dos IDs, dos etiquetas y dos códigos válidos, y comprueban que cada caso se rechaza antes de publicar el NPY correspondiente. También se probó NaN en ProtT5 e Inf en SecondaryBERT. Las pruebas existentes conservan cobertura de grupos repetidos, grupo ausente, dimensiones, interrupciones y verificación por recibos.

### MLM

- `train_secondary_mlm.py` añade una guarda anterior al forward y desplaza la carga de Transformers a los puntos de uso. Los batches válidos conservan máscaras, arquitectura, pérdida y updates.
- `validate_secondary_mlm.py` exige objetivos enmascarados al terminar la agregación. Usa el denominador real y mantiene la semántica de los informes válidos.
- `build_secondary_mlm_dataset.py` prepara Parquet y vocabulario en staging hermano. Un fallo anterior al renombrado deja ausente el destino definitivo. Para repetir un build hay que elegir una ruta nueva. No se añadió durabilidad frente a pérdida de energía.
- `tests/test_secondary_mlm_integrity.py` usa un modelo simulado, tensores y archivos locales temporales. No se cambió ningún peso o informe publicado.

### Predicción UniRef30

`predict_uniref30_secondary_structure.py` valida IDs dentro del chunk y forma y finitud de salidas del modelo. Guarda ambos CSV en un directorio temporal hermano antes de publicar. Una excepción durante el parseo conserva el par previo. Se exige sufijo `.csv` para evitar colisión entre las rutas de predicciones y skips. Se preservan orden, columnas, recorte y tratamiento de residuos no estándar.

### Cargador y escalado histórico

La implementación histórica se mantuvo en solo lectura. Se añadieron fixtures al conjunto de tests existente para verificar medias, desviación poblacional, escala de constantes, multiplicidades y exclusión de filas VALIDATION/TEST, y para comprobar manualmente ROC-AUC, ponderación de pérdida, matriz de confusión, umbral y métricas indefinidas. C1–C3 tienen propuestas delimitadas y pendientes de revisión de compatibilidad.

### Motor LR/MLP protegido

No se modificaron el motor compartido, sus lanzadores ni el código histórico de preparación. El adaptador v2 ahora exige `uint8` para el campo split antes de validar los códigos y abrir el almacenamiento de features. Se añadieron fixtures de tipo incorrecto, muestra histórica TEST 50/50 fija y AUC global frente a promedio por chunk. Conviene separar en el futuro el plan de muestras, el lector de caché y el guardado/recuperación; se pospone mientras el motor esté en uso y hasta disponer de pruebas de compatibilidad.

### Lanzadores

El launcher LR mantiene el comando y su precedencia argparse, y resuelve el log en el directorio efectivo al usar `--output` o sus abreviaturas. La regresión usa un intérprete simulado y verifica rutas con espacios, la forma de argumento separado o con igual y el código de error del pipeline. No se tocaron los launchers MLP, el motor ni artefactos históricos.


### Orquestación D1/v2

La validación de nombres exclusivos quedó en el lector compartido de footers, aplicable a todos sus consumidores sin duplicar comprobaciones. La validación de versión reutiliza el control de enteros existente para los perfiles. Se mantuvieron las fronteras públicas entre la CLI, el adaptador y el motor activo. No se hicieron extracciones de módulos.


### Pruebas de validación D1/v2

Se reutilizó el validador de enteros en la lectura de versiones y se ubicó la comprobación de magia inicial en el lector común Parquet. Las pruebas de estado y catálogos conservan sus fixtures compartidas. Se eliminó un import local redundante y se aisló la precondición de las mutaciones del certificado SecondaryBERT. Sin reorganización del motor histórico.


### Contrato físico de etiquetas

La guarda de int8 se aplica en el punto de lectura común a base y D1, antes de NumPy. La fixture integral escribe el mismo tipo que el catálogo. Se añadió cobertura de mutaciones y propiedad de arrays sin añadir copias al lector ni cambiar el motor histórico.


### Capacidad y pruebas Zstd

Se restringió la capacidad en el constructor compartido v2 y se amplió la fixture existente para pasar opciones sin duplicar contratos. Se mantuvieron la LRU y la ruta de descodificación. El helper histórico y sus imports quedaron intactos.


### Oráculos de entrenamiento

Se ajustaron los tests existentes de paso y checkpoint MLP, aislamiento TEST de LR natural y alineación del sampler balanceado. El test MLP restaura RNG y número de hilos al terminar. No hubo cambios de implementación del motor ni nuevas abstracciones.


### Recuentos y oráculos de preparación

Se añadió una guarda de dominio al recuento antes de operar con uint8. Se amplió el oráculo de asignación por lotes y se añadió la prueba de colisión de histogramas con scores ordenados. La fórmula de asignación, los esquemas, los motores y las métricas se conservaron.


### Oráculos de concatenación

Se añadieron dos pruebas focalizadas y se agruparon imports repetidos. La primera compara cada modalidad con su fuente esperada, con distintos tamaños de lote y orden de memoria. La segunda documenta la aceptación de un intercambio exclusivo del payload primario. No se cambió código histórico ni se añadió una supuesta ruta de herencia D1.


### Dirección de destino de la auditoría

Se añadió una guarda local antes del registro de cobertura y de la indexación. La regresión usa SQLite en memoria y NPY temporal, con cierre explícito. No se reorganizaron los generadores, el motor ni el layout histórico.


### Forma de páginas IEDB

Se añadió una guarda en el límite del lector de páginas y se reemplazó el oráculo basado solo en longitud por aserciones de registros, orden y recibo de paginación. Los tests usan llamadas simuladas en memoria. Se conservaron las reglas científicas y no se modificó el motor histórico.


### Validación de etiquetas y entradas

El lector de cabecera del índice global ahora diagnostica fuentes vacías en el mismo límite de validación de esquema. Se añadieron oráculos de tokens y tipos y se reforzó la comprobación de etiquetas por fila. Se conservaron las reglas científicas y el entrenamiento.


### Esquema del resumen de proteínas

La publicación usa una lista explícita de campos para proteins.tsv en vez de deducirla de la primera fila. Las pruebas de producción se limitan a temporales y mantienen los formatos existentes. No se cambió el motor ni las claves científicas.


### Oráculos y documentación de reconstrucción

Se amplió el oráculo por fila de reconstrucción y los casos de recuperación para interrupción y sustitución con cardinalidad conservada. Se añadió a la guía de pruebas el alcance de las comprobaciones. Los cambios se limitaron a pruebas y documentación.


### Documentación histórica y v2

Cambios localizados en el inventario técnico y el README del pipeline. Se conservaron tablas, cifras históricas y enlaces de operación. Se añadió contexto para D1, D2, clasificadores y alcance de integridad, sin modificaciones de código ni artefactos.


### Alcance operativo de las guías

Se ubicaron notas de alcance histórico y enlaces a D1 junto a las instrucciones. Se explicitaron reemplazos, eliminación en archivado y alcance del chequeo de splits. No hubo cambios de implementación.


### Guarda previa a la retirada y documentación

Se reutilizó la firma existente para seguir el comprimido desde la verificación hasta la retirada y se conservó el esquema del recibo. Se añadió una regresión con sustitución después de la publicación del recibo. Se aclararon verificación, extracción y atomicidad por archivo en los dos documentos.


### Inventarios locales

Cambios localizados a documentación e informes. Se preservaron los formatos y rutas históricas y se incorporaron referencias al inventario D1, al checkpoint v2 y a los recibos. No se modificaron scripts ni artefactos.


### Documentación de reportes

Se añadieron notas localizadas en ambos índices para ubicar la evidencia de procedencia, interpretar checkpoints y evitar mezclar protocolos. Se mantuvieron tablas y archivos de resultados existentes.


### Alcance del historial experimental

Cambios localizados de redacción, referencia cruzada y cifra repetida. Los comandos históricos se conservan como registro. No hubo cambios en código ni se reconstruyeron resultados borrados.


### Oráculo de splits del ejemplo

Se reutiliza la asignación sintética en generación y comprobación y se añadió una regresión con dos posiciones de igual clase. No se modificó el motor histórico ni el workflow.


### Diagnóstico de grupos y guías

Conversión localizada de split validado para mantener índices enteros. Se añadió un caso uint64. Guías ajustadas para indicar salidas reemplazables, archivo destructivo, extracción en staging, alcance de manifiesto y diferencia de protocolo histórico/v2.


### Diagnósticos locales

El CSV se renombra después del recuento y se elimina el temporal si discrepa. El NPZ se abre con cierre explícito y valida media y escala. Se añadieron dos regresiones en el archivo de auditorías de fuentes.


### Publicación y marcadores IEDB

Se separó la escritura en staging de la publicación del destino, se validó el inventario de miembros y se adelantó el cotejo del recuento antes de persistir el marcador SQLite. Se añadieron dos regresiones offline. Los formatos y los criterios científicos se conservaron.


### Tipos de coordenadas y estado documental

Guarda localizada con una regresión por extremo booleano. Se aclaró que el flujo por fila es histórico y que el hook v2 ya selecciona con VALIDATION. La nota de claves secundarias pendientes ahora remite al cierre de fase 3C.

### Exportación de la investigación de embeddings

`investigate_embedding_cases.py` escribe CSV con cabeceras incluso sin casos y generaliza el título del informe a muestras de cualquier tamaño. Se añadió una regresión en `tests/test_source_audits.py`.

### Cierre documental

Se restauró la continuidad de la tabla del inventario de fase 3B y se identificaron las secciones históricas de reutilización y particiones. Las referencias remiten a los contratos publicados en 4C y 4D.

---

## 4. Validación

### Pruebas

Entorno `nap_env`, Python 3.10, CPU, CUDA oculto solo en el proceso de pruebas, BLAS y OpenMP con un hilo. Comando `python -B -m unittest discover -s tests -t . -v`.

| Fase | Total | Aprobadas | Fallidas | Omitidas | Tiempo |
|---|---:|---:|---:|---:|---:|
| Línea base | 152 | 150 | 0 | 2 | 46,84 s |
| Fixture nueva, antes del arreglo | 1 | 0 | 1 | 0 | 0,002 s |
| Lector, después del arreglo | 6 | 6 | 0 | 0 | 0,066 s |
| Suite final | 153 | 151 | 0 | 2 | 50,29 s |

Las omisiones corresponden a `test_multi_gpu_cli_and_portable_checkpoint` y `test_single_gpu_cli`, que requieren CUDA. El fallo deliberado previo al arreglo demostró que la fixture detecta la apertura y expulsión innecesarias. Se comprobó sintaxis Python 3.10 mediante AST y enlaces relativos desde los Markdown del snapshot.

### Benchmark

`OPENBLAS_NUM_THREADS=1 nice -n 15 python -B -m examples.benchmark_block_reader`, ocho archivos sintéticos por un total de 4 MiB, 32.768 filas por pasada. Las tasas son una comprobación acotada posterior al arreglo.

| Orden | Sin caché | Caché de cuatro aperturas |
|---|---:|---:|
| Secuencial | 1.386.866 filas/s | 10.545.402 filas/s |
| Aleatorio | 1.499.681 filas/s | 2.609.802 filas/s |

El pico RSS del proceso fue de 49,04 MiB. La apertura con validación promedió 55 µs. No se controló el estado de la caché del sistema operativo entre las mediciones históricas y esta ejecución, por lo que las cifras no demuestran una mejora de rendimiento general. La prueba de regresión compara directamente el número de aperturas.

### Artefactos y procesos

Se comprobó el estado de Git, la lista de rutas modificadas y la continuidad de la MLP por PID y registro. La suite se ejecutó con fixtures temporales. El examen de las rutas ignoradas fue nominal. No se recalcularon manifiestos, hashes de payload completos, embeddings, splits, etiquetas ni scalers.

### Continuación del bloque A

| Ejecución | Resultado |
|---|---|
| Línea base del bloque, reconstrucción, estructuras, etiquetas y archivado | 29 aprobadas, 1,25 s |
| Regresión de edición del original tras publicar el recibo, antes del arreglo | Fallo esperado. El código anterior permitió borrar la fuente modificada. |
| Archivado, concatenación y estructuras tras el arreglo | 39 aprobadas, 3,23 s |
| Suite CPU completa | 154 pruebas, 152 aprobadas, 0 fallos y 2 omitidas por CUDA, 45,17 s |

Las pruebas de archivado y concatenación trabajaron sobre archivos temporales. El cambio conserva los recibos existentes. Se verificaron sintaxis, imports, `git diff --check` y continuidad del proceso histórico.

### Reconstrucción y validador de splits

| Ejecución | Resultado |
|---|---|
| Línea base de reconstrucción, estructuras, recuperación y validación v2 | 21 aprobadas |
| Regresiones de protección de rutas y ranking antes de corregir | Fallos esperados en ambos casos |
| Pruebas afectadas tras las dos correcciones | 23 aprobadas |
| Suite CPU tras reconstrucción | 156 pruebas, 154 aprobadas, 2 omitidas por CUDA |
| Línea base de preparación y validación histórica de splits | 18 aprobadas |
| Regresión de arranque del validador antes de corregir | Falló `python -m` por el import; la invocación directa pasó |
| Pruebas afectadas tras el arreglo del import | 19 aprobadas |
| Suite CPU final | 157 pruebas, 155 aprobadas, 0 fallos, 2 omitidas por CUDA, 46,53 s |

Imports de los cinco módulos revisados, sintaxis Python 3.10 y `git diff --check` verificados. La MLP seguía activa (PID 3348177), con último bloque registrado 2.260/14.499 en la época 2. Las pruebas usaron fixtures y no se ejecutó el constructor o el validador sobre datos certificados.

### Particionado y metadatos

| Ejecución | Resultado |
|---|---|
| Línea base de preparación, validación histórica y v2 | 27 aprobadas |
| Prueba independiente de asignación y tres regresiones iniciales antes de corregir | El oráculo coincidió; las tres regresiones reprodujeron sus fallos |
| Pruebas afectadas tras corregir particionado | 31 aprobadas |
| Suite CPU tras particionado | 161 pruebas, 159 aprobadas y 2 omitidas por CUDA |
| Regresión de metadatos antes de corregir | La fixture reprodujo la conversión de 256 a 0 tanto para y como para split |
| Pruebas afectadas tras corregir metadatos | 32 aprobadas |
| Suite CPU final | 162 pruebas, 160 aprobadas, 0 fallos y 2 omitidas por CUDA, 49,16 s |

La fixture temporal del constructor confirmó que la comprobación de configuración acepta una edición de igual longitud y fecha restaurada (A11). Se detuvo en la frontera de extracción. Se verificaron sintaxis, imports, `git diff --check` y proceso histórico. No se ejecutaron constructores ni escrituras sobre artefactos certificados.

### Firmas y recuperación histórica

La línea base anterior tenía 162 pruebas, con 160 aprobadas y 2 omitidas por CUDA. Se reprodujeron la sobrescritura parcial de FASTA y la truncación con un hueco en el prefijo. La prueba de modo estricto falló inicialmente porque la opción aún no existía. El caso de mismo tamaño y fecha restaurada ya se había reproducido en la tanda anterior contra la barrera original.

| Ejecución | Resultado |
|---|---|
| Pruebas afectadas tras firmas y publicación FASTA | 38 aprobadas |
| Suite CPU tras firmas y publicación FASTA | 164 pruebas, 162 aprobadas y 2 omitidas por CUDA |
| Pruebas afectadas finales | 39 aprobadas |
| Suite CPU final | 165 pruebas, 163 aprobadas, 0 fallos, 2 omitidas por CUDA, 45,55 s |

Las fixtures probaron reanudación interrumpida con entrada intacta, cambios de longitud, cambio de contenido de igual tamaño con fecha restaurada, compatibilidad histórica con aviso, rechazo de cambios de modalidad y mapa incompleto de hashes. La fixture de huecos comprueba que el fallo conserva el CSV y la cola, y que un prefijo completo permite el rollback esperado. No se iniciaron descargas ni reconstrucciones reales.

### Bloque B · ProtT5 y SecondaryBERT

La fixture de ProtT5 histórico falló antes del arreglo al reusar el directorio y perder el índice. La fixture v2 de shard ausente pasó con el código existente. La primera pasada afectada aprobó 36 pruebas. La primera suite completa terminó con un error al escanear registros de avisos después del import eager de Transformers, que activó un módulo opcional dependiente de torchvision. Se movió la importación al cargador de modelos y se repitieron las pruebas.

Se reprodujo el offset negativo de SecondaryBERT v2 mediante SQLite en memoria y un NPY sintético comprimido. No se escribieron catálogos ni embeddings reales. Los casos de orden y alineación ya cubiertos por las fixtures de concatenación se incluyeron en las regresiones de esta tanda. No se ejecutó inferencia real.

#### Caché acotada

Se usaron dos NPY sintéticos de 64 × 768 en float32, generados con NumPy con semillas 0 y 1. Cada uno se comprimió con Zstd y recibió un recibo temporal con SHA-256 del contenido original. Se alternaron ocho veces ambos archivos mediante `OriginalBatches.historical_archive` y `cached`, comprobando la igualdad de la última fila en cada consulta. Cada ejecución partió con caché vacía, en CPU y con un hilo BLAS.

| Capacidad | Descompresiones | Tiempo |
|---|---:|---:|
| 1 matriz | 16 | 0,1659 s |
| 2 matrices | 2 | 0,0234 s |

El conteo demuestra el efecto en ese patrón adverso. Los tiempos incluyen procesos Zstd, verificación y prueba de igualdad. No representan la latencia, RSS ni tasa de fallos de caché de los archivos reales.

Las pruebas afectadas finales aprobaron **48** casos. La segunda suite CPU completa registró **167 pruebas, 165 aprobadas, 0 fallos y 2 omitidas por CUDA**. Pasaron la sintaxis Python 3.10, los imports de los cuatro módulos y `git diff --check`. No se modificaron artefactos certificados. La MLP histórica seguía activa con PID 3348177 y registró el bloque 2.310 de la época 2 durante la revisión.

### Offsets, manifiesto histórico y LRU

La prueba histórica inicial reprodujo la aceptación del campo fraccionario. La fixture del nuevo lector usa SQLite en memoria y Zstd temporal; cubre offsets −1, −3, 2 y 5 para una matriz de dos filas, offset válido repetido, shard sin archivo, referencia a un shard inexistente y matriz de cero filas.

- Afectadas: **38 aprobadas**.
- Suite CPU: **169 pruebas, 167 aprobadas, 0 fallos y 2 omisiones por CUDA**, 53,59 s.
- Sintaxis, imports, huellas del piloto y `git diff --check` verificados. Sin lectura masiva ni escrituras en artefactos certificados.

#### Caché acotada

Cuatro matrices sintéticas de 256 × 768 en float32 (0,75 MiB de valores cada una) con recibos SHA-256. Secuencia de 32 accesos: alternancia 0/1 ocho veces, luego 0/1/2/3 cuatro veces. Cada capacidad se midió en un proceso nuevo mediante `_load_secondary_archive` y la LRU `cached`. El tiempo cubre el bucle y el RSS es el pico de todo el proceso.

| Matrices | Accesos | Descompresiones | Tiempo | Pico RSS |
|---:|---:|---:|---:|---:|
| 1 | 32 | 32 | 0,6376 s | 121,83 MiB |
| 2 | 32 | 16 | 0,3189 s | 120,88 MiB |
| 4 | 32 | 4 | 0,0898 s | 121,16 MiB |

El pico pequeño incluye importación y generación de fixtures. Esa base domina y las diferencias no estiman el RSS incremental del corpus. Para un bloque histórico de 102.400 × 768, los valores ocupan 300 MiB. Las capacidades 1, 2 y 4 podrían retener 300, 600 y 1.200 MiB respectivamente, antes de buffers de descompresión y parseo NPY. El loader retiene temporalmente bytes descomprimidos y la matriz interpretada; la descompresión usa un subproceso, fuera del RSS del padre. Durante entrenamiento v2 el adaptador agrupa claves por shard dentro de cada llamada y expulsa la matriz menos recientemente usada. La selección por filas puede dispersar claves; la localidad entre lotes queda sin medir. `secondary_cache` admite 1–4 y conserva el valor predeterminado 1.

### Concatenación histórica

Las pruebas previas al cambio reprodujeron las permutaciones de grupo, etiqueta y split. La prueba de NaN/Inf pasó con el código original. Después del cambio se actualizó la fixture de clave ausente para que el índice fuente también declarase el grupo inexistente, y así siguiera comprobando el rechazo en SecondaryBERT. La primera corrida afectada detectó un error en la posición CSV que modificaba esa fixture y se corrigió la selección por nombre de columna.

- Pruebas afectadas finales: **47 aprobadas**.
- Suite CPU: **172 pruebas, 170 aprobadas, 0 fallos, 2 omisiones por CUDA**, 46,85 s.
- Sintaxis Python 3.10, imports del concatenador y `git diff --check` verificados. Se usaron NPY y CSV temporales. Se verificó continuidad de la MLP. No se ejecutaron conversiones sobre matrices reales ni se modificaron archivos certificados.

No se realizó un benchmark de los CSV reales. La nueva pasada de preparación valida la correspondencia fila a fila y la memoria queda limitada por los chunks de lectura, además de los buffers existentes de conversión.

### Entrenamiento, métricas y publicación MLM

Con tensores CPU se confirmó que la pérdida original con todas las etiquetas ignoradas es NaN. El validador anterior alcanzó la escritura de métricas con una fixture de cero máscaras. El constructor anterior dejó un directorio visible tras interrumpir la escritura de `train.parquet`. Las regresiones finales comprobaron el rechazo anterior al forward, la ausencia de publicación en validación inválida, la pérdida `ln(8)` y perplexity 8 para 25 tokens válidos, y la recuperación en un destino nuevo después de interrumpir el staging.

- Pruebas afectadas: **3 aprobadas**.
- Suite CPU: **175 pruebas, 173 aprobadas, 0 fallos y 2 omisiones por CUDA**, 47,68 s.
- Sintaxis Python 3.10, imports, huellas del piloto y `git diff --check` verificados. DDP/GPU no se ejecutaron. No se cargaron modelos reales ni se escribieron artefactos científicos.
- MLP histórica activa, PID 3348177, época 2 y bloque 2.480 de 14.499 en la última comprobación.

### UniRef30 y Gloo

El predictor original aceptó cuatro tensores inválidos y duplicados de ID en las fixtures nuevas. El código actualizado pasó esas comprobaciones y conservó el par anterior al rechazar el segundo ID. Con IDs distintos publicó secuencias en orden. El predictor se importó con TensorFlow simulado y no se ejecutó inferencia real.

- Afectadas: **5 aprobadas**.
- Suite CPU: **177 pruebas, 175 aprobadas, 0 fallos y 2 omitidas por CUDA**, 46,11 s.
- Prueba Gloo acotada: dos procesos CPU, rendezvous por archivo temporal, timeout 10 s en el grupo y 30 s en el padre. Validó rechazo coordinado con un rank sin máscaras, aceptación cuando ambos tienen objetivos y validación global de dos ventanas y 25 tokens cuando un rank tiene cero máscaras. Modelo simulado; no prueba pasos de optimizador, scheduler, AMP ni NCCL. El programa de prueba quedó como fixture de sesión en `/tmp/nap_mlm_gloo_probe.py`.
- Sintaxis Python 3.10, imports pure-CPU, huellas del piloto y `git diff --check` verificados. No se escribieron artefactos certificados ni se hicieron descargas.

### Cargador, scalers y métricas LR/MLP

- Afectadas: **12 aprobadas**. Se verificaron dos acumuladores TRAIN con un arreglo de cuatro filas TRAIN y dos filas retenidas con NaN. Se comprobó la multiplicidad del grupo secundario repetido, la escala de constantes y la varianza poblacional. Las pruebas de métricas combinaron batches de una y tres observaciones y verificaron conteos y tasas calculables manualmente, además de clase única.
- Una fixture independiente reprodujo truncamiento de identificadores fraccionarios, Inf con escala cero y media incorrecta con pesos fraccionarios. Los tres casos quedan documentados pendientes; no se escribieron cambios sobre los módulos históricos.
- Suite CPU: **180 pruebas, 178 aprobadas, 0 fallos y 2 omisiones por CUDA**, 60,53 s. Sintaxis 3.10, imports, huellas del piloto y `git diff --check` verificados.
- La MLP histórica seguía activa (PID 3348177) en época 2, bloque 2.530 de 14.499. No se recalcularon scalers ni se ejecutaron diagnósticos que recorran archivos científicos.

### Motor LR/MLP y tipos de splits v2

- La fixture reprodujo la aceptación de `int8` negativo y `float64` antes del arreglo. Las asignaciones `uint8` y las pruebas de VALIDATION natural y TEST final siguieron pasando.
- Dos cachés sintéticas independientes construyeron el mismo manifiesto TEST, sin filas repetidas y con igual número por clase. La prueba de AUC confirmó el efecto de agregar puntuaciones globalmente frente a promediar chunks y la equivalencia entre acumuladores exactos con empate de cero.
- Se reprodujeron en temporales la identidad de caché sin cambio tras editar un NPY de split in situ y el alias cuando se retienen batches CPU. No se tocaron las cachés existentes.
- Afectadas finales: **28 pruebas, 26 aprobadas y 2 omitidas por CUDA**. Suite CPU: **183 pruebas, 181 aprobadas, 0 fallos y 2 omisiones por CUDA**, 46,93 s.
- Sintaxis 3.10, imports y `git diff --check` verificados. Los cuatro manifiestos de filas históricos se compararon en solo lectura bajo un límite de 4 MiB por archivo. No se abrieron checkpoints activos ni se recalcularon embeddings o scalers.

### Lanzadores, caché y reanudación

- Launcher LR: los dos casos de override fallaron antes de corregir la ruta. Pasaron después con rutas que contienen espacios y propagación del código 23 a través de `tee`.
- Ladder MLP: intérprete simulado y dos archivos de checkpoint falsos en temporales reprodujeron la aceptación de la etapa con origen y scaler distintos. No se leyó ni alteró ningún checkpoint real.
- Caché: fixture con archivo intacto, edición de igual tamaño, fecha restaurada, cambio de longitud, reemplazo y caché truncada. Se comprobó además el reuso incorrecto de bytes de igual tamaño y el alias de lotes CPU retenidos.
- Reanudación: fixture real CPU pequeña de dos chunks/dos épocas, con interrupción inyectada después de confirmar recuperación. Pesos, tensores AdamW, scheduler y RNG Torch coincidieron exactamente solo en esa configuración. La entrada directa aceptó batch distinto en otra reanudación de la misma fixture.
- Afectadas: **24 pruebas, 23 aprobadas y 1 omitida por CUDA**. Suite CPU: **184 pruebas, 182 aprobadas, 0 fallos y 2 omitidas por CUDA**, 49,44 s. Pasaron `bash -n`, sintaxis Python 3.10, import de fixtures y `git diff --check`.
- Manifiestos históricos STAGE/ALL leídos con un límite de 4 MiB por archivo. La MLP seguía activa en época 2, bloque 2.580 de 14.499. No hubo escrituras en artefactos certificados ni cambios del motor activo.

### CLI de metadatos y planificación D1/v2

- Antes del arreglo, el footer de dos columnas homónimas fue aceptado y las dos configuraciones con `true` y `1.0` pasaron la comprobación de versión. Las dos pruebas se ejecutaron con PyArrow disponible y configuraciones temporales.
- Afectadas **34 aprobadas**. Suite CPU **186 ejecutadas, 184 aprobadas, 0 fallos y 2 omitidas por CUDA**, 49,99 s.
- Sintaxis Python 3.10, imports, JSON de perfiles y `git diff --check` verificados. `validate-d1` devolvió PASS en modo de metadatos. Git no registró cambios en `data`, `model`, `results` ni en el scaler histórico versionado. La integridad de payloads grandes queda fuera de esta comprobación.
- La MLP seguía activa con PID 3348177. Último avance observado en el log durante la validación, época 2 de 10 y chunk 2.600 de 14.499. PID anterior de LR ausente. No se lanzaron entrenamientos reales ni se alteraron sus archivos.

### Mutaciones, footers y barrera de reanudación D1/v2

- Antes del arreglo, la lectura acotada aceptó magia inicial corrupta y los comandos aceptaron versiones JSON no enteras. Las correcciones pasaron las regresiones. Las pruebas adicionales usan Parquet, NPY y SQLite temporales, con checkpoints simulados fuera del repositorio.
- Afectadas **40 aprobadas**. Suite CPU **192 ejecutadas, 190 aprobadas, 0 fallos y 2 omitidas por CUDA**, 49,38 s.
- Pasaron sintaxis Python 3.10, imports, `git diff --check` y `validate-d1` en modo metadatos. SHA-256 del manifiesto D1 y del informe de splits coincidieron antes y después. Git no mostró cambios en `data`, `model` ni `results`. La verificación de huellas quedó limitada a esos dos documentos.
- MLP activa, PID 3348177, época 2/10, bloque 2.610/14.499 en el último log leído. PID anterior de LR ausente. No se escribieron artefactos científicos ni se interrumpieron procesos.

### Mutaciones del lector y preparación

- Reproducción anterior al arreglo: float64 e int64 binarios aceptados y booleano rechazado indirectamente por Arrow. Regresión de tipo físico aprobada tras la corrección.
- Afectadas **21 aprobadas**. Suite CPU **195 ejecutadas, 193 aprobadas, 0 fallos y 2 omitidas por CUDA**. El ensayo puntual de sustitución de código uint8 se ejecutó por separado.
- Sintaxis Python 3.10, imports y git diff --check aprobados. SHA-256 del manifiesto D1 y del informe de splits coincidieron antes y después. Git no registró cambios en data, model ni results.
- MLP histórica activa con PID 3348177, época 2/10, bloque 2.660/14.499 observado en lectura del log. No se ejecutaron entrenamientos reales ni se modificaron archivos operativos.

### Capacidad de caché y archivos comprimidos

- La regresión reprodujo aceptación de 1.5, 2.5 y true antes del cambio. Las pruebas con Zstd real cubrieron hits, evicción, relectura, truncamiento, formato inválido, tamaño discrepante, recibo incompatible, bloque válido de otra ruta y restauración.
- Pasaron **32 afectadas**. Suite CPU **197 ejecutadas, 195 aprobadas, 0 fallos y 2 omitidas por CUDA**. Los mensajes de Zstd por archivos inválidos fueron esperados.
- Pasaron sintaxis Python 3.10, imports, git diff --check y validate-d1 en modo metadatos. Coincidieron las huellas SHA-256 de manifiesto D1 e informe de splits. Git no mostró cambios en data, model ni results.
- MLP histórica activa con PID 3348177. Último log leído en época 2/10, bloque 2.660/14.499. PID histórico de LR ausente. Las escrituras de pruebas se limitaron a temporales.

### Pruebas LR/MLP y oráculos de entrenamiento

- Afectadas **15 ejecutadas, 13 aprobadas y 2 omitidas por CUDA**. Suite CPU **197 ejecutadas, 195 aprobadas, 0 fallos y 2 omitidas por CUDA**.
- Sintaxis Python 3.10, imports y git diff --check aprobados. Coincidieron las huellas SHA-256 del manifiesto D1 y del informe de splits. Git no mostró cambios en data, model, results ni neural_network/MLP.
- MLP activa con PID 3348177, época 2/10 y bloque 2.670/14.499 en el último log leído. PID histórico de LR ausente. Las ejecuciones de prueba fueron sintéticas y temporales.

### Preparación y métricas agregadas

- Antes de la corrección se reprodujo uint8 128 contado como TRAIN. Después pasaron la guarda de dominio, la comparación entre lotes y el oráculo AP.
- Afectadas **25 ejecutadas, 24 aprobadas y 1 omitida por CUDA**. Suite CPU **199 ejecutadas, 197 aprobadas, 0 fallos y 2 omitidas por CUDA**, 48,94 s.
- Sintaxis Python 3.10, imports, git diff --check y validate-datasets/validate-splits en modo metadatos aprobados. Coincidieron las huellas de manifiesto D1 e informe de splits. Git no mostró modificaciones en data, model, results ni neural_network/MLP.
- MLP histórica activa, PID 3348177, época 2/10 y bloque 2.700/14.499 en el último log leído. PID histórico de LR ausente. Pruebas confinadas a fixtures temporales.

### Concatenación y almacenamiento de embeddings

- Fixture de intercambio exclusivo de filas primarias: publicación y verificación completa aceptaron el archivo, con vectores primarios permutados y secundaria/etiquetas intactas. La fixture de tamaño de lote y orden Fortran reprodujo exactamente ambas modalidades.
- Afectadas **37 aprobadas**. Suite CPU **201 ejecutadas, 199 aprobadas, 0 fallos y 2 omitidas por CUDA**.
- Pasaron sintaxis Python 3.10, imports y git diff --check. SHA-256 del manifiesto D1 y del informe de splits coincidieron. Git no mostró modificaciones en data, model, results ni neural_network/MLP.
- MLP histórica activa, PID 3348177, época 2/10 y bloque 2.720/14.499 en el último log leído. PID histórico de LR ausente. No se escribieron artefactos de producción.

### Pruebas de procedencia y direcciones

- Antes del arreglo, el offset -1 leyó la última fila y el offset igual al tamaño produjo IndexError. La regresión exige rechazo explícito en ambas variantes.
- Afectadas **15 aprobadas**. Suite CPU **202 ejecutadas, 200 aprobadas, 0 fallos y 2 omitidas por CUDA**.
- Pasaron sintaxis Python 3.10, imports y git diff --check. SHA-256 de manifiesto D1 e informe de splits coincidieron. Git no mostró modificaciones en data, model, results ni neural_network/MLP.
- MLP activa con PID 3348177, época 2/10 y bloque 2.720/14.499 del último log leído. PID histórico de LR ausente. Se usaron fixtures temporales.

### Paginación e integridad de descargas

- El código anterior aceptó los tres payloads malformados de la fixture. Tras el cambio, los tres se rechazaron y los registros válidos y sus recibos conservaron el orden.
- **12 afectadas aprobadas**. Suite CPU **203 ejecutadas, 201 aprobadas, 0 fallos y 2 omitidas por CUDA**.
- Pasaron sintaxis Python 3.10, imports y git diff --check. Coincidieron los SHA-256 del manifiesto D1 y del informe de splits. Git no mostró cambios en data, model, results ni neural_network/MLP.
- MLP histórica activa, PID 3348177, época 2/10 y bloque 2.730/14.499 según el último log leído. PID histórico de LR ausente. Sin descargas reales.

### Etiquetas globales y reconciliación

- CSV vacío reprodujo StopIteration antes del arreglo. Pasaron la regresión, los siete tokens inválidos y las comprobaciones de tipo y etiquetas por fila.
- Afectadas **9 aprobadas**. Suite CPU **205 ejecutadas, 203 aprobadas, 0 fallos y 2 omitidas por CUDA**.
- Sintaxis Python 3.10, imports y git diff --check aprobados. Coincidieron las huellas del manifiesto D1 y del informe de splits. Git no mostró cambios en data, model, results ni neural_network/MLP.
- MLP histórica activa, PID 3348177, época 2/10 y bloque 2.740/14.499 según el último log leído. PID histórico LR ausente. Pruebas confinadas a temporales.

### Recuperación estructural y pruebas SecondaryBERT

- Reproducido IndexError con inventario sin pendientes. Después del cambio, overlay vacío y cabeceras válidas, cobertura conservada. La fixture con ventanas dispersas aprobó para recuento correcto y rechazó una fila ausente.
- **11 afectadas aprobadas**. Suite CPU **207 ejecutadas, 205 aprobadas, 0 fallos y 2 omitidas por CUDA**.
- Sintaxis Python 3.10, imports y git diff --check aprobados. Coincidieron SHA-256 del manifiesto D1 y del informe de splits. Git no mostró modificaciones en data, model, results ni neural_network/MLP.
- MLP histórica activa, PID 3348177, época 2/10 y bloque 2.790/14.499 según el último log leído. PID histórico LR ausente. Pruebas en temporales y sin inferencia real.

### Reconstrucción y publicación estructural

- Se reprodujo aceptación de una sustitución de posición válida con recuento conservado. Un fallo inyectado durante el informe dejó el destino ausente y limpió staging; una ejecución nueva publicó. El oráculo de reconstrucción pasó para todas las filas del caso simple.
- **18 afectadas aprobadas**. Suite CPU **207 ejecutadas, 205 aprobadas, 0 fallos y 2 omitidas por CUDA**.
- Pasaron sintaxis Python 3.10, imports y git diff --check. Coincidieron las huellas del manifiesto D1 y el informe de splits. Git no mostró cambios en data, model, results ni neural_network/MLP.
- MLP histórica activa, PID 3348177, época 2/10 y bloque 2.800/14.499 en el último log leído. PID histórico LR ausente. Escrituras de prueba confinadas a temporales.

### Contratos de datos y modelos

- Enlaces y anclas locales de ambos documentos comprobados. Revisados CLI de planificación y validate-d1 en modo metadatos, con PASS. No se ejecutaron comandos operativos de preparación ni se recertificaron cifras históricas.
- Afectadas **22 ejecutadas, 21 aprobadas y 1 omitida por CUDA**. Suite CPU **207 ejecutadas, 205 aprobadas, 0 fallos y 2 omitidas por CUDA**.
- Sintaxis Python 3.10, imports y git diff --check aprobados. Coincidieron SHA-256 del manifiesto D1 y del informe de splits. Git no mostró cambios en data, model, results ni neural_network/MLP.
- MLP histórica activa, PID 3348177, época 2/10 y bloque 2.830/14.499 en el último log consultado. PID anterior LR ausente.

### Guías de ejecución y particionado

- Comprobados enlaces, anclas, rutas y opciones CLI por lectura estática de los parsers. No se ejecutaron los comandos operativos de ejemplo.
- **28 pruebas afectadas aprobadas**. Suite CPU **207 ejecutadas, 205 aprobadas, 0 fallos y 2 omitidas por CUDA**.
- Sintaxis Python 3.10, imports y git diff --check aprobados. SHA-256 del manifiesto D1 y del informe de splits coincidieron. Git no mostró cambios en data, model, results ni neural_network/MLP.
- MLP histórica activa, PID 3348177, época 2/10, bloque 2.870/14.499 en el último log leído. PID anterior LR ausente.

### Archivado y restauración

- Antes de la guarda, el reemplazo irrecuperable posterior al recibo no impidió la retirada. Después, la misma regresión conservó el original.
- **44 afectadas aprobadas**. Suite CPU **208 ejecutadas, 206 aprobadas, 0 fallos y 2 omitidas por CUDA**.
- Pasaron sintaxis Python 3.10, imports y git diff --check. Coincidieron los SHA-256 de manifiesto D1 e informe de splits. Bajo data, model, results y neural_network/MLP, el único cambio observado fue documental en data/used_data/README.md.
- MLP histórica activa, PID 3348177, época 2/10, bloque 2.880/14.499 en el último log consultado. PID anterior de LR ausente. Archivado y corrupción probados exclusivamente en temporales.

### Inventarios locales

- Comprobados enlaces, anclas, rutas de datos y opciones de checkpoint. validate-d1 dio PASS en modo metadatos.
- **29 pruebas afectadas aprobadas**. Suite CPU **208 ejecutadas, 206 aprobadas, 0 fallos y 2 omitidas por CUDA**.
- Pasaron sintaxis Python 3.10, imports y git diff --check. Coincidieron las huellas SHA-256 del manifiesto D1 y del informe de splits. Cambios de esta tanda limitados a documentación e informes.
- MLP histórica activa, PID 3348177, época 2/10 y bloque 2.880/14.499 en el último log consultado. PID previo LR ausente.

### Inventario de informes y resultados

- Pasaron enlaces, recuentos del CSV histórico, sintaxis Python 3.10, imports y git diff --check. Coincidieron SHA-256 de manifiesto D1 e informe de splits.
- Afectadas **25 ejecutadas, 23 aprobadas y 2 omitidas por CUDA**. Suite CPU **208 ejecutadas, 206 aprobadas, 0 fallos y 2 omitidas por CUDA**.
- Cambios de la tanda limitados a documentación e informes. MLP histórica activa, PID 3348177, época 2/10 y bloque 2.890/14.499 en el último log leído. PID anterior LR ausente.

### Historial experimental MLP

- Pasaron enlaces locales, coherencia aritmética de las 24 matrices de confusión Best/Last y comprobación de los tres mínimos TEST STAGE y de su cobertura de épocas. Las métricas publicadas a partir de archivos eliminados no se recomputaron.
- Afectadas **12 ejecutadas, 11 aprobadas y 1 omitida por CUDA**. Suite CPU **208 ejecutadas, 206 aprobadas, 0 fallos y 2 omitidas por CUDA**.
- Pasaron sintaxis Python 3.10, imports, git diff --check y huellas del manifiesto D1 y del informe de splits. Cambios limitados a documentación e informes.
- MLP histórica activa, PID 3348177, época 2/10 y bloque 2.900/14.499 en el último log consultado. PID anterior LR ausente.

### Ejemplo sintético y CI

- El intercambio de dos filas de validación y test con misma clase pasó antes del arreglo y se rechazó después. Ejecución del ejemplo aprobada. Dos generaciones con semilla 42 produjeron NPY idénticos.
- **5 afectadas aprobadas**. Suite CPU **209 ejecutadas, 207 aprobadas, 0 fallos y 2 omitidas por CUDA**. Workflow revisado estáticamente.
- Pasaron sintaxis Python 3.10, imports y git diff --check. Coincidieron los SHA-256 del manifiesto D1 y del informe de splits. Motor histórico sin cambios.
- MLP histórica activa, PID 3348177, época 2/10 y bloque 2.920/14.499 del último log consultado. PID histórico LR ausente.

### Entorno, guías y diagnósticos

- Pasaron 51 pruebas relacionadas con guías y preparación. Para C27, 19 pruebas afectadas aprobadas. Validación global final **210 ejecutadas, 208 aprobadas, 0 fallos y 2 omitidas por CUDA**.
- Pasaron benchmark sintético de bloques, verificación registro por registro del CSV agregado, sintaxis Python 3.10, imports, lectura local de YAML/TOML/JSON, enlaces de las guías comprobadas y git diff --check. No se crearon entornos ni se ejecutaron comandos operativos de producción.
- Coincidieron los SHA-256 del manifiesto D1 y del informe de splits. Motor histórico sin cambios. La MLP seguía activa (PID 3348177), época 2/10 y bloque 2.940/14.499 en el último log consultado.

### Auditoría IEDB y regresiones de diagnósticos

- Antes de los cambios, la prueba de recuento reemplazó el CSV previo y los tres NPZ no finitos atravesaron la validación. Las regresiones pasan tras la corrección. **16 pruebas afectadas aprobadas**.
- Suite CPU **212 ejecutadas, 210 aprobadas, 0 fallos y 2 omitidas por CUDA**. Pasaron sintaxis Python 3.10, imports y git diff --check.
- Coincidieron los SHA-256 del manifiesto D1 y del informe de splits. No hubo red, descargas ni cambios en artefactos del entrenamiento. MLP histórica activa, PID 3348177, época 2/10 y bloque 3.660/14.499 en el último log leído.

### Publicación IEDB y checkpoint de ingesta

- Se reprodujeron un miembro ausente aceptado, residuos de publicación ante fallo y un marcador de ingesta escrito antes de la validación. Pasaron las fixtures temporales con tar comprimido, error de informe, destino preexistente y SQLite.
- **14 pruebas afectadas aprobadas**. Suite CPU **214 ejecutadas, 212 aprobadas, 0 fallos y 2 omitidas por CUDA**. Sintaxis Python 3.10, imports y git diff --check aprobados.
- Coincidieron los SHA-256 del manifiesto D1 y del informe de splits. MLP activa, PID 3348177, época 2/10, bloque 3.690/14.499 en el último log consultado. No se ejecutaron consultas reales ni se modificaron archivos operativos de la MLP.

### Evidencia y auditorías de fuentes

Evidencia pendiente: 9 pruebas dirigidas aprobadas. Suite CPU intermedia: 213 aprobadas, 2 omitidas por CUDA. SHA-256 D1 y splits coincidentes. PID histórico 3348177 observado en época 2/10, bloque 3700/14499.

Auditoría de fuentes: la regresión de muestra vacía falló con IndexError antes del cambio. Después, 12 pruebas dirigidas aprobadas.

### Validación global de cierre

- Suite CPU en Python 3.10: 216 pruebas ejecutadas en 48,697 s, 214 aprobadas, 0 fallos y 2 omitidas por CUDA.
- Sintaxis Python 3.10: 91 archivos Python del inventario analizados. Imports de los siete módulos de auditoría de esta sesión correctos.
- Inventario: 144 rutas versionadas únicas. `git diff --check` sin incidencias.
- SHA-256 del manifiesto D1 y de `splits/validation.json` iguales a la referencia tomada al inicio. La verificación se limita a esos dos archivos.
- MLP histórica observada en lectura, PID 3348177 activo, época 2/10, bloque 3710/14499. Rama `ml_model_comparison`, HEAD `49c343b`. Cambios locales sin commit ni push.

---

## 5. Trabajo pendiente

**Inventario original completo.** Las rutas y tareas de revisión general que aparecen en los hitos anteriores son históricas. Los riesgos que siguen abiertos están en la sección final.

1. Completar la lectura semántica por archivo. [Cobertura](coverage.md) delimita las rutas que ya se leyeron en detalle. La clasificación del inventario es preliminar.
2. Completar el mapa de dependencias con invocaciones externas, imports dinámicos y consumidores de datos declarados en manifiestos. Las dependencias estáticas son un punto de partida.
3. Ampliar fixtures del scaler, índices, splits inválidos y reanudación de extremo a extremo. Fijar primero el comportamiento exigido por cada contrato. Preservar las pruebas y checkpoints de formatos anteriores.
4. Medir, en una ventana autorizada, picos de memoria y fallos de caché de la lectura v2. Terminar ese piloto antes de dimensionar el ajuste completo del scaler de D1.
5. Revisar documentación y tests de todos los componentes restantes. Extraer código compartido solo después de verificar equivalencia. Conservar informes que forman parte de evidencia publicada.
6. Revisar el alcance de generalización de D1 con una auditoría de similitud aprobada y separada de la entrega certificada. D2 permanece pendiente. El almacenamiento histórico dispone de un lector por rangos y una comparación piloto de catálogos. [Informe previo](../../docs/PIPELINE.md)
7. Definir la integración de PR-AUC y average precision con ejemplos de clases ausentes y un contrato de salida versionado. Probar por separado la selección de checkpoint y el momento de evaluación TEST.

### Punto de continuación del bloque A

Empezar por `data_pipeline/scripts/rebuild_iedb/rebuild.py`, líneas 1–599. Continuar con el resto del archivo y los tres módulos de selección, vistas y recuperación indicados en [cobertura](coverage.md). Añadir fixtures que interrumpan un constructor y modifiquen una fuente sin cambiar el tamaño ni la fecha. Determinar qué fases rechazan el cambio y cuáles ya publicaron resultados intermedios. Mantener la compatibilidad con manifiestos existentes y estimar el coste antes de proponer hashes completos. Los bloques B–F siguen pendientes según el orden solicitado.

### Punto de continuación tras el constructor

La lectura de `rebuild.py`, selección, vistas y recuperación está registrada. Sigue `data_pipeline/scripts/data_splitting/split_nap_cnb_v2.py` desde la línea 1. Mantener abiertas las pruebas de cambio de insumo con firma aparente conservada (A11), recuperación sin gaps (A16) y medición de RAM y rutas de vistas (A17).

### Siguiente punto tras particionado

Leer `data_pipeline/scripts/data_classification/fetch_parent_proteins_fastas.py` desde la línea 1 y luego `epitope_classification.py`. Continúan abiertos A11 (barrera de reanudación reproducida, falta estrategia compatible), A16 (fixture de recuperación sin gaps), A17/A23 (RSS de vistas y splits) y A22/A24 (interrupciones de publicación).

### Siguiente etapa

Retomar el bloque B en `data_pipeline/scripts/embeddings/primary_structure/generate_prott5_embeddings.py`, línea 1. Quedan pendientes la compatibilidad de firmas de contenido en cachés auxiliares y en otros constructores, las fixtures de logs desordenados o duplicados, la recuperación estructural sin gaps y el perfil acotado de RAM de las vistas. Las firmas opcionales nuevas protegen el reinicio del constructor, sin elevar las garantías de los validadores históricos que leen sus metadatos.

### Siguiente etapa de embeddings

Retomar `data_pipeline/scripts/embeddings/secondary_structure/check_secondary_embeddings.py`, línea 1. Después revisar predicción de estructura, concatenación y entrenamiento del encoder. Quedan B2–B5, B7 y la medición de relecturas en un patrón real de consumo aprobado. Aumentar la caché aumenta memoria retenida y no se cambió el valor predeterminado. Continúan abiertos los riesgos del bloque A de recuperación sin gaps, logs duplicados o desordenados, pico RSS de las vistas y publicación interrumpida.

### Siguiente etapa de concatenación

Retomar en `data_pipeline/scripts/embedding_concatenation/concatenate_primary_secondary.py`, línea 1. Quedan las pruebas de intercambio de vectores, el protocolo seguro de recibos de caché, la auditoría de marcadores históricos y la revisión del encoder. Conservar la llamada interna del piloto firmado y utilizar la ruta documentada validada para lectura autónoma.

### Siguiente etapa del encoder

Retomar `data_pipeline/scripts/secondaryBERT/train_secondary_mlm.py`, línea 1. Quedan la correspondencia criptográfica de los NPY históricos a nivel fuente y la reanudación ante cambios con metadatos conservados, las pruebas de publicación MLM interrumpida, y la caracterización de la evaluación sin tokens enmascarados. Los riesgos anteriores de cachés auxiliares, logs, recuperación estructural, memoria de vistas y localidad de SecondaryBERT comprimido siguen abiertos.

### Continuación UniRef30

Retomar `data_pipeline/scripts/secondaryBERT/predict_uniref30_secondary_structure.py`, línea 1. Revisar luego preparación y clustering FASTA. Quedan B18–B20, la publicación de pesos finales, una comprobación DDP real acotada, y la identidad por fila histórica (B12). Conservar las tareas anteriores de cachés auxiliares, logs, recuperación estructural, memoria y localidad.

### Continuación del bloque C

Retomar `neural_network/MLP/dataset.py`, línea 1, en solo lectura mientras la MLP esté activa. Quedan la firma por chunk y publicación conjunta de UniRef, aislamiento de restos tras repartir FASTA, recibos del clustering, prueba DDP de pasos de optimizador/scheduler, y diseño de reanudación exacta MLM. Se conservan los pendientes previos de cachés auxiliares, logs, recuperación estructural sin gaps, memoria de vistas, compatibilidad, localidad y trazabilidad histórica.

### Motor compartido LR/MLP

Retomar `neural_network/MLP/mlp_layernorm_shuffled_ladder100_dualeval.py`, línea 1, en modo lectura mientras siga activo. Completar auditoría de checkpoint, LR, evaluación, orden de batches, pesos y guardas. Mantener pendientes C1–C3 en los módulos históricos, cuantificación de homología y una auditoría separada de la procedencia del scaler sin recalcularlo. Las tareas de cachés, logs, recuperación estructural, UniRef, memoria, AMP/DDP, reanudación y trazabilidad previa permanecen abiertas.

### Continuación de lanzadores

Retomar `neural_network/MLP/run_shuffled_pipeline.sh`, línea 1, sin modificar archivos que use la MLP activa. Revisar después `run_chunk_ladder100_dualeval.sh` y `neural_network/logistic_regression/run.sh`. Mantener C1–C3 y C8–C9, exactitud de reanudación, pruebas de homología y los riesgos previos. La interpretación de BEST histórico conserva la advertencia de selección por TEST. Los riesgos de UniRef, AMP/DDP, cachés auxiliares, logs, recuperación estructural, memoria y trazabilidad previa siguen abiertos.

### Continuación de orquestación

Retomar `data_pipeline/nap_cnb_v2.py`, línea 1. Mantener C8–C9 (caché y préstamo de búfer), C11–C13 (certificación de etapa, verificación al reanudar y bloqueo de logs), validación CUDA de equivalencia y los pendientes de splits, índices, escalado, UniRef, AMP/DDP, cachés auxiliares, recuperación y trazabilidad. El protocolo BEST histórico y sus limitaciones se preservan.


### Continuación de pruebas de contratos D1/v2

Retomar `tests/test_nap_cnb_v2_validation.py`, línea 1. Continuar con las pruebas especializadas y de estado aún pendientes. Investigar metadatos que cambian entre lecturas, referencias a archivos grandes con estadísticas conservadas y discrepancias entre el estado de metadatos y la lectura del adaptador mediante fixtures. El preflight permanece deshabilitado para ejecutar entrenamientos y el motor v2 rechaza reanudaciones. Quedan pendientes la homología, la identidad de cachés, la equivalencia CUDA y los riesgos históricos, de publicación y de recuperación ya inventariados.


### Continuación del lector de batches D1/v2

Retomar `tests/test_nap_cnb_v2_batches.py`, línea 1. Completar la matriz de mutaciones sobre el lector real de la fixture: tipo físico de etiquetas, nulos, duplicados, sustituciones de código por otro válido, orden, ID y vectores. Separar la detección de contenido al abrir un lector de cualquier cambio observado tras poblar una caché. Conservar los riesgos previos de identidad histórica, reanudación y recuperación, CUDA, AMP/DDP, publicación, homología e integridad exhaustiva D1. Los ensayos acotados aquí no fijan el coste de rehashear grandes payloads.


### Continuación de fixtures de preparación

Retomar `tests/helpers.py`, línea 1. Pendientes en v2: regresión permanente para sustitución de un código uint8 válido, nulos, corruptelas y evicción Zstd, pruebas de tipos de row group y evaluación de coste de recibos por shard. Mantener trazabilidad histórica, homología, validación exhaustiva del contenido, equivalencia CUDA, propiedad de buffers históricos, reanudación histórica, AMP/DDP, publicación y recuperación. Investigar por separado el ResourceWarning de CSV de preparación.


### Continuación de pruebas de dataset y motor

Retomar `tests/test_dataset_and_mlp.py`, línea 1. La regresión base de corrupción y evicción Zstd queda cubierta. Quedan evicción LRU con capacidad mayor a uno, dimensiones maliciosas declaradas en cabecera, medición RSS, política explícita de snapshots, recibos de identidad por clave histórica, nulos y validación exhaustiva, más los riesgos históricos ya inventariados.


### Continuación de pruebas de preparación

Retomar `tests/test_data_preparation.py`, línea 1. Quedan cobertura AP agregada entre chunks, reproducibilidad CUDA, comprobaciones históricas de identidad y reanudación, trazabilidad de embeddings, memoria de caché, homología y demás pendientes previos.


### Continuación de pruebas de concatenación

Retomar `tests/test_embedding_concatenation.py`, línea 1. Quedan procedencia de históricos, homología, pruebas de herencia en rutas que conserven vínculo original-variante, identidad y memoria de cachés, equivalencia CUDA y los pendientes de entrenamiento, recuperación e integridad ya inventariados. Se caracterizó AP agregada en un caso sintético; queda medir la aproximación en distribuciones reales.


### Continuación de pruebas de auditoría de fuentes

Retomar `tests/test_source_audits.py`, línea 1. Mantener la trazabilidad independiente de embeddings históricos, picos de RAM, homología, identidad y memoria de cachés, validación exhaustiva, reanudación y equivalencia CUDA. La fixture de herencia padre–variante queda ligada a una futura ruta D2 real. Mantener abierta la evaluación de la AP aproximada sobre distribuciones reales.


### Continuación de auditorías de descarga

Retomar `tests/test_iedb_download_audit.py`, línea 1. Continúan pendientes direcciones destino duplicadas, identidad histórica independiente, validación exhaustiva D1, vínculo D2, homología, memoria y coherencia de cachés y los riesgos previos de entrenamiento y recuperación.


### Continuación de pruebas de etiquetas globales

Retomar `tests/test_global_epitope_labels.py`, línea 1. Quedan cobertura de fallos de transporte, archivos incompletos y publicación, unicidad por identificador, destinos repetidos y nulos, trazabilidad histórica, integridad exhaustiva D1, D2 y riesgos de entrenamiento, homología y recuperación ya inventariados.


### Continuación de pruebas de recuperación estructural

Retomar `tests/test_recover_structures.py`, línea 1. Mantener pendientes cobertura de nulos e IDs de procedencia, vínculos históricos de vectores, integridad exhaustiva D1, homología, D2, publicación y riesgos de entrenamiento registrados.


### Continuación de pruebas de reconstrucción

Retomar `tests/test_rebuild_iedb.py`, línea 1. Quedan interrupción completa de la publicación, sustitución de posiciones con cardinalidad conservada, procedencia de embeddings, integridad exhaustiva D1, homología, equivalencia CUDA, reanudación histórica y demás riesgos registrados.


### Continuación de contratos de datos

Retomar `data_pipeline/docs/data_and_models.md`, línea 1. Queda la verificación independiente de conjuntos de posiciones y claves en entradas históricas, semántica ante caída fuera de excepciones controladas, integridad exhaustiva D1, identidad de vectores, homología, D2 y riesgos de entrenamiento y publicación previos.


### Continuación de la guía de etapas

Retomar `data_pipeline/scripts/README.md`, línea 1. Mantener abiertos la correspondencia independiente de vectores, integridad exhaustiva y homología D1, D2, caída abrupta y posiciones con recuento conservado, cachés, recuperación y riesgos históricos de entrenamiento enumerados en los informes.


### Continuación de documentación de archivado

Retomar `data_pipeline/scripts/data_archiving/README.md`, línea 1. Mantener pendientes integridad exhaustiva y homología D1, identidad histórica y cachés, recuperación y caída abrupta, D2, métricas aproximadas y validaciones operativas ya inventariadas.


### Continuación del inventario de datos

Retomar `data/README.md`, línea 1. Permanecen pendientes la verificación ante caída abrupta, coordinación frente a escritores externos, destino parcial en extracción, correspondencia histórica de vectores, integridad exhaustiva y homología D1, D2 y riesgos operativos y de entrenamiento previos.


### Continuación de los informes de datos

Retomar `reports/README.md`, línea 1. Continúan pendientes procedencia independiente de vectores, versiones de fuentes históricas no registradas, integridad exhaustiva D1, D2, homología, caída abrupta, recuperación, cachés y riesgos operativos previos.


### Continuación del historial experimental

Retomar `docs/HISTORIAL.md`, línea 1. Queda cotejar trazabilidad de cada ejecución histórica y conservar los pendientes de identidad de datos y vectores, independencia, integridad D1, cachés, reanudación, D2 y publicación enumerados previamente.


### Continuación del ejemplo CPU

Retomar `examples/synthetic_mlp.py`, línea 1. Quedan procedencia por ejecución eliminada, reproducibilidad CUDA e histórica, trazabilidad de vectores, integridad exhaustiva D1, homología, D2, cachés y recuperación previamente inventariadas.


### Continuación del entorno CPU

Retomar `env/README.md`, línea 1. Quedan ejecución alojada de CI, equivalencia CUDA, integridad exhaustiva D1, correspondencia histórica, homología, D2, cachés, recuperación y los riesgos de entrenamiento previos.


### Continuación de diagnósticos


Retomar `data_pipeline/scripts/iedb_download_audit/audit.py`, línea 1. Quedan **27 archivos**. Añadir fixtures para exportación por recuento, extracción interrumpida y media no finita en diagnósticos antes de cambiar su contrato.


### Continuación del bloque IEDB

Retomar `data_pipeline/scripts/iedb_modified_audit/audit.py`, línea 1. Quedan **22 archivos**. Mantener los riesgos de extracción interrumpida, publicación conjunta, miembros ausentes y validación de informes IEDB, junto con los riesgos científicos y operativos anteriores.


### Continuación de auditorías de evidencia pendiente

Retomar `data_pipeline/scripts/iedb_pending_audit/audit.py`, línea 1. Quedan **18 archivos**. Pendientes técnicos: validación exhaustiva de esquemas CSV, integridad y concurrencia durante publicación, identidad de entradas y marcadores históricos, además de los riesgos científicos previos.


### Continuación de auditoría de fuentes

Retomar `data_pipeline/scripts/source_audits/exact_embeddings.py`, línea 1. Quedan **11 archivos** del inventario. Los riesgos previos de caché, publicación, trazabilidad y garantías científicas siguen abiertos.

### Continuación documental

Retomar `docs/HISTORIAL.md`, línea 1. Quedan siete archivos documentales. En las auditorías de fuentes quedan por validar con fixtures la publicación parcial, la dependencia del orden en el recuento de candidatos recuperados y las métricas para pares cuyo coseno no está definido.

### Inventario original completo

Cobertura 144/144. Las rutas de continuación anteriores registran hitos históricos. El análisis de riesgos sigue abierto para publicación conjunta e interrupciones, identidad fuerte de entradas en reanudación, discontinuidades, escalabilidad a corpus completo, equivalencia CUDA y generalización a proteínas u homólogos no vistos. D2 y la validación exhaustiva de todos los vectores quedan fuera de este cierre.

---

## 6. Evaluación final de NAP-CNB

### 1. Resumen ejecutivo

**D1 es la base para una comparación sobre primarias exactas no vistas.** Antes de lanzar nuevas corridas, se debe verificar el contenido del snapshot que utilizará el lector, ligar el scaler a TRAIN y validar el lanzamiento aislado con el protocolo v2. Para afirmar generalización a proteínas nuevas se requiere una evaluación separada por proteína y homología. La comparación histórica LR/MLP es descriptiva porque BEST se seleccionó con TEST STAGE y el reparto por fila fragmentó grupos. [Contrato D1](../../docs/PIPELINE.md) · [Historia técnica](../../docs/HISTORIAL.md)

### 2. Estado final de la auditoría

144/144 archivos originales, más uno local. La última validación registró 214 pruebas CPU aprobadas, 0 fallos y 2 omisiones CUDA. Pasaron la sintaxis Python 3.10 en 91 archivos, siete imports y el cotejo de SHA-256 del manifiesto D1 y del informe de splits. Ese cotejo cubrió dos documentos. Las mutaciones de fixtures demuestran límites de detección, sin evidencia en los informes de corrupción de D1. Esta evaluación documental interpreta los estados de cierre y conserva los estados intermedios como antecedentes. [Cobertura](coverage.md) · [Hallazgos](findings.md) · [Cambios](refactoring_changes.md) · [Validación](validation.md) · [Pendientes](pending.md)

### 3. Inventario consolidado

R = reproducido en fixture, M = medido o documentado en una entrega o corrida, H = hipótesis por inspección. La pérdida se refiere a artefactos o evidencia, y la corrupción silenciosa se refleja también en el impacto. Los códigos originales entre paréntesis permiten ubicar la evidencia. Las mitigaciones se contabilizan dentro del problema abierto correspondiente.

| ID · Componente | Problema y evidencia | Estado | Impacto científico / técnico | Pérdida | Prioridad, justificación y acción |
|---|---|---|---|---|---|
| G01 · Snapshot D1, lector y verificador | R: sustituciones válidas de etiqueta, ID, split o vector pasan comprobaciones parciales; mmap y lectores nuevos pueden observar generaciones distintas. B4: Store de verificación puede crear estado. | Abierto | Cambios silenciosos de población o features / un PASS rápido acredita metadatos. | Baja | P0 antes de nuevos resultados D1. Verificar bytes y claves contra identidad independiente, con verificador de solo lectura y snapshot inmutable. |
| G02 · Procedencia de embeddings históricos | R: intercambio exclusivo de dos filas ProtT5 pasó concatenación y verificación SHA. M: recibos y offsets acreditan bytes y direcciones desde su registro (B12, B24, C4). | Limitación conocida | Una asociación previa incorrecta puede sobrevivir / integridad física no acredita identidad de inferencia. | Baja | P0 si se pretende certificar asociación histórica completa. Exigir evidencia independiente o limitar la afirmación. |
| G03 · Direcciones de lectura | R: C1 trunca fracciones a fila o grupo; B2 lee la última fila con offset negativo. El lector autónomo documentado y el adaptador v2 rechazan el offset; la llamada interna firmada conserva comportamiento histórico. | Abierto en legado y llamada interna | Otro vector puede leerse silenciosamente / validación debe preceder a conversión e indexación. | Baja | P0 para reutilizar esas rutas sin entradas ya validadas. Añadir guardas y versionar la compatibilidad de huellas. |
| G04 · Identidad al reanudar constructores | R: A11 acepta cambios con tamaño y fecha conservados. M: modo estricto cubre crudo, FASTA y estructuras. H: cachés curadas/previas, etiquetas globales, selección y caché SSD conservan garantías parciales (A30, B7, B13). | Abierto con mitigación parcial | Puede mezclar referencias, etiquetas o features / reinicio no identifica todos los insumos. | Media | P0 para reconstrucción que vaya a certificarse. Fijar ficheros auxiliares y hashes, probar cambios y conservar esquema histórico. |
| G05 · Publicación conjunta y recuperación | H: renombrados separados en metadatos, descarga, embeddings, UniRef, informes y checkpoints. B9 observa que el validador histórico acepta done.flag por presencia. A26 corrigió huecos por nombres en el prefijo; A27 deja contenido y log corrupto pendientes. Staging estructural probado con excepción controlada (A22, A24, B3, B5, B23). | Abierto con correcciones locales | Puede mezclar generaciones / recuperación incompleta. | Alta al sobrescribir | P1 general, P0 para promover entregas que podrían mezclar generaciones. Probar interrupción y publicar una generación verificable como unidad. |
| G06 · Archivo y restauración | R: corregidas retiradas de original editado y de original con comprimido sustituido (A10, C25). H: carrera residual, recibo y archivo separados, extracción tar parcial. | Abierto para durabilidad y concurrencia | Se puede perder la fuente para reproducir / restauración incompleta. | Alta | P0 antes de retirar copia única. Coordinar escritores y probar restauración con copia verificable. |
| G07 · Independencia histórica | M: 55.595.967 de 55.763.575 grupos en varios splits; asignación por fila. | Limitación conocida | Posible dependencia entre entrenamiento y evaluación / el recuento no estima el efecto causal sobre AUC. | Nula | P0 para inferencias confirmatorias. Usar evaluación independiente y tratar las cifras históricas como exploratorias. |
| G08 · Independencia D1 y homología | M: separación por primaria exacta; 28.475 de 28.485 hashes de proteína compartidos y 49.118.918 ventanas originales con solapamiento. Homología sin medir (A8). | Limitación conocida | D1 mide primarias retenidas en un universo proteico compartido / incertidumbre correlacionada entre filas. | Nula | P0 para afirmar generalización proteica, P1 para caracterizar dependencia en D1. Evaluación separada por proteína y homología. |
| G09 · Etiquetas y selección | M: conflictos históricos, MAX global en D1, negativos operacionales y filtro de estructura. | Limitación conocida | El objetivo global agrega contextos y la cobertura desigual afecta estimandos / requiere trazabilidad a la base familiar. | Nula | P1 para interpretar comparaciones. Declarar objetivo, prevalencias, attrición y estratos. |
| G10 · Scaler | R: carga directa con escala cero genera Inf (C2); pesos fraccionarios sesgan la media (C3), aunque el consumidor usa multiplicidades enteras. M: oráculo TRAIN y varianza poblacional; falta identidad completa de población del NPZ histórico (C6). | Abierto en legado, guardas v2 | Una escala errónea invalida comparabilidad / finitud y pertenencia TRAIN requieren verificaciones distintas. | Baja | P0 para uso con scaler inválido o incompatible; P2 para pesos fraccionarios fuera del uso actual. Validar y ligar NPZ y población TRAIN. |
| G11 · Caché histórica de evaluación | R: C8 permite reutilizar muestra tras cambiar split in situ y bytes corruptos de igual tamaño. | Abierto | Puede alterar métricas y BEST / la caché no genera batches TRAIN. | Media para evidencia | P1 para reinicios históricos; P0 si sustenta una inferencia confirmatoria. Autenticar muestra, entradas y caché. |
| G12 · Checkpoints y etapas | R: C11 salta etapa con dataset distinto y scaler ausente; C12 acepta batch distinto. Una fixture histórica CPU preservó pesos, AdamW, scheduler y RNG. Hook v2 bloquea reanudación. | Abierto para recuperación | Riesgo de saltos y cambios de exposición / CLI v2 es de planificación. | Media | P1 antes de reanudar. Contrato de identidad, configuración y cursor con pruebas continuo frente a reanudado. |
| G13 · Selección y comparabilidad | M: BEST por TEST STAGE; 36 direcciones compartidas entre STAGE y ALL de 58.012 cada una en la pareja auditada. Hook v2 usa VALIDATION y TEST final en fixture. | Limitación conocida del legado | Sesgo de selección; prevalencia, avance, cadencia y protocolo afectan comparación. | Nula | P0 para convertir BEST histórico en resultado confirmatorio. Congelar selección en VALIDATION. |
| G14 · Métricas | R: AUC 0,875 global frente a 1 por chunk. AP 0,5 histogramada frente a 1 exacta en una colisión. M: AP ausente en balanceada (A6, C5). | Limitación conocida | Métricas de ranking y clase minoritaria sensibles al método / agregación debe conservar comparaciones entre chunks. | Baja si faltan logits | P1 para comparar. Computar sobre predicciones conjuntas y definir empates, clase ausente y aproximación. |
| G15 · D2 | M: planificado; los derivados históricos heredan etiqueta y estructura del padre y el split histórico es por fila. | Limitación conocida | Herencia carece de apoyo experimental independiente / falta vínculo versionado y prueba de pertenencia. | Nula | P1 antes de evaluar D2. Mantener evaluación original de D1 y exigir trazabilidad y aislamiento de TRAIN. |
| G16 · IEDB y referencias | R: C22, C30–C33 corrigieron forma de páginas, miembros, publicación, marcador y coordenadas en rutas ensayadas. H: accesión FASTA (A28), tipos CSV, unicidad, transporte, asserts y cifras fijas en informes restantes. | Abierto en rutas restantes | Evidencia incompleta o atribuida a otro contexto / validación parcial por etapa. | Media | P1 para nueva evidencia que afecte etiquetas; P2 para diagnóstico aislado. Fixtures offline con esquema, identidad, completitud y fallo de publicación. |
| G17 · Recuperación estructural y diagnósticos de fuentes | R: sustitución válida de posición conserva recuento y pasa por contrato; staging conserva el destino ante excepción; A16 resuelto por C24. H: nulos, destinos duplicados, orden, cosenos indefinidos, evidencia vacía A12 y cierre de CSV. | Abierto para oráculos restantes | Informes y overlays pueden requerir un conjunto independiente de posiciones / cardinalidad sola insuficiente. | Baja | P2 para diagnóstico; P1 si autoriza artefactos. Probar claves, conjuntos, permutaciones y cierre de recursos. |
| G18 · MLM/UniRef | H: drop_last, reparto por worker, caché incompleta y restos de chunks (B18–B20, B23). M: split por filas, checkpoints de inferencia sin estado reanudable, falta de recibos de clustering. | Abierto para regeneración | Cobertura y validación del encoder pueden depender de corpus y topología / continuidad incompleta. | Media | P1 si se regenera o compara encoder; P2 con encoder fijo. Fijar corpus, cobertura, runtime y estado por rank. |
| G19 · Memoria, E/S y rutas | M: LRU reduce relecturas en Zstd sintético. H: vistas, splits, concatenación, predicción y MLM retienen datos en RAM; rutas relativas a CWD (A4, A17, A23, B10, B14, B16). | Abierto | Coste y riesgo de abortar / rendimiento de producción sin medir. | Baja | P2. Medir picos de proceso/subproceso, fallos de caché y lecturas con presupuesto. |
| G20 · Buffers, coordinación y deuda | R: C9 comparte almacenamiento de lotes CPU retenidos. H: locks de distinto alcance, logs compartidos, duplicación y funciones muy grandes (C13, A2–A3, A29, B6). | Abierto | Un cliente que retenga lotes puede obtener datos incorrectos / logs mezclados y mantenimiento frágil. | Baja | P2 para propiedad de búfer y bloqueo, P3 para refactorizar. Definir contratos y comprobar equivalencia. |
| G21 · Entorno y hardware | M: suite CPU y Gloo de guardas con modelo simulado; CUDA omitido, CI alojada sin ejecución acreditada, versiones históricas incompletas. | Abierto | Equivalencia numérica y repetición exacta pendientes / topología y dependencias inciden en ejecución. | Baja | P1 antes de una campaña GPU. Registrar runtime y verificar tolerancias en el hardware objetivo. |

#### Correcciones cerradas

| ID · Componente | Evidencia y defecto | Estado, impacto, pérdida, prioridad residual y acción |
|---|---|---|
| F01 · Operación | R: A1 alteraba LRU ante petición inválida, A15 fallaba como módulo, C10 ubicaba mal el log. | Corregidos. Impacto científico indirecto de trazabilidad, E/S y ejecución; pérdida baja. P3, conservar regresiones. |
| F02 · Reconstrucción | R: A13 permitía anidar salida en insumos; A14 dividía entre cero; C24 fallaba con overlay vacío; C33 aceptaba booleanos. | Corregidos. Aislamiento, coordenadas e informes; pérdida baja tras guardas. P2, conservar fixtures. |
| F03 · Splits y metadatos | R: A18–A21, A5/C7, C18, C20, C26–C27. Nulos, etiquetas inválidas, tipos, desbordes, alineación de fixture y promoción uint64. | Corregidos. Afectaban recuentos o integridad de asignación; pérdida baja. P1, mantener oráculos. |
| F04 · Embeddings | R: B1 borraba el índice; B8 truncaba offsets fraccionarios; B11 admitía metadatos permutados; C19 dejaba eludir la evicción; C21 admitía destino inválido. | Corregidos en rutas ensayadas. Riesgo original de pérdida de índice y asociación incorrecta. P1, mantener guardas; G02 cubre la identidad previa. |
| F05 · MLM y UniRef | R: B14 salida parcial, B15 métricas vacías, B17 pérdida NaN, B21–B22 IDs duplicados y tensores inválidos. | Corregidos; impacto en corpus, métricas y ejecución, pérdida media en publicación antigua. P1 si se regenera, mantener regresiones. |
| F06 · Validación y diagnósticos | R: C14–C17 esquema, magia Parquet y versión; C23 CSV vacío; C28 reemplazo prematuro; C29 media no finita; C34 muestra vacía. | Corregidos. Impacto en fiabilidad de informe y aceptación de datos, pérdida baja tras corrección. P2, mantener pruebas. |
| F07 · Documentación y pruebas | M: A9, separación histórico/v2, cifra MLP armonizada y oráculos de aislamiento, sampler y estado reforzados. | Corregido o aclarado. Impacto en interpretación y cobertura, pérdida nula. P3, conservar referencias. |

Las correcciones A25 de salida FASTA parcial y C30–C32 de publicación/ingesta quedan en G05 y G16 respectivamente. Las filas abiertas con correcciones parciales conservan el alcance de sus regresiones. [Hallazgos](findings.md) · [Cambios](refactoring_changes.md) · [Validación](validation.md)

### 4. Matriz de riesgos

| Nivel | Condición y decisión |
|---|---|
| P0 · Crítico | Bloquear el uso del snapshot cuando su identidad, correspondencia de filas o scaler no estén acreditados (G01–G04, G10). Bloquear operaciones destructivas sin restauración verificable (G06). Bloquear afirmaciones de independencia o de evaluación confirmatoria que el protocolo contradiga (G07–G08, G13). |
| P1 · Alto | Resolver antes de consumir la ruta afectada: publicación, caché, reanudación, métricas, evidencia, D2 y equivalencia operativa (G05, G09, G11–G18, G21). Un piloto desde cero y con entradas fijas puede prescindir de rutas históricas y reanudación. |
| P2 · Medio | Acotar RAM/E/S, completar oráculos de diagnóstico y resolver propiedad de buffers y coordinación (G17, G19–G20). Subir prioridad si el componente pasa a decidir una entrega o una métrica principal. |
| P3 · Bajo | Mantener índices y documentación, y simplificar utilidades solo con equivalencia demostrada. |

Los P0 describen condiciones concretas de uso y de interpretación. Las prioridades condicionales indican qué operación activa cada bloqueo. El expediente no demuestra un incidente de corrupción de la entrega certificada. [Validación](validation.md)

### 5. Validez científica

| Dimensión | Garantía respaldada | Límite e implicación |
|---|---|---|
| Secuencias y embeddings | ProtT5 v2 liga inventario de primarias y bytes por lote con pesos y configuración fijados. SecondaryBERT liga clave C/H/E y blob en vectores nuevos; las referencias históricas usan índices y recibos con contraste numérico muestral. El lector concatena 1.024 + 768 valores en el orden contractual. | La identidad de archivos, la exactitud del join y la identidad de la entrada de inferencia previa al primer recibo son tres comprobaciones. La fixture de intercambio invalida extrapolar desde el hash de salida al origen. |
| Conflictos de etiquetas | En el legado, 3.494.284 primarias tenían ambos valores. En la base v2 se preserva la etiqueta familiar; D1 asigna MAX por primaria y conserva estructuras distintas. Hay 3.378.126 pares con ambas etiquetas originales antes de consolidar globalmente. | El objetivo es evidencia registrada en al menos un contexto para la primaria. Un negativo operacional expresa ausencia de evidencia positiva elegible según las reglas. Las métricas no se deben interpretar como estimación separada de afinidad, presentación o inmunogenicidad. |
| Construcción de D1 | La validación 4B–4D documenta 49.123.503 ventanas seleccionadas, 49.022.360 filas base y 15.100.592 pares D1 originales, con 12.083.630 TRAIN, 1.507.558 VALIDATION y 1.509.404 TEST. La asignación BLAKE2b con semilla 42 fue reproducida en la validación publicada. | El PASS rápido durante la auditoría consultó metadatos. Una validación del consumo debe ligar filas, claves, recibos y bytes al mismo snapshot y conservar asignaciones certificadas. |
| Particiones y homología | Una primaria exacta y todos sus pares primaria/C/H/E comparten split. Se midió solapamiento de proteínas y ventanas originales. | TEST incluye primarias exactas retenidas dentro de proteínas ampliamente compartidas. Las ventanas cercanas pueden inducir dependencia. Se necesita un criterio de identidad/cobertura y una cohorte separada para generalización proteica o a homólogos. |
| Normalización | Los oráculos verifican ajuste solo con TRAIN, acumulación poblacional en float64 y escala 1 para constantes. El adaptador v2 comprueba arrays y procedencia declarada. | Un NPZ histórico existente requiere verificar población y bytes. Si un método se ajusta sobre draws balanceados, cambia su población estadística y debe declararse. |
| Checkpoint y umbral | La integración v2 probó selección por pérdida de VALIDATION natural y TEST único al final. El legado balanceado elige por TEST STAGE. LR natural tiene su propio protocolo con VALIDATION. | La política manual de hiperparámetros y umbral debe quedar congelada antes de TEST. Los checkpoints históricos conservan valor descriptivo y BEST participa del sesgo de selección. |
| Métricas y comparabilidad | ROC-AUC exacto agregado y pérdida por observación se contrastaron con oráculos. Los manifiestos STAGE y ALL correspondientes coinciden entre la LR balanceada y la MLP auditadas. | Comparar solo avances equivalentes bajo la misma muestra. TRAIN ONLINE acumula predicciones con pesos cambiantes. TEST ALL es una muestra balanceada, no el censo. AP histogramada y exacta requieren etiquetas distintas; estratos pequeños como H2-L deben incluir soporte e incertidumbre. |

[Organización de D1 y resultados 4B–4D](../../docs/PIPELINE.md) · [Historia técnica](../../docs/HISTORIAL.md) · [Hallazgos y oráculos](findings.md)

### 6. Reproducibilidad

Por **repetición exacta** se entiende replicar estado, población y resultados con artefactos y entorno fijados. Una receta preservada permite intentar una corrida nueva. Una tabla preservada permite reconstruir el relato y comprobar su aritmética.

| Experimento | Evidencia preservada y carencias | Dictamen |
|---|---|---|
| MLP BatchNorm, LayerNorm y ladders tempranos; comparación de scalers y 14.503 bloques | Historial, fragmentos de configuración, tablas y métricas. Para corridas con outputs eliminados faltan checkpoints, logs, muestras o estados de optimizer. Hubo comparaciones de estadísticas de BatchNorm, scalers y ámbitos de TEST distintos. | Reconstrucción descriptiva. Los casos sin artefactos esenciales carecen de repetición exacta y reevaluación verificable. |
| MLP concatenada 10/50/100 chunks | Código, recetas, dataset y scaler de referencia retenidos según el historial. Se eliminaron directorios de corrida, checkpoints y cachés. En 50 chunks se perdió el checkpoint específico de extensión. | Receta parcial para nuevos ensayos y tablas históricas revisables. Pesos y evaluación original irrecuperables con la evidencia disponible. |
| MLP histórica de 14.499 chunks y LR balanceada | Código compartido, configuración, ruta de scaler y entradas comunes, logs y manifiestos de evaluación cotejados. Inventario registra archivos de estado. Queda verificar disponibilidad e identidad de cada checkpoint, población, scaler, snapshot y runtime para la época concreta. | Comparación descriptiva a igual avance. Reevaluación de checkpoints retenidos condicionada a esa verificación. Repetición exacta y equivalencia CUDA sin demostrar. |
| LR natural | Código y configuración, log con monitor acumulado, inventario de checkpoint y scaler de referencia. La corrida documentada se detuvo durante TRAIN. | Snapshot parcial trazable. La AP y AUC del monitor son aproximadas y no sustituyen resultados finales. No hay resultado final que reproducir. |
| ProtT5 histórico, SecondaryBERT y preentrenamiento MLM | Archivos, índices, recibos y encoder local de inferencia. ProtT5 histórico carece de revisión/tokenizer por lote; MLM carece de cursor, estados de optimizer/RNG y topología fijada por ejecución. | Reutilización verificable de bytes donde existen recibos. Reproducción exacta de sus procesos históricos de generación o entrenamiento sin acreditar. |
| D1 con LR/MLP | Manifiestos y almacenes certificados, perfiles y guía; integración sintética CPU. Catálogos y reglas permiten verificar la preparación. Aún falta evidencia de una corrida D1 con resultado comparable. | Preparación trazable bajo recibos y snapshot; resultados de entrenamiento pendientes. |
| Fixtures CPU | Código, semillas y entorno de prueba registrados. Equivalencia CPU en el caso de recuperación acotado. | Repetibles dentro de la configuración descrita; la suite omite dos casos CUDA. |

Para cada ejecución retenida conviene generar una ficha con commit y diff, argumentos efectivos, hashes de dataset/split/embeddings/scaler, membresía de muestras, checkpoint y cursor, logs, logits por ID, método de métrica, versiones de paquetes, driver, GPU y semillas. Marcar como ausente aquello que el expediente no pueda acreditar. Un digest de un archivo eliminado solo identifica el artefacto histórico. [Historial MLP](../../docs/HISTORIAL.md) · [Inventario y dependencias](../NAP_CNB_repository_audit.md) · [Historia técnica](../../docs/HISTORIAL.md) · [Validación](validation.md)

### 7. Plan priorizado

#### Antes de entrenar

| Tarea y prioridad | Objetivo, componentes y dependencias | Prueba y aceptación | Riesgo de ejecución |
|---|---|---|---|
| T1 · P0 | Verificar snapshot D1. CLI v2, adaptador, manifiesto, vistas, splits, catálogos y recibos. Depende de acceso de solo lectura y referencias de identidad confiables. | Fixtures con cambios de igual tamaño/mtime, duplicados, offsets inválidos y mezcla de generaciones. En la entrega candidata, certificar cobertura, claves, etiquetas, asignaciones y bytes contra el recibo pertinente, con omisiones explícitas y cero discrepancias sin resolver en el alcance usado. | E/S sobre NPY/Zstd; presupuestar y ejecutar fuera de procesos activos. |
| T2 · P0 | Preparar scaler D1 con el adaptador y las asignaciones de T1, en destino aislado. | Oráculo de momentos TRAIN, exclusión de VALIDATION/TEST y rechazo de estadísticas inválidas. Verificar dimensión, modalidad, finitud, escalas positivas y hash ligado a TRAIN y al snapshot. | Lectura amplia y relecturas Zstd; evitar reutilizar por coincidencia de ruta. |
| T3 · P1 | Validar el lanzamiento v2 desde cero y el entorno objetivo, con el hook y perfiles LR/MLP. Depende de T1–T2. | Fixture integral que registre identidad de batch, selección VALIDATION, TEST único y destino nuevo. Prueba GPU acotada antes de escalar y medición de memoria/localidad. Lanzamiento reproducible bajo tolerancias declaradas; reanudación bloqueada hasta T8. | OOM, contención y discrepancias CPU/GPU. Mantener salida aislada. |

#### Antes de comparar modelos

| Tarea y prioridad | Objetivo, componentes y dependencias | Prueba y aceptación | Riesgo de ejecución |
|---|---|---|---|
| T4 · P0 | Congelar protocolo LR/MLP sobre el mismo D1, scaler y evaluación. Fijar presupuesto, semillas, criterio de BEST y umbral. Depende de T1–T3. | Cotejar pertenencia e IDs de evaluación, registrar decisiones en VALIDATION y verificar una evaluación TEST por configuración cerrada. Comparar exposiciones equivalentes o declarar diferencias como preguntas separadas. | Selección indirecta con TEST y diferencias de muestreo. |
| T5 · P1 | Unificar métricas del motor y exportación por ID. Definir ROC-AUC global, AP, pérdida, prevalencia, umbral y matriz de confusión. | Oráculos con empates, dos chunks, clase ausente y distribución desbalanceada; mismos resultados al permutar lotes. Identificar aproximación y tolerancia si se usa. Guardar predicciones y cobertura. | Memoria al ordenar scores, acceso al holdout y resultados indefinidos por estrato. |

#### Antes de publicar resultados

| Tarea y prioridad | Objetivo, componentes y dependencias | Prueba y aceptación | Riesgo de ejecución |
|---|---|---|---|
| T6 · P0/P1 | Acotar afirmaciones D1 y, para generalización proteica, construir evaluación separada por proteína/homología. Depende de catálogo de proteínas y trazabilidad de ventanas. | Cotejar disjunción exacta, hashes, intervalos y similitud con umbrales de identidad y cobertura predefinidos. Para una afirmación proteica, mantener proteínas y grupos homólogos definidos íntegros y reportar cobertura; para D1, reportar dependencia e incertidumbre acorde, incluida prevalencia por estrato. | Componentes grandes y escaso soporte en familias raras; declarar cambios de población. |
| T7 · P1 | Cerrar expediente reproducible y separar resultados históricos, D1 y escenarios futuros. Depende de T4–T6. | Una segunda lectura verifica fichas y reproduce tablas desde predicciones y etiquetas fijadas. Cualquier comparación con derivados exige procedencia, solapamiento comprobado y evaluación original común antes de incorporarse. | Falta de artefactos históricos y cifras redondeadas; publicar el alcance efectivamente reproducible. |

#### Mejoras posteriores o condicionadas a otras rutas

| Tarea y prioridad | Objetivo, componentes y dependencias | Prueba y aceptación | Riesgo de ejecución |
|---|---|---|---|
| T8 · P1 | Reanudación y publicación conjunta en launchers, monitor, checkpoints, reordenación y constructores. Versionar recibos y compatibilidad. | Fallos inyectados antes y después de publicación, prefijos con huecos, cambios de batch/scaler/caché y corrida continua frente a reanudada. Nuevo lector acepta solo generaciones completas; conserva el resultado previo ante fallo. | Compatibilidad de marcadores y huellas. Probar exclusivamente en destinos aislados. |
| T9 · P1/P2 | Endurecer insumos IEDB, recuperación estructural y MLM/UniRef antes de regenerarlos. Depende de catálogos versionados, esquemas y recibos. | Replay offline de miembros ausentes, referencia incorrecta, identidad de posiciones con recuento intacto, cobertura por rank/worker y par de archivos interrumpido. Los candidatos incompletos quedan fuera de publicación. | Confundir un cambio de aceptación de datos con un cambio meramente técnico. |
| T10 · P0 para retirada / P2–P3 para optimizar | Preservar fuentes antes de archivar y medir memoria antes de refactorizar vistas, split, LRU y helpers. | Restauración independiente con digest original antes de retirar fuentes. Pilotos con RSS, E/S y equivalencia de salida antes de optimizar. | Pérdida irreversible, interferencia con lectores activos o cambios de semántica en utilidades compartidas. |

### 8. Criterios para autorizar nuevos entrenamientos

1. El snapshot D1 y su identidad han pasado T1 en la ruta de lectura real. Las asignaciones certificadas se conservan.
2. El scaler de T2 está ligado a TRAIN. El entorno, configuración, semilla, hardware y destino quedan identificados.
3. El piloto T3 demuestra que las filas de evaluación quedan fuera del ajuste, que la selección usa VALIDATION y que TEST se ejecuta tras cerrar decisiones. Hay presupuesto de RAM y E/S para escalar.
4. La corrida comienza desde cero mientras la reanudación v2 siga deshabilitada. Las operaciones que regeneren fuentes, encoders o datos derivados requieren superar las pruebas de su propia ruta.

### 9. Criterios para autorizar comparaciones científicas

1. Mismo estimando, información disponible, snapshot, evaluación y definición de métricas. Presupuesto y prevalencia declarados por modelo.
2. Hiperparámetros, checkpoint y umbral congelados con VALIDATION. TEST cerrado hasta ese momento. Auditar IDs, etiquetas y predicciones por fila y usar agregación global.
3. Presentar soporte, prevalencia e incertidumbre con la dependencia por proteína en mente. Para proteínas u homólogos no vistos, exigir T6 con holdout separado.
4. Limitar las comparaciones históricas a muestras y momentos concordantes, con la selección usando TEST STAGE explícita en el informe.

### 10. Limitaciones que seguirán abiertas

La evidencia acumulada seguirá limitada para reconstruir la asociación inicial de vectores históricos sin registros independientes y para recuperar pesos o muestras eliminados. D1 representa evidencia registrada bajo un filtro estructural, con negativos operacionales y proteínas compartidas. La auditoría no midió homología exhaustiva ni revalidó todos los payloads certificados. CUDA, caída abrupta, concurrencia externa y rendimiento a escala requieren pruebas propias. D2 permanece fuera del contrato certificado. Esta evaluación no ejecutó entrenamientos ni intervino en la MLP. [Pendientes](pending.md) · [Validación](validation.md)

# Embeddings y representaciones — informes originales

Los nueve informes de esta línea, unidos el 15 de diciembre de 2026 tal como se
escribieron. Su conclusión está en
[la auditoría consolidada](auditoria_consolidada.md); esto es el detalle.

**Lo que miden, en una línea:** ninguna de las 14.530.324 entradas ProtT5
históricas tenía procedencia verificable, lo que obligó a regenerar ProtT5 por
completo; los SecondaryBERT sí la tenían. Las auditorías de contenido salieron
limpias —secuencias repetidas con vectores bit-exactos, finitud, cobertura—, así
que el problema nunca fue el dato sino el recibo.

1. [NAP-CNB v2 · auditoría de embeddings históricos](#1-nap-cnb-v2--auditoría-de-embeddings-históricos) — `nap_cnb_v2_embedding_audit.md`
2. [NAP-CNB v2 · fase 3A de ProtT5](#2-nap-cnb-v2--fase-3a-de-prott5) — `prott5_audit_3a.md`
3. [NAP-CNB v2 · validación ampliada ProtT5](#3-nap-cnb-v2--validación-ampliada-prott5) — `prott5_audit_3a2.md`
4. [NAP-CNB v2 · fase 3A.3 de procedencia ProtT5](#4-nap-cnb-v2--fase-3a3-de-procedencia-prott5) — `prott5_audit_3a3.md`
5. [ProtT5 · propuesta para 3A.4](#5-prott5--propuesta-para-3a4) — `prott5_audit_3a4_estrategia.md`
6. [Auditoría de redundancia exacta de embeddings](#6-auditoría-de-redundancia-exacta-de-embeddings) — `exact_embeddings_sample.md`
7. [Coste y optimización de la auditoría exacta de embeddings](#7-coste-y-optimización-de-la-auditoría-exacta-de-embeddings) — `exact_embeddings_cost.md`
8. [Seis secuencias con representaciones diferentes](#8-seis-secuencias-con-representaciones-diferentes) — `embedding_representation_cases.md`
9. [Sensibilidad de Primary a un cambio de aminoácido](#9-sensibilidad-de-primary-a-un-cambio-de-aminoácido) — `primary_mutation_test.md`

---

## 1. NAP-CNB v2 · auditoría de embeddings históricos

Se auditó la selección definitiva de **49.123.503 ventanas**. La auditoría separa la coincidencia exacta de entrada de la reutilización certificada. Los conflictos numéricos quedan pendientes de resolución.

| Métrica | ProtT5 | SecondaryBERT |
|---|---:|---:|
| Entradas únicas NAP-CNB v2 | 14.530.324 | 1.847.436 |
| Entradas con embedding histórico localizado | 14.260.167 | 1.819.032 |
| Entradas sin coincidencia localizada | 270.157 | 28.404 |
| Entradas con embedding reutilizable verificado | 0 | 1.819.032 |
| Entradas con procedencia insuficiente | 14.260.167 | 0 |
| Entradas incompatibles por valores no finitos | Sin cotejo exhaustivo | 0 |
| Entradas con candidatos numéricamente contradictorios | Sin cotejo exhaustivo | 0 |
| Entradas sin embedding reutilizable | 14.530.324 | 28.404 |
| Ventanas cubiertas | 0 | 49.083.724 |
| Ventanas pendientes | 49.123.503 | 39.779 |
| Dimensiones | 1.024 | 768 |

### Cobertura conjunta verificada

| Estado | Ventanas | Porcentaje |
|---|---:|---:|
| Ambos | 0 | 0,000 % |
| Solo ProtT5 | 0 | 0,000 % |
| Solo SecondaryBERT | 49.083.724 | 99,919 % |
| Ninguno | 39.779 | 0,081 % |
| Total | 49.123.503 | 100 % |

Por coincidencia de entrada, antes de verificar los vectores, **48.727.283** ventanas tenían candidatos para ambas modalidades. ProtT5 tenía candidatos para **48.735.569** ventanas y SecondaryBERT para **49.083.724**. Entre las **468.559** ventanas con estructura recuperada, **465.155** tienen un SecondaryBERT verificado.

### Frecuencias y contexto de proteína

| Medida | Primaria | C/H/E |
|---|---:|---:|
| Ventanas | 49.123.503 | 49.123.503 |
| Entradas únicas | 14.530.324 | 1.847.436 |
| Claves con más de una aparición | 11.440.938 | 1.558.957 |
| Apariciones adicionales sobre la primera | 34.593.179 | 47.276.067 |

Hay **15.100.592 pares únicos**. **547.627** primarias se asocian a más de una estructura y **601.847** estructuras se comparten entre primarias distintas. El cruce se hizo por la cadena C/H/E de cada observación tras resolver la recuperación por `window_id`.

### Procedencia y controles

#### ProtT5

El generador documenta `Rostlab/prot_t5_xl_half_uniref50-enc` con T5Tokenizer sin minúsculas automáticas, separación por espacios y sustitución de U/Z/O/B y símbolos fuera del alfabeto por X. El límite del tokenizador es 30 tokens, con tokens especiales y padding. La media usa la máscara de atención del último estado oculto, por lo que incluye los tokens especiales activos. El código usa pesos FP16 en CUDA y exporta float32 sin normalización L2. La revisión de los pesos, el tokenizador y el entorno no están fijados por lote. [Generador](../../data_pipeline/scripts/embeddings/primary_structure/generate_prott5_embeddings.py)

Se leyeron **1.449.852.950** filas de entrada en **14.503** CSV de bloques Zstandard sin leer sus vectores. Cada bloque tenía una matriz archivada con recibo. Descontando la cabecera NPY de 128 bytes observada en las muestras, los 14.503 tamaños son múltiplos de 4.096 bytes y suman el mismo número de filas. Es una comprobación de tamaño compatible con 1.024 float32, además de las dimensiones comprobadas en la muestra. Entre las coincidencias, **14.249.139** estaban también en el índice de originales y **11.028** solo en otros registros históricos. **11.978.645** claves de v2 tenían más de un candidato histórico. **0** claves de v2 presentes en el índice histórico de originales carecen de una entrada en los CSV ProtT5. Se comparó la secuencia cruda exacta. El mapeo a X del generador no se utilizó para declarar equivalencia entre primarias crudas distintas.

La auditoría previa de 11.030 originales verificó dimensiones y finitud dentro de su muestra, y cotejó 41 direcciones contra los concatenados. Eso demuestra integridad muestral, mientras que la revisión de modelo sigue sin fijar. El cotejo exhaustivo de todos los bloques primarios implicaría cerca de 3,59 TB comprimidos. Las coincidencias ProtT5 quedan pendientes de procedencia y validación numérica, incluidas las muestras. [Auditoría anterior](#6-auditoría-de-redundancia-exacta-de-embeddings) · [Presupuesto de lectura](#7-coste-y-optimización-de-la-auditoría-exacta-de-embeddings)

#### SecondaryBERT

Los once manifiestos registran el mismo BERT de `model/secondary_bert` y la huella `7714351fc71dd4c3b929d9835d00bdb7d4869e982b9fb32054e4bf9c3846b72d`, que coincide con la del modelo local. Esta huella combina contenido de configuración y metadatos de pesos. El SHA-256 actual de los pesos locales es `9f116bddfad5f9232ca4d6e1f9cc183edfb9a60d46b6925ba310f245d7e30aa3`. La clave es la cadena `clean_ss` exacta, que registra los estados efectivamente codificados. Los manifiestos indican lote 4.096 y bloques de 102.400 filas. El generador usa C=5, H=6, E=7, una secuencia de 25 estados rodeada de CLS/SEP y media del último estado oculto sobre los 25 tokens biológicos. El código aplica autocast FP16 en CUDA y escribe float32 sin normalización L2. [Generador](../../data_pipeline/scripts/embeddings/secondary_structure/generate_secondary_bert_embeddings.py)

Se leyeron **551** bloques canónicos, **55.763.575** vectores y **131,317 GB** comprimidos. Se comprobó cada checksum de archivo archivado, dimensión 768, dtype float32, finitud y correspondencia de los IDs del bloque con el CSV que contiene `clean_ss`. La salida anterior `chunks_pooled/` tiene **551** recibos de contenido distintos de los bloques vigentes. En H2-L, ambas matrices float32 tienen forma 4.448 × 768. El bloque antiguo contiene un único vector distinto frente a 2.328 en el vigente. Al comparar las matrices posición por posición, la diferencia máxima fue aproximadamente 7,44. El manifiesto vigente dirige a `chunks/`; la salida anterior carece de un manifiesto separado que fije su configuración y se mantuvo fuera de los candidatos compatibles. Se verificaron duplicados mediante SHA-256 de los valores float32 en orden, con ceros de ambos signos canonicalizados. El criterio de aceptación fue igualdad exacta, sin margen numérico. Una huella diferente o un candidato no finito mantiene la clave fuera de reutilización. **1.595.976** claves de v2 tuvieron candidatos históricos repetidos.

Los concatenados son derivados float32, con segmentos 1.024 y 768, y `normalized=false` en el manifiesto. La auditoría usa las fuentes originales para decidir identidad y compatibilidad. Los concatenados son direccionables por posición con los índices de origen. Sus comprobaciones muestrales se reutilizaron como evidencia auxiliar.

### Coste pendiente y almacenamiento

| Escenario | ProtT5 | SecondaryBERT |
|---|---:|---:|
| Entradas sin candidato exacto | 270.157 | 28.404 |
| Ventanas sin candidato exacto | 387.934 | 39.779 |
| Espacio float32 para cubrir solo ausentes | 1,107 GB | 0,087 GB |
| Entradas pendientes con los criterios de esta auditoría | 14.530.324 | 28.404 |
| Espacio float32 si se calculan todas las pendientes | 59,516 GB | 0,087 GB |

Las entradas con candidatos pendientes pueden reducir ese coste si se fija su procedencia o se resuelven los conflictos. El tiempo de inferencia se estima como entradas únicas divididas por entradas/s. A **100 entradas/s** de ProtT5 y **1.000 entradas/s** de SecondaryBERT, los escenarios completos pendientes serían **40.36 h** y **0.01 h** respectivamente. Son tasas ilustrativas, sin inferencias de benchmark.

Un índice por entrada con una dirección de 16 bytes costaría aproximadamente **0,262 GB** de direcciones en el límite superior de todas las claves. Los diccionarios de claves y sus metadatos se sumarían a esa cifra. Los vectores históricos referenciados ocupan **0 GB adicionales**. Concatenar físicamente las 49.123.503 filas en 1.792 float32 requeriría **352,117 GB** antes de metadatos y compresión.

Para la etapa posterior, usar diccionarios por entrada exacta y configuración, guardar los vectores nuevos una vez y agrupar lecturas históricas por bloque. Los NPY comprimidos requieren descomprimir el bloque para leer una fila. Las direcciones deben vincular el grupo histórico con archivo y desplazamiento verificados. El índice auxiliar de direcciones por clave queda fuera de esta auditoría.

### Integridad y archivos

Se verificaron las firmas del manifiesto definitivo y los SHA-256 de los suplementos, la unión estructural por `window_id`, la exclusión de las 81.601 ventanas, los recuentos de las once familias y la cobertura de las 49.123.503 ventanas. Los 281.555 holdouts permanecen fuera porque se leen únicamente los Parquet binarios. Las frecuencias se derivaron de las fuentes, sin alterar secuencias, etiquetas, coordenadas ni estructuras.

- `embedding_sources.tsv` inventaría las fuentes y su grado de verificación.
- `embedding_coverage_summary.tsv` registra la cobertura global y por familia.
- `missing_prott5_sequences.parquet` contiene las frecuencias, candidatos y causa por primaria pendiente.
- `missing_secondarybert_structures.parquet` contiene las frecuencias y causa por estructura pendiente.
- `verified_secondarybert_frequencies.parquet` completa las frecuencias de la modalidad con las claves verificadas.

Los inventarios y TSV ocupan **63.439.877 bytes**, sin incluir este informe.

---

## 2. NAP-CNB v2 · fase 3A de ProtT5

El checkpoint público reprodujo el procedimiento documentado, con diferencias numéricas frente a los 68 vectores de la muestra. La magnitud y la estabilidad de esas diferencias delimitan la evidencia de compatibilidad. Los bloques carecen de una huella de ejecución que permita certificar, solo con este piloto, las 14.260.167 entradas con candidato histórico.

### Modelo, tokenizador y procedencia

El generador registra `Rostlab/prot_t5_xl_half_uniref50-enc` y carga tanto el encoder como `T5Tokenizer` sin fijar revisión. El cambio entre `9731ea3` y `57628ce` ajustó las rutas de los datos. [Generador del repositorio](../../data_pipeline/scripts/embeddings/primary_structure/generate_prott5_embeddings.py)

El piloto fijó la revisión pública `94a6abc029ae13029317b140b7424e012bf8dfbf`. El archivo público de pesos de 2.416.373.051 bytes se publicó en `e380a83`. La revisión `f94c9e6` fijó la configuración y los archivos del tokenizador. Las revisiones posteriores de la rama principal solo cambiaron el README. Esto sustenta la elección de la copia pública. Los metadatos locales históricos carecen de un identificador de revisión, hashes de pesos y tokenizador o manifiesto de la ejecución que la vincule directamente. [Historial de Rostlab](https://huggingface.co/Rostlab/prot_t5_xl_half_uniref50-enc/commits/main) · [Pesos en revisión fija](https://huggingface.co/Rostlab/prot_t5_xl_half_uniref50-enc/blob/94a6abc029ae13029317b140b7424e012bf8dfbf/pytorch_model.bin) · SHA-256 verificados (`checkpoint_hashes.json`, artefacto retirado)

No se encontró el checkpoint en el directorio de modelos del proyecto, la caché Hugging Face de Pascal, la copia de respaldo del repositorio ni las rutas de caché configuradas en la sesión. Se descargó una sola copia pública en almacenamiento temporal y se cotejó el SHA-256 LFS de los pesos y los identificadores de objeto Git de los archivos auxiliares. Se usó `spiece.model`, con SHA-256 `74da7b4afcde53faa570114b530c726135bdfcdb813dec3abfb27f9d44db7324`.

El código histórico limpia las secuencias, convierte U/Z/O/B y caracteres fuera del alfabeto declarado en X, separa residuos con espacios, activa tokens especiales y aplica padding y truncado a un máximo de 30 tokens. Promedia el último estado oculto según la máscara de atención, que incluye EOS. Usa lotes de 32 entradas limpias por primera aparición dentro de cada bloque. En CUDA carga FP16 y escribe los 1.024 componentes como float32. El código incluye una ruta CPU en FP32. Se desconoce qué versión de PyTorch, Transformers y CUDA se usó efectivamente en cada ejecución histórica y si todos los bloques se generaron en el mismo entorno.

### Piloto y criterios

- Se seleccionaron filas originales con semilla 20261119. Se cubrieron las once familias y se añadieron bloques central y final para HLA-A, HLA-B y H2-K. Es una muestra estratificada dirigida.
- Se verificaron el checksum de cada archivo histórico de vectores, la secuencia primaria exacta y su dirección mediante Parquet, CSV e identificadores físicos del bloque. Se verificaron la forma y el tipo de las matrices, además de la finitud de las filas originales comprobadas en los bloques examinados.
- Cada comparación se ejecutó con el lote de entradas limpias reconstruido a partir de los CSV y la deduplicación del generador. Se ejecutó dos veces para medir repetibilidad en el entorno actual. El criterio de igualdad exacta compara los valores float32 almacenados. Las métricas de diferencia se exponen sin declarar un umbral de aceptación aproximada.
- Transformers 5.17.0 del entorno principal no cargó `spiece.model` mediante la API histórica. El piloto utilizó una instalación temporal de Transformers 4.57.6, SentencePiece 0.2.3 y tokenizers 0.22.2, con PyTorch 2.14.0, CUDA 13.0 y una NVIDIA GeForce RTX 3090 en FP16. Se ejecutó offline después de verificar los archivos públicos.

| Métrica | Resultado |
|---|---:|
| Vectores comparados | 68 |
| Bloques / familias | 17 / 11 |
| Filas con primaria presente en la selección v2 | 65 |
| Coincidencias exactas en toda la muestra | 0 / 68 |
| Coincidencias exactas entre entradas presentes en v2 | 0 / 65 |
| Diferencia absoluta máxima | 0.00085449219 |
| RMSE mediano | 4.0100779e-05 |
| Distancia L2 relativa máxima | 0.0029240324 |
| Similitud coseno mínima | 0.9999957277 |
| Diferencia máxima al repetir el mismo lote | 0 |
| Secuencias tokenizadas comparadas con SentencePiece | 2176 |
| Discrepancias de tokenización | 0 |
| Entradas por pasada / lotes | 2176 / 68 |
| Vectores de la muestra con limpieza aplicada | 0 |
| Lectura de matrices históricas comprimidas | 4.142 GB |
| VRAM pico asignada por PyTorch | 3.097 GiB |

| Familia | Filas | Iguales | Error absoluto máximo |
|---|---:|---:|---:|
| HLA-A | 12 | 0 | 0.00036621094 |
| HLA-B | 12 | 0 | 0.00030517578 |
| HLA-C | 4 | 0 | 0.00030517578 |
| HLA-DP | 4 | 0 | 0.00030660629 |
| HLA-DQ | 4 | 0 | 0.00048828125 |
| HLA-DR | 4 | 0 | 0.00085449219 |
| H2-D | 4 | 0 | 0.00054931641 |
| H2-K | 12 | 0 | 0.00048828125 |
| H2-L | 4 | 0 | 0.00061035156 |
| H2-IA | 4 | 0 | 0.00024414062 |
| H2-IE | 4 | 0 | 0.00024414062 |

El tokenizador del piloto coincidió con SentencePiece en todas las entradas probadas. Los tokens no se guardaron como parte de la generación histórica. La coincidencia del piloto verifica la preparación actual, mientras que el cotejo contra los vectores archivados mide su compatibilidad numérica.

Las marcas de modificación archivadas de los bloques muestreados abarcan del 09/06/2026 al 30/06/2026. Se usan como indicio temporal de los archivos, sin atribuirles una versión de software.

### Control de precisión

Se repitieron cuatro lotes de HLA-A bajo tres configuraciones. Desactivar la reducción FP16 de precisión reducida dejó las métricas idénticas. El control en FP32 con TF32 desactivado redujo el error máximo de esas cuatro filas, aunque tampoco reprodujo exactamente ningún vector histórico.

| Configuración | Coincidencias exactas | Diferencia absoluta máxima | L2 relativa máxima |
|---|---:|---:|---:|
| FP16 por defecto | 0 / 4 | 0,000244141 | 0,124348 % |
| FP16 sin reducción de precisión reducida | 0 / 4 | 0,000244141 | 0,124348 % |
| FP32 en GPU sin TF32 | 0 / 4 | 0,000149071 | 0,074744 % |

Este control muestra sensibilidad a la precisión y deja abierta la causa exacta de la diferencia histórica. Mediciones del control (`precision_control.tsv`, artefacto retirado) · Configuración (`precision_environment.json`, artefacto retirado)

### Decisión de reutilización

La prueba aporta evidencia directa de la salida del checkpoint público para las filas identificadas. Una decisión de reutilización a escala de corpus requiere una garantía del origen por lote o un criterio explícito de compatibilidad empírica, con muestreo ampliado por fecha, familia y bloque y un umbral numérico justificado si se acepta una equivalencia aproximada. Los 270.157 casos sin candidato exacto siguen siendo una categoría aparte. El piloto no cambia la clasificación del corpus en la auditoría anterior.

El TSV conserva la dirección, secuencia, efecto de la limpieza y métricas por fila. Los artefactos guardan metadatos, hashes y comparaciones numéricas. Los vectores experimentales se mantuvieron en memoria. Comparaciones (`pilot_comparisons.tsv`, artefacto retirado) · Resumen reproducible (`pilot_summary.json`, artefacto retirado) · Código del piloto (`pilot.py`, artefacto retirado)

---

## 3. NAP-CNB v2 · validación ampliada ProtT5

Se compararon **576 secuencias crudas distintas de v2** en **32 bloques y once familias**. Cumplieron los criterios **572/576 comparaciones válidas (99,306 %)**. Se observaron **4 fallos válidos** y **0 comparaciones inválidas**.

### Protocolo y alcance

Antes de la inferencia se fijaron coseno ≥ 0,99999, L2 relativa ≤ 0,5 %, diferencia absoluta máxima ≤ 0,002, dimensión 1.024, finitud y asociación verificada. Los máximos de la fase 3A dejan margen frente a los tres umbrales. FP32 redujo el error en el control anterior sin establecer su causa. Los umbrales conservan su carácter provisional. Configuración fijada (`validation_config.json`, artefacto retirado) · Plan y hash previo (`sampling_plan.json`, artefacto retirado)

El inventario incluyó **14.503 bloques** de las once familias. Se sortearon hasta tres por familia, uno por tercio de orden temporal de archivo. Se usó la fecha de modificación archivada como aproximación del orden histórico. Se evitó reutilizar bloques del piloto cuando había alternativa. Todas las entradas limpias que se compararon positivamente son ajenas a 3A. Se seleccionaron 384 secuencias en los sorteos internos aleatorios y las restantes mediante estratos dirigidos. Se cubrieron entradas raras, frecuentes, duplicadas, variantes históricas ya existentes y residuos especiales cuando estuvieron disponibles. La muestra incluye 501 secuencias presentes en varias familias de v2, 70 filas de variantes históricas y 0 secuencias con residuos especiales o limpieza aplicada. La muestra no es proporcional al tráfico de ventanas ni a las fechas.

Se presupuestaron y leyeron **7.753 GB** de matrices comprimidas canónicas, frente a **3.589 TB** del inventario. Se verificaron los recibos, dimensiones, tipo y alineación de índices CSV y NPY. Los lotes de 32 se reconstruyeron con el generador de 3A, incluidos los contextos de lote. Solo se compararon positivamente claves de la selección definitiva. La singularidad de claves por bloque se midió en los bloques abiertos. El inventario previo aporta las multiplicidades globales por clave. El solapamiento exacto entre todos los pares de bloques quedó fuera del alcance.

Se reutilizó el checkpoint local fijado en 94a6abc029ae13029317b140b7424e012bf8dfbf y se verificaron sus hashes. Se ejecutó en una RTX 3090, con el tokenizador legado y FP16 de 3A. El contexto sigue sin acreditar la revisión y biblioteca de cada lote histórico. Fecha de ejecución 2026-11-19T12:49:23.321260+01:00. Entorno y huellas (`execution_environment.json`, artefacto retirado)

### Controles e incertidumbre

En las secuencias especiales hubo 0 aprobadas y 0 fallos válidos. En las estándar hubo 572 aprobadas y 4 fallos válidos. Esta comparación es descriptiva y combina estratos dirigidos y aleatorios.

| Control | Total | Aceptados |
|---|---:|---:|
| cross_family_random | 576 | 0 |
| nearest_vector_in_block | 576 | 0 |
| one_residue | 103 | 0 |

Hubo **0 controles aceptados con entrada limpia distinta**. Las colisiones con entrada limpia idéntica se registran aparte. La identidad cruda y la dirección verificada son requisitos independientes de la proximidad numérica. Se cotejaron 40 pares de ocurrencias históricas detectadas en la pasada de bloques muestreados. 40 fueron exactos y 0 cumplieron los umbrales sin identidad exacta. El cotejo de duplicados abarca una parte de las ocurrencias globales y puede omitir apariciones en bloques anteriores a la selección de una clave.

| Precisión | Filas | L2 relativa mediana | L2 relativa máxima | Máx. absoluto |
|---|---:|---:|---:|---:|
| history_fp16 | 11 | 0,060 % | 0,154 % | 0.00036621094 |
| history_fp32 | 11 | 0,053 % | 0,119 % | 0.00027967989 |
| fp16_fp32 | 11 | 0,055 % | 0,194 % | 0.00044440478 |

Las diferencias FP16/FP32 se midieron sobre entradas de las once familias. La comparación identifica sensibilidad al cálculo. Los entornos históricos siguen indeterminados.

Kruskal–Wallis exploratorio de la L2 relativa en las porciones aleatorias por bloque dio p=0.0531. Por tercio temporal, comparando medianas de bloque, dio p=0.198. El análisis no separa efectos de fecha, composición y familia. Los intervalos de Wilson del TSV usan solo el estrato aleatorio de cada bloque y describen esa población elegible. La regla A exigía límite inferior ≥95 %, además de controles adecuados y comparaciones aprobadas. Con 12 ensayos y todos aprobados, el límite inferior es 75,751 %.

| Categoría | Bloques | Secuencias únicas | Ventanas | Con SecondaryBERT verificado |
|---|---:|---:|---:|---:|
| A | 0 | 0 | 0 | 0 |
| B | 29 | 104.928 | 523.440 | 523.410 |
| C | 14.471 | 14.155.239 | 48.212.129 | — |
| D_only | 3 | 0 | 0 | — |
| conflict | — | 0 | 0 | — |
| missing | — | 270.157 | 387.934 | — |

Del total histórico de 1.449.852.950 filas, los bloques A contienen 0 (0,000 %) y los B 2.784.704 (0,192 %). Es una fracción de direcciones históricas, incluidas variantes, y se distingue de la cobertura de entradas v2.

La fila D contabiliza bloques incompatibles y claves cuyos candidatos son exclusivamente D. Hay **11.306 claves (54.638 ventanas)** con algún candidato D, incluidas claves que admiten otra categoría. Cuando se detecta un candidato D para una clave A/B, se retiene la clave en conflicto. Las cifras A/B se calcularon mediante claves exactas y filas direccionables. Las claves C incluyen bloques sin comparación o con evidencia insuficiente. Ningún bloque sin muestreo recibió una categoría favorable por cercanía a otro.

### Escenarios

| Escenario | Entradas por inferir | Ventanas afectadas | GB float32 | Horas ilustrativas a 100 entradas/s |
|---|---:|---:|---:|---:|
| A · solo bloques A | 14.530.324 | 49.123.503 | 59.516 | 40.36 |
| B · A y B sin conflicto | 14.425.396 | 48.600.063 | 59.086 | 40.07 |
| C · regeneración con evidencia insuficiente | 14.530.324 | 49.123.503 | 59.516 | 40.36 |

Las tasas son escenarios de planificación, sin benchmark de producción. El escenario conservador preserva solo candidatos con evidencia A. El ampliado acepta incertidumbre por bloque y guarda punteros históricos para su revisión. Una regeneración con checkpoint y entorno fijados resolvería la trazabilidad de los casos restantes, con coste de cómputo y almacenamiento. La estrategia operativa depende del nivel de evidencia que se acepte. Los escenarios se estimaron sin ejecutarlos.

### Resultados y archivos

- HLA-DR/1350 fila 14984 con coseno 0.999871786, L2 relativa 1,606 % y estado fail.
- HLA-DQ/31 fila 22158 con coseno 0.999926545, L2 relativa 1,213 % y estado fail.
- HLA-DR/876 fila 41398 con coseno 0.999971982, L2 relativa 0,754 % y estado fail.
- HLA-DR/876 fila 58506 con coseno 0.999989457, L2 relativa 0,459 % y estado fail.
- HLA-B/139 fila 57450 con coseno 0.999990928, L2 relativa 0,426 % y estado pass.

Con el criterio prerregistrado, **0 secuencias y 0 ventanas** alcanzaron cobertura A. La evidencia B, si existe, es una base para ampliar los ensayos por bloque y revisar las fuentes antes de autorizar reutilización a escala.

Manifiesto de muestras (`sample_manifest.parquet`, artefacto retirado) · Comparaciones (`embedding_comparisons.parquet`, artefacto retirado) · Controles negativos (`negative_controls.parquet`, artefacto retirado) · Precisión (`precision_control.parquet`, artefacto retirado) · Duplicados (`historical_duplicate_checks.parquet`, artefacto retirado) · Resumen por bloque (`block_validation_summary.tsv`, artefacto retirado) · Estadísticas (`metric_statistics.tsv`, artefacto retirado) · Cobertura (`prott5_coverage_3a2.tsv`, artefacto retirado)

Los vectores se conservaron en memoria durante el piloto. El resultado consiste en metadatos y métricas. Los datos v2 y los archivos históricos se abrieron en lectura. No se generaron los embeddings pendientes ni se abrió una fase de entrenamiento.

### Investigación de los fallos

Se repitió FP16 para las cuatro filas fallidas y se verificó su asociación con el registro original usando el Parquet histórico, el grupo, la secuencia cruda exacta y su fila en el bloque. Los cuatro errores FP16 se reprodujeron. El control focalizado reabrió solo los tres bloques afectados. La clasificación sigue el protocolo original en FP16.

| Familia y bloque | Fecha del archivo | Fila | L2 relativa FP16 | L2 relativa FP32 | Estado en FP32 |
|---|---|---:|---:|---:|---|
| HLA-DQ/31 | 2026-06-23 | 22158 | 1.21322 % | 1.49290 % | fail |
| HLA-DR/876 | 2026-06-19 | 41398 | 0.75406 % | 0.16886 % | pass |
| HLA-DR/876 | 2026-06-19 | 58506 | 0.45920 % | 0.07455 % | pass |
| HLA-DR/1350 | 2026-06-20 | 14984 | 1.60631 % | 2.32906 % | fail |

Los dos casos de HLA-DR/876 pasaron en FP32. Los casos de HLA-DQ/31 y HLA-DR/1350 empeoraron en FP32. La asociación histórica verificada y la repetición de FP16 descartan un error de dirección en estas cuatro filas. La causa de la discrepancia numérica sigue indeterminada. Control de los fallos (`failure_controls.parquet`, artefacto retirado)

En la selección completa hay **0 secuencias con símbolos fuera del alfabeto estándar y candidato histórico** y **0 sin candidato**. Ese subgrupo está ausente de la selección definitiva de v2.

### Recomendación

Mantener fuera los tres bloques D y conservar el resto de candidatos para trazabilidad. Los 29 bloques B son candidatos a una validación posterior por bloque. En el escenario ampliado cubrirían el **1.066 %** de las ventanas v2 y ahorrarían **0,430 GB** de float32. La evidencia disponible es insuficiente para reutilizar el corpus histórico en conjunto. Los resultados tampoco justifican ordenar de inmediato la regeneración masiva. La decisión sobre B y la ampliación de evidencia anteceden a cualquier cálculo de producción.

La lectura adicional de matrices comprimidas para el control focalizado fue de 0.759 GB. El plan enumeró todos los bloques antes de la selección de la muestra.

---

## 4. NAP-CNB v2 · fase 3A.3 de procedencia ProtT5

El catálogo canónico contiene **14.503 bloques de 11 fuentes, una por familia**. Se identificaron **12 series probables** que reúnen **13.399 bloques (92,388 %)** y **1 estrato sin procedencia resuelta**, H2-D, con **1.104 bloques**. Se acreditaron **0 grupos de procedencia común**, **0 ejecuciones identificables de los bloques de junio** y **0 configuraciones efectivas vinculadas por recibo a sus salidas**. El número real de ejecuciones sigue indeterminado. Las series permiten organizar un muestreo. La evidencia actual es insuficiente para certificar reutilización por grupo.

### Reconstrucción documental

- El Git de respaldo conserva un log de HLA-A retirado en abril por `8f400fe`. El proceso falló al importar NumPy. El log demuestra un intento y una ruta anterior, con un resultado anterior a los archivos de junio. Registro estructurado (`prott5_provenance_evidence.json`, artefacto retirado)
- El commit `8226263` del 14 de mayo registró chunks, deduplicación y media sobre tokens activos, con encoder Rostlab. `a16f051` del 27 de mayo reorganizó el generador y conservó lote 32, límite 30 y media mediante máscara. `ee001fb` del 10 de junio añadió la entrada por CLI, metadatos de proteína y un NPY auxiliar. El cambio de noviembre `57628ce` documentado en 3A ajustó rutas en el generador actual. El respaldo permite distinguir versiones de código. Las matrices carecen de una relación verificable con un commit de ejecución. [Código actual](../../data_pipeline/scripts/embeddings/primary_structure/generate_prott5_embeddings.py)
- La interfaz de junio y el código actual procesan un CSV por invocación. El modelo se carga una vez y se emiten consecutivamente bloques de hasta 100.000 filas. Dentro de cada bloque se deduplican entradas limpias para inferir y se expanden según el índice de filas. Se escriben el NPY y los identificadores, CSV y entradas de índice. El código omite matrices existentes y elimina el índice maestro al arrancar. Esto permite conservar vectores anteriores al reanudar con otro entorno. El índice maestro posterior puede recopilar direcciones de varios periodos.
- La huella de esquema de las salidas indica el generador con identificador de proteína o un procedimiento equivalente. Los 14.503 recibos encajan con archivos de 1.024 float32 si se descuenta la cabecera NPY observada de 128 bytes. Los encabezados CSV de todos los bloques contienen el identificador de proteína. Los tres primeros bloques HLA-A/B/C tienen recibos del 9 de junio, antes del commit del 10. En esos puntos, los recibos de sus NPY auxiliares e índices se sitúan a menos de un segundo del vector. Es compatible con código local adelantado a Git u otro flujo de escritura. La fecha del commit por sí sola carece de poder para identificar con certeza el código ejecutado.
- El modelo del código es `Rostlab/prot_t5_xl_half_uniref50-enc`, con `T5Tokenizer` sin minúsculas automáticas, limpieza de residuos raros, espacios, límite 30 y media con máscara que incluye EOS. La ruta CUDA usa FP16 y la salida float32, con CPU FP32 como alternativa. Se desconoce la rama efectivamente ejecutada, revisión de pesos, hash de tokenizador, versiones de librerías, dispositivo y backend efectivos por bloque. La revisión pública `94a6abc029ae13029317b140b7424e012bf8dfbf` y sus hashes pertenecen al protocolo de validación. [Fase 3A](#2-nap-cnb-v2--fase-3a-de-prott5)
- El manifiesto de barajado referencia las once fuentes originales. Los 14.499 chunks concatenados son salidas derivadas de 1.792 dimensiones que conservan referencias y datos float32, con `normalized=false`. Por tanto, se inventariaron los 14.503 bloques originales como entidades primarias. [Manifiesto de derivados](../../data/data_input_nn_shuffled_concatenate/reorder_manifest.json)

### Cronología y grupos

Los recibos de archivo conservan las marcas de modificación de origen. Las fechas describen escritura o copia del archivo. Los 14.503 SHA-256 originales consignados son distintos. Esto descarta bloques completos idénticos en el catálogo por huella, mientras que la redundancia por fila sigue existiendo. La secuencia de identificadores es contigua en cada familia.

Se separaron las secuencias cronológicas en pausas de más de una hora. HLA-C tiene una pausa de **24 h 19 min 46 s** entre 1930 y 1931. HLA-DR tiene una de **20 h 23 min 30 s** entre 408 y 409. H2-D tiene **18 inversiones** y se dejó sin asignar a una ejecución ni configuración común. En las comprobaciones puntuales, los recibos de los auxiliares acompañan las inversiones. La causa podría ser generación paralela, escrituras posteriores o copias. Los índices maestros de HLA-C, HLA-DR y H2-D conservan marcas del 22 de septiembre, meses después de sus vectores. Todos los índices maestros consultados empiezan en chunk 0. Esto acredita diferencias de cronología del índice y el vector, con reanudación o reconstrucción entre las hipótesis. No se vinculó ningún salto temporal con un cambio concreto de modelo o precisión.

### Cobertura de las series

La pasada de metadatos leyó **3.219 GB** comprimidos y reconcilió **1.449.852.950 filas** y todas las multiplicidades por clave de la auditoría anterior. El cálculo por grupo usa la unión de claves primarias exactas. Los recuentos de ventanas ponderan cada clave por su número de apariciones v2. Las filas de la tabla pueden solaparse entre sí.

| Serie o estrato | Nivel | Bloques | Periodo del archivo | Claves v2 potenciales | Ventanas potenciales | Bloques con 3A o 3A.2 | Fallos 3A.2 |
|---|---|---:|---|---:|---:|---:|---:|
| HLA-A-period-1 | probable | 2.656 | 2026-06-09 a 2026-06-17 | 9.393.089 | 40.513.092 | 6 | 0 |
| HLA-B-period-1 | probable | 2.767 | 2026-06-09 a 2026-06-17 | 9.395.159 | 40.523.758 | 6 | 0 |
| HLA-C-period-1 | probable | 1.931 | 2026-06-09 a 2026-06-15 | 7.360.957 | 34.266.313 | 4 | 0 |
| HLA-C-period-2 | probable | 94 | 2026-06-16 a 2026-06-16 | 370.287 | 1.824.835 | 0 | 0 |
| HLA-DP-period-1 | probable | 1.308 | 2026-06-18 a 2026-06-22 | 4.606.784 | 24.586.530 | 4 | 0 |
| HLA-DQ-period-1 | probable | 622 | 2026-06-23 a 2026-06-25 | 2.257.811 | 13.301.609 | 4 | 1 |
| HLA-DR-period-1 | probable | 409 | 2026-06-16 a 2026-06-17 | 1.232.238 | 6.279.727 | 2 | 0 |
| HLA-DR-period-2 | probable | 1.564 | 2026-06-18 a 2026-06-22 | 5.367.814 | 25.935.147 | 2 | 3 |
| H2-D-unresolved | unknown | 1.104 | 2026-06-19 a 2026-06-25 | 3.874.247 | 13.806.301 | 4 | 0 |
| H2-K-period-1 | probable | 1.566 | 2026-06-10 a 2026-06-15 | 5.792.734 | 18.541.569 | 6 | 0 |
| H2-L-period-1 | probable | 2 | 2026-06-30 a 2026-06-30 | 4.727 | 39.546 | 2 | 0 |
| H2-IA-period-1 | probable | 466 | 2026-06-25 a 2026-06-26 | 1.741.052 | 6.886.102 | 4 | 0 |
| H2-IE-period-1 | probable | 14 | 2026-06-30 a 2026-06-30 | 56.182 | 305.930 | 4 | 0 |

La unión de las series probables cubre **14.079.212 de 14.260.167 claves candidatas (98,731 %)** y **48.538.951 ventanas**. El estrato H2-D aporta **180.955 claves** y **196.618 ventanas** exclusivas. En conjunto son 14.260.167 claves y 48.735.569 ventanas. La cobertura por procedencia común demostrada y por reutilización certificada es **0**.

La evidencia experimental existente abarca **644 comparaciones** en **48 bloques distintos**. Dentro de v2, corresponde a **641 claves** con **3.778 apariciones**. La frecuencia de una clave mide cuántas ventanas se beneficiarían de resolver esa entrada; cada comparación se hizo con una dirección histórica concreta.

### Cuatro fallos

Las cuatro entradas son secuencias de 25 aminoácidos estándar y su entrada limpia coincide con la primaria cruda. Se mantuvieron como D **HLA-DQ/31, HLA-DR/876 y HLA-DR/1350**. Los tres están dentro de sus series sin pausa local larga. Sus vecinos inmediatos siguen en C y se conservaron sin reasignarlos por proximidad. Las asociaciones fueron verificadas en 3A.2. El diagnóstico actual compara un vector histórico alternativo por clave y reutiliza las métricas archivadas del piloto, cuyos vectores inferidos no se guardaron.

| Bloque y fila | Clave | Candidatos históricos | Alternativa histórica | ¿Históricos idénticos? | L2 relativa 3A.2 FP16 → FP32 |
|---|---|---:|---|---|---:|
| HLA-DQ/31/22158 | `GQLALNLSSIILDVNQDRLTQRAIE` | 6 | HLA-A/179/35944 (C) | Sí | 1,213 % → 1,493 % |
| HLA-DR/876/41398 | `KMPLKSIAESRILPLMTIGMHLSQA` | 5 | HLA-A/1037/10750 (C) | Sí | 0,754 % → 0,169 % |
| HLA-DR/876/58506 | `VKIRNKVFGLQGVSRGMYDGPVYEV` | 4 | HLA-A/1037/34046 (C) | Sí | 0,459 % → 0,075 % |
| HLA-DR/1350/14984 | `SFKGHINEKNFVGLASNGDYIACGS` | 6 | HLA-A/1747/94256 (C) | Sí | 1,606 % → 2,329 % |

Los controles de precisión anteriores rescataron dos casos en FP32 y empeoraron otros dos. En la comparación histórica se encontraron **4 alternativas idénticas de cuatro**. Para esas filas, una coincidencia exacta en otro bloque debilita la hipótesis de una corrupción aislada de la fila, sin identificar el backend de generación. Se mantienen abiertas varias hipótesis, como diferencias de librería o kernels, procedencia compartida entre copias y configuraciones sin registrar. La evidencia disponible carece de un vínculo que señale un cambio de modelo, tokenizador o pooling como causa. La lectura dirigida fue de **1.533 GB** en **6** matrices. Las cuatro direcciones alternativas de HLA-A quedan señaladas individualmente. Al almacenar el mismo vector, presentan la misma discrepancia FP16 que la fila D para esa clave. Los bloques HLA-A siguen en C y requieren evidencia adicional. Investigación por fila (`prott5_failure_investigation.tsv`, artefacto retirado)

### Viabilidad y recomendación

La validación por grupos solo sustituiría al criterio por bloque si se demuestra la procedencia y se define qué riesgo de bloques atípicos se acepta. Con el Wilson de 3A.2 hacen falta **73 aciertos por unidad**. La validación individual nominal de los 14.503 bloques sumaría **1.058.719 comparaciones** y leería unos **3.589 TB**. Mientras se mantienen los tres D apartados, los otros 14.500 requieren **1.058.500** nominales. El [plan para 3A.4](#5-prott5--propuesta-para-3a4) cuantifica las alternativas, sus riesgos y propone una etapa acotada de 160 comparaciones.

Usar las doce series probables para estratificar el muestreo y perseguir evidencia documental por lote. Mantener H2-D sin atribución común y los tres D identificados. La cobertura potencial es alta y justifica ampliar la evidencia antes de considerar una regeneración general. La fase 3A.4 queda pendiente de revisión.

Inventario de bloques (`prott5_block_provenance.tsv`, artefacto retirado) · Resumen de procedencia (`prott5_provenance_groups.tsv`, artefacto retirado) · Evidencias y uniones exactas (`prott5_provenance_evidence.json`, artefacto retirado) · [Estrategia y costes](#5-prott5--propuesta-para-3a4)

La fase de auditoría se ejecutó en lectura sobre los archivos históricos y v2. Los productos guardan descripciones, hashes y recuentos.

Para reproducir desde la raíz, ejecutar `inventory.py`, compilar `coverage_scan.cpp` con C++17, hilos y libzstd, y ejecutar el binario con `/tmp/nap_prott5_3a3 8`. Después ejecutar `investigate.py` y `publish.py` en el entorno con NumPy, pandas y PyArrow, con la raíz del repositorio en `PYTHONPATH`. Las rutas de entradas y de Git se fijan en los scripts. La cobertura se contrasta clave por clave con los recuentos previos. Las matrices puntuales se usaron en memoria y se ejecutaron **0 inferencias**.

---

## 5. ProtT5 · propuesta para 3A.4

La unidad de evidencia determina qué se puede extrapolar. El límite inferior de Wilson bilateral al 95 % para `n/n` es `n/(n+z²)`. Con `z=1,95996` y un límite exigido de 0,95 hacen falta **73 aciertos de 73**. En 3A.2 la regla A exigía además que todas las comparaciones fueran válidas y satisfactorias. Se conservan los umbrales de coseno, L2 relativa y diferencia máxima. Los 12 aleatorios por bloque de 3A.2 daban 75,751 % incluso con todos aprobados.

| Estrategia | Unidades | Comparaciones o inferencias | Lectura histórica | Escenario GPU a 100 entradas/s |
|---|---|---:|---:|---:|
| A · individual, tres D en cuarentena | 14.500 bloques | 1.058.500 comparaciones nominales; 1.058.152 adicionales si esos 348 ensayos aleatorios son elegibles | 3.588 TB | 2.940–94.089 h GPU |
| B · grupos demostrados | 0 grupos demostrados hoy | A sigue siendo el coste de referencia; por cada grupo futuro, 73 sería el mínimo nominal de claves iid y se añade muestreo de bloques | Sin ahorro demostrado | Sin ahorro demostrado |
| C · 12 series probables como unidades, solo hipótesis | 12 series y 1.104 bloques H2-D sin agrupar | 876 comparaciones nominales para las series; 81.468 si además se valida H2-D individualmente | Para las series se debe presupuestar según bloques abiertos; H2-D completo añade 290.174 GB | 876 objetivos requieren 0,002–0,078 h; 81.468 requieren 0,226–7,242 h |
| D · regeneración parcial | 270.157 primarias sin candidato si se aceptaran todas las alternativas; 14.530.324 con el criterio de evidencia vigente | 270.157–14.530.324 inferencias | Referencias de secuencia v2 | 0,750–40,362 h |

Las cifras GPU son sensibilidad aritmética, sin benchmark. Para cada comparación, la reconstrucción exacta de lotes consume entre una y hasta 32 entradas de modelo por objetivo, según solapamiento. Los tiempos de E/S y verificación se suman. A–C solo necesitan metadatos y métricas permanentes; conservar los vectores del piloto sería redundante. D ocuparía **1,107–59,516 GB** de float32, una fila por primaria única. Descartar solo los tres D no deja claves exclusivamente D, según 3A.2. Las alternativas siguen sin certificar. El escenario C tiene **14.079.212 claves potenciales** y **48.538.951 ventanas potenciales** en la unión de las series, antes de retirar específicamente las direcciones D. Como cota conservadora, la retirada puede reducir esa unión hasta en 11.306 claves y 54.638 ventanas si sus alternativas quedaran fuera de las series.

### Qué garantiza cada método

- La validación individual controla un umbral de frecuencia de éxito **por bloque** con muestreo independiente. Su coste se acerca al de leer todos los bloques. Un fallo medido mantiene su consecuencia bajo la regla fijada.
- Un grupo demostrado exige un manifiesto de ejecución o evidencia equivalente que enlace pesos, tokenizador, código, parámetros y salidas. El intervalo de grupo se refiere a su población muestreada. Como ejemplo de riesgo, 29 bloques elegidos al azar dan al menos 95 % de probabilidad de tocar un bloque atípico si el 10 % de los bloques lo es y la prueba interna lo detecta siempre. Para el 5 % hacen falta 59. Si el bloque atípico tiene 10 % de filas incompatibles y se muestrean 12, la sensibilidad interna es aproximadamente 72 % y el ejemplo del 10 % requiere unos 41 bloques. Son cálculos de planificación con independencia aproximada; los bloques pequeños admiten corrección de población finita.
- Un modelo jerárquico por bloque y serie puede estimar heterogeneidad y predecir riesgo en bloques sin abrir. Requiere suficientes bloques en cada estrato, validación fuera de muestra y un modelo explícito de selección. La contracción entre grupos es útil para priorizar, con riesgo de enmascarar atípicos si se agrupan ejecuciones heterogéneas. El resultado seguiría siendo una estimación y cualquier uso operativo exigiría acordar su papel junto al criterio A.
- Combinar evidencia documental y muestreo en dos etapas preserva el control de bloque y concentra lecturas. Las series probables sirven de estratos hasta que exista una razón demostrable para extrapolar.

### Primera etapa propuesta

Seleccionar dos series por cobertura marginal de ventanas, dejando para diagnóstico las series con bloques D o filas idénticas a fallos, con bloques inéditos repartidos en cinco puntos del orden de archivo. En cada bloque, elegir doce primarias v2 distintas por un sorteo dentro del catálogo elegible y cuatro controles positivos dirigidos por multiplicidad, frecuencia e intervalo de escritura. Reservar negativos difíciles de un residuo con entradas limpias distintas. Excluir de los estimadores las 644 observaciones anteriores; se reutilizan para fijar referencias, comprobar los rangos de error, detectar patrones y mantener en cuarentena HLA-DQ/31, HLA-DR/876 y HLA-DR/1350.

| Serie | Bloques concretos propuestos | Ventanas candidatas del grupo |
|---|---|---:|
| HLA-B-period-1 | 1, 692, 1384, 2074, 2765 | 40.523.758 |
| H2-K-period-1 | 1, 392, 784, 1173, 1564 | 18.541.569 |

Son **160 comparaciones nuevas** en diez bloques y **2.568 GB** comprimidos de matrices. La cota de contexto es **5.120 entradas de modelo** si cada objetivo ocupa su propio lote de 32. Una pasada FP16 y un control FP32 focalizado son suficientes para el cribado. Un positivo fuera de umbral, una discrepancia de dirección o un negativo discriminable que pase detiene la promoción de la serie y dirige una investigación del bloque. Si todo pasa, el resultado permite planificar la segunda etapa, con un sorteo probabilístico de bloques y potencia definida. La categoría A individual sigue exigiendo el criterio original. Promover una serie requeriría además acreditar la procedencia o aprobar explícitamente otro criterio inferencial.

HLA-A aporta cuatro direcciones históricas con salida idéntica a los fallos y queda como diagnóstico separado, sin cambiar sus categorías por bloque. H2-D queda en un estrato propio. Sus inversiones temporales y el índice maestro posterior justifican muestrear segmentos y cambios antes de extrapolar. HLA-C y HLA-DR se estratifican a ambos lados de sus pausas. Los vecinos de los D se pueden usar como diagnósticos separados sin cambiar su estado a partir de la proximidad.

---

## 6. Auditoría de redundancia exacta de embeddings

Alcance: prefix_plus_addressed_shuffle_sample. Corpus: 15,135,904 secuencias distintas.

| Medida | Total |
|---|---:|
| Observaciones originales comparadas | 11,030 |
| Secuencias distintas en la auditoría | 8,703 |
| Secuencias repetidas | 1,203 |
| Repetidas con todos los ProtT5 iguales | 1,203 |
| Repetidas con todos los SecondaryBERT iguales | 1,197 |
| Repetidas con ambas modalidades iguales en todas sus observaciones | 1,197 |
| Repetidas con algún par ProtT5 igual | 1,203 |
| Repetidas con algún par SecondaryBERT igual | 1,198 |
| Repetidas con algún par igual en ambas modalidades | 1,198 |
| Secuencias con más de una representación conjunta | 6 |
| Filas que podrían retirarse en el alcance auditado | 2,321 |
| Filas que quedarían en el alcance auditado | 8,709 |
| Pares de embeddings idénticos con etiquetas globales diferentes | 0 |
| Secuencias exactas con etiquetas globales contradictorias | 0 |

### Comparación tras barajar

Se cotejaron 41 originales con direcciones de origen explícitas. Diferencias ProtT5: 0. Diferencias SecondaryBERT: 0.

### Procedencia y límites

El primer registro de cada grupo de 26 corresponde a la secuencia original. Las direcciones y los metadatos del grupo, proteína y etiqueta original se verifican frente a los archivos. La deduplicación propuesta usa secuencia, ambas modalidades y etiqueta global.
SHA-256 solo selecciona candidatos. Cada igualdad declarada se verifica valor por valor en float32, sin tolerancia. Los ceros con signo se consideran numéricamente iguales. Los no finitos se rechazan.
La muestra combina prefijos por familia y originales del primer bloque local rastreados en los primeros chunks barajados. Sus proporciones no se extrapolan al corpus.
La tabla propuesta conserva una fila por observación y su representante. Revisar conflictos y decidir cómo preservar la procedencia y los futuros splits antes de aplicar una limpieza.

### Ejemplos

- Secuencia `AACLCFRSEQEDEVLLVSSSRYPDQ`, origen 1:360 → representante 0:20.
- Secuencia `AACLCFRSEQEDEVLLVSSSRYPDQ`, origen 2:20 → representante 0:20.
- Secuencia `AACLCFRSEQEDEVLLVSSSRYPDQ`, origen 5:20 → representante 0:20.
- Secuencia `AAFISRLSISKDNSKSQVFFKMNSL`, origen 7:187 → representante 6:248.
- Secuencia `AAFISRLSISKDNSKSQVFFKMNSL`, origen 9:329 → representante 6:248.
- Origen 9:0:91676 → barajado 0:23817, ProtT5 exacto True, SecondaryBERT exacto True.
- Origen 9:0:46046 → barajado 0:35152, ProtT5 exacto True, SecondaryBERT exacto True.
- Origen 1:0:47866 → barajado 0:51106, ProtT5 exacto True, SecondaryBERT exacto True.

---

## 7. Coste y optimización de la auditoría exacta de embeddings

### Implementación actual

- Lee las observaciones originales por lotes Parquet. Mantiene un bloque de ProtT5 y otro de SecondaryBERT por fuente activa. Usa un archivo mapeado a disco para los vectores originales de toda la auditoría.
- Calcula un SHA-256 por modalidad y observación. SQLite ordena primero por hash de modalidad en todo el corpus. Las clases se asignan comprobando los valores exactos de cada candidato con los de su representante. Un hash coincidente puede terminar en varias clases.
- Agrupa por secuencia después de verificar las clases de modalidad. La clave final combina secuencia original, clase ProtT5, clase SecondaryBERT y etiqueta global. Una consulta separada agrupa por ambas modalidades sin la secuencia para detectar vectores idénticos con etiquetas diferentes.
- Lee el índice barajado por chunks, conserva solo las direcciones originales y coteja ambas modalidades frente a los vectores originales. La fase mezcla lecturas en orden barajado con accesos dispersos al archivo de vectores y búsquedas SQLite por fila.

La implementación no depende de `group_id` para establecer igualdad de dos observaciones. Las distancias del informe de casos se usan únicamente para describir diferencias.

### Presupuesto del código actual

| Concepto | Base de la estimación |
|---|---|
| Archivos de embeddings originales a leer | 14.503 bloques ProtT5 con 3,589 TB comprimidos y 1.102 bloques SecondaryBERT con 0,131 TB comprimidos. |
| Datos originales a descomprimir | Aproximadamente 6,11 TB de valores float32. ProtT5 contiene 26 registros por observación y el original ocupa uno de ellos. |
| Índice barajado | 26,08 GB comprimidos y 1.449.852.950 direcciones por examinar. Después se cotejan 55.763.575 originales. |
| Temporales de vectores | 372,26 GiB de valores float32 y 0,83 GiB de asignaciones de modalidad. Estos tamaños se derivan de la forma de los archivos con NumPy. |
| Espacio libre recomendado | 500–600 GiB para vectores, SQLite, índices, ordenaciones y margen. La cifra de SQLite requiere verificación en un piloto mayor. |
| RAM | 1,9 GiB de RSS pico en la muestra. Reservar al menos 8 GiB de RAM disponible para bloques y cachés, con margen adicional para la caché del sistema. El archivo mapeado puede aumentar los residentes de forma transitoria. |
| Tiempo | La muestra tardó 103 s, con 11 bloques Primarios y 12 chunks del índice barajado. Escalar ese tiempo por el número de bloques Primarios arroja unas 38 h como orden de magnitud, sin medir el coste completo de los índices y accesos aleatorios. Presupuestar 2–4 días en condiciones comparables. En disco mecánico bajo carga puede ser más. |

Como comprobación de sensibilidad, leer y descomprimir 6,11 TB a un rendimiento efectivo de 50, 100 o 200 MB/s tomaría 34, 17 o 8,5 horas respectivamente. Esos cálculos excluyen la validación posterior, la agrupación y el barajado.

### Optimizaciones propuestas

1. **Ordenar metadatos compactos antes de materializar vectores.** Representar la secuencia por un ID derivado de coincidencia exacta y escribir IDs, procedencia y hashes en registros binarios o Parquet por partición. Las dos huellas SHA-256 ocupan unos 3,32 GiB para las 55,8 millones de filas. Con IDs y direcciones, el núcleo sería del orden de 5–7 GiB antes de índices. El índice global existente aporta los recuentos de secuencia sin recalcular embeddings.
2. **Separar candidatos por tarea.** Particionar por ID de secuencia para deduplicación. Usar una segunda agrupación compacta de candidatos por el par de hashes de modalidad, independiente de la secuencia, para detectar posibles conflictos de etiqueta. En ambas rutas, programar los candidatos por archivo/bloque original y cotejar los valores exactos de los dos vectores antes de confirmar igualdad. Conservar clases separadas ante colisiones. Medir el disco pico en el piloto, ya que un volumen alto de candidatos puede obligar a releer bloques o mantener más vectores temporales.
3. **Compactar las direcciones después del barajado.** Filtrar los originales en una sola lectura del CSV y guardar un mapa compacto por bloque. Evaluar direcciones ordenadas y cotejos vectorizados. Los hashes distintos pueden descartar igualdad sin comparación adicional. Los hashes iguales conservan el cotejo valor por valor. Agrupar por bloque para evitar consultas SQLite y accesos dispersos por observación.
4. **Solapar y limitar la decodificación.** Probar 2–4 lectores de archivos originales con una cola acotada. Leer cada bloque de origen una vez por fase, extraer los originales y calcular hashes por lotes de trabajo. Medir MB/s descomprimidos, coste por grupo candidato, RSS, tamaño de temporales y tiempo de cotejo en SSD antes de elegir la concurrencia.
5. **Medir por fase en un piloto estratificado.** Incluir bloques de todas las familias, varios puntos del archivo barajado y secuencias repetidas en proteínas diferentes. Comparar los IDs de representante, los conflictos de etiqueta y la igualdad después del barajado con la implementación actual. Un diseño por particiones puede reducir temporales si acepta una segunda lectura agrupada. La ganancia de tiempo y el pico de disco dependen de ese intercambio y todavía no están medidos.

La auditoría completa y las optimizaciones propuestas quedan pendientes de ejecución e implementación respectivamente. Se conserva el criterio de secuencia, dos vectores y etiqueta exactamente iguales.

---

## 8. Seis secuencias con representaciones diferentes

Se verificaron 15 apariciones y 15 pares en los bloques originales. Las métricas descriptivas se calcularon en float64 sobre los valores almacenados. La igualdad se comprobó sin tolerancia.

### `GVQSEVKLEESGGGLVQPGGSMKLS`

2 apariciones. ProtT5 idéntico: True. SecondaryBERT idéntico: False.

| Familia | Grupo | Proteína | Inicio | Entrada C/H/E |
|---|---:|---|---:|---|
| H2-IA | 558 | http://www.uniprot.org/uniprot/A0A075B5T2 | 16 | `CCCCEEEEEECCCCEECCCCCEEEE` |
| H2-IA | 652 | http://www.uniprot.org/uniprot/A0A075B5T3 | 16 | `CCCCEEEEECCCCCEECCCCCEEEE` |

SecondaryBERT, pares distintos: 1. Diferencia máxima absoluta 0.35686672. Distancia euclídea 1.9385798–1.9385798. Coseno 0.99441884–0.99441884.
Pares distintos con entrada estructural diferente: 1. Pares distintos con entrada estructural igual: 0. Fingerprint de modelo coincidente entre apariciones: True.

### `KGVQSEVKLEESGGGLVQPGGSMKL`

2 apariciones. ProtT5 idéntico: True. SecondaryBERT idéntico: False.

| Familia | Grupo | Proteína | Inicio | Entrada C/H/E |
|---|---:|---|---:|---|
| H2-IA | 557 | http://www.uniprot.org/uniprot/A0A075B5T2 | 15 | `CCCCCEEEEEECCCCEECCCCCEEE` |
| H2-IA | 651 | http://www.uniprot.org/uniprot/A0A075B5T3 | 15 | `CCCCCEEEEECCCCCEECCCCCEEE` |

SecondaryBERT, pares distintos: 1. Diferencia máxima absoluta 0.36513114. Distancia euclídea 1.9991968–1.9991968. Coseno 0.99421594–0.99421594.
Pares distintos con entrada estructural diferente: 1. Pares distintos con entrada estructural igual: 0. Fingerprint de modelo coincidente entre apariciones: True.

### `LKGVQSEVKLEESGGGLVQPGGSMK`

2 apariciones. ProtT5 idéntico: True. SecondaryBERT idéntico: False.

| Familia | Grupo | Proteína | Inicio | Entrada C/H/E |
|---|---:|---|---:|---|
| H2-IA | 556 | http://www.uniprot.org/uniprot/A0A075B5T2 | 14 | `ECCCCCEEEEEECCCCEECCCCCEE` |
| H2-IA | 650 | http://www.uniprot.org/uniprot/A0A075B5T3 | 14 | `ECCCCCEEEEECCCCCEECCCCCEE` |

SecondaryBERT, pares distintos: 1. Diferencia máxima absoluta 0.39529431. Distancia euclídea 1.9323578–1.9323578. Coseno 0.99461789–0.99461789.
Pares distintos con entrada estructural diferente: 1. Pares distintos con entrada estructural igual: 0. Fingerprint de modelo coincidente entre apariciones: True.

### `LLKGVQSEVKLEESGGGLVQPGGSM`

2 apariciones. ProtT5 idéntico: True. SecondaryBERT idéntico: False.

| Familia | Grupo | Proteína | Inicio | Entrada C/H/E |
|---|---:|---|---:|---|
| H2-IA | 555 | http://www.uniprot.org/uniprot/A0A075B5T2 | 13 | `EECCCCCEEEEEECCCCEECCCCCE` |
| H2-IA | 649 | http://www.uniprot.org/uniprot/A0A075B5T3 | 13 | `EECCCCCEEEEECCCCCEECCCCCE` |

SecondaryBERT, pares distintos: 1. Diferencia máxima absoluta 0.42165482. Distancia euclídea 2.0510339–2.0510339. Coseno 0.99390461–0.99390461.
Pares distintos con entrada estructural diferente: 1. Pares distintos con entrada estructural igual: 0. Fingerprint de modelo coincidente entre apariciones: True.

### `RASGVPDRFSGSGSGTDFTLKISRV`

5 apariciones. ProtT5 idéntico: True. SecondaryBERT idéntico: False.

| Familia | Grupo | Proteína | Inicio | Entrada C/H/E |
|---|---:|---|---:|---|
| HLA-C | 330 | http://www.uniprot.org/uniprot/A0A075B6P5 | 79 | `CCCCCCCCCCCCCCCCEEEEEEEEE` |
| HLA-DP | 678 | http://www.uniprot.org/uniprot/A0A075B6P5 | 79 | `CCCCCCCCCCCCCCCCEEEEEEEEE` |
| HLA-DQ | 409 | http://www.uniprot.org/uniprot/A0A075B6P5 | 79 | `CCCCCCCCCCCCCCCCEEEEEEEEE` |
| HLA-DQ | 788 | http://www.uniprot.org/uniprot/A0A087WW87 | 80 | `ECCCCCCCCCCCCCCCEEEEEEEEE` |
| HLA-DQ | 789 | http://www.uniprot.org/uniprot/A0A087WW87 | 80 | `ECCCCCCCCCCCCCCCEEEEEEEEE` |

SecondaryBERT, pares distintos: 6. Diferencia máxima absoluta 0.42340361. Distancia euclídea 3.3317164–3.3317164. Coseno 0.98563321–0.98563321.
Pares distintos con entrada estructural diferente: 6. Pares distintos con entrada estructural igual: 0. Fingerprint de modelo coincidente entre apariciones: True.

### `VQSEVKLEESGGGLVQPGGSMKLSC`

2 apariciones. ProtT5 idéntico: True. SecondaryBERT idéntico: False.

| Familia | Grupo | Proteína | Inicio | Entrada C/H/E |
|---|---:|---|---:|---|
| H2-IA | 559 | http://www.uniprot.org/uniprot/A0A075B5T2 | 17 | `CCCEEEEEECCCCEECCCCCEEEEE` |
| H2-IA | 653 | http://www.uniprot.org/uniprot/A0A075B5T3 | 17 | `CCCEEEEECCCCCEECCCCCEEEEE` |

SecondaryBERT, pares distintos: 1. Diferencia máxima absoluta 0.36680639. Distancia euclídea 1.9489831–1.9489831. Coseno 0.99437492–0.99437492.
Pares distintos con entrada estructural diferente: 1. Pares distintos con entrada estructural igual: 0. Fingerprint de modelo coincidente entre apariciones: True.

### Interpretación

Las cadenas C/H/E proceden del campo clean_ss archivado por SecondaryBERT, cotejado con proteína, secuencia, posición y grupo originales. Una diferencia de estas cadenas demuestra que cambió la entrada del modelo. Los parámetros registrados se incluyen en el resumen. No se realizó una inferencia controlada para aislar el efecto numérico del contexto frente a posibles diferencias de ejecución.
Las distancias son descriptivas. No intervienen en la definición de duplicado.

---

## 9. Sensibilidad de Primary a un cambio de aminoácido

Prueba del 17 de noviembre de 2026. Se utilizaron embeddings ProtT5 existentes;
no se regeneraron embeddings ni se modificaron datasets, splits o scaler.

### Muestra

- 110 grupos: 10 por cada una de las 11 familias, en un chunk original aleatorio por familia; semilla 42.
- 2.750 pares original–variante: las 25 sustituciones conservadoras BLOSUM62 por grupo.
- Referencia: 495 pares de originales de grupos distintos de la misma familia y chunk, excluyendo secuencias iguales. Difieren en 19–25 posiciones (mediana 24); 155 pares pertenecen a la misma proteína. No representan necesariamente proteínas diferentes.

### Resultados

| Medida, mediana | Un aminoácido cambiado | Grupos distintos |
|---|---:|---:|
| Similitud coseno del vector original | 0,988318 | 0,433430 |
| Distancia L2 relativa a la norma del primer vector | 15,47 % | 107,88 % |
| Distancia L2 después del scaler del MLP | 6,5997 | 44,2879 |
| RMS de la diferencia después del scaler | 0,2062 | 1,3840 |

La distancia mediana después del scaler es aproximadamente 6,7 veces menor
para las sustituciones que para la referencia de grupos distintos. No hubo
ningún vector original–variante exactamente idéntico en los 2.750 pares.

El 90 % central de las distancias relativas original–variante está entre
7,46 % y 50,56 %. La similitud coseno mínima fue 0,24634: algunas sustituciones
produjeron desplazamientos grandes, pese a ser conservadoras según BLOSUM62.
La distancia relativa es `norm(variante-original)/norm(original)`; no es el
porcentaje de componentes modificadas ni el cambio de probabilidad del MLP.

### Interpretación y límites

En esta muestra las variantes suelen conservar embeddings próximos al original,
pero el efecto depende de la secuencia y la sustitución. Repartir variantes de
un grupo entre train y test permite evaluar ejemplos próximos a los de train;
no equivale a evaluar grupos nuevos. Esta prueba no cuantifica por sí sola
cuánto cambia la accuracy ni valida que las variantes conserven su etiqueta.

Las identidades/posiciones de las variantes se reconstruyeron usando el generador
BLOSUM62 conservado. Se verificaron el orden de 26 filas, grupo, proteína,
etiqueta y SHA-256 de los archivos descomprimidos. No se contrastaron las cadenas
mutantes leyendo independientemente el CSV aumentado archivado. Es un estudio
descriptivo de una muestra por familia, con pares dependientes, no una estimación
para todas las mutaciones posibles ni una predicción del efecto biológico.

### Archivos

- `mutation_pairs.csv`: cada sustitución, secuencias, proteína, grupos, posición y distancias.
- `reference_pairs.csv`: pares de referencia e información de proteína/secuencia.
- `summary.json`: cuantiles globales y resultados por familia.
- `comparison.png`: comparación gráfica; las cajas omiten los puntos atípicos.
- Script reproducible: `data_pipeline/scripts/measure_primary_mutations.py`.

# Etiquetas y particiones — informes originales

Los cuatro informes de esta línea, unidos el 15 de diciembre de 2026 tal como
se escribieron. Su conclusión está en
[la auditoría consolidada](auditoria_consolidada.md); esto es el detalle.

**Lo que miden, en una línea:** el 93,53 % de las filas positivas tenía una
secuencia que aparecía como negativa en otro sitio, y el 99,70 % de los grupos
caía en varias particiones. Las dos cosas están resueltas en la cadena vigente
—ventana con etiqueta por coordenada y partición por componente conexa—, de modo
que estos informes describen el problema, no el estado actual.

1. [Análisis conjunto de los datos — 17 de noviembre de 2026](#1-análisis-conjunto-de-los-datos--17-de-noviembre-de-2026) — `data_contradictions.md`
2. [Global epitope labels](#2-global-epitope-labels) — `global_epitope_labels_sample.md`
3. [Auditoría de epítopos positivos potencialmente omitidos — completa](#3-auditoría-de-epítopos-positivos-potencialmente-omitidos--completa) — `omitted_epitopes_full.md`
4. [Auditoría de epítopos positivos potencialmente omitidos — muestra](#4-auditoría-de-epítopos-positivos-potencialmente-omitidos--muestra) — `omitted_epitopes_sample.md`

---

## 1. Análisis conjunto de los datos — 17 de noviembre de 2026

Las comprobaciones solicitadas han terminado. La muestra técnica de embeddings pasó. Los hallazgos principales afectan a la definición de las etiquetas y a la independencia de los grupos entre splits; no demuestran corrupción de embeddings ni explican por sí solos el rendimiento del MLP.

### Secuencias con anotaciones mixtas

- Filas originales: 55,763,575; secuencias distintas: 15,135,904.
- Secuencias con ambas etiquetas al combinar las 11 familias: 3,494,284 (23.09 %).
- Filas que contienen esas secuencias: 21,877,306 (39.23 %).
- Filas cuya secuencia tiene ambas etiquetas dentro de su propia familia: 916,544 (1.64 % de todas las filas originales).
- Filas señaladas globalmente pero consistentes dentro de su propia familia: 20,960,762 (95.81 % de las filas señaladas). La etiqueta opuesta aparece fuera de esa familia.

El número de filas señaladas no es un número de secuencias distintas, de errores confirmados ni de entradas completas idénticas. No se compararon embeddings en esta búsqueda. Dentro de una familia, las secuencias pueden corresponder a distintas proteínas, posiciones o anotaciones; las modalidades estructurales también pueden diferir. Los negativos se construyen por ausencia de epítopos positivos anotados, no por evidencia experimental negativa.

| Familia | Filas originales | Filas con ambas etiquetas globalmente | % global | Filas con ambas etiquetas dentro de la familia | % dentro de familia |
|---|---:|---:|---:|---:|---:|
| human/mhc-I/HLA-A | 10,214,658 | 4,097,008 | 40.11 | 231,037 | 2.26 |
| human/mhc-I/HLA-B | 10,639,963 | 4,481,313 | 42.12 | 362,240 | 3.40 |
| human/mhc-I/HLA-C | 7,788,459 | 3,278,058 | 42.09 | 68,769 | 0.88 |
| human/mhc-II/HLA-DP | 5,027,325 | 2,559,927 | 50.92 | 36,880 | 0.73 |
| human/mhc-II/HLA-DQ | 2,389,441 | 1,245,355 | 52.12 | 36,079 | 1.51 |
| human/mhc-II/HLA-DR | 7,588,227 | 3,641,040 | 47.98 | 116,976 | 1.54 |
| mouse/mhc-I/H2-D | 4,244,842 | 887,062 | 20.90 | 14,313 | 0.34 |
| mouse/mhc-I/H2-K | 6,022,825 | 1,220,769 | 20.27 | 33,859 | 0.56 |
| mouse/mhc-I/H2-L | 4,448 | 2,761 | 62.07 | 0 | 0.00 |
| mouse/mhc-II/H2-IA | 1,790,731 | 446,573 | 24.94 | 16,391 | 0.92 |
| mouse/mhc-II/H2-IE | 52,656 | 17,440 | 33.12 | 0 | 0.00 |

El 93.53 % de las filas positivas tiene una secuencia que aparece como negativa en alguna parte del conjunto. Para las negativas, la proporción equivalente es 27.58 %. Esto justifica revisar el significado del objetivo y el contexto MHC disponible; no autoriza a cambiar automáticamente etiquetas ni a eliminar todos los casos.

### Distribución de grupos entre splits

Se revisaron las 1,449,852,950 filas aumentadas y 55,763,575 grupos. El reparto por filas es exactamente 80/10/10: TRAIN=1,159,882,360, VALIDATION=144,985,295, TEST=144,985,295.

- Grupos en varios splits: 55,595,967 (99.70 %).
- Grupos en los tres splits: 48,726,754 (87.38 %).
- Grupos solo en TRAIN: 167,608.
- Todos los grupos presentes en VALIDATION y TEST también aparecen en TRAIN. No hay grupos exclusivos de VALIDATION o TEST.

El solapamiento concuerda con la política implementada de repartir filas después de generar 26 variantes por grupo. No es una avería del shuffle: el reparto actual permite explícitamente compartir grupos. Sirve para evaluar variantes de grupos conocidos, pero no para estimar generalización a grupos nuevos. Cambiar a un split por grupo sería un cambio del protocolo de evaluación. Separar por proteína o clúster de similitud sería una condición adicional; esta comprobación no la ha evaluado.

### Primary/Secondary y sensibilidad a sustituciones

La muestra de 33 grupos (3 por familia, 3 chunks) coincidió exactamente con Primary shuffled archivado y Secondary original: diferencias máximas cero y valores finitos. Es evidencia favorable limitada a la muestra, no una verificación exhaustiva ni un contraste de Primary anterior al shuffle.

En la prueba de 110 grupos y 2.750 sustituciones BLOSUM62, la similitud coseno mediana fue 0,9883. La distancia mediana después del scaler fue 6,60, frente a 44,29 en 495 pares de originales distintos de la misma familia. Las variantes suelen ser próximas, aunque algunas sustituciones producen cambios grandes. No se midió el efecto sobre predicciones o accuracy. Véase `results/primary_mutation_test/report.md` para los límites de muestreo y de reconstrucción de variantes.

### Próximo paso recomendado

1. Definir si el objetivo es detectar cualquier epítopo anotado o predecirlo bajo un contexto MHC concreto. Comprobar si ese contexto debe estar en la entrada o si conviene separar tareas por familia. Un identificador numérico de grupo no sustituye al contexto biológico.
2. Revisar una muestra de anotaciones mixtas dentro de familia, incluyendo proteína, posición, epítopo seleccionado y evidencia. No eliminar por defecto el 39,23 % de filas señalado globalmente.
3. Si interesa generalizar a ejemplos nuevos, diseñar un protocolo que mantenga cada grupo y sus variantes en un único split. Para proteínas nuevas, el criterio de separación debe ampliarse; hacerlo solo por grupo no basta. El scaler de un futuro protocolo se debe ajustar con su nuevo TRAIN.
4. Reentrenar una referencia con el objetivo y la evaluación acordados antes de dedicar recursos a otros cambios de arquitectura. Las métricas antiguas siguen siendo descriptivas del protocolo anterior; tampoco eran un TEST final independiente, porque TEST STAGE seleccionaba checkpoints.

No se han modificado etiquetas, splits, embeddings o scaler durante este análisis.

Fuentes: `results/data_contradictions/{summary.json,analysis.json,contradictions.csv}`, `results/group_split_check/{summary.json,group_splits.csv}`, `results/sampled_modalities_check/summary.json` y `results/primary_mutation_test/summary.json`.

---

## 2. Global epitope labels

First 10,000 rows per family; counts describe only the sample.

A positive label requires at least one positive source annotation for the exact original sequence.
Label zero means unlabeled in the input scope. A positive annotation does not establish binding across families, immunogenicity across organisms, or equivalent biological context.
Evidence counts are source rows and may include repeated observations.

### Original data

- Rows: 104,448
- Distinct original sequences: 64,209
- Rows labeled positive in their source family: 11,944
- Rows labeled negative in their source family: 92,504
- Exact sequences with both original labels: 1,918 (12,107 source rows)

### Global labels

- Positive distinct sequences: 4,003
- Unlabeled distinct sequences: 60,206
- Globally positive rows: 17,222
- Globally unlabeled rows: 87,226
- Rows with a changed label: 5,278 (5.05%)

### By family

| Family | Rows | Original + | Original − | Global + | Unlabeled | Converted | % of original − |
|---|---:|---:|---:|---:|---:|---:|---:|
| human/mhc-I/HLA-A | 10,000 | 773 | 9,227 | 1,321 | 8,679 | 548 | 5.94% |
| human/mhc-I/HLA-B | 10,000 | 1,148 | 8,852 | 2,072 | 7,928 | 924 | 10.44% |
| human/mhc-I/HLA-C | 10,000 | 349 | 9,651 | 1,092 | 8,908 | 743 | 7.70% |
| human/mhc-II/HLA-DP | 10,000 | 1,966 | 8,034 | 3,036 | 6,964 | 1,070 | 13.32% |
| human/mhc-II/HLA-DQ | 10,000 | 3,242 | 6,758 | 4,321 | 5,679 | 1,079 | 15.97% |
| human/mhc-II/HLA-DR | 10,000 | 2,413 | 7,587 | 3,202 | 6,798 | 789 | 10.40% |
| mouse/mhc-I/H2-D | 10,000 | 330 | 9,670 | 351 | 9,649 | 21 | 0.22% |
| mouse/mhc-I/H2-K | 10,000 | 240 | 9,760 | 290 | 9,710 | 50 | 0.51% |
| mouse/mhc-I/H2-L | 4,448 | 126 | 4,322 | 126 | 4,322 | 0 | 0.00% |
| mouse/mhc-II/H2-IA | 10,000 | 916 | 9,084 | 965 | 9,035 | 49 | 0.54% |
| mouse/mhc-II/H2-IE | 10,000 | 441 | 9,559 | 446 | 9,554 | 5 | 0.05% |

### Cross-family positive evidence

- Exactly 1 family: 3,411
- Exactly 2 families: 430
- Exactly 3 families: 138
- More than 3 families: 24

| Positive families | Distinct sequences |
|---:|---:|
| 0 | 60,206 |
| 1 | 3,411 |
| 2 | 430 |
| 3 | 138 |
| 4 | 23 |
| 5 | 1 |
| 6 | 0 |
| 7 | 0 |
| 8 | 0 |
| 9 | 0 |
| 10 | 0 |
| 11 | 0 |

### Validation

The audit checked family labels, original values, source and row identifiers, global evidence, and sequence totals against the original input scope. No embeddings, variants, scalers, or splits were generated or changed.

---

## 3. Auditoría de epítopos positivos potencialmente omitidos — completa

Corpus completo. La evidencia se leyó completa de las once familias.

- Proteínas revisadas: 30,383
- Epítopos positivos distintos: 681,805
- Pares proteína–epítopo: 706,158
- Ocurrencias positivas con coordenadas verificadas y longitud ≤25: 655,192
- Filas revisadas: 55,763,575 (33,248,661 sin anotación global positiva)

| Evidencia | Filas | Ventanas distintas | Secuencias distintas |
|---|---:|---:|---:|
| coordinate_verified | 0 | 0 | 0 |
| sequence_only | 596,063 | 170,771 | 169,597 |
| Cualquier candidato | 596,063 | 170,771 | 169,597 |

Filas con coincidencias exclusivamente de secuencia: 596,063. Una fila puede aparecer en las dos categorías.

| Familia | Filas revisadas | Coordenadas verificadas | Coincidencia de secuencia |
|---|---:|---:|---:|
| HLA-A | 10,214,658 | 0 | 132,798 |
| HLA-B | 10,639,963 | 0 | 130,636 |
| HLA-C | 7,788,459 | 0 | 107,616 |
| HLA-DP | 5,027,325 | 0 | 62,153 |
| HLA-DQ | 2,389,441 | 0 | 29,395 |
| HLA-DR | 7,588,227 | 0 | 85,540 |
| H2-D | 4,244,842 | 0 | 15,321 |
| H2-K | 6,022,825 | 0 | 24,172 |
| H2-L | 4,448 | 0 | 32 |
| H2-IA | 1,790,731 | 0 | 8,031 |
| H2-IE | 52,656 | 0 | 369 |

### Ambigüedades y revisión

- Ventanas sin coordenadas verificadas contra FASTA: 0.
- Ventanas con versiones FASTA incompatibles: 0.
- Eventos de evidencia con `missing_or_conflicting_epitope_coordinates`: 102,654.
- Eventos de evidencia con `epitope_absent_from_archived_fasta`: 5,149.
- Eventos de evidencia con `missing_protein_or_epitope`: 4,007.
- Eventos de evidencia con `missing_fasta`: 1,299.
- Eventos de evidencia con `positive_longer_than_window`: 5,502.

Los identificadores de proteína se compararon por URL completa y secuencia FASTA cuando estaba disponible. Las versiones conflictivas dentro de un mismo origen se excluyeron de los hallazgos. Los aciertos por secuencia no confirman el locus. La muestra por prefijo no permite extrapolar tasas.
Revisar los aciertos por coordenadas y resolver identidad y locus de los ambiguos antes de decidir cambios de etiqueta.

### Ejemplos

- sequence_only en `www.uniprot.org/uniprot/A0A087WZ13`, HLA-A, ventana `RIPLNPYLNLHSLLPASNLAGKEAR` en 503, epítopo `HSLLPASNL` (?–?), etiqueta global 0.
- sequence_only en `www.uniprot.org/uniprot/A0A087WZ13`, HLA-A, ventana `RIPLNPYLNLHSLLPASNLAGKEAR` en 503, epítopo `LPASNLAGKEA` (?–?), etiqueta global 0.
- sequence_only en `www.uniprot.org/uniprot/A0A087WZ13`, HLA-A, ventana `RIPLNPYLNLHSLLPASNLAGKEAR` en 503, epítopo `YLNLHSLL` (?–?), etiqueta global 0.
- sequence_only en `www.uniprot.org/uniprot/A0A087WZ13`, HLA-A, ventana `GKEARGWGGAGRSRRPAEGPPTNPP` en 523, epítopo `AEGPPTNPP` (?–?), etiqueta global 0.

---

## 4. Auditoría de epítopos positivos potencialmente omitidos — muestra

Primeras 10,000 filas de cada familia. La evidencia se leyó completa de las once familias.

- Proteínas revisadas: 197
- Epítopos positivos distintos: 681,805
- Pares proteína–epítopo: 706,158
- Ocurrencias positivas con coordenadas verificadas y longitud ≤25: 655,192
- Filas revisadas: 104,448 (69,091 sin anotación global positiva)

| Evidencia | Filas | Ventanas distintas | Secuencias distintas |
|---|---:|---:|---:|
| coordinate_verified | 0 | 0 | 0 |
| sequence_only | 463 | 395 | 395 |
| Cualquier candidato | 463 | 395 | 395 |

Filas con coincidencias exclusivamente de secuencia: 463. Una fila puede aparecer en las dos categorías.

| Familia | Filas revisadas | Coordenadas verificadas | Coincidencia de secuencia |
|---|---:|---:|---:|
| HLA-A | 10,000 | 0 | 0 |
| HLA-B | 10,000 | 0 | 0 |
| HLA-C | 10,000 | 0 | 0 |
| HLA-DP | 10,000 | 0 | 105 |
| HLA-DQ | 10,000 | 0 | 56 |
| HLA-DR | 10,000 | 0 | 167 |
| H2-D | 10,000 | 0 | 15 |
| H2-K | 10,000 | 0 | 0 |
| H2-L | 4,448 | 0 | 32 |
| H2-IA | 10,000 | 0 | 13 |
| H2-IE | 10,000 | 0 | 75 |

### Ambigüedades y revisión

- Ventanas sin coordenadas verificadas contra FASTA: 0.
- Ventanas con versiones FASTA incompatibles: 0.
- Eventos de evidencia con `missing_or_conflicting_epitope_coordinates`: 102,654.
- Eventos de evidencia con `epitope_absent_from_archived_fasta`: 5,149.
- Eventos de evidencia con `missing_protein_or_epitope`: 4,007.
- Eventos de evidencia con `missing_fasta`: 1,299.
- Eventos de evidencia con `positive_longer_than_window`: 5,502.

Los identificadores de proteína se compararon por URL completa y secuencia FASTA cuando estaba disponible. Las versiones conflictivas dentro de un mismo origen se excluyeron de los hallazgos. Los aciertos por secuencia no confirman el locus. La muestra por prefijo no permite extrapolar tasas.
Revisar los aciertos por coordenadas y resolver identidad y locus de los ambiguos antes de decidir cambios de etiqueta.

### Ejemplos

- sequence_only en `www.uniprot.org/uniprot/A0A096LP25`, HLA-DP, ventana `NKGPQLQKEAVSGPMAGKPFRPQSL` en 1070, epítopo `GPMAGKPFRPQSL` (?–?), etiqueta global 0.
- sequence_only en `www.uniprot.org/uniprot/A0A0A0MS15`, HLA-DP, ventana `QCEVQLVESGGGLVQPGRSLRLSCT` en 18, epítopo `LVQPGRSL` (?–?), etiqueta global 0.
- sequence_only en `www.uniprot.org/uniprot/A0A0B4J1Z2`, HLA-DP, ventana `FIYYASSLQSGVPSRFSGSGSGTDY` en 69, epítopo `SRFSGSGSGTDY` (?–?), etiqueta global 0.
- sequence_only en `www.uniprot.org/uniprot/A0A0B4J1Z2`, HLA-DP, ventana `YYASSLQSGVPSRFSGSGSGTDYTL` en 71, epítopo `SRFSGSGSGTDYTL` (?–?), etiqueta global 0.

# NAP-CNB v2 — el pipeline retirado, sus artefactos y sus experimentos

> 🗄️ **Documento de archivo. Nada de lo que describe está en uso.** El pipeline
> v2 —`data_input_nn`, el módulo `nap_cnb_v2`, `prott5_v2`, las vistas D1 y D2—
> está retirado, y el módulo y la mayoría de los scripts que cita ya no existen
> en el repositorio: sus nombres quedan como texto, recuperables en el historial
> de git. Se conserva porque **fija la procedencia de D1** y porque documenta por
> qué se rehízo todo.
>
> **Lo vigente está en otro sitio:** el estado del proyecto y las decisiones
> abiertas en `CLAUDE.md`, que manda sobre este documento cuando discrepen; el
> pipeline en [el índice de etapas](../../data_pipeline/scripts/README.md); los
> números en [`results/RESULTADOS.md`](../../results/RESULTADOS.md).

**Refundido el 15 de diciembre de 2026 a partir de tres documentos**, que a su
vez venían de trece: `PIPELINE.md` (que refundió siete sobre organización del
dataset, ProtT5, SecondaryBERT, consistencia estructural y BLOSUM62),
`HISTORIAL.md` (que refundió seis sobre historia técnica, experimentos del MLP,
índice de evidencia, guía de entrenamiento y plan de refactorización) y
`data_and_models.md` (procedencia, esquema e inventario, **en inglés**, que se
conserva en su idioma porque es el contrato tal como se escribió).

## Índice

| Parte | Qué contiene | De dónde venía |
|---|---|---|
| **A. Qué predecía, y las trampas del pipeline histórico** | La unidad de predicción, qué mezclaba la etiqueta, las tres trampas | `HISTORIAL.md` §1–2 |
| **B. Cómo se construía el dataset** | IEDB → ventanas, Q3, ProtT5 y SecondaryBERT, vistas y particiones, almacenamiento, BLOSUM62 y D2, verificación, reglas | `PIPELINE.md` |
| **C. Los experimentos** | Los que no valen y por qué, el paso a v2, los que sí valen, perfiles de entrenamiento | `HISTORIAL.md` §3–6 |
| **D. Procedencia, esquema e inventario** (inglés) | Fuentes, artefactos, identificadores, registros de integridad, el contrato D1/D2, modelos, validación registrada | `data_and_models.md` |
| **E. Deuda técnica y cronología** | Lo que la revisión recomendó, las dependencias que impedían retiradas, el calendario | `HISTORIAL.md` §7–8 |

> **Dos partes dicen lo mismo sobre D1 y no se ha eliminado ninguna**: B.4 trae
> las cifras de las vistas y de las particiones, y D trae el contrato en los
> términos en que se redactó. En un documento de archivo la redundancia es
> preferible a decidir hoy cuál de las dos versiones era la buena.

---

# Parte A — Qué predecía el modelo, y las trampas del pipeline histórico

### A.1. Qué predice realmente el modelo

La unidad de predicción es una **ventana de 25 residuos** de una proteína madre. La etiqueta positiva indica que la ventana contiene un epítopo con evidencia positiva registrada en el contexto MHC correspondiente.

**Eso no es lo mismo que afinidad, presentación ni inmunogenicidad.** Son cosas distintas y el dataset las mezcla:

- Un **ensayo de unión a MHC** mide la unión péptido-MHC.
- La **identificación de un ligando eluido** da evidencia de presentación bajo las condiciones del ensayo.
- Un **ensayo de respuesta de célula T** mide reconocimiento o respuesta celular.

NAP-CNB combina evidencia de las exportaciones MHC y T-cell en **una sola etiqueta binaria de ventana**. El objetivo es, por tanto, «evidencia registrada de epítopo bajo las reglas del dataset», y **no cuantifica ninguna de las tres propiedades por separado**. Los negativos son operativos: no afirman ausencia verificada de nada.

> Medido el 24 nov 2026: el **98,64 %** de los pares péptido-alelo proviene de elución por espectrometría de masas. Lo que el dataset mide mayoritariamente es **presentación**. Ver CLAUDE.md §0.7.4.

---

### A.2. El pipeline histórico y sus trampas

El descargador fusionaba registros de ensayo por texto del péptido, coordenadas e identificadores de fuente. El clasificador descargaba la proteína madre, mapeaba la evidencia y enumeraba ventanas de 25 aa. Para una ventana con varios epítopos candidatos guardaba **un epítopo seleccionado y una puntuación de posición**: un formato compacto que ayudó al entrenamiento y **dejó mucho menos detalle de ensayo disponible para revisar después**.

Tres trampas que conviene recordar:

1. **Los identificadores son locales al fichero.** `group_id` y `protein_group_id` se reinician entre ficheros. Una unión externa por un entero suelto está mal por construcción.
2. **Una primaria compartida entre familias, proteínas o coordenadas puede ser observaciones distintas.** Solo el hash de la proteína completa identifica alias exactos.
3. **El aumento BLOSUM62 heredaba la etiqueta y la estructura del padre.** Una secuencia sintética con la etiqueta del progenitor es una suposición de modelado, no un resultado de ensayo.

**SecondaryBERT** se preentrenó con enmascaramiento sobre estructuras predichas de un corpus derivado de UniRef. Su subconjunto de validación de 100.000 proteínas dio **accuracy de token enmascarado 0,885621 y macro-F1 C/H/E 0,873589**. Eso mide reconstrucción del alfabeto estructural, no utilidad para predecir epítopos.

---

---

# Parte B — Cómo se construía el dataset

### B.1. De IEDB a ventanas

**Fuente.** Exportaciones MHC y T-cell de IEDB para once familias: HLA-A/B/C, HLA-DP/DQ/DR, H2-D/K/L, H2-IA/IE. Las proteínas madre se descargan de UniProt.

> ⚠️ Los filtros exactos de esa descarga **no estaban documentados** y se certificaron el 24 nov 2026 leyendo el código. Están en CLAUDE.md §0.6.3, hallazgo I. Dos que importan: solo se descargaban ensayos `*Positive*` (ningún negativo experimental) y solo epítopos de la propia especie. El script nuevo, `build_iedb_dataset_v2.py`, cambia ambas cosas.

**Unidad de entrada.** Una ventana de **25 aminoácidos**. Una ventana es positiva cuando contiene íntegramente un epítopo verificado; la intersección parcial no basta. El intervalo de inicios positivos es `max(1, epitope_end - 24) .. min(epitope_start, protein_length - 24)`.

**Identidad.** `group_id` identifica la ventana original dentro de un fichero de clasificación y `protein_group_id` la proteína dentro de ese mismo fichero. **Los dos se reinician entre ficheros**, así que un entero suelto no identifica nada: cualquier unión externa necesita el fichero de origen o la entrada del manifiesto.

**Resultado (fase 1):**

| | |
|---|---:|
| Proteínas elegibles | 78.620 |
| Ventanas generadas | 49.486.659 |
| **Ventanas binarias** | **49.205.104** |
| Positivas | 5.594.529 |
| Negativas operativas | 43.610.575 |
| Primarias únicas | 14.554.919 |
| Holdouts (péptidos modificados) | 281.555 |

> **«Negativa operativa» no significa negativa experimental.** Significa que esa ventana no tiene anotación positiva. Es una tarea *positive-unlabeled*; tratarla como negativa es una decisión operativa, no un hecho medido.

---

### B.2. Estructura secundaria C/H/E

**Predictor.** UNet-C Ensemble (en documentación antigua, *ProteinUnet*), TensorFlow/Keras. Procesa la proteína completa en segmentos con relleno de hasta 1.024 residuos; para proteínas más largas usa solape, descarta márgenes internos, promedia probabilidades y asigna el estado de máxima probabilidad por residuo. El recorte aplica `i = window_start - 1` y `[i:i+25]`, y comprueba longitud, rango y coincidencia exacta con los 25 aa esperados.

**Cobertura: 99,834 %, y es el techo.** Las 159 proteínas pendientes (81.601 ventanas) contienen residuos que el predictor **rechaza antes de inferir**. Se ejecutaron 0 predicciones nuevas y hubo 0 errores: son incompatibilidades de alfabeto, no fallos. Insistir no las resuelve.

**Selección definitiva** — solo ventanas con C/H/E verificada:

| | Dataset binario | Selección definitiva |
|---|---:|---:|
| Ventanas | 49.205.104 | **49.123.503** |
| Positivas | 5.594.529 | 5.587.074 |
| Negativas operativas | 43.610.575 | 43.536.429 |
| Prevalencia | 11,370 % | **11,374 %** |

El impacto por familia es despreciable salvo en **H2-L, que pierde 46 de sus 145 positivos (31,7 %)** y se queda con 99. Esa familia no sostiene ningún análisis.

**Consistencia verificada.** En los seis casos de secuencia primaria con más de una entrada estructural: 0 inconsistencias en 15 apariciones y 12 loci. Las 11 comparaciones con SecondaryBERT distinto tienen exactamente un estado C/H/E distinto; las 4 con la misma entrada y configuración dan vectores idénticos, diferencia máxima 0. **Las diferencias de vector siempre van acompañadas de un cambio real en la entrada.**

---

### B.3. Representaciones

#### B.3.1 ProtT5 — 1.024 dimensiones por primaria exacta

Modelo `Rostlab/prot_t5_xl_half_uniref50-enc`, revisión `94a6abc029ae13029317b140b7424e012bf8dfbf`, copia local en `model/prott5/`.

**Configuración fijada.** Los 25 caracteres originales se conservan; U, B y Z se convierten a X y X sigue X; el resto de caracteres fuera del alfabeto se rechaza. Residuos separados por espacios. SentencePiece genera 25 tokens de residuo más EOS, todos activos: **26 posiciones activas por fila, sin padding**. El último estado oculto del encoder se promedia en float32 **con EOS incluido**. Cálculo en FP16, vectores en float32. Atención eager, algoritmos deterministas, TF32 deshabilitado. Lote medido óptimo: **256**.

**Resultado certificado:**

| | |
|---|---:|
| Embeddings | **14.530.324** |
| Shards NPY | 146 (100.000 filas cada uno) |
| Tamaño | 59.516.225.792 bytes |
| Tiempo | 7,054 h |
| Ritmo | 572,17 secuencias/s |
| GPU | 1 × RTX 3090, VRAM pico 2,76 GiB |

La reapertura verificó forma, tipo, finitud y digest de **todas** las filas con **cero inferencias nuevas**; el inventario pasó recuento, unicidad y SHA-256 **sin colisiones**.

```bash
PY=python; M=data_pipeline.scripts.embeddings.primary_structure.prott5_v2
CKPT=model/prott5/94a6abc029ae13029317b140b7424e012bf8dfbf
export PYTHONPATH="$PWD/.venv/prott5-v2-deps:."; export CUDA_VISIBLE_DEVICES=2

"$PY" -m "$M" inventory                       # claves, longitudes, hashes; sin cargar el modelo
"$PY" -m "$M" full --checkpoint "$CKPT" --output results/nap_cnb_v2_prott5/final --batch-size 256
"$PY" -m "$M" progress --output results/nap_cnb_v2_prott5/final   # SQLite de solo lectura
"$PY" -m "$M" verify   --output results/nap_cnb_v2_prott5/final   # con el escritor detenido
"$PY" -m "$M" locate --sequence MMKFKPNQTRTYDREGFKKRAACLC
```

Cada lote se valida, se sincroniza y se confirma en una transacción SQLite con un SHA-256 que vincula claves ordenadas y bytes. **Un corte entre inferencia y confirmación puede repetir como mucho un lote.** Se necesita un único escritor por almacén. Reanudar es relanzar el mismo comando.

#### B.3.2 SecondaryBERT — 768 dimensiones por cadena C/H/E exacta

`BertForMaskedLM` de 12 capas, 12 cabezas y dimensión oculta 768, en `model/secondary_bert`. Se usa el encoder y se promedian las posiciones biológicas de su última capa. Cada cadena produce 27 tokens: `CLS=2, C=5, H=6, E=7, SEP=3`. Autocast FP16 en CUDA, salida float32.

| | |
|---|---:|
| Estructuras C/H/E únicas | **1.847.436** |
| Ventanas cubiertas | 49.123.503 |
| Reutilizadas del histórico | 1.819.032 |
| Generadas nuevas | 27.404 (en 13,99 s) |
| Pendientes | **0** |
| Índice SQLite | 416.288.768 bytes |

**La compatibilidad con el histórico está demostrada**: 264 comparaciones sobre las once fuentes dieron **diferencia máxima 0, RMSE máximo 0 y coseno mínimo 1**, es decir coincidencia bit a bit, frente a criterios de ≤ 0,01, ≤ 0,002 y ≥ 0,99999. Huella del modelo: `7714351fc71dd4c3b929d9835d00bdb7d4869e982b9fb32054e4bf9c3846b72d`.

```bash
python -m data_pipeline.scripts.embeddings.secondary_structure.secondarybert_v2 index
python -m data_pipeline.scripts.embeddings.secondary_structure.secondarybert_v2 pilot
python -m data_pipeline.scripts.embeddings.secondary_structure.secondarybert_v2 generate
```

> **Coste de lectura:** la mediana de leer, descomprimir y verificar un bloque histórico fue **4,73 s**. Es la limitación real para lecturas aleatorias. Un almacén compacto de las 1.819.032 claves históricas ocuparía 5.588.066.304 bytes en float32 y simplificaría el acceso, a costa de mantener una copia derivada.

#### B.3.3 Reglas de reutilización

**Compartir un vector exige que la entrada sea idéntica y la configuración también.**

- **ProtT5:** 25 aa exactos, misma limpieza, mismos pesos y tokenizer, mismo pooling y misma política numérica.
- **SecondaryBERT:** los 25 estados C/H/E exactos más la huella de pesos, tokenizer, mapa de tokens y pooling. **Compartir por 25 aa no vale**: la misma primaria puede tener estructuras distintas en proteínas distintas.
- Ante vectores distintos para entradas idénticas: comprobar configuración y **conservar las representaciones separadas mientras la diferencia no se explique**.

---

### B.4. Vistas, D1 y particiones

| Vista | Filas | Etiqueta |
|---|---:|---|
| Selección definitiva | 49.123.503 | por familia y ventana |
| Base v2 | 49.022.360 | `label_original` |
| Índice global | 14.530.324 | `label_global` por primaria |
| **D1** | **15.100.592** | `label_global`, clave `(secuencia, estructura)` |

`label_original` describe la evidencia verificada en el contexto familiar de una ventana. `label_global` es el **máximo** de las etiquetas originales observadas para una primaria exacta: responde a «existe evidencia positiva en algún contexto», que es una pregunta distinta.

**Partición de D1:** por **primaria exacta**, semilla 42, versión `primary-blake2b-mod10-v1`. La misma primaria conserva su split aunque cambie su estructura.

| | Filas |
|---|---:|
| TRAIN | 12.083.630 |
| VALIDATION | 1.507.558 |
| TEST | 1.509.404 |

**Partición alternativa por componentes conexos de proteína** (`results/nap_cnb_v2_protein_split/`), que sí elimina la fuga por homología:

| | Componentes | Filas | Prevalencia |
|---|---:|---:|---:|
| TRAIN | 13.105 | 12.079.478 | 25,758 % |
| VALIDATION | 1.504 | 1.510.799 | 24,151 % |
| TEST | 1.701 | 1.510.315 | 24,385 % |

Las 28.872 accessions de UniProt colapsan en **16.349 componentes** tras 12.523 fusiones, porque una misma primaria de 25 aa aparece en varias proteínas. 8.265 son componentes de una sola proteína. **16.349 es el número real de unidades independientes del estudio**, frente a los 49,1 M de ventanas.

> **Lo que la partición de D1 mide y lo que no.** Mide generalización a primarias exactas no vistas. **No acredita independencia por proteína** ni controla homología. Para eso está la partición por componentes.

**Condición de comparabilidad:** cualquier conjunto futuro que se compare con D1 **debe conservar exactamente su VALIDATION y su TEST**, con sus identidades, etiquetas y asignaciones.

---

### B.5. Almacenamiento y acceso

| Ruta | Tamaño | Qué es |
|---|---:|---|
| `data/data_input_nn_shuffled_concatenate/` | 9,5 T | Histórico concatenado, float32 × 1.792, 14.499 chunks. Entrada de los entrenadores históricos |
| `data/data_input_nn_shuffled/` | 3,6 T | Histórico barajado, `.zst` + índice maestro |
| `data/data_input_nn/` | 3,4 T | Embeddings originales `.zst`. Raíz de procedencia |
| `results/nap_cnb_v2_d1_materialized/` | 99 G | D1 materializado: NPY + Parquet por bloque |
| `results/nap_cnb_v2_prott5/` | 56 G | Los 146 shards certificados |
| `data/used_data/` | 31 G | Archivos verificados de fuentes, con SHA-256 |

**D1 materializado.** Cada bloque es `NNNN.npy` (matriz C, float32: columnas 0–1023 ProtT5, 1024–1791 SecondaryBERT) más `NNNN.parquet` con `observation_id`, `group_id`, `global_label` y `split`. **La fila 0 del Parquet es la fila 0 de la matriz.** Para trabajar con una partición, seleccionar primero las posiciones en el Parquet y después indexar la matriz. Las características **no están normalizadas**.

```python
np.load(path, mmap_mode="r", allow_pickle=False)
```

**Rendimiento medido** (lector de bloques NPY directo, retirado el 24 nov 2026; caché caliente): secuencial sin caché de aperturas 503 MB/s, con caché de 4 → 1.914 MB/s; aleatorio 722 → 1.316 MB/s. Una apertura con validación cuesta 226 µs. **Para resolver por ID puntual, SQLite gana a Parquet por dos órdenes de magnitud** (7,88 µs frente a 2.312 µs); Parquet sigue siendo mejor para escanear columnas de lotes grandes.

> **Un offset del NPY descomprimido no sirve en Zstandard.** Para `.npy.zst` hay que agrupar por fichero y decodificar secuencialmente. No hay índices de frames seekables.

---

### B.6. BLOSUM62 y el estado de D2

**D2 no está construido y la recomendación vigente es no construirlo** (CLAUDE.md §0.5.5).

El corpus histórico declara **55.763.575 grupos y 1.449.852.950 filas**, compatible con 26 filas por grupo (el original más 25 variantes). Una auditoría comprobó 286 filas en 11 grupos: **la aritmética y esa muestra no certifican uniformidad por grupo, ausencia de repeticiones, ni una versión fijada de código, semilla o dependencias.**

**Contrato de etiquetas.** Las variantes conservan la etiqueta de la secuencia original. Una etiqueta heredada **identifica el origen de la anotación y no añade evidencia experimental sobre la variante**.

**Piloto H2-L** (`results/nap_cnb_v2_blosum_materialized/`): 89.179 variantes de 3.569 observaciones TRAIN; se retiraron 46 filas por fuga a VALIDATION/TEST y 550 duplicadas. Dos resultados desaconsejan continuar:

1. **La etiqueta de la fuente histórica difiere de la heredada en 51.717 filas**, el 58 %.
2. **De 3.569 padres comparados, coincidieron bit a bit 0.** Distancia L2 mediana 0,00178512 (rango 0,00110911–0,0537279): diferencia pequeña, compatible con otra precisión numérica, pero **impide mezclar históricos y certificados sin resolver la procedencia del encoder**.

Estado: **E1 ✅ · E2 ✅ · E3 ❌ no ejecutado · E4 ❌ no ejecutado**.

> El método publicado (Wert2021) **nunca materializó variantes a disco**: aplicaba BLOSUM62 *on-batch* durante el entrenamiento y como **post-proceso en inferencia**, con +7,6 % de precisión. Esa es la vía con evidencia.

---

### B.7. Verificación

```bash
python -m unittest discover -s tests -t . -v
```

**135 pruebas, todas pasan** (24 nov 2026). Cubren reconstrucción, estructuras, splits, concatenación, ProtT5 v2, SecondaryBERT, archivado y los entrenadores.

> **La CLI de consulta `data_pipeline.nap_cnb_v2` se retiró el 24 nov 2026**, junto con el resto del instrumental de auditoría. Daba estados `CERTIFIED`/`PRESENT`/`MISSING`/`INCONSISTENT` leyendo footers y catálogos, sin recorrer las matrices. Cumplió su función —certificar D1— y el proyecto ha pasado de auditar a corregir. Se recupera del historial de git si vuelve a hacer falta:
>
> ```sh
> git show <commit-anterior>:data_pipeline/nap_cnb_v2.py
> ```

### B.8. Reglas que conviene no romper

1. **Fijar la GPU explícitamente** con `CUDA_VISIBLE_DEVICES` y comprobar antes que está libre. Ver las reglas de servidor compartido en CLAUDE.md §0.0.
2. **Un solo escritor por almacén.**
3. **El scaler se ajusta solo con TRAIN**, y cada población tiene el suyo: los scalers histórico, base y D1 **representan poblaciones distintas y no son intercambiables**.
4. **Un puntero físico válido no acredita** correspondencia con D1, unicidad de secuencia, equivalencia entre versiones de embeddings ni identidad estructural de una variante.
5. **Registrar siempre** revisión del modelo, tokenizer, pooling, dtype, semilla y configuración. Sin eso, un vector no es reutilizable.

---

# Parte C — Los experimentos

### C.1. Los experimentos históricos, y por qué no valen

**Protocolo:** arquitectura 1792 → 512 → 128 → 1, LayerNorm, ReLU, dropout 0,30, BCEWithLogitsLoss, AdamW, lr 0,001, decay 0,0001, batch 8.192 con 4.096 filas por clase, coseno con T0=20, semilla 42, sin early stopping. `STAGE` evalúa sobre el alcance de chunks actual; `ALL` sobre el conjunto completo; ambas con muestras balanceadas fijas.

**Tres defectos de diseño, asumidos entonces como exploratorios:**

1. **Partición por fila**, permitiendo que grupos y proteínas aparezcan en varios splits.
2. **Selección del checkpoint por la pérdida de TEST STAGE**, lo que convierte TEST en población de selección.
3. **Evaluación balanceada al 50/50**, que no es la prevalencia real.

#### Qué salió

| Experimento | Resultado observado | Qué lo invalida |
|---|---|---|
| BatchNorm, 10 chunks | Estadísticas en inferencia: loss 1,880200, AUC 0,986282. Diagnóstico con estadísticas de lote: loss 0,050603, AUC 0,998883 | **Dependencia brutal de la normalización en inferencia.** Motivó el cambio a LayerNorm |
| LayerNorm, 10 chunks | TEST época 98: AUC **0,999990**, accuracy 99,9269 % | Subconjunto diminuto, partición por fila, selección en TEST |
| Escalera barajada, 20 chunks | AUC 0,999996 | Igual |
| Doble evaluación, 100 chunks | **STAGE AUC 0,999086 · ALL AUC 0,585285**, con los mismos pesos | **El mismo checkpoint pasa de 0,999 a 0,585 solo cambiando el alcance de evaluación** |
| MLP directo, 14.503 bloques | Época 1: AUC 0,665027 | Una sola época |
| Barajado global, 10/50/100 chunks | STAGE AUC 0,704909 / 0,744102 / 0,749762 | Presupuestos de épocas distintos; no comparables entre sí |
| LR balanceada, histórica | TEST ALL AUC **0,6962** (época 1) | Mismo protocolo defectuoso |
| MLP histórica, 14.499 chunks | TEST **0,795539** (época 1) | **99,70 % de los grupos en varias particiones, 87,38 % en las tres** |

#### La lección

**El contraste entre STAGE 0,999086 y ALL 0,585285 con los mismos pesos es el resultado más informativo de toda la línea histórica.** Demuestra que aquellas cifras describían la muestra de evaluación, no la capacidad del modelo.

La auditoría de grupos midió **55.595.967 de 55.763.575 grupos en varias particiones, y 48.726.754 en las tres**. Con eso, el 0,7955 no estima generalización: mide fuga.

> **Ninguna métrica de esta sección debe citarse como generalización.** Se conservan porque documentan por qué se rehízo todo.

---

### C.2. Por qué se pasó a v2

#### C.2.1 La evaluación no significaba nada

Un buen resultado sobre una muestra local con partición por fila **no dice nada sobre el comportamiento en una cohorte independiente por proteína**. La respuesta de v2 fue una partición compartida por **identidad primaria exacta** con comprobación de procedencia. Eso elimina el solape exacto de primaria y de representación. **El solape por proteína y por coordenadas siguen siendo limitaciones medidas aparte** — y de ahí la partición por componentes.

#### C.2.2 Las etiquetas se contradicen

La auditoría encontró **3.494.284 primarias distintas con ambas etiquetas**, de 15.135.904 secuencias únicas sobre 55.763.575 filas originales. Un modelo que solo ve la secuencia y su estructura se topa con etiquetas opuestas para observaciones idénticas.

Parte de esa heterogeneidad **puede ser biológicamente legítima** —especificidad de MHC, proteína de origen, evidencia distinta—, pero eso no elimina la ambigüedad para representaciones exactas que llevan las dos etiquetas.

La decisión fue **reconstruir evidencia y etiquetas desde registros validados con su traza, en lugar de editar filas históricas en disputa**. La reconstrucción conserva las etiquetas por familia y añade la agregación global como vista separada: dos preguntas científicas, un solo registro de procedencia.

#### C.2.3 Los embeddings no eran reutilizables

La auditoría encontró candidatos históricos exactos para 14.260.167 claves, pero **una clave coincidente no acredita un vector compatible**. Las pruebas numéricas ampliadas dieron cuatro fallos; dos mejoraron con diagnóstico FP32 y dos empeoraron. El direccionamiento era correcto y **la causa quedó sin determinar**. → **Regeneración completa de ProtT5 bajo protocolo fijado.**

Para SecondaryBERT la evidencia fue más fuerte: mapeo documentado, dimensión, acuerdo numérico entre candidatos repetidos y huella de configuración. → **Conservar las direcciones históricas certificadas y generar solo las claves que faltaban.** Los `chunks_pooled/` antiguos quedaron fuera de la reutilización certificada.

---

### C.3. Los resultados que sí valen

TEST puntuado una vez, modelo elegido por VALIDATION, prevalencia real conservada:

| Experimento | Partición | ROC-AUC | AP | Prevalencia |
|---|---|---:|---:|---:|
| **E1** · LR | primaria exacta | 0,654641 | 0,375738 | 25,451 % |
| **E2** · MLP | primaria exacta | 0,680107 | 0,412129 | 25,451 % |
| MLP · solo ProtT5 | primaria exacta | **0,682302** | **0,415255** | 25,451 % |
| MLP · solo SecondaryBERT | primaria exacta | 0,601431 | 0,316272 | 25,451 % |
| LR | componentes de proteína | 0,662294 | 0,379399 | 24,385 % |
| MLP | componentes de proteína | 0,674668 | 0,395093 | 24,385 % |

Tres lecturas, desarrolladas en [`results/RESULTADOS.md`](../../results/RESULTADOS.md):

1. **Es generalización real.** Eliminar toda la fuga por homología cuesta 0,0054.
2. **SecondaryBERT resta.** Solo ProtT5 (0,682302) supera a ProtT5 + SecondaryBERT (0,680107).
3. **El techo no es el modelo.** Entre lineal y red hay 0,0255.

**Y con el protocolo contaminado el MLP aparentaba +0,0987 sobre la LR, frente a +0,0255 con partición limpia: alrededor del 74 % de su ventaja aparente era fuga.** La capacidad extra se gastaba en memorizar grupos compartidos, algo que un modelo lineal no puede hacer. (Los dos protocolos difieren también en balanceo y datos aumentados, así que es una magnitud consistente, no una descomposición causal.)

---

### C.4. Perfiles de entrenamiento

| Perfil | Script | Modelo y optimización |
|---|---|---|
| `lr_balanced` | `neural_network/logistic_regression/train.py` | Logit lineal 1.792 → 1, BCEWithLogitsLoss, AdamW, lr 0,001, decay 0,0001, batch 8.192 con 50/50 exacto |
| `lr_natural` | `neural_network/logistic_regression/train_natural.py` | Logit lineal, BCE + L2 explícito, Adam. Prevalencia natural. **Sustituido por el balanceado** |
| `mlp_historical` | `neural_network/MLP/mlp_layernorm_shuffled_ladder100_dualeval.py` | 1792 → 512 → 128 → 1, LayerNorm, dropout 0,30, coseno T0=20 |

**Matriz de compatibilidad con v2:** LR y MLP sobre datos originales con etiqueta original o global están en `INCOMPLETE` (base y D1 validados, falta el scaler TRAIN de producción). Sobre BLOSUM62 con etiqueta original, `INCOMPATIBLE`: el histórico solo sirve para *replay* con sus propios splits y scaler. Con etiqueta global, **no disponible**: D2 no existe.

> ⚠️ **El motor histórico tiene un defecto que hay que arreglar antes de volver a entrenar.** Su rama de selección por VALIDATION depende de `getattr(args, "v2_checkpoint_contract", None)`, y **ese argumento no existe en el parser**: siempre vale `None`, así que la rama correcta es **inalcanzable** y siempre selecciona por TEST. Además solo importa `roc_auc_score`: **no calcula AP ni PR-AUC**, que es la métrica con la que compara el proyecto. Detalle en CLAUDE.md §0.8.

---

---

# Parte D — Procedencia, esquema e inventario

> Esta parte está **en inglés**, como se escribió. Describe el contrato D1/D2
> y el inventario de artefactos. **D1 está cerrado y D2 nunca se construyó**,
> de modo que esto es historia, no un contrato en vigor.

All paths are relative to the `lperez_nn/` project root unless stated otherwise. Code and documentation share one Git repository; datasets and model weights are excluded.

### Source data and versions

| Source | Use | Recorded provenance | Version/date coverage |
|---|---|---|---|
| IEDB | Positive linear-peptide MHC and T-cell assays for human and mouse | `mhc_export` and `tcell_export` API exports; merged events retain peptide, coordinates, source and parent IDs | The downloader does not pin a database release or write a download timestamp into the exported schema |
| UniProt / NCBI Protein | Parent protein sequences used to validate epitope coordinates and generate windows | Retrieval CSVs retain `protein_url`, `db`, `id_full`, `id_base`, `resolved_id` and the retrieved sequence | Accession fallback may use a base ID; a database release or retrieval timestamp is not recorded by the script |
| UniRef50 | Protein sequences for secondary-structure MLM pretraining | Input `uniref50.fasta`, MMseqs2 cluster TSV and representative FASTA | The clustering script does not record the source release, acquisition date or original FASTA checksum in a dataset manifest |

These statements describe the provenance captured by the current scripts and inspected manifests. Download dates and exact source releases are not established here; dates in report or archive filenames are processing dates, not evidence of source acquisition. “UniRef30” names the local 30%-identity representative set derived from UniRef50, not an official database release.

The `download`, `protein retrieval` and `clustering` scripts define the queries and transformations. Their current configuration alone does not reproduce a historical upstream snapshot.

### Local storage

| Path | Contents |
|---|---|
| `data/data_input_nn/` | Original embeddings, now archived as verified `.zst` files |
| `data/data_input_nn_shuffled/` | Shuffled sources and metadata, archived after concatenation |
| `data/data_input_nn_shuffled_concatenate/` | Independent concatenated features and metadata for training |
| `data/used_data/` | Verified raw, intermediate and UniRef50 `.tar.zst` archives |
| `model/unet_c_ensemble/` | ProteinUnet weights |
| `model/secondary_bert/` | SecondaryBERT weights, tokenizer and local validation results |
| `neural_network/MLP/` | Classifier code and local fitted TRAIN scaler |
| `results/` | Local training metrics and checkpoints |
| `logs/` | Local operational logs |
| `reports/` | Data processing and validation reports |

See [data](../../data/README.md) and [archive restoration](../../data/used_data/README.md) before rerunning generation scripts. Historical scripts use `data/data_raw/`, `data/data_intermediate/` and `data/data_uniref50/`; those directories are currently archived. Default data and model paths are resolved from the project location. Existing CLI path options select external storage when needed.

### Historical dataset artifacts

| Artifact | Producer | Contents |
|---|---|---|
| `merged_unique_events.csv` | `build_iedb_dataset.py` | Deduplicated positive IEDB events |
| Parent FASTA CSVs | `fetch_parent_proteins_fastas.py` | Validated UniProt/NCBI parent sequences |
| `classification_*.csv` | `epitope_classification.py` | Labeled 25-aa examples and identifiers |
| `classification_*_blosum.csv` | `generate_blosum62_variants.py` | Original plus 25 single-substitution variants per 25-aa example |
| `secondary_struct_*.csv` | `predict_secondary_structure.py` | Full-protein C/H/E predictions |
| `classification_*_ss.csv` | `add_secondary_structure.py` | Mapped structural windows and mapping status |
| MLM Parquet splits | `build_secondary_mlm_dataset.py` | Structural sequences for BERT pretraining and evaluation |
| ProtT5 chunks | `generate_prott5_embeddings.py` | `(N_variants, 1024)` float32 features |
| SecondaryBERT chunks | `generate_secondary_bert_embeddings.py` | `(N_groups, 768)` pooled float32 features |
| Concatenated chunks | `concatenate_primary_secondary.py` | `(N_rows, 1792)` unnormalized float32 features with independent metadata |

Human datasets cover MHC-I HLA-A/B/C and MHC-II HLA-DP/DQ/DR. Mouse datasets cover MHC-I H2-D/K/L and MHC-II H2-IA/IE. These labels aggregate families, not individual alleles.

IDs are local to each classification dataset. A window containing multiple epitopes can produce multiple examples and group IDs. The historical row split allows shared groups and proteins across splits; see `split generation`.

### Example generation and identifiers

Historical classification uses one-residue sliding windows of 25 amino acids, after validating epitope coordinates against the parent sequence. A window receives label 1 if it fully contains a recorded positive epitope, otherwise 0. These negatives are not experimentally verified negatives. Several contained epitopes can produce several examples for one physical window.

BLOSUM62 augmentation retains the original sequence plus one highest-scoring alternative substitution per position: 26 rows per valid 25-aa example. Variants inherit the label and the original group's structural embedding; structures are not predicted independently for each mutant.

| Identifier | Meaning and scope |
|---|---|
| `protein_group_id` | Protein ID local to an original species/class/family dataset; not globally unique after mixing datasets |
| Original `group_id` | Classification-example ID within one source dataset, shared by its augmented variants |
| `source_dataset_id` | Source entry in `reorder_manifest.json`, including its original Primary index and Secondary path |
| `source_group_id` | Original group ID before mixing |
| `source_chunk_id`, `source_row_idx_in_chunk` | Original Primary chunk and zero-based row position |
| Shuffled `group_id` | `source_group_id + group_id_offset`, using the offset recorded for that source dataset |
| `chunk_id`, `row_idx_in_chunk` | Physical output location after shuffling; row position is zero-based |

The source-row fields live in the shuffled master CSVs, now retained in verified source archives. The independent training tree contains the copied source-level `reorder_manifest.json` and compact per-chunk `y`, `group_id` and `split_id` arrays, not the full original-row provenance table. Join source data by dataset and identifiers, not by the physical row order of independently generated modalities.

### Historical stored schema and row order

The historical concatenated training dataset has 1,449,852,950 rows in 14,499 chunks of up to 100,000 rows. Features are unnormalized `float32` NPY arrays; column order is `[ProtT5: 0–1023 | SecondaryBERT: 1024–1791]`. For each `chunk_XXXXXX_X.npy`, position `i` corresponds to position `i` in `chunk_metadata/chunk_XXXXXX_y.npy`, `..._group_id.npy` and `..._split_id.npy`.

The shuffle manifest records seed 42, 1,024 buckets, chunk size, source mappings, offsets and final counts. Concatenation preserves shuffled row order. Split IDs are TRAIN=0, VALIDATION=1 and TEST=2; assignment is approximately 80/10/10 by row and label within each physical chunk. Groups and proteins may occur in multiple splits. The MLP uses fixed selected chunks, changes traversal order each epoch and balances TRAIN minibatches without rewriting the stored data.

### Integrity records

| Record or check | Scope |
|---|---|
| `reorder_manifest.json` | Source mappings, shuffle parameters and row/chunk totals; source paths may reflect the original machine |
| `feature_layout.json` and `INCOMPLETE` | Feature dimensions, normalization status and completion state; markers are not standalone integrity proofs |
| Per-chunk `chunk_XXXXXX_X.json` | Output SHA-256, byte size and input signature; new records also store SHA-256 for each copied metadata array. Conversion compares every feature value against its source modalities |
| `check_master_split.py` | Split proportions, source-row consistency and agreement between CSVs and metadata |
| `check_secondary_embeddings.py` | Manifest/ID/shape checks, with sampled numerical finiteness and variability checks |
| `*.archive.json` and `ARCHIVED.json` | Per-file original/archive SHA-256 records and completed archive-tree marker; decompressed content is verified before source removal |
| `*.tar.zst.sha256` and `*.verification.json` | Historical raw/intermediate/UniRef archive checksums and records of full GNU tar comparison against original directories |

Full `--verify-only` verification checks feature and metadata content; normal completed-output checks hash metadata, inspect feature size/shape/type and hash features with changed recorded timestamps. Quick checks are not a complete feature-content verification. Legacy records without metadata hashes require original source metadata or its archive checksum records; an output cannot supply its own independent source evidence. Checksums establish consistency with recorded local artifacts. An exchange of historical ProtT5 rows before the first recorded hash can pass conversion and SHA-256 verification. The original index resolves a physical position. Independent evidence is needed to link each historical vector to its original sequence. See `source archiving` for restoration. The concatenated training tree is independent of the source archives; those archives are needed to recover detailed source-row provenance.

### Certified D1 and planned D2

D1 uses original observations. Reconstruction checks one-based inclusive coordinates and 25-residue windows. The base view retains local labels. D1 takes the maximum local label for each exact primary sequence and applies it to each distinct primary–secondary representation. In the historical global-label catalog, zero positive evidence is represented by numeric 0 and status `unlabeled`.

The D1 assignment uses the exact primary key and seed 42. Every representation of that key shares a split. Protein overlap, overlapping windows and homology can still create dependence across splits. D2 is planned and requires a versioned original–variant link and explicit label and split inheritance.

The stored D1 modalities are separate. ProtT5 resolves a 1,024-value vector via the ordinal in the inventory identified by its SHA-256. SecondaryBERT resolves a 768-value vector via the exact structural key. The reader joins them in that order into 1,792 float32 values. Metadata checks examine contracts and references within their stated scope. They leave exhaustive row joins, historical vector identity and biological validation outside that scope.

Structural recovery checks the source reference, coordinates, C/H/E crop and expected counts. It publishes through a staging directory and final rename. Each invocation requires a new output location. A controlled failure before rename was tested. Abrupt termination and detecting a different valid position with the same count remain open.

See part B.4 of this document for the D1 views and splits, and the `v2 training guide`.

### Public availability

GitHub contains the pipeline and training code, documentation, environment specifications and [aggregate chunk-label counts](../../reports/README.md). Full datasets, manifests stored inside dataset directories, model weights/tokenizers, fitted scalers, verification records, logs and training outputs remain local and are excluded by `.gitignore`.

A `synthetic example` generates artificial data for loader, normalization and CPU inference checks without the local artifacts.

### Models

| Model | Role |
|---|---|
| ProteinUnet | TensorFlow/Keras SavedModel (`saved_model.pb`, `variables/`); predicts per-residue C/H/E states |
| SecondaryBERT | BERT MLM with an eight-token vocabulary, hidden size 768, 12 layers, 12 attention heads, intermediate size 3072 and 30 position embeddings |
| `Rostlab/prot_t5_xl_half_uniref50-enc` | ProtT5 encoder/tokenizer loaded through Hugging Face by the primary embedding generator |

SecondaryBERT must preserve uppercase C/H/E with token IDs 5/6/7. The embedding checker rejects references to the legacy `secondary_bert_mlm` directory. See `SecondaryBERT training` for tokenizer checks and model output selection.

### Classifier evaluation

LR produces one affine logit. The MLP uses hidden layers of 512 and 128 units with LayerNorm, ReLU and dropout, then produces one logit. Both use binary cross-entropy with logits in the shared engine. The historical balanced LR and MLP share the TRAIN-only scaler and balanced sampler. The historical MLP selects BEST by loss on TEST STAGE. Historical checkpoints support recovery with known compatibility limits.

The v2 hook selects by VALIDATION loss and evaluates TEST at the end. It rejects `--resume` and `--init-checkpoint`. The v2 CLI plans runs in dry-run mode. The scaler for a v2 view is fitted to its TRAIN population.

Natural LR reports histogram-based average precision. A synthetic score collision yielded AP 0.5 where exact ranking yielded 1.0. This example describes the approximation, with the observed error specific to that fixture.

### Recorded validation

The local `model/secondary_bert/validation_metrics.json` records a run on 100,000 validation proteins, producing 275,119 windows and 1,031,372 masked tokens:

| Metric | Value |
|---|---:|
| MLM loss | 0.255735 |
| Perplexity | 1.291411 |
| Masked-token accuracy | 0.885621 |
| Macro-F1 C/H/E | 0.873589 |
| Original unknown tokens | 0 |
| Predicted non-C/H/E tokens | 0 |
| All synthetic-pattern embeddings identical | false |

These measure reconstruction of predicted structural states, not epitope classification or experimental structure accuracy. The run used a subset of validation, not the test split.

The structural embedding log records 11/11 datasets passing, with 55,763,575 rows in 551 chunks. Numerical finiteness and variability checks sample rows; they do not inspect every float. These logs and weights are local artifacts, not included in GitHub.

---

# Parte E — Deuda técnica y cronología

### E.1. Deuda técnica

La revisión del pipeline recomendó **reorganización mínima**: mantener los scripts donde están y añadir una interfaz de consulta y validación de solo lectura. Esa interfaz se construyó (`data_pipeline/nap_cnb_v2.py`) y **se retiró el 24 nov 2026 junto con el resto del instrumental de auditoría**, una vez certificado D1: el proyecto pasó de auditar a corregir. Sigue en el historial de git.

**La idea que sigue vigente:** separar tres cosas que aparecen mezcladas en la documentación y en los imports —**construir** artefactos de una fase, **consultar** una entrega certificada y **reproducir** un experimento histórico.

Inventario: **0 grupos de scripts idénticos byte a byte**, pero sí responsabilidades repetidas. Hay normalización de URL en clasificación, FASTA, recorte estructural y rebuild, con tratamientos distintos de esquemas, barras y valores vacíos. `archive_inputs.signature` usa identidad física y tamaño; `rebuild.signature` usa ruta resuelta, tamaño y mtime: **consolidarlas exige preservar ambos contratos**.

Dependencias que impiden retiradas directas:

- `rebuild_iedb/rebuild.py` importa `FAMILIES`, `ROOT`, bloqueo y JSON de `global_epitope_labels/build.py`. **Eliminar ese módulo rompe el constructor.**
- `iedb_modified_audit` importa lógica de `iedb_pending_audit` y de descarga, con tests que comprueban esos contratos.
- `source_audits/investigate_embedding_cases.py` consume `exact_embeddings.OriginalVectors`; `recover_epitope_coordinates` consume `omitted_epitopes`.

**Oportunidades de espacio**, por orden, y ninguna sin migrar antes a sus consumidores:

1. **9,5 TiB** del concatenado histórico. Es dependencia activa de MLP y LR.
2. **Hasta 3,6 TiB** del árbol barajado, conservando índice maestro, manifiestos y checksums.
3. Cachés de evaluación de ~799 MiB en los resultados históricos.

---

### E.2. Cronología

| Fecha (2026) | Hito |
|---|---|
| 26 y 28 oct | Compilación del historial MLP; barajado global previo a la generación de splits |
| 10 y 17 nov | Retirada de artefactos experimentales antiguos |
| 16–19 nov | Auditorías de fuentes y de evidencia; informes de reconstrucción |
| 19 nov | **ProtT5 regenerado y certificado**, 7,05 h |
| 20 nov | **SecondaryBERT fase 3C cerrada** |
| 22–23 nov | D1 certificado; piloto BLOSUM H2-L; E1 y E2 ejecutados; ablación por modalidad |
| 23 nov | Partición por componentes de proteína |
| 24 nov | Verificación de procedencia IEDB; revisión del MLP en ejecución; refundición de esta documentación |

> El commit más antiguo del repositorio principal es `9731ea3` (11 nov 2026), **pero el trabajo es anterior**. Varios logs y checkpoints originales ya no están en el árbol, y las cifras de aquellas ejecuciones se conservan reconstruidas desde históricos JSONL archivados.

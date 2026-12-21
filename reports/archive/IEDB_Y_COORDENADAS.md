# Fuentes IEDB y coordenadas — informes originales

Los ocho informes de esta línea, unidos el 15 de diciembre de 2026 tal como se
escribieron. Su conclusión está en
[la auditoría consolidada](auditoria_consolidada.md); esto es el detalle.

**Lo que miden, en una línea:** de dónde salieron los registros históricos de
IEDB, qué pasó con los péptidos modificados, y hasta qué punto las coordenadas
del epítopo son fiables. Esa última pregunta sigue viva: la cadena actual
verifica cada coordenada contra la secuencia de la proteína y localiza el
péptido como subcadena exacta cuando falla.

1. [Auditoría comparativa de la descarga y normalización de IEDB](#1-auditoría-comparativa-de-la-descarga-y-normalización-de-iedb) — `iedb_download_audit.md`
2. [Verificación de descarga IEDB](#2-verificación-de-descarga-iedb) — `iedb_verificacion_descarga_20261124.md`
3. [Auditoría de la evidencia de péptidos modificados](#3-auditoría-de-la-evidencia-de-péptidos-modificados) — `iedb_modified_audit.md`
4. [Verificación de los 44.907 eventos pendientes de IEDB](#4-verificación-de-los-44907-eventos-pendientes-de-iedb) — `iedb_pending_evidence.md`
5. [Origen y fiabilidad de las coordenadas de epítopos](#5-origen-y-fiabilidad-de-las-coordenadas-de-epítopos) — `epitope_coordinate_provenance.md`
6. [Recuperación de coordenadas de epítopos](#6-recuperación-de-coordenadas-de-epítopos) — `recovered_epitope_coordinates.md`
7. [Impacto contrafactual de las coordenadas fuente aplicadas al FASTA parent](#7-impacto-contrafactual-de-las-coordenadas-fuente-aplicadas-al-fasta-parent) — `epitope_counterfactual.md`
8. [Reproducir la auditoría contrafactual](#8-reproducir-la-auditoría-contrafactual) — `epitope_counterfactual_reproduccion.md`

---

## 1. Auditoría comparativa de la descarga y normalización de IEDB

### Resultado de la comparación A/B

Se procesaron **1.985.260 registros en 22 exportaciones de 11 familias**. La reproducción A coincide exactamente con las claves completas de los **948.344 eventos** de los CSV fusionados históricos. La variante B conserva los mismos ensayos en **1.016.016 grupos**, incluidos los pendientes. Los 67.672 grupos extra reflejan el cambio de agrupación e identidad, además de los eventos sin coordenadas.

| Familia | Registros MHC | Registros T-cell | Eventos A | Grupos B | Añadidos | Pares A→B modificados | Retirados del conjunto simple |
|---|---:|---:|---:|---:|---:|---:|---:|
| HLA-A | 522.162 | 10.197 | 195.414 | 213.392 | 979 | 27.286 | 10.343 |
| HLA-B | 593.273 | 1.045 | 292.749 | 309.754 | 241 | 32.853 | 16.125 |
| HLA-C | 136.838 | 313 | 70.315 | 74.786 | 19 | 8.253 | 3.813 |
| HLA-DP | 161.793 | 345 | 83.149 | 88.294 | 19 | 6.460 | 1.355 |
| HLA-DQ | 47.617 | 777 | 32.443 | 33.744 | 33 | 2.159 | 896 |
| HLA-DR | 346.917 | 6.297 | 187.806 | 203.954 | 272 | 21.996 | 6.202 |
| H2-D | 45.517 | 519 | 22.514 | 23.391 | 20 | 2.537 | 1.694 |
| H2-K | 87.256 | 1.050 | 46.755 | 50.129 | 63 | 6.291 | 2.993 |
| H2-L | 44 | 114 | 20 | 23 | 2 | 1 | 0 |
| H2-IA | 20.679 | 2.101 | 16.958 | 18.288 | 127 | 2.656 | 1.485 |
| H2-IE | 233 | 173 | 221 | 261 | 16 | 25 | 1 |

- **Coordenadas ausentes.** A descartó **2.038 registros**, agrupados en **1.791 eventos** pendientes en B. Ninguno se convirtió automáticamente en evidencia positiva.
- **Deduplicación.** A colapsó **1.034.878 registros** adicionales. Los brutos permitieron reconstruir **1.983.222 vínculos ensayo–evento**, y **327.644 eventos** tenían varios ensayos. El fusionado no guardaba los IRIs de ensayo de ninguna fila, incluida la representativa.
- **Extracción.** La regex encontró un bloque en **147.987 registros** que B deja pendientes por no ser péptidos simples con el alfabeto estándar de 20 aminoácidos. Para las secuencias que sí cumplen el criterio simple, A y B coincidieron. El contraste auxiliar con la caché previa de IEDB cubrió **8.038 pares modificados** y en todos se conservaba el esqueleto lineal. El error demostrado en esos casos es perder la distinción química o de anotación. Los 147.987 registros requieren revisión, y la muestra de la caché no permite estimar cuántas secuencias lineales son incorrectas.
- **Cambios y exclusiones.** Hay **110.517 pares de claves A→B** modificados. De **95.832 grupos A** con algún registro dudoso, **50.925** conservan otro registro simple. Los **44.907** restantes quedan fuera del conjunto apto para normalización automática y permanecen en la procedencia. Los IRIs source y parent se conservan sin reescribirlos.
- **Referencias y modalidades.** B conserva **326 referencias source** y **40 parent** adicionales, contadas por familia. Las **22.931 filas T-cell** carecen de IRI de epítopo en los campos comprobados y preservan el IRI del ensayo. El IRI ontológico OBI del tipo de ensayo es un campo distinto.

La tabla comparativa incluye recuentos de secuencias distintas, ensayos, referencias y descartes por familia. Los 780.024 péptidos A y 742.030 péptidos simples B son sumas por familia. B deja en revisión los nombres no simples. Tabla comparativa (`comparison_by_family.csv`, artefacto retirado) · Desglose MHC y T-cell (`by_family_assay_type.csv`, artefacto retirado) · Cualitativos (`qualitative.csv`, artefacto retirado)

### Filtros y paginación

Se sustituyó **un filtro por vez** sobre el mismo archivo: cualitativo, nombre del hospedador, organismo fuente, clase o familia MHC. Hubo **cero recuperaciones y cero exclusiones dentro del archivo**. Los cualitativos archivados fueron Positive (1.971.739), Positive-Low (5.702), Positive-Intermediate (2.521) y Positive-High (5.298). El filtro de nombre conserva taxones de cepas y subtaxones. Los 108.759 IRIs de hospedador y 5.626 de organismo fuente que difieren del taxón base requieren comprobar ascendencia antes de sustituir el nombre por igualdad de taxón.

El código histórico sumaba 1.000 al offset hasta encontrar una página vacía. Detectaba fallos HTTP y no registraba recuentos esperados, orden estable, rangos ni solapamientos. Los CSV archivados no traen los encabezados ni totales históricos. Una fusión reproducida fielmente demuestra consistencia local y no certifica cuántos registros nunca se descargaron.

La consulta vigente del **18 de noviembre de 2026** quedó registrada con hora UTC. Los recuentos MHC amplios y el del ensayo HLA-A 699 agotaron su tiempo. Un recuento amplio de HLA-A T-cell devolvió 10.484 con ambos filtros cualitativos frente a 10.197 archivados. Esa diferencia entre fechas puede reflejar revisiones de IEDB y no se atribuye al descargador. La prueba acotada de la API ordenada por ID recuperó **9 epítopos en 3 páginas**, con rangos consecutivos, sin duplicados y con el mismo total exacto antes y después. Esa prueba valida el cliente experimental para la consulta probada.

Filtros por familia y modalidad (`filters.csv`, artefacto retirado) · Prueba vigente con fecha y parámetros (`live_counts.json`, artefacto retirado) · [API de IEDB](https://query-api.iedb.org/docs/swagger/) · [Paginación PostgREST](https://postgrest.org/en/stable/references/api/pagination_count.html)

### Sensibilidad de las ventanas

De los eventos añadidos sin coordenadas, **1.054** tienen una secuencia simple y ambas referencias. **1.043** también tienen FASTA parent local y **25 de las 40** referencias parent nuevas tienen FASTA archivado. El cribado no produjo una coincidencia única de hasta 25 residuos para estos eventos. Quedan **cero positivos nuevos confirmados** y el número de incorporaciones depende de verificar las referencias y recuperar los intervalos.

De los grupos que quedan pendientes sin otro registro simple, **41.427** pasaban el cotejo local del clasificador. Sus intervalos abarcan **491.850 posiciones positivas históricas**. **192.024** conservan otro evento bajo el criterio anterior. Las otras **299.826** perderían ese respaldo local si se retiraran los pendientes sin resolverlos. En **2.171 pares familia–parent** desaparecería el último evento admisible bajo la regla histórica. Son posiciones por familia, proteína e inicio y constituyen un escenario condicional. No demuestran falsos positivos ni cambios de etiqueta global y no se suman a la auditoría anterior del remapeo source→parent.

Escenario por familia (`window_sensitivity.json`, artefacto retirado)

### Ejemplos reales

- **Vínculo colapsado.** H2-IA MHC, filas 11 y 12, ensayos 200008 y 200009, para EEQTQQIRLQAEIFQAR.
- **Añadido pendiente.** H2-IA MHC, fila 340, ensayo 1678222. KLHRVAPKIKAKMMESGT conserva ambas referencias y carece de intervalo.
- **Modificado y en revisión.** H2-IA MHC, fila 286, ensayo 1646002. De GPPGPSGPAGERGEQG + HYLGLUCGAL(P3), A retiene GPPGPSGPAGERGEQG. B conserva el nombre y la modificación por separado.
- **Alfabeto ambiguo.** H2-IA MHC, fila 15776, ensayo 18495215. El nombre comienza por X y se conserva pendiente. El cambio no es un recorte de la regex.
- **Filtros.** No hay ejemplos de cambios de selección en el archivo histórico, porque ninguna sustitución individual cambió su selección.

Índices de fila base cero, sin cabecera. Añadidos (`added_events.csv.gz`, artefacto retirado) · Eliminados de la vía simple (`removed_events.csv.gz`, artefacto retirado) · Modificados (`modified_events.csv.gz`, artefacto retirado) · Descartes y motivos (`discarded_records.csv.gz`, artefacto retirado) · Procedencia completa (`event_assay_provenance.csv.gz`, artefacto retirado)

### Propuesta para los scripts principales

1. Guardar la respuesta bruta, parámetros, fecha y versión si el servicio ofrece un snapshot. Usar orden o cursor con clave única, cotejar total y rango por página, buscar solapamientos y publicar un marcador de finalización.
2. Separar entidades químicas, eventos y ensayos. Retener los IRIs fuente y parent exactos, el resultado cualitativo y la relación muchos-a-muchos entre evento y ensayo. Conservar coordenadas ausentes como pendientes.
3. Validar el péptido completo mediante campos estructurados de IEDB y conservar las modificaciones. No trasladar evidencia de un péptido modificado al péptido simple sin validarla.
4. Adoptar un conjunto explícito de positivos, revisar los alelos y alias con procedencia y verificar la ascendencia taxonómica. Comparar en una misma versión antes de cambiar la consulta principal.
5. Remapear source→parent después de resolver la estructura y la evidencia. Reconstruir ventanas solo tras validar las referencias.

Los scripts originales y los datos originales se conservaron. Para esta auditoría no se ejecutó una reconstrucción completa ni se trabajó con embeddings, splits, scaler o entrenamiento.

---

## 2. Verificación de descarga IEDB

- Descarga nueva: `data/data_raw_20261124`
- Snapshot histórico: extraído de `data/used_data/data_raw.tar.zst` (snapshot del 10 nov 2026, 3,2 GB al extraer).
  Se extrajo a un directorio temporal que ya no existe; es re-extraíble con `zstd -dc ... | tar xf -`.
- Dataset de Wert2021: `/data/nap/lperez_nn/reference/neoantigenpred_zip/neoantigenpred-master/media/downloadable_content/H2Kb_data.csv`

### 1. Nuevo frente al histórico, por `assay_id`

| Familia | Export | Viejo | Nuevo | Dup. viejo | Solo viejo | Solo nuevo | Intercalado | Común |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| human/mhc-I/HLA-A | mhc | 522162 | 569013 | 0 | 0 | 46851 | 0 | 522162 |
| human/mhc-I/HLA-A | tcell | 10197 | 10484 | 0 | 0 | 287 | 10 | 10197 |
| human/mhc-I/HLA-B | mhc | 593273 | 664053 | 0 | 0 | 70780 | 0 | 593273 |
| human/mhc-I/HLA-B | tcell | 1045 | 1114 | 0 | 0 | 69 | 0 | 1045 |
| human/mhc-I/HLA-C | mhc | 136838 | 139852 | 0 | 0 | 3014 | 0 | 136838 |
| human/mhc-I/HLA-C | tcell | 313 | 320 | 0 | 0 | 7 | 0 | 313 |
| human/mhc-II/HLA-DP | mhc | 161793 | 162186 | 0 | 0 | 393 | 0 | 161793 |
| human/mhc-II/HLA-DP | tcell | 345 | 347 | 0 | 0 | 2 | 0 | 345 |
| human/mhc-II/HLA-DQ | mhc | 47617 | 50191 | 0 | 0 | 2574 | 0 | 47617 |
| human/mhc-II/HLA-DQ | tcell | 777 | 780 | 0 | 0 | 3 | 0 | 777 |
| human/mhc-II/HLA-DR | mhc | 346917 | 405608 | 0 | 0 | 58691 | 0 | 346917 |
| human/mhc-II/HLA-DR | tcell | 6297 | 6375 | 0 | 0 | 78 | 23 | 6297 |
| mouse/mhc-I/H2-D | mhc | 45517 | 45583 | 0 | 0 | 66 | 0 | 45517 |
| mouse/mhc-I/H2-D | tcell | 519 | 528 | 0 | 0 | 9 | 0 | 519 |
| mouse/mhc-I/H2-K | mhc | 87256 | 87593 | 0 | 0 | 337 | 0 | 87256 |
| mouse/mhc-I/H2-K | tcell | 1050 | 1076 | 0 | 0 | 26 | 0 | 1050 |
| mouse/mhc-I/H2-L | mhc | 44 | 44 | 0 | 0 | 0 | 0 | 44 |
| mouse/mhc-I/H2-L | tcell | 114 | 114 | 0 | 0 | 0 | 0 | 114 |
| mouse/mhc-II/H2-IA | mhc | 20679 | 29895 | 0 | 0 | 9216 | 0 | 20679 |
| mouse/mhc-II/H2-IA | tcell | 2101 | 2113 | 0 | 1 | 13 | 0 | 2100 |
| mouse/mhc-II/H2-IE | mhc | 233 | 233 | 0 | 0 | 0 | 0 | 233 |
| mouse/mhc-II/H2-IE | tcell | 173 | 173 | 0 | 0 | 0 | 0 | 173 |

**Totales.** Viejo 1985260 filas (0 duplicadas), nuevo 2177675. Solo en el viejo 1, solo en el nuevo 192416 (33 intercaladas), común 1985259.

> Cómo leerlo: `Dup. viejo` > 0 indicaría que el paginado por `offset` sin `order` repetía filas. `Intercalado` cuenta los `assay_id` nuevos **por debajo** del máximo del snapshot viejo: esos sí serían filas que el paginado antiguo se saltó. Si `Intercalado` ≈ 0, lo nuevo es crecimiento real de IEDB.

### 2. Nuestro mouse/mhc-I/H2-K frente al H-2Kb de Wert2021, por péptido

| Magnitud | Valor |
|---|---:|
| wert peptidos unicos | 12394 |
| wert positivos | 9827 |
| wert positivos con accession | 8903 |
| wert negativos explicitos | 2567 |
| nuestros peptidos unicos | 45150 |
| positivos de wert presentes | 5504 |
| positivos de wert presentes pct | 56.01 |
| positivos de wert ausentes | 4323 |
| nuestros que wert no tiene | 39646 |
| negativos de wert presentes | 0 |

> La clave de comparación es la **secuencia de péptido**, no el ensayo: el CSV de Wert procede de otro export de IEDB. `negativos de wert presentes` debe ser 0 en el perfil `legacy` (no descarga negativos) y >0 en el perfil `full`.

---

## 3. Auditoría de la evidencia de péptidos modificados

### Alcance y procesamiento histórico

Se recorrieron los 1.985.260 registros de los 22 CSV MHC y T-cell archivados usando la tabla de procedencia que reproduce sus filas y claves originales. El descargador conservaba los metadatos químicos en el bruto. Al crear el CSV fusionado, la regex escogía el primer bloque de letras del nombre y descartaba el resto. La deduplicación por familia usaba ese bloque, inicio, fin, source y parent. La tabla fusionada perdía el identificador de estructura, la modificación y los vínculos de ensayo. Las referencias o posiciones distintas podían producir eventos diferentes incluso con la misma estructura. El signo + no se usó como clasificador.

[Normalización histórica](../../data_pipeline/scripts/data_download/build_iedb_dataset.py#L133) · [Fusión histórica](../../data_pipeline/scripts/data_download/build_iedb_dataset.py#L208) · [Manual de curación de IEDB](https://curationwiki.iedb.org/wiki/index.php/Curation_Manual)

### Entidades, esqueletos y equivalentes

Hay **147.985 registros modificados**, **147.985 ensayos con IRI distinto**, **95.177 IDs de epítopo modificado** y **81.679 esqueletos lineales** identificados. Entre los simples del archivo se identificaron **652.704 IDs** y **652.704 secuencias**. Quedaron 1 registros modificados sin ID y 15 sin esqueleto lineal resoluble con los datos recuperados.

**54.686 esqueletos modificados** tienen una entidad simple distinta en el catálogo consultado. **49.237** aparecen con respaldo positivo simple en los ensayos archivados. El nivel A consulta el catálogo de IEDB y mide existencia. B–D se limitan a positivos archivados de las once familias, con un IRI de ensayo independiente. La consulta del catálogo no demuestra positividad en una familia.

| Familia | Modificados únicos | A, simple en catálogo | B, positivo simple | C, misma referencia | D, locus verificado | Sin B con esqueleto conocido | % sin B | No determinado |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| HLA-A | 24.892 | 18.360 | 15.219 | 15.126 | 14.725 | 9.673 | 38,86% | 0 |
| HLA-B | 31.226 | 20.640 | 15.392 | 15.178 | 13.955 | 15.834 | 50,71% | 0 |
| HLA-C | 7.993 | 5.650 | 4.298 | 4.261 | 4.067 | 3.695 | 46,23% | 0 |
| HLA-DP | 6.429 | 5.306 | 5.175 | 5.095 | 4.997 | 1.254 | 19,51% | 0 |
| HLA-DQ | 2.103 | 1.442 | 1.203 | 1.192 | 1.088 | 900 | 42,80% | 0 |
| HLA-DR | 20.798 | 15.995 | 15.295 | 15.216 | 13.891 | 5.492 | 26,41% | 11 |
| H2-D | 2.344 | 1.618 | 829 | 823 | 612 | 1.515 | 64,63% | 0 |
| H2-K | 6.141 | 4.049 | 3.262 | 3.252 | 3.104 | 2.876 | 46,83% | 3 |
| H2-L | 1 | 1 | 1 | 1 | 1 | 0 | 0,00% | 0 |
| H2-IA | 2.469 | 1.375 | 1.000 | 974 | 569 | 1.469 | 59,50% | 0 |
| H2-IE | 7 | 7 | 6 | 6 | 2 | 1 | 14,29% | 0 |
| **Global, IDs deduplicados** | 95.177 | 65.876 | 57.269 | 56.774 | 52.743 | 37.894 | 39,81% | 14 |

C exige el mismo identificador source o parent con la versión y la isoforma intactas. D exige la misma referencia parent archivada, su hash y el mismo intervalo verificado para ambas evidencias. Se exige una anotación explícita para la referencia exacta, un remapeo previo validado o una proyección inequívoca desde la fuente. D es una cota de lo que se pudo verificar. La falta de coincidencia D no demuestra que no exista un locus equivalente.

Las consultas de IEDB registraron 0 lotes fallidos. Se observaron 0 respuestas con 1.000 o más filas en la caché. Los recuentos incompletos o las estructuras sin enlace quedan como desconocidos.

IDs con respaldo, sin respaldo o pendientes (`epitope_equivalents.csv`, artefacto retirado) · Equivalentes y ensayos trazables por registro (`modified_assays.csv`, artefacto retirado) · Distribución química original (`modifications.csv`, artefacto retirado) · Componentes de modificación (`modification_components.csv`, artefacto retirado)

### Origen de las duplicaciones

| Tipo | Registros implicados | IDs de epítopo | Eventos familiares |
|---|---:|---:|---:|
| Varios ensayos del mismo epítopo y clave | 1.284.106 | 255.152 | 301.025 |
| Distintas entidades modificadas fusionadas en la misma clave | 32.098 | 21.313 | 9.470 |
| Entidades simples y modificadas distintas fusionadas | 244.375 | 97.842 | 51.196 |
| Mismo epítopo en referencias o posiciones distintas | 808.703 | 117.961 | 284.570 |
| Otros casos con química o ID incierto | 34 | 1 | 1 |

Hay **51.196 claves mixtas demostradas** con IDs distintos. Añadir solo el estado simple/modificado a esas claves habría evitado al menos una fusión entre categorías por clave. Los registros implicados no son la cantidad de filas deduplicadas porque una clave puede reunir varios ensayos. Las categorías de auditoría pueden solaparse. Las referencias y posiciones distintas se conservaron como claves distintas y no producen duplicación en esa etapa.

Tabla de duplicaciones (`duplicate_sources.csv`, artefacto retirado)

### Posiciones positivas históricas

| Familia | Positivas históricas | Con simples | Con modificados | Ambas | Solo modificados | % solo modificados | Ambiguas sin simples |
|---|---:|---:|---:|---:|---:|---:|---:|
| HLA-A | 1.542.748 | 1.460.926 | 263.110 | 181.288 | 81.822 | 5,30% | 0 |
| HLA-B | 2.039.694 | 1.924.284 | 333.278 | 217.868 | 115.410 | 5,66% | 0 |
| HLA-C | 799.606 | 764.780 | 95.698 | 60.872 | 34.826 | 4,36% | 0 |
| HLA-DP | 243.947 | 238.030 | 27.060 | 21.143 | 5.917 | 2,43% | 0 |
| HLA-DQ | 108.383 | 104.712 | 8.674 | 5.003 | 3.671 | 3,39% | 0 |
| HLA-DR | 440.835 | 416.995 | 66.792 | 42.952 | 23.840 | 5,41% | 0 |
| H2-D | 181.137 | 173.489 | 18.129 | 10.481 | 7.648 | 4,22% | 0 |
| H2-K | 382.785 | 359.630 | 59.863 | 36.708 | 23.155 | 6,05% | 0 |
| H2-L | 99 | 99 | 17 | 17 | 0 | 0,00% | 0 |
| H2-IA | 50.779 | 47.251 | 7.659 | 4.131 | 3.528 | 6,95% | 0 |
| H2-IE | 1.269 | 1.260 | 45 | 36 | 9 | 0,71% | 0 |

Se cotejaron las filas positivas reales con el FASTA archivado y los eventos que pueden explicar la anotación seleccionada en esa posición. El respaldo simple histórico conserva esa regla local y su trazabilidad. No equivale a revalidar la referencia source de todos los eventos históricos. Se incorporaron además los remapeos ya verificados que disponen de ensayo simple independiente. Un positivo simple en otra familia preserva la etiqueta global.

### Impacto global y volumen de entrenamiento

De las **3.717.641 secuencias positivas actuales**, **3.558.191** conservan respaldo simple, **159.450** quedan respaldadas exclusivamente por evidencia modificada y **0** quedan ambiguas. La pérdida inequívoca bajo la regla de excluir solo los modificados representa **4,29%** de los positivos y **1,05%** de las secuencias del índice completo. Las ambiguas se mantienen aparte para revisión. Ninguna se declara negativa experimental.

| Métrica | Histórico | Escenario con evidencia simple y ambiguos aparte | Diferencia | % sobre el histórico |
|---|---:|---:|---:|---:|
| unique_global_positive | 3.717.641 | 3.558.191 | -159.450 | 4,29% |
| unique_global_unlabeled | 11.418.263 | 11.418.263 | 0 | 0% |
| positive_original_rows_global_label | 22.514.914 | 21.784.109 | -730.805 | 3,25% |
| operational_unlabeled_original_rows | 33.248.661 | 33.248.661 | 0 | 0% |
| original_rows_in_scenario | 55.763.575 | 55.032.770 | -730.805 | 1,31% |

Se trazaron **730.805 filas originales** de secuencias que perderían su respaldo y **0** de secuencias ambiguas. De ellas, 176.263 y 0 respectivamente tenían una anotación familiar positiva. Todas las apariciones en estos grupos tenían etiqueta global positiva, incluso cuando la etiqueta familiar era 0.

El manifiesto de BLOSUM62 es consistente con 26 filas por grupo original. A partir de los identificadores de origen, se estiman **19.000.930 filas** en grupos sin respaldo simple y **0** en grupos ambiguos. Se comprobó directamente en metadatos archivados la pertenencia y etiqueta familiar de **286 filas** de **11 grupos**. Las estimaciones no certifican cada grupo ni su asignación posterior a splits. Las variantes heredaron la etiqueta y carecen de respaldo experimental independiente.

Secuencias sin respaldo o ambiguas (`sequence_loss.csv`, artefacto retirado) · Trazabilidad de filas originales (`affected_original_groups.csv.gz`, artefacto retirado) · Muestra de direcciones BLOSUM62 (`blosum_address_sample.csv`, artefacto retirado) · Comparación global (`global_comparison.csv`, artefacto retirado)

### Comparación con las auditorías anteriores

Se cruzaron **42.809** de los 42.809 grupos modificados previamente verificados. **4.753** tienen un positivo simple de la misma secuencia y familia, y **3.411** tienen respaldo simple en el mismo locus verificado.

De las 167.119 secuencias del escenario estricto anterior, **159.450** continúan sin otro respaldo conocido, **0** quedan ambiguas y **7.669** conservan respaldo simple. Dentro de estas últimas, 0 tienen evidencia histórica identificable y 7.669 quedan respaldadas solo tras incluir remapeos simples verificados. Los remapeos se agregaron por secuencia y no se sumaron como casos nuevos independientes.

La auditoría no modifica etiquetas ni decide qué evidencia se usará para entrenar. Los conteos de sensibilidad son contrafactuales. Se preservaron los ficheros originales y no se reconstruyeron datasets, embeddings ni splits.

Resumen por familia (`by_family.csv`, artefacto retirado) · Cobertura de entidades (`entities.json`, artefacto retirado) · Impacto estructurado (`impact.json`, artefacto retirado)

---

## 4. Verificación de los 44.907 eventos pendientes de IEDB

### Alcance y cruce

Se recuperaron **56.192 registros de ensayo** para **44.907 grupos familiares**. **2.543** grupos ya aparecían en la auditoría de coordenadas. **2.122** tenían un mapeo verificado en esa auditoría. La unión se hizo por familia, esqueleto anterior, coordenadas y ambas referencias, conservando versiones e isoformas. Se equipararon los esquemas HTTP y HTTPS. Cada grupo se cuenta una sola vez en la tabla final. El cruce histórico por FASTA reproduce 41.427 grupos que pasaban el cotejo local y 491.850 posiciones positivas. Se localizaron anotaciones compatibles atribuidas a esos grupos en 491.850 posiciones de los Parquet originales. El escenario de retirada usa filas realmente observadas.

Todos los vínculos de ensayo (`assay_links.jsonl.gz`, artefacto retirado) · Estado por grupo (`event_resolution.csv`, artefacto retirado) · Cobertura de consultas (`coverage.json`, artefacto retirado)

### Estados finales y solapamientos

| Estado mutuamente excluyente | Grupos |
|---|---:|
| Esqueleto ausente de la referencia parent | 253 |
| Intervalo o proyección sin verificar | 254 |
| Péptido modificado con esqueleto y locus parent verificados | 42.809 |
| Necesita referencia o esqueleto resoluble | 1.591 |

**2.180** grupos tienen una corrección de extremos comprobada y sin conflicto de locus. Esa marca se cruza con la identidad molecular y no forma una categoría excluyente.
De los grupos con evidencia simple o modificada mapeada, **42.385** también reproducen exactamente el intervalo en su referencia source. Cuando falta esa comprobación, solo se acepta el locus parent si existe una anotación explícita para la misma versión o secuencia o un mapeo previo verificado y vinculado a la estructura original. Las columnas de estructuras separan ambos controles.
Se obtuvieron **47.004 de 47.004** IDs solicitados a IEDB y hubo **0** lotes sin respuesta utilizable. Los estados de referencia pendiente reflejan las fuentes y versiones recuperadas en esta ejecución. Un locus verificado para la entidad modificada conserva esa evidencia experimental. Aplicar esa positividad a la ventana sin modificar requeriría evidencia adicional. [Manual de curación de IEDB sobre residuos modificados](https://curationwiki.iedb.org/wiki/index.php/Curation_Manual)

### Distribución por familia

| Familia | Verificados simples o modificados | Coordenadas corregidas | No verificados | Posiciones históricas | Secuencias afectadas |
|---|---:|---:|---:|---:|---:|
| H2-IA | 1.167 | 98 | 318 | 5.789 | 6.473 |
| H2-IE | 1 | 0 | 0 | 11 | 11 |
| H2-D | 1.586 | 38 | 108 | 12.741 | 13.166 |
| H2-K | 2.905 | 60 | 88 | 33.486 | 34.215 |
| HLA-DR | 5.740 | 575 | 462 | 39.708 | 43.135 |
| HLA-DQ | 806 | 46 | 90 | 5.645 | 5.986 |
| HLA-DP | 1.295 | 26 | 60 | 9.239 | 9.457 |
| HLA-B | 15.689 | 650 | 436 | 206.603 | 215.024 |
| HLA-A | 9.945 | 413 | 398 | 131.081 | 135.329 |
| HLA-C | 3.675 | 274 | 138 | 47.547 | 50.696 |
| H2-L | 0 | 0 | 0 | 0 | 0 |

Las posiciones se deduplican dentro de familia, proteína e inicio. Las secuencias se deduplican en el agregado global. Los recuentos de secuencias por familia pueden solaparse.

### Impacto sobre etiquetas globales

Las posiciones históricas cubren **437.427** secuencias distintas. Al incluir loci remapeados, se evaluaron **455.775** secuencias del índice actual. En ambos escenarios se conserva cualquier evidencia histórica independiente fuera de estos 44.907 grupos, en cualquiera de las 11 familias. Para atribuir retiradas se cotejaron filas positivas reales por proteína, inicio y epítopo seleccionado. Los loci con una anotación indistinguible aportada por otro evento se conservaron de forma conservadora. No se volvió a validar toda esa evidencia independiente.

| Escenario hipotético | Global 1 que se conserva | Global 1 → 0 | Global 0 → 1 | Secuencias positivas nuevas fuera del índice |
|---|---:|---:|---:|---:|
| Conservar de forma hipotética el respaldo de los modificados ya mapeados | 445.499 | 2.849 | 7.427 | 1.088 |
| Exigir respaldo simple para el péptido sin modificar | 281.229 | 167.119 | 0 | 0 |

El primer escenario excluye los grupos sin respaldo verificable, corrige los loci y permite que los modificados mapeados sostengan hipotéticamente la etiqueta histórica. El segundo conserva solo respaldo simple de los grupos auditados. El contraste cuantifica la decisión química pendiente. Una etiqueta operativa 0 expresa ausencia de respaldo elegible, no negatividad experimental.
Los ascensos del primer escenario comparten **7.427** secuencias con los ascensos de la auditoría anterior. No deben sumarse como conjuntos disjuntos.

Distribución y cambios globales por familia (`by_family.csv`, artefacto retirado) · Escenarios por secuencia (`global_scenarios.csv`, artefacto retirado)

### Ejemplos trazables

- **Péptido modificado con esqueleto y locus parent verificados.** H2-IA, GPPGPSGPAGERGEQG + HYLGLUCGAL(P3), source 642–657, parent 642–657. Ensayo http://www.iedb.org/assay/1646002, grupo 002256dd3ee2cfde0b60ccaa9322334fb2b47a129bddbfefd120406ca7edc884.
- **Necesita referencia o esqueleto resoluble.** H2-IA, AGGGREREKAERQPGT + OX(R12), source 211–226, sin intervalo parent verificado. Ensayo http://www.iedb.org/assay/2378838, grupo 9c1f0e0a14d9f2d20d59f8e7747662f8e0d6f346ecb107bd1aa3b885cf920511.
- **Intervalo o proyección sin verificar.** H2-IA, AAPEAAAAPEVAAAPATPA + OX(P3, P9), source 157–175, sin intervalo parent verificado. Ensayo http://www.iedb.org/assay/2378802, grupo df06927587918ce3116d5c9364171ddfcd83756922e4685fb54b8842d16d9f81.
- **Esqueleto ausente de la referencia parent.** H2-IA, AAARGAAGTESRANRVR + DEAM(R4), source 7–23, sin intervalo parent verificado. Ensayo http://www.iedb.org/assay/2378791, grupo cac9476096740e70d428cea9dd88b82d1d433c64ce89eab9f447d464745668a6.

### Cambios que requieren los scripts originales

1. **Descarga.** Conservar los resultados cualitativos, IRIs de ensayo y estructura, metadatos de modificación y coordenadas ausentes. Registrar fecha y controles de integridad por página.
2. **Normalización.** Sustituir la extracción por regex por campos estructurados de IEDB. Distinguir la entidad modificada de su esqueleto lineal y conservar la relación muchos-a-muchos con los ensayos.
3. **Clasificación.** Verificar la versión de la referencia y remapear los intervalos fuente al parent antes de crear ventanas. Separar evidencia de entidad modificada, respaldo simple, proyección y casos pendientes. Agregar por secuencia conservando las evidencias independientes.

No se editaron los scripts principales ni sus datos, y no se reconstruyeron datasets completos ni se calcularon embeddings.

---

## 5. Origen y fiabilidad de las coordenadas de epítopos

### Conclusión

El dataset fusionado conserva **coordenadas de la proteína fuente de IEDB**, pero el clasificador las coteja sin remapeo con el **FASTA de la proteína parent**. Esa combinación explica el mecanismo de exclusión observado. Los 102.654 eventos incompatibles enlazan a una URL de fuente distinta de la URL parent. Las dos URLs pueden representar versiones o alias de una misma proteína, y también secuencias de isoformas, precursores, cadenas maduras o constructos distintos. El examen individual demuestra varias de esas causas y deja pendiente cuantificar cada una en todo el corpus.

Hay una vía para recuperar coordenadas verificables sin deducirlas solo del texto del epítopo. IEDB registra posiciones en accesiones alternativas bajo `curated_source_antigens`. Si esa accesión identifica la versión exacta del FASTA archivado, se pueden validar sus posiciones directamente. Cuando el registro solo identifica otra secuencia, un alineamiento entre secuencias completas puede proyectar un intervalo fuente que ya ha sido verificado. No se aplicó ningún cambio al dataset. [Esquema oficial de la IQ-API](https://query-api.iedb.org/docs/swagger/iedb_api.json) · [Distinción entre fuente curada y parent](https://discuss.iedb.org/t/immune-epitope-database-query-api-iq-api/154)

### Campos, procedencia e indexación

| Archivo o etapa | Campos | Significado |
|---|---|---|
| `mhc_export_full.csv` y `tcell_export_full.csv` | `epitope__starting_position`, `epitope__ending_position` | Intervalo del péptido lineal en la proteína fuente de referencia de IEDB. |
| Exportaciones completas | `epitope__source_molecule_iri`, `epitope__molecule_parent_iri` | Identificador de la secuencia fuente y referencia parent, respectivamente. El texto, los comentarios, el ensayo y la publicación están disponibles en columnas adicionales. |
| `merged_unique_events.csv` | Los dos campos de coordenadas anteriores, `epitope__name_canonical`, `source_id`, `parent_id`, `protein_id` | Se copian las coordenadas de la API. `source_id` conserva la fuente, `parent_id` conserva el parent y `protein_id` es una copia local del parent. La fusión canoniza el nombre del péptido, elimina filas sin extremos y deduplica por péptido, ambos extremos y ambas referencias. |
| `*_parent_protein_fasta.csv` | `protein_url`, `db`, `id_full`, `id_base`, `resolved_id`, `fasta` | Se descarga por `parent_id`. El descargador prueba el ID completo y puede recurrir al base. El encabezado puede conservar la versión de secuencia UniProt como `SV`. |
| CSV de ventanas originales | `window_start`, `selected_epitope`, `epitope_pos_score`, `protein_url`, `protein_group_id`, `group_id` | `window_start` y la puntuación son cálculos locales. Los límites fuente del epítopo no se guardan con la ventana. Los IDs de grupo son locales al CSV. |

El clasificador usa **1-based e inclusivo** en ambos extremos. Su comprobación Python es `protein_seq[start - 1:end]` y la longitud esperada es `end - start + 1`. El inicio de ventana se guarda como `i + 1`. El esquema oficial identifica la referencia fuente. La convención numérica se comprobó en los datos archivados y en las accesiones fuente de los ejemplos.

En **936.940 eventos fusionados** con FASTA parent archivado, extremos enteros y péptido de 1–25 residuos, el corte 1-based inclusivo coincidió en **829.137**. La alternativa 0-based con extremo inclusivo coincidió en **4.525**, con 42 coincidencias compartidas. En el grupo de 102.654, la alternativa coincide en 4.483. Eso no justifica cambiar la convención ni aplicar un desplazamiento general. El ejemplo Q92538 demuestra que un desplazamiento aparente de +1 también puede deberse a una versión distinta.

- [Descarga y fusión](../../data_pipeline/scripts/data_download/build_iedb_dataset.py#L208)
- [Descarga de FASTA y fallback](../../data_pipeline/scripts/data_classification/fetch_parent_proteins_fastas.py#L284)
- [Cotejo y construcción de ventanas](../../data_pipeline/scripts/data_classification/epitope_classification.py#L336)

### Qué explican los 102.654 eventos

- **100.550** tienen un intervalo parent en rango y de longitud correcta cuyos residuos discrepan. **2.104** tienen un intervalo fuera de rango o inválido para el parent.
- Las **102.654** URLs fuente difieren del parent tras equiparar HTTP y HTTPS. **94.670** también difieren en el token de acceso tras ignorar el sufijo numérico de versión y, si procede, el de isoforma. **6.581** tienen el mismo token al ignorar solo la versión y **1.403** comparten base al ignorar también el sufijo de isoforma. Son comparaciones de identificadores, no pruebas de identidad de secuencia.
- **80.425** URLs fuente llevan un sufijo de versión con punto y **696** URLs parent llevan un sufijo de isoforma con guion. En estos eventos, **ningún** FASTA archivado registra `id_full` diferente de `resolved_id`. El fallback es un riesgo del diseño, pero no se observó como causa en este grupo. Solo tres URLs fuente estaban también en el archivo FASTA local por coincidencia exacta de URL dentro del mismo organismo, y una validó el intervalo fuente directamente.
- Los puntos con un intervalo recuperado presentan desplazamientos positivos y negativos. Las posiciones coincidentes con +1 merecen verificación por accesión y versión. No se puede asignar a todos los eventos una causa biológica o de curación a partir del intervalo por sí solo.

El fallo de procesamiento demostrado es comparar coordenadas de una referencia con otra sin traducirlas. Esto deja los epítopos incompatibles fuera de la construcción de ventanas positivas. Las coordenadas pueden ser correctas en su propia secuencia fuente. IEDB también documenta que, históricamente, puede conservar numeraciones de autor que discrepan de una base de referencia. En los ejemplos verificados, el cambio de referencia explica los casos sin necesidad de postular un error de numeración de IEDB. [Manual de curación de IEDB](https://curationwiki.iedb.org/wiki/index.php/Curation_Manual)

### Ejemplos rastreados

Los índices de registro son **base cero y excluyen la cabecera**. Para HLA-A, los archivos se encuentran bajo `data_raw/human/mhc-I/HLA-A/` en `data/used_data/data_raw.tar.zst`. Se localizó cada exportación por familia, péptido canónico, coordenadas y las dos URLs. El detalle de los 12 ejemplos incluye índices, IRI de ensayo, IRI de epítopo cuando existe, PMID, encabezado FASTA y correspondencia de accesiones.

| Evento fusionado y registro bruto | Intervalo que se verifica en la fuente | Evidencia sobre el FASTA parent archivado |
|---|---|---|
| HLA-A 21, MHC 22, IEDB 16587 | `AAA73576.1`, 2333–2343 | `P49327.3`, 2335–2345, registrado por IEDB y validado en FASTA. Las referencias tienen 2.509 y 2.511 residuos. |
| HLA-A 23, T-cell 515, ensayo 1809091, IEDB 37182 | `P13284.2`, 27–35 | `P13284.3`, 16–24, registrado por IEDB y validado. Los FASTA tienen 261 y 250 residuos. Es un cambio de versión de secuencia. |
| HLA-A 34, MHC 38, IEDB 74794 | `Q92841.1`, 146–154 | `Q92841.2`, 225–233, registrado por IEDB y validado. La secuencia fuente es exactamente el sufijo parent tras 79 residuos. UniProt anota isoformas sin ese tramo N-terminal. |
| HLA-A 170, MHC 224, IEDB 75980 | `P01591.3`, 110–118 | `P01591.4`, 132–140. La fuente de 137 residuos es exactamente la cadena 23–159 del precursor archivado. UniProt anota péptido señal 1–22. |
| HLA-A 421, MHC 862, IEDB 42961 | Cadena PDB `2B5T_I`, 281–298 | `P01008.1`, 313–330, registrado por IEDB y validado. El desplazamiento es compatible con la cadena procesada tras la señal 1–32 y el alineamiento verifica el tramo. La cadena PDB completa difiere del sufijo parent. |
| HLA-A 684, MHC 1772, IEDB 10091 | `P01860.1`, 242–250 | 329–337 en `P01860.2`, registrado por IEDB. El FASTA público de esa versión es idéntico al FASTA archivado de la isoforma `P01860-1`. |
| HLA-A 1417, MHC 3107, IEDB 156660 | `Q92538.2`, 1053–1062 | `Q92538.3`, 1054–1063. Ambos intervalos están curados y ambos pasan con sus secuencias respectivas en 1-based inclusivo. El +1 no es un error de indexación. |
| HLA-A 8601, MHC 12605, IEDB 424582 | `AAH01973.1`, 44–52 | La secuencia aparece en 282–290 y 609–617 del FASTA `Q4VC44.2`. IEDB registra explícitamente 282–290 y el alineamiento de la secuencia fuente apoya ese intervalo. |
| HLA-A 81, MHC 100, IEDB 4966 | `Q13848`, 17–25 | El FASTA fuente de la fusión BCR/ABL contiene el péptido en ese intervalo. El parent ABL1 archivado `P00519` no lo contiene. La API vigente lista otro parent para ese epítopo. No procede trasladar este evento al FASTA archivado. |

Para HLA-B 147375, MHC 219295 e IEDB 509391, el archivo FASTA local también contiene la URL exacta de la fuente `A0A0U1RQK7`. El intervalo fuente **654–662** y el parent `O43432.2` **465–473** coinciden exactamente con sus secuencias. IEDB registra ambos. Es un ejemplo que se puede comprobar con el archivo local y la anotación alternativa sin buscar primero el péptido en el target.

- Rastreo de registros brutos y fusionados (`trace.json`, artefacto retirado)
- Validación de referencia, hashes de FASTA y alineamientos (`reference_validation.json`, artefacto retirado)
- Anotaciones de IEDB consultadas para los ejemplos (`iedb_curated_examples.json`, artefacto retirado) · Registro GILT 37182 (`iedb_curated_gilt.json`, artefacto retirado)
- [Características de JCHAIN](https://rest.uniprot.org/uniprotkb/P01591.json) · [Características de DDX17](https://rest.uniprot.org/uniprotkb/Q92841.json) · [Características de antitrombina](https://rest.uniprot.org/uniprotkb/P01008.json)

### Criterio de uso para una futura corrección

1. Recuperar la referencia del ensayo positivo y su epítopo desde la exportación completa, conservando la accesión y versión fuente. El CSV fusionado permite reconstruir el vínculo, pero elimina los IDs de ensayo y publicación.
2. Priorizar un intervalo explícito de IEDB en la **misma versión o secuencia comprobada del FASTA parent** y confirmar residuos, límites, proteína y contención. Para un IRI sin versión, exigir evidencia de identidad de la secuencia.
3. Si falta un intervalo directo, validar primero el intervalo original en la versión fuente. Proyectarlo después con un alineamiento de proteínas completas y aceptar como candidato fuerte solo un mapeo inequívoco sin huecos a través del péptido y con coincidencia exacta en el parent. Registrar la accesión, versión y hash de ambas secuencias, el intervalo original y el método de remapeo.
4. Mantener por separado los loci inferidos solo por coincidencia única, las secuencias repetidas sin mapeo inequívoco, los cambios de parent y las fuentes que no pueden resolverse. Una ocurrencia única en el FASTA no demuestra por sí sola que el ensayo se refiera a ese parent.
5. Someter a auditoría el cruce completo antes de usar los resultados para cambiar etiquetas. Se comprobó la viabilidad en ejemplos seleccionados. La cobertura de `curated_source_antigens` y de las proyecciones verificadas en todo el grupo sigue sin medirse.

La regla conserva la evidencia positiva y exige una correspondencia documentada entre la referencia del ensayo y la ventana. No se corrigió ninguna etiqueta ni coordenada de origen.

---

## 6. Recuperación de coordenadas de epítopos

Se reprodujeron los **102,654** eventos del grupo original. La búsqueda mantuvo la URL completa y la versión del FASTA archivado de cada proteína.

| Ocurrencias exactas en la proteína FASTA | Eventos |
|---|---:|
| Una | 102,420 |
| Varias | 234 |
| Ninguna dentro del grupo de 102.654 | 0 |
| Ninguna, categoría separada de la auditoría original | 5,149 |

### Coordenadas fuente

- `both_absent`: 0 eventos del grupo original.
- `partially_absent`: 0 eventos del grupo original.
- `contradictory_or_invalid`: 102,654 eventos del grupo original.
- `correct_length_wrong_residues`: 100,550 eventos.
- `outside_fasta_or_invalid_order`: 2,104 eventos.

Desplazamientos más frecuentes entre el intervalo fuente y el inferido: (+1, +1) en 4,482, (-1, -1) en 1,680, (+25, +25) en 1,548, (+2, +2) en 1,242, (+3, +3) en 1,179. Los desplazamientos no son uniformes.

Las coordenadas contradictorias o inválidas requieren revisión aunque la secuencia tenga una única ocurrencia. Las coincidencias múltiples no se resolvieron por proximidad.

### Ventanas candidatas que contienen la ocurrencia única

- 583,806 de 596,063 filas.
- 167,902 ventanas por proteína y posición.
- 167,502 secuencias de ventana distintas.
- 583,806 filas tienen al menos un evento con coordenadas fuente contradictorias o inválidas.

| Familia de la ventana | Filas |
|---|---:|
| HLA-A | 130,517 |
| HLA-B | 128,438 |
| HLA-C | 105,473 |
| HLA-DP | 60,264 |
| HLA-DQ | 28,521 |
| HLA-DR | 83,093 |
| H2-D | 15,105 |
| H2-K | 24,023 |
| H2-L | 32 |
| H2-IA | 7,971 |
| H2-IE | 369 |

Las posiciones son 1-based e inclusivas e inferidas por una coincidencia única en FASTA. El resultado se conserva por separado de los epítopos con coordenadas originales verificadas.

### Ejemplos

- `www.uniprot.org/uniprot/A0A087WZ13`, HLA-A, ventana en 503, epítopo `HSLLPASNL` inferido en 513–521.
- `www.uniprot.org/uniprot/A0A096LP25`, HLA-A, ventana en 1070, epítopo `GPMAGKPFRPQSL` inferido en 1082–1094.
- `www.uniprot.org/uniprot/A0A0A0MQW0`, HLA-A, ventana en 417, epítopo `FGDSFGRLGGGM` inferido en 428–439.
- `www.uniprot.org/uniprot/A0A0A0MS15`, HLA-A, ventana en 18, epítopo `LVQPGRSL` inferido en 30–37.

---

## 7. Impacto contrafactual de las coordenadas fuente aplicadas al FASTA parent

### Qué hacía el clasificador

La descarga seleccionaba ensayos positivos de péptidos lineales del organismo, clase y familia indicados. La fusión conservaba ambos extremos de IEDB y los identificadores fuente y parent. El clasificador agrupaba por parent y aplicaba directamente al FASTA parent un corte 1-based inclusivo sobre esas coordenadas. Exigía coincidencia exacta de residuos y contención completa del epítopo en una ventana de 25 aa. No bastaban una coincidencia en otra posición, una similitud de secuencia o una puntuación de posición. La puntuación solo se calculaba después de confirmar la contención.

Si una proteína tenía algún evento que superaba el filtro, se generaban todas sus ventanas consecutivas de 25 aa. Por posición, se escribía una fila por epítopo positivo contenido o una sola fila de etiqueta 0 si no había ninguno. Si la proteína quedaba sin eventos retenidos, no se generaba ninguna ventana para esa familia. El fallo puede afectar tanto a las etiquetas y la multiplicidad de filas como a la cobertura de proteínas.

[Clasificador original](../../data_pipeline/scripts/data_classification/epitope_classification.py#L336) · [Filtros de descarga](../../data_pipeline/scripts/data_download/build_iedb_dataset.py#L246) · [Descripción de los campos de IEDB](https://query-api.iedb.org/docs/swagger/iedb_api.json)

### Recuperación de eventos

Se enlazaron los **102.654 eventos** del grupo auditado con las exportaciones de ensayos originales. Los 903 lotes de IEDB devolvieron 90.240 registros distintos, sin lotes fallidos. Se recuperaron **92.623 eventos (90.23 %)** y **10.031** quedaron sin resolver.

| Resultado por evento | Eventos |
|---|---:|
| IEDB en una accesión alternativa con FASTA idéntico al archivado | 61 |
| IEDB en la versión exacta del parent | 68.468 |
| Fuente versionada de NCBI y proyección por alineamiento | 22.501 |
| Secuencia fuente versionada no verificada | 9.036 |
| Proyección ambigua, discontinua o con residuos distintos | 75 |
| Alineamiento fuera del límite o demasiados óptimos | 728 |
| Fuente con versión exacta de UniProt y proyección por alineamiento | 1.593 |
| El intervalo original no reproduce el péptido en su fuente | 192 |

Solo se aceptó evidencia directa para la misma versión del FASTA o con secuencia completa idéntica comprobada. Para proyección se exigió coincidencia exacta en la fuente versionada, un alineamiento global de proteínas completas y un único intervalo sin huecos que conservara los residuos en todos los óptimos enumerados. Se excluyeron matrices de más de 15 millones de celdas y casos con más de 64 alineamientos óptimos. Los eventos con una coincidencia de péptido aislada quedaron sin resolver. El grupo de 5.149 sin péptido en el parent pertenece a la categoría separada de la auditoría anterior y no participa en estas recuperaciones.

Se reintentaron los lotes de NCBI fallidos y se consultó UniProt para 1.110 accesiones fuente con versión explícita. UniProt devolvió 979 versiones exactas y permitió verificar 1.598 proyecciones antes de aplicar la prioridad de anotación directa. La cobertura es la alcanzada con las versiones y los servicios consultados. No equivale a una estimación de cuántos eventos serían recuperables con todas las versiones históricas.

Estado y coordenadas de cada evento (`event_resolution.csv`, artefacto retirado)

### Filas positivas existentes

Las **9.855.547** filas positivas conservan el epítopo seleccionado en un intervalo retenido por el clasificador y verificable contra el FASTA archivado. El control no detectó una fila positiva sin su anotación seleccionada ni una fila que necesitase apoyarse solo en otro epítopo retenido. Los 102.654 eventos investigados no generaron sus propias filas positivas. Recuperarlos sí añade evidencia a ventanas que ya eran positivas.

- 1.404.140 filas positivas coinciden con la posición de un evento recuperado, en 637.145 ventanas distintas por familia, proteína e inicio.
- 971.534 de esas filas conservan un epítopo seleccionado diferente de al menos uno de los recuperados.
- Cero falsos positivos demostrados por este grupo de eventos excluidos. El control del FASTA y de la regla local no audita independientemente la procedencia fuente de todos los eventos ya retenidos.

### Negativos originales y ventanas que faltaban

**207.302 filas originalmente etiquetadas 0** contienen un epítopo con coordenadas recuperadas y verificadas. Afectan a **196.837 secuencias distintas**. Etiqueta 0 significa que el clasificador no asignó una anotación positiva familiar a esa observación.

| Familia | Filas verificadas | Secuencias distintas | Proteínas |
|---|---:|---:|---:|
| HLA-A | 55.802 | 55.778 | 2.767 |
| HLA-B | 107.905 | 107.751 | 4.119 |
| HLA-C | 14.314 | 14.310 | 775 |
| HLA-DP | 479 | 479 | 34 |
| HLA-DQ | 3.825 | 3.825 | 233 |
| HLA-DR | 15.594 | 15.547 | 1.004 |
| H2-D | 2.274 | 2.274 | 136 |
| H2-K | 5.047 | 5.037 | 282 |
| H2-L | 0 | 0 | 0 |
| H2-IA | 2.025 | 2.025 | 218 |
| H2-IE | 37 | 37 | 2 |

Además, **2.350 pares familia–proteína** no tenían ninguna ventana generada. Ninguno tenía un epítopo que supere el filtro original. Con los eventos recuperados se podrían generar **1.635.285 posiciones de ventana**, de las cuales **52.617** contienen al menos un evento verificado. El recuento es por posición de ventana. Varias anotaciones pueden producir varias filas en una misma posición.

Filas negativas con evidencia verificada (`negative_candidates.csv`, artefacto retirado) · Distribución por proteína (`negative_by_protein.csv`, artefacto retirado) · Pares familia–proteína ausentes (`omitted_proteins.csv`, artefacto retirado)

### Cambios hipotéticos de la etiqueta global

| Escenario en las 15.135.904 secuencias existentes | Secuencias |
|---|---:|
| 0 → 1 al corregir filas existentes | 106.243 |
| 0 → 1 adicionales si se incorporan las ventanas omitidas | 18.736 |
| **0 → 1 total con las dos vías** | **124.979** |
| 1 → 0 atribuibles al grupo auditado | 0 |
| Etiqueta sin cambiar con la evidencia verificada | 15.010.925 |
| Subconjunto sin cambios, aún ambiguo y actualmente global 0 | 49.956 |

El cálculo preserva toda evidencia positiva ya retenida en cualquiera de las once familias. El subconjunto ambiguo contiene secuencias existentes sin evidencia global positiva verificada cuya ventana es compatible con al menos un locus aún sin resolver. Esa compatibilidad sirve para acotar el impacto pendiente. Fuera del corpus actual aparecerían además **15.187** secuencias positivas distintas si se materializaran las ventanas omitidas.

Escenarios por secuencia (`global_scenarios.csv`, artefacto retirado) · Resumen estructurado (`impact.json`, artefacto retirado)

### Recomendación

Reconstruir la evidencia y las etiquetas a partir de los ensayos originales de IEDB con un paso explícito de remapeo de referencias. Conservar por separado evidencia directa, proyecciones verificadas y eventos pendientes. Regenerar las ventanas de las proteínas que no llegaron al dataset y conservar los positivos independientes al agregar por secuencia. La auditoría actual acota el impacto del grupo investigado. Quedan por revisar la procedencia completa de positivos ya retenidos y las demás categorías de eventos excluidos antes de usar una reconstrucción como referencia definitiva.

No se modificaron los datos originales, las etiquetas, los embeddings, los splits, el scaler ni los procesos de entrenamiento.

---

## 8. Reproducir la auditoría contrafactual

Desde la raíz del repositorio y con el entorno `nap_env`, estos scripts reconstruyen la recuperación, el control de positivos existentes y el cálculo contrafactual. Usan los CSV y Parquet archivados de solo lectura. Los resultados y las respuestas de la API quedan en `results/epitope_counterfactual_20261118`. Las consultas se omiten cuando se dispone de la caché ya guardada.

```bash
export PYTHONPATH="$PWD"
audit=results/epitope_counterfactual_20261118/reproduction
python "$audit/epitope_counterfactual.py"
python "$audit/epitope_retry_source.py"
python "$audit/epitope_uniprot_source.py"
python "$audit/epitope_counterfactual_impact.py" baseline
python "$audit/epitope_counterfactual_finalize.py"
```

La segunda etapa puede ejecutarse de forma independiente. La etapa final necesita las otras dos. Los archivos CSV son resultados de auditoría y no sustituyen a ninguna tabla de entrenamiento.

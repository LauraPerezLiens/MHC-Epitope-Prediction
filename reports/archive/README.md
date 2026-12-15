# Informes de auditoría conservados

Estos son los informes originales de las auditorías de datos, embeddings,
procedencia y fuentes IEDB. Sus directorios en `results/` se retiraron el
23 de noviembre de 2026 tras volcar los hallazgos en
[la auditoría consolidada](auditoria_consolidada.md), que es el documento a
leer primero. Lo que queda aquí es el detalle completo de cada una.

> **El 15 de diciembre de 2026 los 38 documentos sueltos se fundieron en cinco.**
> Cada informe conserva su texto íntegro como una sección numerada, con el nombre
> del fichero original anotado en el índice de cada documento. Lo que se buscaba
> era dejar de tener cuarenta ficheros de una página cada uno; no se reescribió
> ni se resumió ninguno.

| Documento | Qué reúne |
|---|---|
| [auditoria_consolidada.md](auditoria_consolidada.md) | **El diagnóstico. Se lee primero.** |
| [ETIQUETAS_Y_PARTICIONES.md](ETIQUETAS_Y_PARTICIONES.md) | 4 informes: contradicciones de etiqueta, etiqueta global, epítopos omitidos |
| [EMBEDDINGS_Y_REPRESENTACIONES.md](EMBEDDINGS_Y_REPRESENTACIONES.md) | 9 informes: procedencia de ProtT5 (fases 3A a 3A.4), redundancia exacta, casos de representación, sensibilidad a mutación |
| [IEDB_Y_COORDENADAS.md](IEDB_Y_COORDENADAS.md) | 8 informes: descarga y normalización, péptidos modificados, evidencia pendiente, coordenadas y contrafactual |
| [experiments/README.md](experiments/README.md) | 11 informes: preparación del aumento BLOSUM62 y líneas base de D1 |
| [code_audit/README.md](code_audit/README.md) | 6 informes: la auditoría de código sobre el commit `49c343b` |
| [NAP_CNB_repository_audit.md](NAP_CNB_repository_audit.md) | Auditoría del repositorio, sin fundir: ya era un documento único |

Los artefactos de datos que acompañaban a cada informe —los `.json`, `.csv` y
`.jsonl` que siguen en este directorio— no se tocaron.

Los directorios retirados contenían además artefactos de datos —CSV, Parquet,
JSONL y matrices— que sumaban 3,2 GB. **Esos datos no se conservaron.** Por eso
los enlaces internos de estos informes a ficheros vecinos de su directorio
original ya no resuelven.

> ⚠️ **Y desde el 27 de noviembre tampoco resuelven la mayoría de los enlaces a
> código y a `docs/`.** El commit `e7c2f2a` retiró 37 scripts de la cadena
> antigua, la sesión del 27 nov retiró tres más con sus tests, y la del 15 dic
> otros cinco; `docs/PIPELINE.md` y `docs/HISTORIAL.md` ya no existen —su
> contenido está en [`docs/archive/NAP_CNB_v2_retirado.md`](../../docs/archive/NAP_CNB_v2_retirado.md)—.
> **Los enlaces rotos se dejan como están a propósito:** reapuntarlos a otra cosa
> falsearía el informe, que describe el código que de verdad se auditó en su día.
> Para ver ese código, `git show <commit>:<ruta>`; los commits están en el
> historial y nada se perdió.

## Los hallazgos, en una línea cada uno

### Etiquetas y particiones

| Hallazgo | Dónde |
|---|---|
| El 93,53 % de las filas positivas tiene una secuencia que aparece como negativa en otro sitio; 3.494.284 secuencias con ambas etiquetas | [§1](ETIQUETAS_Y_PARTICIONES.md) · [resumen](data_contradictions_summary.json) |
| 99,70 % de los grupos en varias particiones, 87,38 % en las tres; ningún grupo exclusivo de VALIDATION o TEST | [group_split_check_summary.json](group_split_check_summary.json) |
| Construcción y verificación de la etiqueta global | [§2](ETIQUETAS_Y_PARTICIONES.md) |
| 596.063 filas con coincidencia de secuencia sin anotación positiva: ruido en la clase negativa | [§3 y §4](ETIQUETAS_Y_PARTICIONES.md) |

### Embeddings y representaciones

| Hallazgo | Dónde |
|---|---|
| **0 de 14.530.324 entradas ProtT5 reutilizables con procedencia verificada**; 1.819.032 SecondaryBERT sí | [§1](EMBEDDINGS_Y_REPRESENTACIONES.md) |
| 0 ejecuciones identificables y 0 configuraciones vinculadas por recibo; H2-D sin procedencia resuelta | [§2 a §4](EMBEDDINGS_Y_REPRESENTACIONES.md) |
| Propuesta de validación que motivó regenerar ProtT5 por completo | [§5](EMBEDDINGS_Y_REPRESENTACIONES.md) |
| De 1.203 secuencias repetidas, 1.203 con todos los ProtT5 idénticos | [§6 y §7](EMBEDDINGS_Y_REPRESENTACIONES.md) |
| 33 grupos con coincidencia exacta, diferencia máxima cero | [sampled_modalities_check_summary.json](sampled_modalities_check_summary.json) |
| Seis secuencias con representaciones distintas, caracterizadas | [§8](EMBEDDINGS_Y_REPRESENTACIONES.md) |
| Variantes BLOSUM62 a coseno mediano 0,9883 | [§9](EMBEDDINGS_Y_REPRESENTACIONES.md) |

### Fuentes IEDB y coordenadas

| Hallazgo | Dónde |
|---|---|
| 1.985.260 registros; la reproducción A coincide exactamente con las claves de los 948.344 eventos históricos | [§1](IEDB_Y_COORDENADAS.md) |
| El paginado antiguo no dañó los datos: 0 duplicadas, 1 fila perdida de 192.416 | [§2](IEDB_Y_COORDENADAS.md) · [json](iedb_verificacion_descarga_20261124.json) |
| 147.985 registros modificados y 81.679 esqueletos lineales; la normalización histórica descartaba la modificación | [§3](IEDB_Y_COORDENADAS.md) |
| 44.907 grupos pendientes; 253 sin esqueleto y 254 sin intervalo verificado | [§4](IEDB_Y_COORDENADAS.md) |
| Origen y fiabilidad de las coordenadas | [§5](IEDB_Y_COORDENADAS.md) |
| De 102.654 eventos, 102.420 con una única ocurrencia exacta | [§6](IEDB_Y_COORDENADAS.md) |
| 92.623 eventos recuperados (90,23 %); 10.031 sin resolver | [§7 y §8](IEDB_Y_COORDENADAS.md) |
| Piloto de reconstrucción v1 | [summary](iedb_rebuild_v1_pilot_summary.json) · [config](iedb_rebuild_v1_pilot_config.json) |

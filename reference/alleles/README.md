# Alelos del dataset y su pseudosecuencia

Material de la prioridad §0.5.3 de `CLAUDE.md`: meter el alelo en la entrada como
pseudosecuencia al estilo NetMHCpan.

## Ficheros

| | |
|---|---|
| `allele_inventory_20261130.csv/.json` | Censo de los 453 alelos del export limpio con su vigencia en IPD-IMGT/HLA 3.66.0 y una `decision` por alelo. **Generado ad hoc el 30 nov 2026, sin script versionado.** Dos de sus columnas tienen defectos conocidos, abajo. |
| **`pseudosequences_20261214/`** | Salida de `build_allele_pseudosequences.py` del 14 dic. **Es la tabla viva, y la que el entrenamiento referencia por su SHA-256 `fae896a9…`**: 458 alelos, 369 resueltos. |
| `own_derivations.csv` | Las 4 pseudosecuencias que ninguna tabla oficial trae, derivadas por nosotros, **cada una con su método, su fuente y su verificación**. El script las consulta DESPUÉS de las tablas oficiales, nunca en lugar de ellas. |
| `allele_rescue_20261201/` | La tabla del rescate por tipaje del donante: la procedencia de los **29.156** alelos que IEDB dejaba sin nombrar y que `finalize_allele_labels.py` hereda por su regla R2. |
| `study_resolution.csv` | La resolución curada por estudio, de donde salen **83.332** asignaciones. |

### Las cuatro versiones anteriores se borraron el 15 dic 2026

Decisión de Laura: conservar solo lo vivo. Eran 166 KB y **cuatro intentos de la
misma tabla**, todos del 1 y el 2 de diciembre. Lo único que condicionaba algo,
anotado aquí para que no haga falta el fichero:

| Versión | Cobertura | Qué le faltaba |
|---|---:|---|
| `archive/pseudosec_20261201/` | 196 de 453 alelos, 1.480.480 filas | **Clase II sin resolver** (210 alelos, 647.726 filas `pendiente_clase_II`) y los 46 serotipos todavía dentro |
| `archive/pseudosec_20261201_final/` | 196 de 355 | Clase II seguía pendiente (158 alelos); ya sobre el censo definitivo de 2.043.700 filas |
| `archive/pseudosec_20261201_ii/` | la primera **con clase II** | La tabla oficial de DTU entró esa tarde; fue «la tabla que hay que usar» hasta el 14 dic |
| `pseudosequences_20261202/` | 355 alelos | **Nada**: es un subconjunto exacto de la viva |

Lo comprobado antes de borrar la del 2 dic, que era la única con riesgo: sus
**355 alelos están todos** en la del 14 dic, **con la pseudosecuencia idéntica en
los 355**, y la viva añade **103 alelos más**. Las dos declaran las mismas
fuentes con los mismos SHA-256 (`4aa3a189…` clase I, `2d19ed7c…` clase II,
`5e3ca4f5…` derivadas propias); lo único que cambió entre ellas fueron **nombres
de ruta** (`oficial_dtu` → `official_dtu`, `derivadas_propias.csv` →
`own_derivations.csv`) y el script, que pasó de `data_download/` a `alleles/`.

### Defectos conocidos del inventario del 30 nov

Los dos los corrige el script del 1 dic, que no se fía de esas columnas:

1. **La columna `mutaciones` pierde mutaciones.** Para
   `HLA-B*27:05 D74Y D77N mutant` guarda solo `D77N`, y `D74Y` **también cae
   dentro de las 34 posiciones**. El script parsea del nombre del alelo.
2. **Dos alelos legítimos clasificados como serotipo**: `HLA-A*30:14L` [20
   filas] y `HLA-A*24:87` [1]. El primero por el sufijo de expresión `L`, el
   segundo porque la tabla lo lista con dos puntos (`HLA-A24:87`) y se buscaba
   solo la forma sin separador. Los dos están resueltos desde el 1 dic.

## Estado a 1 de diciembre de 2026 (tarde): 99,996 %

Sobre el censo definitivo `data/data_raw_full_20261201_clean_final`, **355 alelos
y 2.043.700 filas**. Los serotipos ya no aparecen aquí porque
`finalize_allele_labels.py` los retiró antes (ver más abajo).

| Estado | Alelos | Filas | % |
|---|---:|---:|---:|
| `tabla_clase_I` — lookup | 184 | 1.479.520 | 72,39 % |
| `tabla_clase_II` — lookup | 146 | 547.006 | 26,77 % |
| `derivada_propia` | 4 | 10.172 | 0,50 % |
| `mutante_desde_salvaje` | 15 | 6.929 | 0,34 % |
| **RESUELTO** | **349** | **2.043.627** | **99,996 %** |
| `sin_entrada_en_tabla` | 4 | 67 | 0,003 % |
| `mutante_incoherente` | 2 | 6 | 0,000 % |

Por familia, en filas resueltas:

| Familia | Clase | Alelos | Filas | Resuelto |
|---|---|---:|---:|---:|
| HLA-B | I | 99 | 653.881 | **100 %** |
| HLA-A | I | 59 | 559.636 | **100 %** |
| HLA-DR | II | 60 | 330.578 | 99,998 % |
| HLA-DP | II | 29 | 155.665 | **100 %** |
| HLA-C | I | 26 | 139.713 | **100 %** |
| H2-K | I | 6 | 87.563 | **100 %** |
| H2-D | I | 5 | 45.576 | **100 %** |
| HLA-DQ | II | 54 | 40.983 | **100 %** |
| H2-IA | II | 10 | 29.841 | 99,983 % |
| H2-IE | II | 5 | 224 | 72,32 % |
| H2-L | I | 2 | 40 | **100 %** |

### Clase II: no hubo que derivarla, estaba publicada

La decisión del 30 nov era derivar la pseudosecuencia de clase II con el criterio
de 4,0 Å, porque la tabla de NetMHCIIpan requería licencia académica de DTU. **El
1 dic se encontró que el material suplementario del artículo de NAR es de acceso
libre y la trae completa**, 5.639 moléculas. Procedencia, SHA-256 y certificación
en [`../pseudosequences/official_dtu_20261201/README.md`](../pseudosequences/official_dtu_20261201/README.md).

Las posiciones quedaron certificadas **por contenido**, igual que las 34 de clase
I contra P04439: las **15 α** extraídas de UniProt `P01903` reproducen los
`QEFFIASGAAVDAIM` que llevan las 5.625 entradas humanas (la DRA es
prácticamente monomórfica), y las **19 β** extraídas de `P01911` reproducen la
entrada `DRB1_1501` exacta — porque `P01911` **es `DRB1*15:01`**, no `*01:01`. El
mapeo β se corroboró además contra literatura independiente con el epítopo
compartido de la artritis en β70-71-74: `DRB1*04:01` da `QKA`, `*04:04` `QRA`,
`*04:02` `DEA` y `*15:01` `QAA`, los cuatro exactos.

### Los residuos `X` se aceptan

**1.682 de las 5.639 entradas oficiales de clase II llevan `X`**, un residuo que
DTU no determinó. Afecta a 22 de nuestros alelos, **32.100 filas, el 1,571 %**. No
es ruido: es **sistemático** — en todas las DQ es la misma posición (α53) y en
`H2-IAq`/`H2-IAu` son α9 y α11.

**Decisión de Laura, 1 dic: se aceptan, contadas en la columna `n_x`.** ProtT5
tiene `X` en su vocabulario (id 23), DTU las usa tal cual en su propio predictor,
y descartarlas quitaría 31.955 filas de HLA-DQ — justo la familia con el peor
ROC-AUC (0,6418 en §0.19.5) y la que este experimento pretende arreglar.

### Lo que no se puede resolver, y por qué

| | Filas | Motivo |
|---|---:|---|
| `H2-IEp`, `H2-IAr`, `H2-IAp`, `H2-IEr` | 67 | **No existe la secuencia.** UniProt revisada no tiene la A-P/A-R beta ni la E-P/E-R; solo la α de A-R (`P14436`). Ni DTU pudo con esos haplotipos: su tabla da `H-2-IAq` y `H-2-IAu` con `XX`. Último recurso sería IPD-MHC. |
| `DRA*01:01/DRB1*03:01 Q74R` y `DRA*01:02/...` | 6 | **No es falta de secuencia: la etiqueta no identifica la molécula.** Declara `Q` en β74 pero la tabla oficial tiene `R`, y el mapeo está corroborado, así que no puede ser salvaje→mutante sobre `DRB1*03:01`. Las dos lecturas dan pseudosecuencias distintas y emitir una sería inventarla. |

## DECIDIDO: los serotipos se descartan

**Decisión de Laura, 1 dic 2026.** Los 46 alelos de serotipo de clase I
—24.781 filas, **1,15 % del dataset y 1,65 % de clase I**— quedan fuera. No es
una pérdida grande de información y el motivo es de fondo, no de ficheros que
falten.

**Qué es un serotipo.** Antes de poder secuenciar, el HLA se tipaba enfrentando
linfocitos a paneles de antisueros. `HLA-A2` significa literalmente «reacciona
con el antisuero anti-A2»: es una **clase de reactividad de anticuerpo**,
definida por un epítopo compartido en la superficie, no por una secuencia. La
nomenclatura moderna conserva el eco — en `HLA-A*02:01` el primer campo es el
grupo de alelos y el segundo la proteína concreta — de modo que `HLA-A2` no es
un alelo impreciso: **es el nombre del grupo entero.**

**Por qué no se le puede dar una pseudosecuencia.** Porque los miembros del
grupo difieren justo en los residuos que importan. Medido sobre la tabla de
clase I, en identidad sobre las 34 posiciones:

| Serotipo | Filas | Alelos del grupo | Pseudosec. distintas | Identidad media | Peor par |
|---|---:|---:|---:|---:|---:|
| **HLA-B15** | 35 | **208** | **208** | 0,831 | **0,500** |
| HLA-A2 | 2.922 | 199 | 199 | 0,889 | 0,618 |
| HLA-B35 | 908 | 167 | 167 | 0,884 | 0,618 |
| HLA-B40 | 1.624 | 151 | 151 | 0,867 | 0,618 |
| HLA-B7 | 3.198 | 136 | 136 | 0,892 | 0,559 |
| HLA-A24 | 4.644 | 113 | 113 | 0,900 | 0,676 |
| HLA-B27 | 1.661 | 88 | 88 | 0,866 | 0,588 |

Ningún grupo repite pseudosecuencia ni una sola vez, y **dos miembros del mismo
«B15» pueden diferir en 17 de los 34 residuos que tocan el péptido.** Darle una
pseudosecuencia es elegir una de 208 y hacer como que sabemos cuál era, que es
**el mismo colapso familia→alelo que §0.4.1 señala como causa número uno del
techo de 0,68**, reintroducido a menor escala en el experimento diseñado para
eliminarlo.

**Y la correspondencia serotipo→grupo no es ni mecánica.** `HLA-B62`, `B60`,
`B61` y `B12` **no tienen ningún alelo con ese primer campo**: son nombres de
serología cuyo equivalente moderno está en otro grupo (B62 y B75–B77 son splits
de B15; B60 y B61 lo son de B40; B12 se dividió en B44 y B45). Una regla por
primer campo los mapearía a nada en silencio. Son 27 filas.

### La opción que se descarta explícitamente

Se podría asignar a cada serotipo **el alelo dominante de su grupo en nuestros
propios datos**. En algunos casos el argumento es sólido —`HLA-A29` ≡ `A*29:02`
con cuota 100 %, igual `A1`, `A25`, `A23`, `A31`, `B8`, `B37`, `B49`, `B50`,
`B53`— pero **se descarta, y por dos razones medidas**:

1. **Las filas de serotipo no son una muestra aleatoria del grupo.** Son
   precisamente las que nadie tipó a cuatro campos: estudios antiguos,
   serología. Que `A*02:01` sea el 85,6 % de las filas del grupo A\*02 describe
   la inmunopeptidómica reciente, no esos 2.922 pares.
2. **En los grupos grandes no hay dominante claro**: `HLA-B15` → `B*15:01` solo
   el 44,0 %, `B40` → `B*40:01` el 50,3 %, `B44` el 59,7 %, `B27` el 65,5 %,
   `A68` el 55,2 %, `A30` el 57,9 %, `A33` el 66,1 %. Ahí el proxy es una moneda
   al aire sobre un surco que cambia.

Si alguna vez se quiere medir, el camino es una opción explícita del script con
una columna que marque esas filas, nunca el comportamiento por omisión.

## Las 4 derivaciones propias

Todas en `own_derivations.csv`, con método y verificación fila a fila. Lo que
tienen en común: **ninguna se aceptó sin un control que la validara contra una
entrada oficial conocida.**

| Alelo | Filas | Cómo | Control |
|---|---:|---|---|
| `H2-IAg7` | 6.529 | α literal de `H-2-IAd` (el NOD expresa Aα^d); β derivada de `Q31135` (gen `H2-Ab1`, cepa NOD) con el mapa transferido por alineamiento contra `P01921` para salvar la deleción de 2 residuos del NOD | el método reproduce 19/19 el tramo β de `H-2-IAd` desde `P01921`; y sale **β56=H, β57=S**, la firma del NOD, que es lo que presupone el mutante `H2-IAg7 H56P, S57D` del propio dataset |
| `HLA-DPA1*01:03/DPB1*06:01` | 3.635 | **desempate, no derivación**: esa clave sale **dos veces en la tabla oficial** con pseudosecuencias distintas, que difieren en una sola posición (α31, `M` vs `Q`). Se extrajo α31 de la secuencia real de `DPA1*01:03` y se eligió la entrada coherente | las 15 α derivadas reproducen 15/15 el tramo α de la entrada **no** conflictiva `DPA10103-DPB10401`, y dan `M` |
| `HLA-DRB4*01:02` | 7 | β de la secuencia de IMGT/HLA `HLA00907` con las 19 posiciones; α constante de DR | el mismo procedimiento sobre `DRB4*01:01` y `*01:03`, que sí están en la tabla, reproduce sus entradas exactas |
| `H2-Dk` | 1 | las 34 posiciones de clase I desde `P14426`, con el mapa transferido por alineamiento contra `P01899` | el *offset* de clase I de ratón (señal 24) reproduce 34/34 `H-2-Db` desde `P01899`; identidad D-B/D-K 87,6 % |

### Tres trampas encontradas al derivar, anotadas para no repetirlas

1. **`P18468` está anotada en UniProt como «I-A beta chain» de cepa NOD, pero su
   gen es `H2-Eb1`**: es una cadena **I-E**, no I-A, y solo tiene 0,583 de
   identidad con la Aβ del NOD. Usarla habría dado una pseudosecuencia falsa que
   además no muestra la firma β57=S. Lo que la delató fue justo esa
   comprobación.
2. **La β de DP no se puede leer con un *offset* crudo**: la numeración de IMGT
   para `DPB1` lleva un indel respecto al marco de DRB, de modo que β9/11/13
   encajan con señal 29 y β26–90 con señal 27. Por eso la β de DP no se rederiva.
3. **Los péptidos señal no son el mismo número en todas partes**: DRA 25, DRB 29,
   DPA1 31, β de I-A de ratón 27, clase I de ratón 24, clase I humana 24. Cada
   uno se validó reproduciendo una entrada oficial antes de usarlo.

## Pendiente

- **Meter la pseudosecuencia en los datos.** Decidido el 1 dic: una fila por
  (ventana, alelo) en los positivos y **un alelo muestreado por señuelo**, en
  proporción a los positivos de ese alelo dentro de su familia y con semilla en
  el manifiesto. Son 59.325.879 filas y prevalencia 24,11 %. **Los embeddings no
  se multiplican**: el fragmento es el mismo y solo cambia el canal del alelo.
- **Filtrar las 73 filas sin pseudosecuencia** y propagarlo a la aumentación y a
  las particiones.

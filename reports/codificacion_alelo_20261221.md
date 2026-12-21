# Qué codificación de alelo conviene — las cinco, medidas con y sin holdout de alelo

**Fecha:** 21 de diciembre de 2026.
**Ejecuciones:** `results/alelo_prior_20261217` y `results/alelo_fuera_20261217`.
**Logs:** `logs/regimenes/alelo_prior_20261217.log` y `logs/regimenes/alelo_fuera_20261217.log`.

> **Por qué se corta en la época 2.** Las dos ejecuciones se lanzaron el 17 dic
> con `--epochs 4 --patience 2` y se pararon el 21 dic a las 09:10, en mitad de
> la época 3, por decisión de Laura. El motivo es que **el veredicto ya es
> estable**: de la época 1 a la 2 el mejor brazo gana +0,0047 de AP y la
> pseudosecuencia en el brazo de holdout *empeora* 0,045 de ROC-AUC, de modo que
> las dos épocas restantes (unas 41 h más, 26 h cada una) no iban a cambiar el
> orden. Las dos épocas completas están en `history.jsonl` con su desglose por
> familia, por especie y por alelo; **los números de este informe salen de ahí
> con un script, no transcritos a mano.** Los `best_*.pt` y `last_*.pt` de la
> época 2 están en disco.

---

## 1. Qué se comparaba

**Cinco codificaciones del alelo, entrenadas en la misma pasada** y por tanto
sobre los mismos lotes en el mismo orden, con la misma red
(512 → 256 → 128, ~13,27 M de parámetros) sobre ProtT5 por residuo de la
ventana de 25 aa:

| Modelo | Qué añade a la entrada | Dim. |
|---|---|---:|
| `mlp` | nada — la línea base sin alelo | 0 |
| `mlp_familia` | one-hot de las 11 familias | 11 |
| `mlp_onehot` | one-hot del alelo | 450 |
| `mlp_pseudo` | pseudosecuencia NetMHCpan de 34 aa, one-hot por posición | 714 |
| `mlp_prior` | **un solo número**: log-odds de la prevalencia del alelo en TRAIN, suavizado con 100 filas | 1 |

**Y dos particiones**, que son lo que de verdad distingue los dos brazos:

| Brazo | Partición | TRAIN | VALIDATION |
|---|---|---:|---|
| `alelo_prior` | por ventana (componente proteína–fragmento) | 85.447.372 filas, prev. 11,18 % | 5.397.445 filas, prev. 11,97 %, **450 alelos, todos vistos en TRAIN** |
| `alelo_fuera` | **alelos enteros retenidos** (`build_allele_holdout.py`) | 63.707.280 filas, prev. 11,09 %, 396 alelos | 1.493.187 filas, prev. 11,67 %, **26 alelos que TRAIN no ha visto nunca** |

Las dos tablas son **byte a byte idénticas en todo salvo `split.npy`**: la del
holdout enlaza simbólicamente cada fichero de la otra y solo sustituye la
partición y el manifiesto. La comparación entre los dos brazos es por tanto una
comparación de la partición y de nada más.

El holdout retiene también la ventana, no solo el alelo: una ventana presentada
por un alelo retenido habría estado en TRAIN bajo otro alelo, y la cifra
absoluta habría salido inflada.

---

## 2. El resultado, en VALIDATION al final de la época 2

### 2.1. Con el alelo visto en TRAIN (`alelo_prior`, n = 5.397.445, prev. 11,97 %)

| Codificación | ROC-AUC | AP | lift | P@1 % | MCC | Brier |
|---|---:|---:|---:|---:|---:|---:|
| **`mlp_prior` (1 dim)** | 0,7698 | **0,3352** | **2,799** | 0,5664 | **0,1557** | 0,0925 |
| **`mlp_onehot` (450 dim)** | **0,7699** | 0,3348 | 2,796 | 0,5634 | 0,1550 | 0,0925 |
| `mlp_pseudo` (714 dim) | 0,7643 | 0,3273 | 2,733 | 0,5544 | 0,1522 | 0,0931 |
| `mlp_familia` (11 dim) | 0,7510 | 0,2953 | 2,466 | 0,4802 | 0,0979 | 0,0952 |
| `mlp` (sin alelo) | 0,6702 | 0,2083 | 1,739 | 0,3388 | 0,0395 | 0,1014 |

### 2.2. Con el alelo retenido (`alelo_fuera`, n = 1.493.187, prev. 11,67 %)

| Codificación | ROC-AUC | AP | lift | P@1 % | MCC |
|---|---:|---:|---:|---:|---:|
| **`mlp_familia`** | **0,7473** | **0,2938** | **2,518** | 0,4746 | 0,0957 |
| `mlp_onehot` | 0,6770 | 0,2061 | 1,767 | 0,3262 | 0,0505 |
| `mlp_prior` | 0,6759 | 0,2049 | 1,756 | 0,3162 | 0,0437 |
| `mlp` (sin alelo) | 0,6724 | 0,2030 | 1,740 | 0,3256 | 0,0333 |
| **`mlp_pseudo`** | **0,6661** | 0,2145 | 1,838 | 0,3594 | 0,0719 |

---

## 3. Lo que dicen los dos juntos

### 3.1. El one-hot de 450 no codifica el surco: codifica la tasa base

`mlp_prior` iguala a `mlp_onehot` con **una dimensión frente a 450**
(0,3352 de AP frente a 0,3348; 0,7698 de ROC frente a 0,7699). Ese único número
es el log-odds de la prevalencia del alelo en TRAIN. Si 450 dimensiones no
superan a su propia tasa base, **lo que las 450 aprenden es la tasa base**, no
química de unión.

Es la confirmación directa, y con el control adecuado, de lo que el desglose por
alelo del 16 dic ya apuntaba.

### 3.2. Nada transfiere a un alelo nuevo salvo la familia, y la pseudosecuencia transfiere *en contra*

Con el alelo retenido, `onehot` y `prior` caen a la línea base sin alelo
(0,6770 y 0,6759 frente a 0,6724), que es **la consecuencia honesta de su
diseño**: el one-hot no tiene columna para un alelo que no vio, y el prior cae
al suavizado, es decir a la prevalencia global.

Lo que no estaba previsto es la pseudosecuencia. **Es la única codificación con
pretensión pan-específica —es el mecanismo entero de NetMHCpan— y queda por
debajo del modelo que no sabe nada del alelo** (0,6661 frente a 0,6724 de ROC).
Y no es que no aprenda: es que *desaprende*. De la época 1 a la 2, en el brazo
de holdout:

| | época 1 | época 2 | Δ |
|---|---:|---:|---:|
| `mlp_pseudo` ROC-AUC | 0,7109 | 0,6661 | **−0,0448** |
| `mlp_pseudo` AP | 0,2432 | 0,2145 | −0,0287 |

Mientras tanto, en el brazo con el alelo visto, la misma pseudosecuencia sube de
0,7640 a 0,7643. **Está sobreajustando a los 396 surcos de TRAIN**: cuanto mejor
los memoriza, peor interpola a los 26 retenidos. Con nuestros datos, los 34
residuos no funcionan como surco sino como identificador del alelo.

`mlp_familia` es la única que aguanta (0,7473), y la razón es trivial: las 11
familias están todas en TRAIN aunque el alelo no, de modo que su etiqueta sigue
siendo visible. No es transferencia, es que no se le ha retenido nada.

### 3.3. Dentro de un alelo, las cinco codificaciones dan lo mismo

Es el punto que decide cómo hay que leer todo lo anterior. Promediando el
ROC-AUC **dentro de cada alelo** (MACRO), en lugar de sobre todas las filas
juntas (GLOBAL):

| | `mlp` | `mlp_familia` | `mlp_onehot` | `mlp_pseudo` | `mlp_prior` |
|---|---:|---:|---:|---:|---:|
| **`alelo_prior`** MACRO (40 alelos) | 0,6790 | 0,6800 | 0,6799 | **0,6811** | 0,6803 |
| **`alelo_prior`** GLOBAL | 0,6702 | 0,7510 | **0,7699** | 0,7643 | 0,7698 |
| **`alelo_fuera`** MACRO (26 alelos) | 0,6557 | 0,6583 | **0,6606** | 0,6577 | 0,6581 |
| **`alelo_fuera`** GLOBAL | 0,6724 | **0,7473** | 0,6770 | 0,6661 | 0,6759 |

**El rango del MACRO es 0,002 en un brazo y 0,005 en el otro; el del GLOBAL es
0,100 y 0,075.** Es decir: casi toda la ganancia que el alelo en la entrada
aporta es **estratificación** —ordenar mejor unos alelos frente a otros según lo
que cada uno presenta de media— y **prácticamente nada es discriminación dentro
de un alelo**, que es lo que un predictor de presentación tiene que hacer.

> 🔴 **CORRECCIÓN DEL 21 DIC 2026, LA MISMA TARDE: esto NO es un resultado
> sobre la representación del alelo. Es una consecuencia forzosa de la
> arquitectura, y la conclusión de arriba está mal leída.**
>
> Los cuatro brazos de alelo concatenaban el alelo **después** del cuerpo, y
> una sola capa lineal sobre `[body(péptido), alelo]` da
>
>     logit(x, a) = W_b · body(x) + W_a · a + b
>
> Para un alelo fijo, `W_a · a` es una constante, de modo que para dos péptidos
> del mismo alelo
>
>     logit(x1, a) − logit(x2, a) = W_b · (body(x1) − body(x2))
>
> que no depende de `a`. **El orden de los péptidos dentro de un alelo es
> idéntico para los 458 alelos, por construcción.** Lo único que el alelo podía
> aprender era un desplazamiento por alelo —«este alelo presenta más»—, nunca
> cuáles. Y por eso los cuatro brazos son parametrizaciones distintas de esa
> misma constante: `mlp_prior`, con UNA dimensión, tiene exactamente la
> capacidad expresiva de `mlp_pseudo` sobre los alelos de TRAIN.
>
> Comprobado empíricamente además del álgebra: con fusión tardía la variación
> del orden dentro de un alelo entre alelos es **6·10⁻⁸** (ruido de coma
> flotante); con fusión temprana, **0,196**.
>
> **Qué sigue valiendo y qué no.** Las cifras de este informe son correctas y
> las comparaciones GLOBAL entre brazos siguen siendo válidas —todos vieron los
> mismos datos—. Lo que no vale es la lectura: el MACRO plano de 0,002 no dice
> que la pseudosecuencia no discrimine, dice que **esta arquitectura no puede
> discriminar dentro de un alelo**, le entre lo que le entre. La pregunta
> «¿sirve meter el alelo?» **no está respondida** por este informe y hay que
> rehacerla con `--fusion early`, que es el valor por omisión desde hoy.
>
> El hallazgo lo aportó una revisión externa del código; la verificación y la
> corrección son de esta sesión.

El desglose por familia lo enseña en tres escalones. En `alelo_prior`, con el
alelo visto:

| Familia | n | Prev. | `mlp` | `mlp_familia` | `mlp_onehot` | `mlp_pseudo` | `mlp_prior` |
|---|---:|---:|---:|---:|---:|---:|---:|
| HLA-A | 1.014.664 | 16,5 % | 0,7019 | 0,7032 | 0,7394 | 0,7311 | 0,7396 |
| HLA-B | 1.025.863 | 23,4 % | 0,6805 | 0,6792 | 0,7240 | 0,7127 | 0,7248 |
| HLA-C | 774.733 | 10,9 % | 0,7084 | 0,7100 | 0,7249 | 0,7226 | 0,7238 |
| HLA-DP | 425.345 | 5,9 % | 0,6480 | 0,6495 | 0,6840 | 0,6724 | 0,6833 |
| HLA-DQ | 181.244 | 5,9 % | 0,5780 | 0,5839 | 0,6211 | 0,6185 | 0,6218 |
| HLA-DR | 624.940 | 7,4 % | 0,6563 | 0,6585 | 0,6749 | 0,6750 | 0,6784 |
| H2-D | 488.488 | 4,5 % | 0,6407 | 0,6438 | 0,6443 | 0,6447 | 0,6434 |
| H2-K | 613.607 | 6,8 % | 0,6846 | 0,6862 | 0,7094 | 0,7096 | 0,7098 |
| H2-IA | 241.459 | 3,3 % | 0,6349 | 0,6327 | 0,6391 | 0,6401 | 0,6407 |

- **`mlp_familia` no aporta nada dentro de su propia familia** (+0,001 de media
  sobre `mlp`): sus 0,7510 globales son enteramente ordenar las 11 familias por
  prevalencia, que va del 3,3 % de H2-IA al 23,4 % de HLA-B.
- **`onehot` y `prior` sí aportan dentro de la familia** (+0,038 en HLA-A,
  +0,044 en HLA-B y en HLA-DQ, +0,036 en HLA-DP): ordenan los alelos *dentro* de
  ella. Pero eso sigue siendo estratificación, un escalón más abajo — el MACRO
  por alelo dice que al llegar al alelo concreto se acabó.
- **Donde no aportan es donde no hay alelos que estratificar**: H2-D (+0,004),
  que es casi todo H2-Db.

En el brazo de holdout, `mlp_familia` queda **igual que `mlp` dentro de cada
familia** (HLA-A 0,7247 frente a 0,7211; HLA-C 0,7289 frente a 0,7311) y aun así
le saca +0,075 globales. Es la demostración más limpia de que ese 0,7473 no es
capacidad predictiva: es orden entre familias.

### 3.4. El desglose por alelo del brazo de holdout, entero

Los 26 alelos retenidos, ROC-AUC dentro de cada uno:

| Alelo | n | Prev. | `mlp` | `mlp_familia` | `mlp_onehot` | `mlp_pseudo` | `mlp_prior` |
|---|---:|---:|---:|---:|---:|---:|---:|
| H2-Kk | 263.126 | 5,6 % | 0,6471 | 0,6510 | 0,6507 | 0,6496 | 0,6500 |
| HLA-A*01:01 | 147.251 | 24,4 % | 0,7205 | 0,7270 | 0,7313 | 0,7298 | 0,7288 |
| HLA-C*03:04 | 136.286 | 11,9 % | 0,7388 | 0,7350 | 0,7347 | 0,7345 | 0,7346 |
| H2-Dq | 101.795 | 4,2 % | 0,6774 | 0,6720 | 0,6693 | 0,6710 | 0,6719 |
| HLA-B*35:01 | 100.743 | 23,7 % | 0,6711 | 0,6747 | 0,6772 | 0,6755 | 0,6755 |
| HLA-DPA1*02:02/DPB1*05:01 | 95.684 | 6,3 % | 0,6367 | 0,6399 | 0,6402 | 0,6374 | 0,6400 |
| HLA-DQA1*02:01/DQB1*02:02 | 87.285 | 8,1 % | 0,5552 | 0,5666 | 0,5677 | 0,5675 | 0,5690 |
| HLA-DRB1*07:01 | 77.119 | 6,8 % | 0,6334 | 0,6388 | 0,6413 | 0,6375 | 0,6397 |
| HLA-C*06:02 | 72.976 | 13,1 % | 0,7200 | 0,7183 | 0,7196 | 0,7209 | 0,7195 |
| HLA-DPA1*02:01/DPB1*09:01 | 53.506 | 7,2 % | 0,6882 | 0,6887 | 0,6898 | 0,6878 | 0,6899 |
| HLA-A*23:01 | 49.058 | 15,7 % | 0,7687 | 0,7626 | 0,7691 | 0,7655 | 0,7704 |
| HLA-C*14:03 | 45.219 | 4,2 % | 0,7542 | 0,7554 | 0,7622 | 0,7580 | 0,7590 |
| HLA-B*18:01 | 45.033 | 26,5 % | 0,6738 | 0,6863 | 0,6876 | 0,6889 | 0,6852 |
| HLA-C*07:01 | 36.894 | 8,4 % | 0,7111 | 0,7126 | 0,7122 | 0,7122 | 0,7113 |
| HLA-DRB1*11:01 | 33.256 | 7,0 % | 0,6228 | 0,6310 | 0,6301 | 0,6302 | 0,6340 |
| HLA-A*30:01 | 29.744 | 13,0 % | 0,6473 | 0,6443 | 0,6388 | 0,6387 | 0,6388 |
| HLA-B*14:02 | 26.227 | 26,7 % | 0,6910 | 0,6943 | 0,6930 | 0,6946 | 0,6929 |
| HLA-A*36:01 | 23.213 | 6,0 % | 0,6882 | 0,6894 | 0,6976 | 0,6971 | 0,6993 |
| HLA-DRB3*01:01 | 18.598 | 6,7 % | 0,5916 | 0,6085 | 0,6114 | 0,6078 | 0,6122 |
| HLA-B*14:03 | 14.266 | 22,1 % | 0,6295 | 0,6283 | 0,6298 | 0,6300 | 0,6311 |
| HLA-B*41:01 | 11.880 | 19,5 % | 0,5131 | 0,5267 | 0,5272 | 0,5203 | 0,5280 |
| HLA-DRB1*14:54 | 8.684 | 2,7 % | 0,7114 | 0,6976 | 0,7096 | 0,6972 | 0,7005 |
| HLA-B*27:04 | 7.344 | 9,7 % | 0,7183 | 0,7100 | 0,7106 | 0,7150 | 0,7140 |
| H2-IAk | 3.665 | 4,0 % | 0,6010 | 0,6289 | 0,6259 | 0,6089 | 0,6158 |
| H2-IEd | 2.297 | 2,0 % | 0,5407 | 0,5277 | 0,5503 | 0,5347 | 0,5186 |
| H2-IAq | 2.038 | 1,2 % | 0,4961 | 0,4990 | 0,4974 | 0,4893 | 0,4806 |

Ningún alelo se separa de los demás por codificación: las cinco columnas van
juntas en los 26 casos, y el peor (H2-IAq, 0,48–0,50) está en el azar para las
cinco. **Si la pseudosecuencia interpolara surcos, aquí es donde tendría que
verse, y no se ve en ninguno.**

---

## 4. Qué codificación conviene

1. **Si el alelo siempre va a estar en TRAIN, la respuesta es `prior`: una
   dimensión.** Iguala al one-hot de 450 y a la pseudosecuencia de 714 con un
   número por alelo, y tiene la virtud de que **dice lo que es**. Un one-hot de
   450 invita a interpretarse como «la red aprende especificidad por alelo»; un
   log-odds de prevalencia no deja lugar a esa lectura.
2. **El one-hot de 450 es defendible como la opción operativa**, porque es lo
   que ya está entrenado y empata en todo. Pero sabiendo que su aportación es la
   tasa base, no el surco.
3. **La pseudosecuencia de 34 aa queda descartada con estos datos**: empata por
   debajo cuando el alelo se ha visto y es la *peor* de las cinco cuando no, por
   sobreajuste a los surcos de TRAIN. Esto **no refuta a NetMHCpan**; dice que
   nuestra formulación —ventana de 25 aa, etiqueta de presentación por
   contención, ProtT5 promediado por residuo y concatenación plana del alelo— no
   extrae del surco lo que él extrae. Una representación por bolsillo, o la
   codificación del par péptido-MHC por posición en lugar de concatenada
   (§0.7.1), siguen sin probarse y son lo que habría que probar antes de dar la
   vía por cerrada.
4. **La familia no se puede usar como respaldo para alelos nuevos**, aunque el
   brazo de holdout la ponga primera. Su 0,7473 es orden entre familias, y dentro
   de cada una no aporta nada sobre no saber el alelo.
5. **Y la conclusión incómoda, que es la que de verdad importa:** ninguna de las
   cinco mejora la discriminación *dentro* de un alelo, que es la tarea. El
   0,77 global del mejor brazo se apoya en un 0,68 por alelo más la
   estratificación. **Meter el alelo en la entrada no ha resuelto lo que §0.13.4
   esperaba que resolviera**, y la predicción de §0.19.5 —que si el alelo servía
   de algo, HLA-DQ sería donde se notara— se cumple solo en su parte
   estratificadora: HLA-DQ sube de 0,5780 a 0,6218 con el alelo visto, y se
   queda en 0,5677 con el alelo retenido.

---

## 5. Procedencia

| | `alelo_prior` | `alelo_fuera` |
|---|---|---|
| Tabla | `data/training_table_w25_coord_20261214_aug_ventana` | `data/training_table_w25_coord_20261214_aug_alelofuera` |
| Scaler | `data/scalers_w25_coord_20261214_aug/scaler_todas.npz` (σ media 0,1647) | el mismo |
| Commit | `8df5e84-sucio` | `8df5e84-sucio` |
| Régimen | `natural` | `natural` |
| Variantes BLOSUM | 1 de 25 por original, 25 grupos rotatorios | ídem |
| Épocas completas | 2 de 4 (parada en la 3) | 2 de 4 (parada en la 3) |
| Segundos por época | 107.790 | 106.643 |
| GPU | 1 | 0 |

- Pseudosecuencias: `reference/alleles/pseudosequences_20261214/allele_pseudosequences.parquet`,
  SHA-256 `fae896a9…`. 458 alelos en la tabla, **369 con pseudosecuencia** y
  322 surcos distintos — es decir, **47 alelos comparten surco con otro**, lo que
  por sí solo limita el techo de esa codificación.
- Partición del holdout: SHA-256 `c2234100…`, derivada de la de ventana
  (`7528ebdc…`) reteniendo 26 alelos en VALIDATION y 28 en TEST, `--frac 0.1`.
- **El MACRO por alelo no cubre todos los alelos**: el desglose se queda en los
  40 alelos con más filas en `alelo_prior` (3.564.606 de 5.397.445 filas, el
  66,0 %) y los 26 retenidos en `alelo_fuera` (los 1.493.187, el 100 %). La cola
  de alelos pequeños no entra en esa media, pero tampoco mueve el GLOBAL, y el
  brazo de holdout —donde la conclusión es la fuerte— sí está cubierto entero.
- La sonda de VALIDATION de los logs son 50.000 filas en RAM, con prevalencia
  11,94 % (`prior`) y 12,07 % (`fuera`); sirve para seguir la ejecución, **no
  para reportar**. Las cifras de este informe son la VALIDATION completa.
- **TEST no se ha puntuado en ninguno de los dos brazos**, y no debe puntuarse
  para elegir entre codificaciones: la elección está hecha en VALIDATION.

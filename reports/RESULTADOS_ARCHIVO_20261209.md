# Resultados archivados — matrices w21 y w25, y el brazo de alelo

> **Qué es este fichero y por qué existe.** El 9 de diciembre de 2026 Laura
> decidió borrar `results/` y `logs/` enteros, porque la cadena de datos se está
> rehaciendo sobre el almacén de embeddings consolidado y ninguna de estas
> ejecuciones se va a repetir tal cual. **Este informe es lo único que queda de
> ellas.** Está extraído de los 20 `resultado.json` con un
> script, no transcrito a mano.
>
> **Lo que se perdió al borrar, y conviene saberlo:** los pesos
> (`best_*.pt`, 1,2 GB), los `history.jsonl` con la métrica época a época, y los
> Parquet de predicciones de D1 que §0.5.2 declaraba como entrada del
> post-proceso BLOSUM62 en inferencia. **Las métricas están todas aquí; los
> modelos entrenados, no.** Y los datos de entrada de las dos matrices ya se
> habían borrado el 27 nov (§0.20.5 bis), de modo que **no son reproducibles**.
>
> **Los hashes de commit están reapuntados** a los que dejó vigentes el
> `filter-branch` del 27 nov: los JSON guardaban los viejos, que solo se
> resuelven por `refs/original`.

## 0. Cómo leer esto

Cuatro modelos por brazo, entrenados en la misma pasada y por tanto **sobre los
mismos lotes en el mismo orden**: `lr_residuo` y `mlp_residuo` sobre el vector
por residuo aplanado (`w × 1024`), y `lr_pooled` y `mlp_pooled` sobre el
promedio de las `w` posiciones, que es el control de *mean pooling*. La métrica
de selección fue siempre **la *average precision* de VALIDATION**, y la
evaluación va **a prevalencia natural**, nunca forzada a 50/50.

`lift` es AP dividido por la prevalencia. Es la cifra comparable entre
conjuntos de prevalencia distinta, y la única que permite ponerse al lado de
Wert2021 (15,9×).

---

## 1. Matriz w21 — TEST puntuado una sola vez

Los diez brazos corrieron del 25 nov 17:46 al 26 nov 04:32, todos con código 0.
**TEST se puntuó el 26 nov de 06:18 a 06:50 con los pesos ya elegidos en
VALIDATION, sin reentrenar.** n = 308.325, prevalencia 0,3044 en los brazos
limpios.

### 1.1. `mlp_residuo` — el mejor de los cuatro en todos los brazos

| Brazo | n | Prev. | ROC-AUC | AP | lift | accuracy | MCC |
|---|---:|---:|---:|---:|---:|---:|---:|
| `primsec_limpio` (ép. 2) | 308.325 | 0,3044 | **0,8301** | 0,6956 | 2,285 | 0,7879 | 0,4641 |
| `primary_limpio` (ép. 2) | 308.325 | 0,3044 | **0,8299** | 0,6944 | 2,281 | 0,7869 | 0,4613 |
| `primsec_limpio_5050` (ép. 3) | 308.325 | 0,3044 | **0,8291** | 0,6910 | 2,270 | 0,7739 | 0,4785 |
| `primary_limpio_5050` (ép. 3) | 308.325 | 0,3044 | **0,8285** | 0,6914 | 2,271 | 0,7770 | 0,4810 |
| `primsbert_limpio` (ép. 3) | 308.325 | 0,3044 | **0,8247** | 0,6873 | 2,258 | 0,7845 | 0,4543 |
| `primsec_contra` (ép. 3) | 332.538 | 0,3257 | **0,8186** | 0,6875 | 2,111 | 0,7685 | 0,4401 |
| `primary_contra` (ép. 3) | 332.538 | 0,3257 | **0,8185** | 0,6878 | 2,112 | 0,7700 | 0,4444 |
| `primsbert_contra` (ép. 3) | 332.538 | 0,3257 | **0,8149** | 0,6819 | 2,094 | 0,7678 | 0,4410 |
| `sbert_limpio` (ép. 2) | 308.325 | 0,3044 | **0,6223** | 0,4018 | 1,320 | 0,6965 | 0,0638 |
| `secondary_limpio` (ép. 2) | 308.325 | 0,3044 | **0,6220** | 0,4028 | 1,323 | 0,6968 | 0,0664 |

### 1.2. `lr_residuo`

| Brazo | n | Prev. | ROC-AUC | AP | lift | accuracy | MCC |
|---|---:|---:|---:|---:|---:|---:|---:|
| `primsec_limpio_5050` (ép. 9) | 308.325 | 0,3044 | **0,7802** | 0,6077 | 1,996 | 0,7113 | 0,3906 |
| `primary_limpio_5050` (ép. 1) | 308.325 | 0,3044 | **0,7787** | 0,6086 | 1,999 | 0,7048 | 0,3806 |
| `primsec_limpio` (ép. 3) | 308.325 | 0,3044 | **0,7780** | 0,6082 | 1,998 | 0,7503 | 0,3720 |
| `primary_limpio` (ép. 3) | 308.325 | 0,3044 | **0,7778** | 0,6078 | 1,997 | 0,7506 | 0,3727 |
| `primsbert_limpio` (ép. 4) | 308.325 | 0,3044 | **0,7750** | 0,6081 | 1,997 | 0,7489 | 0,3374 |
| `primsbert_contra` (ép. 6) | 332.538 | 0,3257 | **0,7666** | 0,6100 | 1,873 | 0,7015 | 0,3756 |
| `primsec_contra` (ép. 6) | 332.538 | 0,3257 | **0,7653** | 0,6034 | 1,853 | 0,7327 | 0,3483 |
| `primary_contra` (ép. 6) | 332.538 | 0,3257 | **0,7651** | 0,6031 | 1,852 | 0,7321 | 0,3470 |
| `secondary_limpio` (ép. 3) | 308.325 | 0,3044 | **0,6118** | 0,3899 | 1,281 | 0,6956 | 0,0407 |
| `sbert_limpio` (ép. 12) | 308.325 | 0,3044 | **0,6086** | 0,3870 | 1,271 | 0,6863 | 0,0922 |

### 1.3. `mlp_pooled` — control de mean pooling

| Brazo | n | Prev. | ROC-AUC | AP | lift | accuracy | MCC |
|---|---:|---:|---:|---:|---:|---:|---:|
| `primsec_limpio_5050` (ép. 7) | 308.325 | 0,3044 | **0,7534** | 0,5616 | 1,845 | 0,7104 | 0,3386 |
| `primary_limpio_5050` (ép. 7) | 308.325 | 0,3044 | **0,7529** | 0,5619 | 1,846 | 0,7083 | 0,3383 |
| `primsbert_limpio` (ép. 4) | 308.325 | 0,3044 | **0,7527** | 0,5570 | 1,830 | 0,7307 | 0,2876 |
| `primary_limpio` (ép. 3) | 308.325 | 0,3044 | **0,7512** | 0,5592 | 1,837 | 0,7324 | 0,2911 |
| `primsec_limpio` (ép. 3) | 308.325 | 0,3044 | **0,7505** | 0,5582 | 1,834 | 0,7328 | 0,2930 |
| `primsec_contra` (ép. 5) | 332.538 | 0,3257 | **0,7425** | 0,5662 | 1,738 | 0,7141 | 0,2758 |
| `primary_contra` (ép. 5) | 332.538 | 0,3257 | **0,7413** | 0,5643 | 1,732 | 0,7144 | 0,2786 |
| `primsbert_contra` (ép. 3) | 332.538 | 0,3257 | **0,7409** | 0,5654 | 1,736 | 0,7159 | 0,2898 |
| `sbert_limpio` (ép. 10) | 308.325 | 0,3044 | **0,6118** | 0,3892 | 1,279 | 0,6953 | 0,0470 |
| `secondary_limpio` (ép. 1) | 308.325 | 0,3044 | **0,5813** | 0,3558 | 1,169 | 0,6956 | 0,0000 |

### 1.4. `lr_pooled`

| Brazo | n | Prev. | ROC-AUC | AP | lift | accuracy | MCC |
|---|---:|---:|---:|---:|---:|---:|---:|
| `primsbert_limpio` (ép. 9) | 308.325 | 0,3044 | **0,7341** | 0,5372 | 1,765 | 0,7230 | 0,2838 |
| `primary_limpio_5050` (ép. 7) | 308.325 | 0,3044 | **0,7310** | 0,5310 | 1,744 | 0,6645 | 0,3081 |
| `primsec_limpio_5050` (ép. 7) | 308.325 | 0,3044 | **0,7310** | 0,5309 | 1,744 | 0,6648 | 0,3079 |
| `primsec_limpio` (ép. 2) | 308.325 | 0,3044 | **0,7309** | 0,5332 | 1,751 | 0,7238 | 0,2796 |
| `primary_limpio` (ép. 2) | 308.325 | 0,3044 | **0,7309** | 0,5332 | 1,751 | 0,7240 | 0,2815 |
| `primsbert_contra` (ép. 9) | 332.538 | 0,3257 | **0,7239** | 0,5443 | 1,671 | 0,7076 | 0,2659 |
| `primary_contra` (ép. 9) | 332.538 | 0,3257 | **0,7209** | 0,5401 | 1,658 | 0,7063 | 0,2652 |
| `primsec_contra` (ép. 9) | 332.538 | 0,3257 | **0,7209** | 0,5400 | 1,658 | 0,7064 | 0,2655 |
| `sbert_limpio` (ép. 10) | 308.325 | 0,3044 | **0,6104** | 0,3895 | 1,280 | 0,6958 | 0,0496 |
| `secondary_limpio` (ép. 6) | 308.325 | 0,3044 | **0,5748** | 0,3443 | 1,131 | 0,6956 | 0,0019 |

### 1.5. VALIDATION, para ver que TEST no cayó

| Brazo | n | Prev. | ROC-AUC | AP | lift | accuracy | MCC |
|---|---:|---:|---:|---:|---:|---:|---:|
| `primsec_limpio_5050` (ép. 3) | 307.982 | 0,3003 | **0,8318** | 0,6975 | 2,323 | 0,7793 | 0,4872 |
| `primsec_limpio` (ép. 2) | 307.982 | 0,3003 | **0,8316** | 0,6971 | 2,322 | 0,7907 | 0,4662 |
| `primary_limpio_5050` (ép. 3) | 307.982 | 0,3003 | **0,8314** | 0,6968 | 2,321 | 0,7807 | 0,4869 |
| `primary_limpio` (ép. 2) | 307.982 | 0,3003 | **0,8306** | 0,6939 | 2,311 | 0,7897 | 0,4629 |
| `primsbert_limpio` (ép. 3) | 307.982 | 0,3003 | **0,8280** | 0,6930 | 2,308 | 0,7885 | 0,4597 |
| `primary_contra` (ép. 3) | 333.661 | 0,3248 | **0,8194** | 0,6904 | 2,126 | 0,7727 | 0,4502 |
| `primsec_contra` (ép. 3) | 333.661 | 0,3248 | **0,8192** | 0,6906 | 2,126 | 0,7710 | 0,4455 |
| `primsbert_contra` (ép. 3) | 333.661 | 0,3248 | **0,8178** | 0,6874 | 2,116 | 0,7710 | 0,4478 |
| `secondary_limpio` (ép. 2) | 307.982 | 0,3003 | **0,6236** | 0,3973 | 1,323 | 0,7002 | 0,0615 |
| `sbert_limpio` (ép. 2) | 307.982 | 0,3003 | **0,6231** | 0,3969 | 1,322 | 0,7005 | 0,0637 |

En `primary_limpio` la diferencia entre VALIDATION y TEST es de **−0,0007 de
ROC-AUC**. La elección de época por AP de VALIDATION no se ajustó a su ruido, de
modo que el 0,83 es una estimación honesta de generalización.

### 1.6. Desglose del brazo de referencia (`w21_primary_limpio`, `mlp_residuo`, TEST)

| Familia | n | Prev. | ROC-AUC | AP | lift |
|---|---:|---:|---:|---:|---:|
| H2-L | 6 | 0,1667 | 1,0000 | 1,0000 | 6,000 |
| HLA-C | 39.085 | 0,2020 | 0,9023 | 0,7413 | 3,670 |
| HLA-B | 62.548 | 0,4445 | 0,8796 | 0,8492 | 1,911 |
| HLA-A | 56.183 | 0,3310 | 0,8773 | 0,7859 | 2,374 |
| HLA-DR | 45.097 | 0,4102 | 0,7831 | 0,7042 | 1,717 |
| H2-K | 31.309 | 0,1564 | 0,7826 | 0,4311 | 2,756 |
| HLA-DP | 26.715 | 0,3537 | 0,7707 | 0,6299 | 1,781 |
| H2-D | 22.972 | 0,0709 | 0,7570 | 0,2152 | 3,036 |
| H2-IA | 11.765 | 0,1222 | 0,7293 | 0,2963 | 2,424 |
| HLA-DQ | 12.373 | 0,2944 | 0,6418 | 0,4333 | 1,472 |
| H2-IE | 272 | 0,0625 | 0,5995 | 0,0803 | 1,284 |

| Especie | n | Prev. | ROC-AUC | AP | lift |
|---|---:|---:|---:|---:|---:|
| human | 242.001 | 0,3549 | 0,8393 | 0,7491 | 2,111 |
| mouse | 66.324 | 0,1203 | 0,7672 | 0,3424 | 2,845 |

> **HLA-C, HLA-B y HLA-A están por encima del 0,865 held-out de Wert2021 y NO
> debe citarse como «mejor que Wert2021»:** la tarea es otra, la unidad es otra
> (fragmento de 21 aa frente a 12-mer) y la prevalencia es otra (20–44 % frente
> a 2,64 %). En *lift* de AP la comparación sigue siendo desfavorable, **2,28×
> frente a 15,9×**.
>
> **HLA-DQ es el único por debajo de 0,70 con datos suficientes**, y hay una
> explicación estructural: en DQ ambas cadenas son polimórficas, así que la
> etiqueta agrupa combinaciones α/β con surcos incompatibles. Es la predicción
> más concreta a favor de meter el alelo en la entrada.

### 1.7. Las cuatro conclusiones, con su resta

| Comparación (TEST, `mlp_residuo`) | Δ ROC-AUC | Δ AP |
|---|---:|---:|
| **No promediar** (residuo − pooled, `primary_limpio`) | **+0,0787** | **+0,1352** |
| Estructura secundaria one-hot sobre ProtT5 (`primsec_limpio` − `primary_limpio`) | **+0,0002** | **+0,0012** |
| SecondaryBERT sobre ProtT5 (`primsbert_limpio` − `primary_limpio`) | **-0,0052** | **-0,0071** |
| SecondaryBERT solo − one-hot solo (16,128 features frente a 63) | **+0,0002** | **-0,0010** |
| Excluir contradicciones (`primary_limpio` − `primary_contra`) | **+0,0115** | **+0,0066** |
| Balanceo 50/50 (`primary_limpio_5050` − `primary_limpio`) | **-0,0015** | **-0,0029** |

**Lo que dicen.** No promediar es, con mucho, el factor dominante: el AP sube un
24 % relativo. La estructura secundaria no aporta nada, y la fila decisiva es la
tercera — SecondaryBERT con 16.128 features y el one-hot con 63 dan el mismo
número, de modo que **no es un problema de escala sino de contenido**: Q3 no
tiene información que ProtT5 no tenga ya. Excluir las contradicciones sí paga, y
el 50/50 no, porque a prevalencia 30 % el balanceo está fuera del régimen en el
que Wert2021 le atribuía +20 %.

### 1.8. Procedencia de los diez brazos

| Brazo | commit | features | contrad. | frac_pos | TRAIN | prev. TRAIN | SHA-256 del scaler |
|---|---|---|---|---|---:|---:|---|
| `w21_primary_contra` | `26b4532` | `primary` | incluidas | — | 2.666.904 | 0,3248 | `aa7eb07ddc58c580` |
| `w21_primary_limpio` | `bb7ad89` | `primary` | excluidas | — | 2.494.946 | 0,3043 | `532ae7fe4e53959c` |
| `w21_primary_limpio_5050` | `26b4532` | `primary` | excluidas | 0,5 | 2.494.946 | 0,3043 | `532ae7fe4e53959c` |
| `w21_primsbert_contra` | `26b4532` | `primary_sbert` | incluidas | — | 2.666.904 | 0,3248 | `aa7eb07ddc58c580` |
| `w21_primsbert_limpio` | `26b4532` | `primary_sbert` | excluidas | — | 2.494.946 | 0,3043 | `532ae7fe4e53959c` |
| `w21_primsec_contra` | `26b4532` | `primary_secondary` | incluidas | — | 2.666.904 | 0,3248 | `aa7eb07ddc58c580` |
| `w21_primsec_limpio` | `bb7ad89` | `primary_secondary` | excluidas | — | 2.494.946 | 0,3043 | `532ae7fe4e53959c` |
| `w21_primsec_limpio_5050` | `26b4532` | `primary_secondary` | excluidas | 0,5 | 2.494.946 | 0,3043 | `532ae7fe4e53959c` |
| `w21_sbert_limpio` | `26b4532` | `sbert` | excluidas | — | 2.494.946 | 0,3043 | `sin scaler` |
| `w21_secondary_limpio` | `26b4532` | `secondary` | excluidas | — | 2.494.946 | 0,3043 | `sin scaler` |

---

## 2. Matriz w25 — solo VALIDATION

Los diez brazos corrieron el 26 nov de 07:43 a 13:44, todos con código 0.
**TEST nunca se puntuó** (`test` vale `null` en los diez JSON), así que estas
cifras **no son comparables con el 0,8301 de TEST de w21**: las prevalencias son
0,3530 y 0,3044. Quedó pendiente y ya no se puede hacer, porque la cadena de
datos de w25 se va a rehacer.

### 2.1. `mlp_residuo`

| Brazo | n | Prev. | ROC-AUC | AP | lift | accuracy | MCC |
|---|---:|---:|---:|---:|---:|---:|---:|
| `primsec_limpio_5050` (ép. 2) | 274.681 | 0,3530 | **0,8289** | 0,7335 | 2,078 | 0,7545 | 0,4848 |
| `primary_limpio_5050` (ép. 2) | 274.681 | 0,3530 | **0,8288** | 0,7328 | 2,076 | 0,7564 | 0,4866 |
| `primsec_limpio` (ép. 2) | 274.681 | 0,3530 | **0,8284** | 0,7362 | 2,085 | 0,7717 | 0,4795 |
| `primary_limpio` (ép. 2) | 274.681 | 0,3530 | **0,8264** | 0,7331 | 2,076 | 0,7710 | 0,4805 |
| `primsbert_limpio` (ép. 3) | 274.681 | 0,3530 | **0,8247** | 0,7286 | 2,064 | 0,7679 | 0,4714 |
| `primary_contra` (ép. 2) | 296.163 | 0,3711 | **0,8174** | 0,7268 | 1,959 | 0,7541 | 0,4538 |
| `primsec_contra` (ép. 2) | 296.163 | 0,3711 | **0,8155** | 0,7243 | 1,952 | 0,7539 | 0,4534 |
| `primsbert_contra` (ép. 2) | 296.163 | 0,3711 | **0,8125** | 0,7226 | 1,947 | 0,7531 | 0,4549 |
| `secondary_limpio` (ép. 3) | 274.681 | 0,3530 | **0,6256** | 0,4560 | 1,292 | 0,6517 | 0,0944 |
| `sbert_limpio` (ép. 3) | 274.681 | 0,3530 | **0,6252** | 0,4562 | 1,292 | 0,6522 | 0,1021 |

### 2.2. `lr_residuo`

| Brazo | n | Prev. | ROC-AUC | AP | lift | accuracy | MCC |
|---|---:|---:|---:|---:|---:|---:|---:|
| `primsec_limpio_5050` (ép. 4) | 274.681 | 0,3530 | **0,7729** | 0,6519 | 1,846 | 0,6955 | 0,3848 |
| `primary_limpio_5050` (ép. 4) | 274.681 | 0,3530 | **0,7726** | 0,6516 | 1,846 | 0,6952 | 0,3844 |
| `primsbert_limpio` (ép. 2) | 274.681 | 0,3530 | **0,7703** | 0,6495 | 1,840 | 0,7264 | 0,3788 |
| `primsec_limpio` (ép. 7) | 274.681 | 0,3530 | **0,7686** | 0,6427 | 1,821 | 0,7233 | 0,3683 |
| `primary_limpio` (ép. 2) | 274.681 | 0,3530 | **0,7622** | 0,6390 | 1,810 | 0,7219 | 0,3690 |
| `primsec_contra` (ép. 2) | 296.163 | 0,3711 | **0,7531** | 0,6361 | 1,714 | 0,7082 | 0,3488 |
| `primary_contra` (ép. 2) | 296.163 | 0,3711 | **0,7529** | 0,6362 | 1,714 | 0,7083 | 0,3494 |
| `primsbert_contra` (ép. 7) | 296.163 | 0,3711 | **0,7508** | 0,6336 | 1,707 | 0,6756 | 0,3563 |
| `secondary_limpio` (ép. 11) | 274.681 | 0,3530 | **0,6139** | 0,4393 | 1,244 | 0,6486 | 0,0695 |
| `sbert_limpio` (ép. 3) | 274.681 | 0,3530 | **0,6115** | 0,4415 | 1,250 | 0,6464 | 0,0953 |

### 2.3. `mlp_pooled` y `lr_pooled` — control de mean pooling

| Brazo | n | Prev. | ROC-AUC | AP | lift | accuracy | MCC |
|---|---:|---:|---:|---:|---:|---:|---:|
| `primary_limpio_5050` (ép. 6) | 274.681 | 0,3530 | **0,7398** | 0,5957 | 1,687 | 0,6955 | 0,3290 |
| `primsec_limpio_5050` (ép. 7) | 274.681 | 0,3530 | **0,7379** | 0,5927 | 1,679 | 0,6921 | 0,3285 |
| `primsec_limpio` (ép. 5) | 274.681 | 0,3530 | **0,7371** | 0,5921 | 1,677 | 0,7015 | 0,2991 |
| `primary_limpio` (ép. 2) | 274.681 | 0,3530 | **0,7360** | 0,5927 | 1,679 | 0,7002 | 0,3072 |
| `primsbert_limpio` (ép. 2) | 274.681 | 0,3530 | **0,7343** | 0,5894 | 1,670 | 0,6990 | 0,3059 |
| `primsbert_contra` (ép. 4) | 296.163 | 0,3711 | **0,7263** | 0,5983 | 1,612 | 0,6842 | 0,2781 |
| `primary_contra` (ép. 4) | 296.163 | 0,3711 | **0,7262** | 0,5983 | 1,612 | 0,6832 | 0,2740 |
| `primsec_contra` (ép. 4) | 296.163 | 0,3711 | **0,7251** | 0,5984 | 1,613 | 0,6834 | 0,2743 |
| `sbert_limpio` (ép. 10) | 274.681 | 0,3530 | **0,6140** | 0,4429 | 1,255 | 0,6478 | 0,0401 |
| `secondary_limpio` (ép. 12) | 274.681 | 0,3530 | **0,5893** | 0,4138 | 1,172 | 0,6469 | -0,0019 |

| Brazo | n | Prev. | ROC-AUC | AP | lift | accuracy | MCC |
|---|---:|---:|---:|---:|---:|---:|---:|
| `primsbert_limpio` (ép. 8) | 274.681 | 0,3530 | **0,7252** | 0,5788 | 1,639 | 0,6933 | 0,2836 |
| `primsec_limpio` (ép. 8) | 274.681 | 0,3530 | **0,7232** | 0,5760 | 1,632 | 0,6916 | 0,2842 |
| `primsec_limpio_5050` (ép. 8) | 274.681 | 0,3530 | **0,7223** | 0,5740 | 1,626 | 0,6596 | 0,3060 |
| `primary_limpio_5050` (ép. 8) | 274.681 | 0,3530 | **0,7223** | 0,5740 | 1,626 | 0,6588 | 0,3060 |
| `primary_limpio` (ép. 3) | 274.681 | 0,3530 | **0,7192** | 0,5735 | 1,624 | 0,6897 | 0,2808 |
| `primsbert_contra` (ép. 8) | 296.163 | 0,3711 | **0,7145** | 0,5837 | 1,573 | 0,6772 | 0,2625 |
| `primsec_contra` (ép. 2) | 296.163 | 0,3711 | **0,7088** | 0,5778 | 1,557 | 0,6745 | 0,2759 |
| `primary_contra` (ép. 2) | 296.163 | 0,3711 | **0,7088** | 0,5777 | 1,557 | 0,6744 | 0,2751 |
| `sbert_limpio` (ép. 12) | 274.681 | 0,3530 | **0,6151** | 0,4425 | 1,253 | 0,6478 | 0,0852 |
| `secondary_limpio` (ép. 8) | 274.681 | 0,3530 | **0,5772** | 0,3925 | 1,112 | 0,6468 | 0,0003 |

### 2.4. Desglose de `w25_primary_limpio` (`mlp_residuo`, VALIDATION)

| Familia | n | Prev. | ROC-AUC | AP | lift |
|---|---:|---:|---:|---:|---:|
| HLA-C | 33.774 | 0,2384 | 0,8960 | 0,7635 | 3,202 |
| HLA-B | 56.819 | 0,5016 | 0,8753 | 0,8704 | 1,735 |
| HLA-A | 49.935 | 0,3813 | 0,8649 | 0,8017 | 2,102 |
| H2-L | 7 | 0,1429 | 0,8333 | 0,5000 | 3,500 |
| HLA-DR | 41.709 | 0,4711 | 0,7819 | 0,7596 | 1,613 |
| H2-K | 27.139 | 0,1826 | 0,7804 | 0,4678 | 2,562 |
| HLA-DP | 24.049 | 0,4083 | 0,7629 | 0,6848 | 1,677 |
| H2-IE | 238 | 0,0714 | 0,7533 | 0,1857 | 2,600 |
| H2-D | 19.682 | 0,0838 | 0,7456 | 0,2372 | 2,830 |
| HLA-DQ | 10.999 | 0,3372 | 0,7204 | 0,6015 | 1,784 |
| H2-IA | 10.330 | 0,1527 | 0,7200 | 0,3438 | 2,252 |

| Especie | n | Prev. | ROC-AUC | AP | lift |
|---|---:|---:|---:|---:|---:|
| human | 217.285 | 0,4085 | 0,8360 | 0,7848 | 1,921 |
| mouse | 57.396 | 0,1429 | 0,7616 | 0,3757 | 2,630 |

### 2.5. Las cuatro conclusiones se reproducen

| Comparación (VALIDATION, `mlp_residuo`) | Δ ROC-AUC | Δ AP |
|---|---:|---:|
| **No promediar** (residuo − pooled, `primary_limpio`) | **+0,0904** | **+0,1403** |
| Estructura secundaria one-hot (`primsec_limpio` − `primary_limpio`) | **+0,0020** | **+0,0031** |
| SecondaryBERT solo − one-hot solo (19,200 features frente a 75) | **-0,0004** | **+0,0002** |
| Excluir contradicciones | **+0,0090** | **+0,0062** |
| Balanceo 50/50 | **+0,0024** | **-0,0003** |

**Es la mejor noticia del lote:** las cuatro conclusiones de w21 se reproducen en
una ventana distinta. En particular **SecondaryBERT con 19.200 features empata
con el one-hot de 75**, con la ventaja numérica para el one-hot — octava
evidencia convergente contra la línea de estructura secundaria.

### 2.6. Procedencia de los diez brazos

| Brazo | commit | features | contrad. | frac_pos | TRAIN | prev. TRAIN | SHA-256 del scaler |
|---|---|---|---|---|---:|---:|---|
| `w25_primary_contra` | `9b640ef` | `primary` | incluidas | — | 2.368.063 | 0,3709 | `0168e55da8b32e95` |
| `w25_primary_limpio` | `26b4532` | `primary` | excluidas | — | 2.222.463 | 0,3543 | `493a99367ebc569d` |
| `w25_primary_limpio_5050` | `9b640ef` | `primary` | excluidas | 0,5 | 2.222.463 | 0,3543 | `493a99367ebc569d` |
| `w25_primsbert_contra` | `9b640ef` | `primary_sbert` | incluidas | — | 2.368.063 | 0,3709 | `0168e55da8b32e95` |
| `w25_primsbert_limpio` | `9b640ef` | `primary_sbert` | excluidas | — | 2.222.463 | 0,3543 | `493a99367ebc569d` |
| `w25_primsec_contra` | `9b640ef` | `primary_secondary` | incluidas | — | 2.368.063 | 0,3709 | `0168e55da8b32e95` |
| `w25_primsec_limpio` | `26b4532` | `primary_secondary` | excluidas | — | 2.222.463 | 0,3543 | `493a99367ebc569d` |
| `w25_primsec_limpio_5050` | `9b640ef` | `primary_secondary` | excluidas | 0,5 | 2.222.463 | 0,3543 | `493a99367ebc569d` |
| `w25_sbert_limpio` | `9b640ef` | `sbert` | excluidas | — | 2.222.463 | 0,3543 | `sin scaler` |
| `w25_secondary_limpio` | `9b640ef` | `secondary` | excluidas | — | 2.222.463 | 0,3543 | `sin scaler` |


---

## 3. El brazo del alelo (`w25_alelo_primary`, 8–9 dic 2026)

La primera ejecución con **la pseudosecuencia NetMHCpan de 34 aa del alelo en la entrada**, sobre la tabla de una fila por (ventana, alelo). Dos modelos: `mlp` sin pseudosecuencia y `mlp_pseudo` con ella, entrenados en la misma pasada y por tanto sobre los mismos lotes. **VALIDATION, n = 5.932.092, prevalencia 0,2411.** Tres épocas, 14,3 h en total; no se puntuó TEST.

| Época | Modelo | pérdida TRAIN | ROC-AUC | AP | lift | accuracy | MCC |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | `mlp` | 0,46668 | **0,6840** | 0,4000 | 1,659 | 0,7626 | 0,1397 |
| 1 | `mlp_pseudo` | 0,42244 | **0,7666** | 0,5076 | 2,105 | 0,7776 | 0,2597 |
| 2 | `mlp` | 0,45621 | **0,6920** | 0,4081 | 1,693 | 0,7624 | 0,1603 |
| 2 | `mlp_pseudo` | 0,41156 | **0,7709** | 0,5126 | 2,126 | 0,7789 | 0,2778 |
| 3 | `mlp` | 0,44799 | **0,6930** | 0,4088 | 1,696 | 0,7630 | 0,1496 |
| 3 | `mlp_pseudo` | 0,40322 | **0,7693** | 0,5137 | 2,131 | 0,7786 | 0,2721 |

**La pseudosecuencia suma +0.0763 de ROC-AUC y +0.1049 de AP** en la mejor época (3).

> 🔴 **Pero ese agregado engaña, y es el hallazgo que importa de esta ejecución:
> la pseudosecuencia estratifica, no discrimina.** Medida *dentro* de cada alelo
> —que es donde un modelo pan-específico tiene que demostrar que sirve— la
> ganancia se desploma a **+0,0011**. Lo que el +0,076 global recoge es sobre
> todo que el modelo aprende a separar alelos entre sí, no a decidir qué péptido
> presenta un alelo dado. **Y HLA-DQ, que §0.19.5 señalaba como el termómetro de
> esta hipótesis, no mejora**: era la predicción concreta y falla.
>
> El brazo de control que faltaba —**pseudosecuencia aleatoria por alelo**, que
> estratifica igual pero no lleva información de surco— no se llegó a correr.
> Es lo que separaría las dos explicaciones, y sigue pendiente.

### 3.1. Por familia, `mlp_pseudo`, mejor época

| Familia | n | Prev. | ROC-AUC | AP | lift |
|---|---:|---:|---:|---:|---:|
| H2-D | 488.533 | 0,1690 | 0,7831 | 0,3858 | 2,283 |
| H2-K | 632.731 | 0,2175 | 0,7768 | 0,4648 | 2,137 |
| HLA-A | 1.148.435 | 0,2895 | 0,7101 | 0,4986 | 1,722 |
| HLA-C | 835.190 | 0,1846 | 0,7022 | 0,3550 | 1,923 |
| HLA-B | 1.302.761 | 0,4394 | 0,6914 | 0,6210 | 1,413 |
| HLA-DR | 652.307 | 0,1239 | 0,6567 | 0,2283 | 1,842 |
| HLA-DP | 440.620 | 0,0989 | 0,6299 | 0,1538 | 1,555 |
| H2-IA | 240.687 | 0,0377 | 0,6102 | 0,0723 | 1,915 |
| H2-IE | 6.471 | 0,0173 | 0,5997 | 0,0399 | 2,304 |
| HLA-DQ | 184.127 | 0,0942 | 0,5655 | 0,1343 | 1,427 |
| H2-L | 230 | 0,0739 | 0,4195 | 0,0623 | 0,843 |

| Especie | n | Prev. | ROC-AUC | AP |
|---|---:|---:|---:|---:|
| human | 4.563.440 | 0,2631 | 0,7608 | 0,5315 |
| mouse | 1.368.652 | 0,1676 | 0,8007 | 0,4257 |

### 3.2. Los 20 alelos con más filas (de 40 con métrica)

| Alelo | n | Prev. | ROC-AUC | AP |
|---|---:|---:|---:|---:|
| `H2-Kb` | 477.054 | 0,2167 | 0,7984 | 0,4770 |
| `H2-Db` | 474.936 | 0,1689 | 0,7851 | 0,3877 |
| `HLA-A*02:01` | 296.433 | 0,3010 | 0,6973 | 0,4900 |
| `H2-IAb` | 165.756 | 0,0390 | 0,6050 | 0,0699 |
| `HLA-DRB1*12:01` | 127.648 | 0,1450 | 0,6623 | 0,2489 |
| `HLA-C*05:01` | 103.558 | 0,1845 | 0,6887 | 0,3379 |
| `HLA-C*12:02` | 101.518 | 0,1943 | 0,6628 | 0,3460 |
| `HLA-DRB1*01:01` | 100.283 | 0,1285 | 0,6771 | 0,2386 |
| `H2-Kd` | 93.093 | 0,2142 | 0,7243 | 0,4268 |
| `HLA-B*08:01` | 88.956 | 0,4516 | 0,7069 | 0,6329 |
| `HLA-B*07:02` | 85.517 | 0,4499 | 0,6377 | 0,5819 |
| `HLA-A*24:02` | 83.407 | 0,2927 | 0,7317 | 0,5353 |
| `HLA-B*15:02` | 77.356 | 0,4436 | 0,7260 | 0,6635 |
| `HLA-A*01:01` | 77.117 | 0,2840 | 0,7259 | 0,5141 |
| `HLA-A*03:01` | 73.301 | 0,3154 | 0,6888 | 0,5168 |
| `HLA-C*03:04` | 72.606 | 0,1868 | 0,7182 | 0,3628 |
| `H2-IAg7` | 68.426 | 0,0358 | 0,6184 | 0,0847 |
| `HLA-B*40:02` | 65.055 | 0,4373 | 0,6944 | 0,6146 |
| `HLA-DQA1*05:05/DQB1*03:01` | 63.360 | 0,1029 | 0,5595 | 0,1458 |
| `HLA-B*35:01` | 63.011 | 0,4389 | 0,7049 | 0,6431 |

---

## 4. Constancia de los logs

`logs/` eran 773 KB en 6 carpetas, borrados el 9 dic. Ninguno contenía una
métrica que no esté ya arriba o en `CLAUDE.md`: eran la salida de ejecución de
cada paso de la cadena. Queda aquí, de cada fichero, su línea de cierre, que es
lo que resumía el resultado del paso.

| Log | KB | Línea de cierre |
|---|---:|---|
| `20261124_iedb/download_full_20261124.log` | 21 | 2026-11-24 17:15:26,669 INFO: DONE |
| `20261124_iedb/peptide_table_20261124.log` | 2 | 2026-11-24 14:56:29,001 INFO: -> resumen en data/peptide_table_20261124/summary.json |
| `20261124_iedb/redownload_iedb_20261124.log` | 1 | 2026-11-24 12:45:34,615 INFO: GET mhc_export page=6 offset=6000 n=1000 |
| `20261127_pipeline/aug_centrado_repo_20261127.log` | 2 | 2026-11-27 11:56:35,408 INFO: DONE |
| `20261127_pipeline/aug_centrado_wert_20261127.log` | 2 | 2026-11-27 12:04:46,604 INFO: DONE |
| `20261127_pipeline/cola_aug_centrado.log` | 0 | COLA_CENTRADO_COMPLETA |
| `20261127_pipeline/download_full_20261126.log` | 21 | 2026-11-26 10:39:56,731 INFO: DONE |
| `20261127_pipeline/fetch_proteins_20261127.log` | 1 | DONE |
| `20261127_pipeline/fragments_centrado_20261127.log` | 2 | DONE |
| `20261127_pipeline/fragments_deslizante_20261127.log` | 6 | 2026-11-27 11:06:06,503 INFO: manifiesto: data/fragments_w25_deslizante_20261127/manifest.json |
| `20261127_pipeline/prevalencia_splits.log` | 1 | TOTAL    54,433,489          \|   8,507,498 positivas \|  15.63 % |
| `20261127_pipeline/slim_clean_20261127.log` | 47 | DONE |
| `20261127_pipeline/slim_clean_v2_20261127.log` | 33 | DONE |
| `20261127_pipeline/slim_clean_v3_20261127.log` | 37 | DONE |
| `20261127_pipeline/slim_emit_csv_20261127.log` | 5 | DONE |
| `20261127_pipeline/splits_centrado_20261127.log` | 1 | DONE |
| `20261127_pipeline/splits_deslizante_20261127.log` | 1 | DONE |
| `20261127_pipeline/unicos_20261127.log` | 0 | embeddings ProtT5 por residuo estimados: 99 GB |
| `20261127_pipeline/windows_w25_20261127.log` | 6 | 2026-11-27 10:31:49,711 INFO: manifiesto: data/windows_w25_20261127/manifest.json |
| `alelo/attach_alelo_20261202.log` | 1 | DONE |
| `alelo/cadena_alelo_20261208.log` | 12 | epoch 1 batch 500 \| 596 ex/s \| mlp 0.4826 mlp_pseudo 0.4410 |
| `alelo/cola_alelo_entrenar.log` | 2 | [12:36:07] COLA ALELO COMPLETA |
| `alelo/cola_alelo_train.log` | 1 | [12:50:09] ALLELE QUEUE COMPLETE |
| `alelo/consolidado_inventario_20261204.log` | 1 | por generar 4.39 TiB; salida final 16.10 TiB |
| `alelo/diag_alelo_20261208.log` | 1 | epoch 1 \| 600 batches \| 142 s \| TRAIN loss mlp 0.4792 mlp_pseudo 0.4371 |
| `alelo/entrenamiento_alelo_20261208.log` | 10 | epoch 4 batch 5,000 \| 2,940 ex/s \| mlp 0.4397 mlp_pseudo 0.3948 |
| `alelo/faltantes_shard0.log` | 133 | DONE |
| `alelo/faltantes_shard1.log` | 133 | DONE |
| `alelo/indice_embeddings_20261208.log` | 5 | DONE in 11.3 min \| localizadas 332,389,002/332,389,002 \| liberables 0.00 TiB |
| `alelo/merge_consolidacion_20261209.log` | 3 | chunk 000579 \| 11,600,000/332,389,002 \| 2,200 seq/s \| 654 files deleted \| 40.5 h left |
| `alelo/merge_ensayo2.log` | 0 | output: 332,389,002 sequences in 16,620 chunks of 20,000; writing from 5 to 24 |
| `alelo/vigilar_merge.out` | 0 | informe escrito en /data/nap/lperez_nn/logs/alelo/MERGE_TERMINADO.txt |
| `alelo/vigilar_merge.sh` | 2 | echo "informe escrito en $FIN" |
| `historico/embed_driver.log` | 0 | TODO_LISTO |
| `historico/fetch_parent_proteins_20261125.log` | 1 | DONE |
| `historico/mlp_stop_after_epoch2.log` | 1 | 2026-11-25T04:33:15Z detenido limpiamente |
| `historico/ss_predict_20261125.log` | 25 | 2026-11-25 15:41:13,868 INFO: Done secondary structure prediction -> data/_ss/secondary_struct_nuevas.csv |
| `w21/cola_w21.log` | 1 | COLA_W21_COMPLETA |
| `w21/cola_w21_e.log` | 0 | COLA_W21_E_COMPLETA |
| `w21/cola_w21_test.log` | 2 | [06:50:03] COLA w21 test COMPLETA |
| `w21/cola_w21_train.log` | 1 | [12:50:09] QUEUE w21 train COMPLETE |
| `w21/embed_w21_gpu0.log` | 4 | DONE |
| `w21/embed_w21_gpu1.log` | 4 | DONE |
| `w21/sbert_w21.log` | 2 | DONE |
| `w21/scaler_w21.log` | 4 | SCALERS_LISTOS |
| `w21/test_w21_primary_contra.log` | 2 | DONE |
| `w21/test_w21_primary_limpio.log` | 2 | DONE |
| `w21/test_w21_primary_limpio_5050.log` | 2 | DONE |
| `w21/test_w21_primsbert_contra.log` | 2 | DONE |
| `w21/test_w21_primsbert_limpio.log` | 3 | DONE |
| `w21/test_w21_primsec_contra.log` | 2 | DONE |
| `w21/test_w21_primsec_limpio.log` | 2 | DONE |
| `w21/test_w21_primsec_limpio_5050.log` | 2 | DONE |
| `w21/test_w21_sbert_limpio.log` | 3 | DONE |
| `w21/test_w21_secondary_limpio.log` | 2 | DONE |
| `w21/train_w21_primary_contra.log` | 12 | DONE |
| `w21/train_w21_primary_limpio.log` | 7 | DONE |
| `w21/train_w21_primary_limpio_5050.log` | 7 | DONE |
| `w21/train_w21_primsbert_contra.log` | 12 | DONE |
| `w21/train_w21_primsbert_limpio.log` | 12 | DONE |
| `w21/train_w21_primsec_contra.log` | 12 | DONE |
| `w21/train_w21_primsec_limpio.log` | 7 | DONE |
| `w21/train_w21_primsec_limpio_5050.log` | 8 | DONE |
| `w21/train_w21_sbert_limpio.log` | 13 | AttributeError: 'NoneType' object has no attribute 'open' |
| `w21/train_w21_secondary_limpio.log` | 10 | AttributeError: 'NoneType' object has no attribute 'open' |
| `w25/cola_w25_train_AE.log` | 1 | [09:18:16] COLA w25 entrenar COMPLETA |
| `w25/cola_w25_train_BCD.log` | 1 | [13:44:28] COLA w25 entrenar COMPLETA |
| `w25/embed_w25_gpu0.log` | 3 | DONE |
| `w25/embed_w25_gpu1.log` | 3 | DONE |
| `w25/sbert_w25.log` | 3 | DONE |
| `w25/scalers_w25.log` | 4 | ### SCALERS_W25_LISTOS 07:26:02 |
| `w25/train_w25_primary_contra.log` | 7 | DONE |
| `w25/train_w25_primary_limpio.log` | 6 | DONE |
| `w25/train_w25_primary_limpio_5050.log` | 8 | DONE |
| `w25/train_w25_primsbert_contra.log` | 10 | DONE |
| `w25/train_w25_primsbert_limpio.log` | 11 | DONE |
| `w25/train_w25_primsec_contra.log` | 7 | DONE |
| `w25/train_w25_primsec_limpio.log` | 10 | DONE |
| `w25/train_w25_primsec_limpio_5050.log` | 8 | DONE |
| `w25/train_w25_sbert_limpio.log` | 11 | DONE |
| `w25/train_w25_secondary_limpio.log` | 11 | DONE |

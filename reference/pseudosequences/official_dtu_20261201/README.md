# Pseudosecuencias oficiales de NetMHCpan y NetMHCIIpan

Descargadas el **1 de diciembre de 2026** del material suplementario del
artículo de NAR, que es de **acceso libre** y no requiere la licencia académica
del paquete del predictor:

```
https://services.healthtech.dtu.dk/suppl/immunology/NAR_NetMHCpan_NetMHCIIpan/
```

| Fichero | Origen | Contenido |
|---|---|---|
| `MHC_pseudo.dat` | `NetMHCpan_train.tar.gz` | **Clase I**, 11.361 entradas / 11.360 claves, 34 aa |
| `pseudosequence.2016.all.X.dat` | `NetMHCIIpan_train.tar.gz` | **Clase II**, 5.640 entradas / 5.639 claves, 34 aa (15 α + 19 β) |
| `allelelist.classI.txt`, `allelelist.classII.txt` | los mismos tar | qué moléculas expresa cada línea celular de los datos MA |

SHA-256 de cada fichero en `SHA256SUMS`. SHA-256 de los tar de origen, que **no
se conservan** (ver abajo):

```
06f2c9f20bb959238bf5d601fca0489a0ed3f17648b952f30640205afca8f9b4  NetMHCpan_train.tar.gz    (91.343.217 B)
f8eb24fb142d736329db686cedbe0f1f8f6c14998f5505a05bff33ba2cfcaf21  NetMHCIIpan_train.tar.gz  (389.377.547 B)
```

## ⚠️ Los datos de péptidos de esos tar NO se conservan, y no deben usarse

Los dos archivos traían además los `train_*`/`test_*` con los péptidos de
entrenamiento de NetMHCpan-4.1 y NetMHCIIpan-4.0. **Se borraron a propósito.**

§0.7.3 de `CLAUDE.md` advierte de que entrenar con los datos de NetMHCpan o
MHCflurry **contamina el benchmark contra esos mismos predictores**, que §0.5.7
fija como requisito para publicar. La tabla de pseudosecuencias es una
**codificación de referencia del surco de unión** y su uso es legítimo; los
péptidos no. Si alguna vez se quieren usar sus particiones como test externo,
tiene que ser una decisión declarada y documentada, no un `tar xzf`
descuidado — por eso no están aquí.

## Lo que esto certifica

**1. El origen de `../pseudosequences.netmhcpan.34aa.csv`, que §0.7.1 dejó
abierto el 24 nov.** Comparadas sus 13.008 entradas contra `MHC_pseudo.dat`:

| | |
|---|---:|
| **Idénticas** | **11.339** |
| **Discrepan** | **0** |
| Presentes solo en nuestro fichero | 1.669 |
| Presentes solo en el oficial | 32 |

**Cero discrepancias.** Nuestro fichero es un **superconjunto** del oficial de
2016 — trae 1.669 alelos más, coherente con proceder de una versión posterior de
NetMHCpan — y los 32 que le faltan son mayormente variantes de convenio de
nombre (`H-2-Qa1` frente a `H2-Qa1`) y BoLA. La deuda documental de §0.7.1 queda
cerrada: es la tabla de NetMHCpan, verificada carácter a carácter contra la
fuente.

**2. Que el conflicto de `HLA-B51:12` es un defecto de origen.** Esa clave
aparece dos veces con pseudosecuencias distintas **también en
`MHC_pseudo.dat`**. No es corrupción nuestra, y la decisión de retirarla del
lookup en lugar de quedarse con la última en silencio sigue siendo la correcta.

**3. Las posiciones de clase II, por contenido.** Ver
`../../alleles/README.md`: las 15 α extraídas de **P01903** reproducen los
`QEFFIASGAAVDAIM` que llevan las 5.625 entradas humanas (15/15), y las 19 β
extraídas de **P01911** reproducen la entrada `DRB1_1501` exacta (19/19).

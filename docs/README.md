# Documentación

| Dónde | Qué contiene |
|---|---|
| **`CLAUDE.md`** (raíz, fuera de git) | **El estado vigente del proyecto y las decisiones abiertas.** Tiene prioridad sobre todo lo demás cuando discrepen. |
| [**El índice de etapas**](../data_pipeline/scripts/README.md) | Cómo se construye el dataset, etapa por etapa, con los comandos. El detalle de cada script está en su propio docstring. |
| [**`results/RESULTADOS.md`**](../results/RESULTADOS.md) | Los números de los experimentos. |
| [`reports/audits/`](../reports/audits/README.md) | Los informes de auditoría del pipeline vigente. |
| [**`IEDB_COLUMNAS.md`**](IEDB_COLUMNAS.md) | Las 113 columnas de IEDB, una por una. **Referencia, no archivo**: de aquí salieron el rescate del alelo por tipaje, la circularidad de `tcell` y la decisión sobre los péptidos modificados. |
| [`archive/`](archive/) | Dos documentos: el pipeline retirado y la copia histórica de `CLAUDE.md`. |

## El flujo vigente

```mermaid
flowchart LR
    IEDB[IEDB mhc_export + UniProt] --> C[Export limpio: 3 filtros]
    C --> A[Alelo literal + pseudosecuencia 34 aa]
    A --> W[Ventanas de 25 aa, paso 1]
    W --> S[Q3 recortada de la proteina completa]
    S --> X[Marca de contradiccion]
    X --> P[Particion por componente conexa]
    P --> B[Aumento BLOSUM62, solo TRAIN]
    X --> E[ProtT5 por residuo, sin promediar]
    B --> E
    E --> N[Scaler ajustado solo con TRAIN]
    P --> N
    N --> H[Seleccion en VALIDATION, TEST puntuado una vez]
```

## Qué hay en `archive/`

**Dos ficheros, y no se pueden juntar.**

| Documento | Qué es |
|---|---|
| [`NAP_CNB_v2_retirado.md`](archive/NAP_CNB_v2_retirado.md) | **Todo el pipeline v2 en un solo documento**, en cinco partes: qué predecía y sus trampas (A), cómo se construía el dataset (B), los experimentos (C), la procedencia y el contrato D1/D2 en inglés (D), deuda técnica y cronología (E). |
| `CLAUDE_historico_completo.md` | La copia histórica de `CLAUDE.md`: el documento del 9 dic más el anexo con las 79 secciones podadas el 27 nov. **Fuera de git**, por su propia línea en `.gitignore`. |

> ⚠️ **Por qué la copia de `CLAUDE.md` NO se funde con el documento anterior.**
> `CLAUDE.md` figura en `.gitignore` desde el commit `835598c` y **nunca ha estado
> versionado**; `docs/`, en cambio, sí lo está. Meter sus 2.785 líneas dentro de
> un documento versionado lo publicaría, que es justo la decisión contraria a la
> que se tomó. Son dos cosas distintas con dos destinos distintos: una es
> documentación del repositorio, la otra es el respaldo de un documento
> deliberadamente no publicado.

### La refundición del 15 de diciembre

Los tres documentos del pipeline retirado —`PIPELINE.md`, `HISTORIAL.md` y
`data_and_models.md`, 536 líneas— pasaron a ser uno. Antes de eso ya eran una
refundición: trece documentos se habían fundido en esos tres el 24 de noviembre.
**Nada se resumió ni se tiró**; lo único que se hizo fue ordenarlos en partes,
renumerar los encabezados y declarar dónde dos de ellos dicen lo mismo sobre D1
—B.4 trae las cifras y D el contrato tal como se redactó—, porque en un archivo
la redundancia es preferible a decidir hoy cuál de las dos versiones era la
buena.

## Nota sobre esta documentación

El 24 de noviembre de 2026 se refundieron 14 documentos en tres; el 4 de
diciembre dos de esos tres pasaron a `archive/`, porque describían el pipeline
retirado; el 15 de diciembre los tres pasaron a ser **uno**, y el análisis de
columnas de IEDB salió del archivo a `docs/`, por ser referencia viva. De 14
documentos a **tres**: este índice, la referencia de columnas y el archivo.
Todos los originales **están en git**, recuperables con
`git show <commit>:docs/<fichero>.md`.

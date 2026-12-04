# Documentación

| Dónde | Qué contiene |
|---|---|
| **`CLAUDE.md`** (raíz, fuera de git) | **El estado vigente del proyecto y las decisiones abiertas.** Tiene prioridad sobre todo lo demás cuando discrepen. |
| [**El índice de etapas**](../data_pipeline/scripts/README.md) | Cómo se construye el dataset, etapa por etapa, con los comandos. El detalle de cada script está en su propio docstring. |
| [**`results/RESULTADOS.md`**](../results/RESULTADOS.md) | Los números de los experimentos. |
| [`reports/audits/`](../reports/audits/README.md) | Los informes de auditoría del pipeline vigente. |
| [`archive/`](archive/) | Documentos del pipeline retirado, conservados por procedencia. |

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

| Documento | Por qué está archivado |
|---|---|
| [`PIPELINE.md`](archive/PIPELINE.md) | El pipeline v2: `data_input_nn`, el módulo `nap_cnb_v2`, las vistas D1 y D2. Retirado; el módulo y los scripts que cita ya no existen. |
| [`data_and_models.md`](archive/data_and_models.md) | El contrato D1/D2 y el inventario de artefactos. **D1 está cerrado y D2 nunca se construyó.** |
| [`HISTORIAL.md`](archive/HISTORIAL.md) | Los experimentos históricos con sus cifras y sus límites. |
| [`ANALISIS_DATASETS.md`](archive/ANALISIS_DATASETS.md) | El análisis de los datasets históricos. |

## Nota sobre esta documentación

El 24 de noviembre de 2026 se refundieron 14 documentos en tres; el 4 de
diciembre dos de esos tres pasaron a `archive/`, porque describían el pipeline
retirado. Todos los originales **están en git**, recuperables con
`git show <commit>:docs/<fichero>.md`.

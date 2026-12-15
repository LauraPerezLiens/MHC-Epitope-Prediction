# Logs

**Policy, Laura's decision of 15 Dec 2026: only what is running stays here.** A
finished run leaves its numbers in its stage's `manifest.json`, in
`reports/audits/`, or — when it left them nowhere else — in the table below. 52
log files were deleted on 15 Dec after extracting what follows.

## What is running right now

| File | What it is |
|---|---|
| `ventanas/cadena6_scaler_y_entrenar_20261215.sh` | **The chain being executed.** Do not delete or edit it while it runs: bash keeps fd 255 open on it and re-reads it by offset, so touching the file breaks the chain at its next step. |
| `ventanas/cadena6_20261215.log` | Its output (fd 1 and 2 of pid 3872643). |
| `ventanas/scaler_exacto_20261215.log` | The scaler's own output, step 1 of three: scaler, comparison against the 2 Dec one, training. |

## What the deleted logs said, where it is not written down anywhere else

### The training of 15 Dec that was stopped, and its VALIDATION probe

Started 09:35, stopped at 10:02 with **no epoch finished**. It was standardised
with `data/scalers_w25_alelo_20261202/scaler.npz`, whose own audit
([`reports/audits/scaler_transfer_20261213.json`](../reports/audits/scaler_transfer_20261213.json))
says `reutilizable: false`. Laura's decision: stop and do it properly rather than
keep a run nobody can vouch for.

**But it ran long enough to leave the first comparison of the two heads**, on a
50,000-row probe of VALIDATION held in RAM (2.56 GB, 858 s to read):

| Epoch 1, batch | `mlp` AP | `mlp` ROC | `mlp_familia` AP | `mlp_familia` ROC |
|---|---:|---:|---:|---:|
| 100 | 0.1722 | 0.6247 | 0.1862 | 0.6435 |
| 200 | 0.1750 | 0.6262 | 0.2135 | 0.6775 |
| 300 | 0.1801 | 0.6344 | **0.2294** | **0.6898** |

**The family one-hot pulls ahead early and the gap widens**: +0.0140 AP at batch
100, +0.0493 at batch 300. Treat it as a smoke signal and not a result — 300
batches of epoch 1, with a scaler declared non-reusable, and a probe of 50,000
rows at 11.94 % prevalence against VALIDATION's 11.97 %. The run it is being
compared against is the one in `cadena6` now, same two MLPs, same body, same
batches; **the only thing that changes is the statistics that standardise the
input**. 13,273,857 parameters the plain one, 13,273,868 with the eleven family
columns.

Also from that log, because it is the first measurement of the variant budget:
with **1 variant of 25 per original and 25 rotating groups**, an epoch is
**85,447,372 rows** at 11.1756 % prevalence, not the 1,110,815,836 of the table.

### The serotype bug of 15 Dec, found twice in one hour

`allele_dataset.py --build-augmented` **aborted** at 08:01:

```
ABORTED: allele without pseudosequence in .../HLA-A/windows_alelo.parquet: 'HLA-A2'
```

and after the fix the selftest reported **5 failures over 20,000 rows**, all of
them serotypes — `HLA-A2`, `HLA-DR`, `HLA-A24`, `HLA-DR11`, `HLA-B7` — whose
pseudosequence came out as **34 X's instead of `None`**. The rev2 run gives
**0 failures over 20,000 rows**. Worth remembering because the two symptoms look
unrelated and have one cause: a serotype does not name a molecule, so it has no
groove, and 34 X's is not an answer to that — it is the absence of one, written
as if it were data.

### The scaler attempt of 14 Dec, abandoned and unusable

It ran 1.47 h and reached **chunk 1,800 of 16,620** — the first 11 % of an
alphabetically ordered store, so not a sample of anything — and it was fitted
against the **13 Dec table of 1,233,997,804 TRAIN rows**, not the 1,110,815,836
of today. Neither its checkpoint nor its verdict is usable, and that is why the
pass now running starts from zero. Its weight census, for the record:
1,233,997,804 rows over 329,397,670 sequences (99.10 % of the store), of which
47,461,454 originals over 12,709,890 sequences (3.82 %).

### The three stores are disjoint

Checked on 15 Dec before building the table: `embeddings_prott5_w25_coord_20261214`
(349,821 sequences) and `..._variantes` (39,156) are each **disjoint from the
16 T consolidated store** (332,389,002). Chained inventory: **332,777,979
sequences, 16,640 chunks**. It matters because the `pos` column addresses the
concatenation, so an overlap would mean two valid addresses for one sequence.

### The merge of the embedding stores, closed 12 Dec

**16,620 of 16,620 chunks, 332,389,002 sequences, 41,790 source files deleted as
it went, `DONE in 81.35 h`** at 1,110 seq/s. On finishing, `/data/nap` was at
59 % and the three source stores it consumed (780 G + 31 G + 4.4 T) were removed.

### Disk, measured, which is why the chain serialises everything

One chunk read is **2.00 s, about 512 MB/s — the raidz1 ceiling in ONE stream**;
accumulating it on a 3090 is 0.020 s. **Several concurrent streams collapse to
~32 MB/s.** Hence the rule the chain follows: nothing else reads `/data` while
the scaler runs, and the training starts only when it is done.

## Where the rest went

Everything else the deleted logs held is already written where it belongs, and
the log was a second copy: the windows audit of 14 Dec (53,513,390 rows, seven
checks at zero, verdict APTO) in
[`reports/audits/auditoria_fragmentos_20261214.json`](../reports/audits/auditoria_fragmentos_20261214.json);
the sequences missing from the store in
[`faltan_en_almacen_20261214.json`](../reports/audits/faltan_en_almacen_20261214.json)
and [`faltan_variantes_20261214.json`](../reports/audits/faltan_variantes_20261214.json);
the parent proteins, the pseudosequences, the windows, the allele expansion, the
partition and its by-fragment resolution, and the augmentation, each in its own
`manifest.json` under `data/` and `reference/`.

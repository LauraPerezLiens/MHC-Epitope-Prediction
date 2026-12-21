# Audit reports

Reports of the **current** pipeline, versioned. The authority on what each one
concluded is the report itself; this is only the index.

| Report | What it certifies |
|---|---|
| [`clean_final_validation_20261215.json`](clean_final_validation_20261215.json) | **The live export**, `data_raw_full_20261201_clean_final`, before fragments are built from it. Verdict **FIT**: 0 structural failures, 2,061,590 rows of which **1,879,233 usable (91.2 %)**, and **6,890 peptides (0.33 %) not locatable in their protein**, below the 2 % threshold. |
| [`clean_export_validation_20261127.json`](clean_export_validation_20261127.json) | The same check on `data_raw_full_20261126_clean`, **an export that no longer exists**. Verdict PASS: 0 structural failures, 0.36 % not locatable. Kept as the record of what was certified in November. |
| [`used_data_borrado_20261215.md`](used_data_borrado_20261215.md) | **Not a certificate but an obituary**: the four archives of `data/used_data/` deleted on 15 Dec, with their bytes and SHA-256. The data is not recoverable; this is the only record that it existed. |

Everything else here is the per-run manifest of a pipeline stage; those live
next to their data under `data/`, not in git.

The reports of the **retired** pipeline — the IEDB download verification, the
embedding audits, the D1 experiments and the consolidated audit — are in
[`../archive/`](../archive/README.md). Nothing references them any more, and
they are kept because §19 requires provenance to survive, not because they
describe anything current.

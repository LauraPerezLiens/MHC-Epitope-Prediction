# Audit reports

Reports of the **current** pipeline, versioned. The authority on what each one
concluded is the report itself; this is only the index.

| Report | What it certifies |
|---|---|
| [`clean_export_validation_20261127.json`](clean_export_validation_20261127.json) | The clean IEDB export, before fragments are built from it. Verdict **PASS**: zero structural failures, 0.36 % of peptides not locatable, and IEDB's coordinates wrong in 6.8 % of rows — which the pipeline is designed not to trust. |

Everything else here is the per-run manifest of a pipeline stage; those live
next to their data under `data/`, not in git.

The reports of the **retired** pipeline — the IEDB download verification, the
embedding audits, the D1 experiments and the consolidated audit — are in
[`../archive/`](../archive/README.md). Nothing references them any more, and
they are kept because §19 requires provenance to survive, not because they
describe anything current.

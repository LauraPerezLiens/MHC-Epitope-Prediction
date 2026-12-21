# Stage 5 — TRAIN / VALIDATION / TEST

| Script | What it does |
|---|---|
| [`build_splits.py`](build_splits.py) | Partition **from scratch**, by connected component of the protein–fragment graph. The only route to `--unit pmid`. |
| [`extend_splits.py`](extend_splits.py) | **Carry an existing partition over** and place only the rows that were not in it. This is what assigned the live split. |

**The unit of independence is the connected component, not the protein.**
Partitioning by `accession` stops one protein landing in two splits, but it does
**not** stop one fragment *sequence* doing so: 18,219 fragments come from more
than one protein. If one of those proteins goes to TRAIN and another to TEST,
the model meets in TEST a vector it has already memorised.

So two proteins are joined whenever they share any fragment sequence (union-find
over nodes `"p:"+accession` and `"f:"+fragmento`, with path compression) and the
whole component goes to a single split. That guarantees both things at once:
no protein and **no sequence** in two splits.

The greedy allocator walks the components from largest to smallest and assigns
each to the split **relatively emptiest in the families that component feeds**,
balancing on the `(familia, etiqueta)` pairs and not just on the family. Two
earlier versions are worth not repeating: balancing the global total only gave
an exact 80/10/10 but left HLA-DQ at 47.08 % prevalence in VALIDATION against
27.68 % in TRAIN; using the **absolute** distance to the target fixed prevalence
but broke the ratios to 66.75/16.22/17.03, because absolute distance rewards the
small bucket.

Result: **80/10/10 exact and prevalence identical to two decimals in all three
splits**, in both variants.

The script **aborts** if any fragment crosses with `--unit componente`: it is an
exit condition, not an informational check.

## `extend_splits.py`, and what it costs

The live partition was not built from scratch: it **inherited**. Of 53,513,390
rows, 53,347,300 (99.69 %) kept the assignment of the 2 Dec partition, 24,177
more were inherited through their protein or their fragment, and only 141,913
were placed by the same greedy -- which is about what `tcell` brings in.
`--previous` is mandatory, and 0 proteins came out with a split discrepant from
the one they already had.

> ⚠️ **The price, declared in its manifest: it is no longer a partition by
> component.** A fragment *sequence* still does not cross, but **neighbouring
> windows of the same protein, which share 24 of 25 residues, can land on
> different sides**. That is the cost of the by-fragment policy Laura fixed on
> 14 Dec. `build_splits.py --unit componente` is the complementary control, and
> it rebuilds from scratch.
>
> It also needed a **resolution pass after the file was written**: tiers 1 and 2
> inherit family by family, so one fragment could be placed in two splits through
> two different families. 32,630 fragments crossed and 37,189 rows were moved, by
> majority of the fragment's rows. **Every crossing measured was between
> families; none within a family and protein.** `--solo-resolver` runs that pass
> on its own.

> ⚠️ **The publication leakage neither of them covers, declared rather than
> fixed:** **11,193 of 108,320 `pmid` cross splits** in the partition the live
> one descends from. One immunopeptidomics study contributes tens of thousands of
> fragments with the same cell type, the same antibody and the same preparation
> bias, and partitioning by protein does not stop the model learning a
> laboratory's technical fingerprint. **`--unit pmid` gives the complementary
> control** and is still a pending arm -- the one that could most plausibly bring
> the figures down.

# Stage 5 — TRAIN / VALIDATION / TEST

| Script | What it does |
|---|---|
| [`build_splits.py`](build_splits.py) | Partition by connected component of the protein–fragment graph. |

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

> ⚠️ **The publication leakage it does NOT cover, declared rather than fixed:**
> 370 of 1,146 `pmid` cross splits in w21 and 384 of 1,151 in w25. One
> immunopeptidomics study contributes tens of thousands of fragments with the
> same cell type, the same antibody and the same preparation bias, and
> partitioning by protein does not stop the model learning a laboratory's
> technical fingerprint. **`--unit pmid` gives the complementary control** and is
> still a pending arm.

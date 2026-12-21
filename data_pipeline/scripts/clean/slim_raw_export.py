#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
slim_raw_export.py — Column projection over IEDB's raw CSVs.

Note on naming: the block names of the column groups, the statistics keys and
the manifest keys stay in Spanish, because they name the manifests already
written to disk.

WHAT IT DOES: TWO MODES, AND THEY DO DIFFERENT THINGS
-----------------------------------------------------
`--columns full` is an INVENTORY. `--columns core` (the default) is the WORKING
DATASET. Do not confuse them: only the second removes rows.

  * `--columns full`  -> 75 columns in `mhc`, 126 in `tcell`. A projection of
    columns and NOTHING ELSE: it removes not a single row (it verifies this and
    aborts if the count changes) and applies no scientific criterion. It only
    drops columns with no information: constant by the query's construction,
    empty in every family, or IRI duplicates of a readable column that is kept.

  * `--columns core`  -> 12 columns in `mhc`, 22 in `tcell`, and THREE ROW
    FILTERS, the SAME in both exports (Laura's decision of 27 Nov 2026, which
    REPLACES the five of 25 Nov recorded in CLAUDE.md 0.6.7 sexies):

      1. `epitope__object_type == "Linear peptide"`. It removes no row —the
         query already filters it at source— and stands as an ASSERTION: if
         something else appeared, the download is not the one we believe.
      2. `assay__qualitative_measurement` starts with "Positive".
      3. `epitope__species` is the one proper to the tree's branch: `Homo
         sapiens` in the human families, `Mus musculus` in the murine ones.

    `assay__method` is NOT filtered: every assay type is kept.

WITHDRAWN FROM THE CORE ON 27 NOV, AND WHY IT MATTERS TO KNOW
-------------------------------------------------------------
Five filters that `core` applied until 27 Nov stop being applied, and become
explicit options (`--drop-modified`, `--only-canonical`, `--require-accession`,
`--drop-mutant-alleles`, `--require-complete`). The new criterion is that this
output be a faithful inventory of what IEDB measures, and that each step
downstream apply its own. Consequences NOT to forget when reading the resulting
table:

  * Rows WITHOUT a parent-protein accession get in (503,288 in the 24 Nov
    download, of them 445,756 from HLA-DR). They cannot be turned into a window:
    the window step needs the accession again and will discard them there.
  * Peptides with a chemical modification get in (188,412 rows). That is why
    `epitope__modifications` is now KEPT in `mhc` —before it was used to filter
    and thrown away—: without it, an oxidised peptide would be
    indistinguishable from the unmodified one.
  * `epitope__name` with letters outside the 20 canonical ones get in (43 rows)
    and laboratory mutant alleles (6,930 rows, 0.35 %).
  * `require_complete` stops being applied, so there are empty cells. It was
    also incompatible with `tcell`: there it took 100 % of the surviving rows,
    because `epitope__modifications` is empty by construction after filter 1 and
    `reference__submission_id` is the alternative to the `pmid` and the two are
    never both there.

What `core` does NOT decide, on purpose, because they are CLAUDE.md 0.6.8.3's
open decisions: `assay_antigen__epitope_relation`,
`mhc_restriction__evidence_code` and the assay type. The columns to take them
are kept or are in `full`.

The list of columns kept is CURATED AND FIXED; it is not derived from the fill
rate of any one file. The reason: a column empty in H2-K may be filled in HLA-A
or in class II. Deciding per file would produce different schemas per family and
make concatenating them impossible.

The inclusion criterion is deliberately generous: "it may be of interest in the
future" is enough to keep a column. Slimming from 113 to ~50 columns already
reduces the volume by an order of magnitude; squeezing further is not worth the
risk of throwing away something that later has to be downloaded again.

PROVENANCE
----------
It writes a `manifest_slim.json` with, per file: input and output rows, the
columns kept with their fill rate and cardinality, the columns dropped with the
reason, SHA-256 and bytes of input and output, and the git commit.

USAGE
-----
    P=/home/nap/miniconda3/envs/nap_env/bin/python

    # the working dataset (the usual thing): the 3 filters, mhc and tcell
    $P -u data_pipeline/scripts/clean/slim_raw_export.py \
        --raw data/data_raw_full_YYYYMMDD \
        --out data/data_raw_full_YYYYMMDD_clean \
        --columns core --kind ambos --census

    # with the filters withdrawn from the core, if they are wanted back:
    $P -u ... --columns core --drop-modified --only-canonical \
        --require-accession --drop-mutant-alleles

    # the full inventory, without filtering rows
    $P -u ... --columns full --out DIR_slim --audit-dropped

    # a single family, and in CSV instead of Parquet:
    $P -u ... --only mouse/mhc-I/H2-K --format csv
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------- #
# Columns kept from `mhc_export`.
#
# Each block carries the reason it is kept. The fill rates quoted are from H2-K
# (94,689 rows) and are indicative: the decision is conceptual, not
# statistical.
# --------------------------------------------------------------------------- #
KEEP_MHC: dict[str, list[str]] = {
    # Keys. `assay_id` is unique and is the provenance and deduplication key;
    # `epitope__epitope_iri` is the epitope's stable id, a better join key than
    # the sequence (two different epitopes may share a sequence).
    "claves": [
        "assay_id",
        "epitope__epitope_iri",
    ],
    # The peptide. `modifications` marks 8.6 % of rows (oxidation 7,542,
    # cysteinylation 413): a modified peptide is not the same chemical object
    # and it must be possible to exclude it or treat it separately.
    "peptido": [
        "epitope__name",
        "epitope__reference_name",
        "epitope__modifications",
        "epitope__modified_residues",
        "epitope__comments",
    ],
    # Parent protein and coordinates. `molecule_parent_iri` carries the UniProt
    # accession, which is what allows the FASTA to be downloaded;
    # `molecule_parent` is only the name and is no use for that. The three
    # (parent + start + end) are present together in 98.22 % of the rows: it is
    # the requirement for reconstructing windows and for generating decoys from
    # the same proteome.
    "proteina_madre": [
        "epitope__molecule_parent",
        "epitope__molecule_parent_iri",
        "epitope__source_molecule",
        "epitope__source_molecule_iri",
        "epitope__starting_position",
        "epitope__ending_position",
    ],
    # The epitope's origin. BOTH are kept: `species` is the aggregated taxon
    # (122 values) and is what has to be used for `source_is_self`, because it
    # groups the strains; `source_organism` is the strain (231 values) and is
    # what is needed to break pathogens down.
    "origen": [
        "epitope__source_organism",
        "epitope__species",
    ],
    # The literal allele and HOW it was attributed. The evidence code is
    # mandatory in order to exclude circular rows (an allele assigned by a
    # predictor) and to separate direct attribution from attribution through the
    # elution antibody.
    "alelo": [
        "mhc_restriction__name",
        "mhc_restriction__evidence_code",
    ],
    # The assay. `response_measured` discriminates better than `method`: it
    # separates `ligand presentation` (87,681) from `dissociation constant KD
    # (~IC50)` (3,015) in 11 values, against `method`'s 21. Both are kept. The
    # quantitative measurement CANNOT be used without `units` (of 4,776 values
    # only 4,321 are nM; the rest angstroms, minutes, degrees) nor without
    # `measurement_inequality` (385 of the nM ones are `>`, censored).
    "ensayo": [
        "assay__method",
        "assay__response_measured",
        "assay__qualitative_measurement",
        "assay__quantitative_measurement",
        "assay__units",
        "assay__measurement_inequality",
        "assay__comments",
        # Empty in H2-K but filled in 3.36 % of the whole (100,289 rows): they
        # allow a graded label and the detection of a "Positive" out of 1/10
        # subjects.
        "assay__number_of_subjects_responded",
        "assay__number_of_subjects_tested",
        "assay__response_frequency_",
    ],
    # Experimental context. This is the technical bias: a single study
    # contributes a whole cell type (hepatocyte 29,979, splenocyte 20,979). A
    # candidate for an additional leakage axis, along with the pmid.
    # `geolocation` is empty in H2-K but filled in 49,300 rows, and the host's
    # geography matters in human: HLA allele frequencies are population-level.
    "contexto": [
        "host__name",
        "host__age",
        "host__sex",
        "host__geolocation",
        "host__mhc_types_present",
        "antigen_presenting_cell__name",
        "antigen_presenting_cell__source_tissue",
        "antigen_presenting_cell__culture_condition",
        "antigen_processing__comments",
        "in_vivo_process__process_type",
        "in_vivo_process__disease",
        "in_vivo_process__disease_stage",
    ],
    # Publication. `pmid` is the leakage axis the partition by protein does not
    # cover (89 distinct pmids for H2-K's 87,593 rows). `authors` is kept even
    # though `pmid` already identifies the study: to measure leakage by
    # LABORATORY (one group publishes several papers with the same protocol and
    # preparation bias) the author is more informative than the pmid. `date`
    # enables a temporal split, a leakage control that was not contemplated.
    "publicacion": [
        "reference__pmid",
        "reference__date",
        "reference__type",
        "reference__journal",
        "reference__title",
        "reference__authors",
        "reference__submission_id",
        "assay__location_of_assay_data_in_reference",
    ],
    # The related object. Only 1.06 % of the rows in H2-K, but it is exactly
    # what interests the neoantigen line: `in-frame neo-epitope` (210) and
    # `analog` (777). Cheap to keep and expensive to download again.
    "objeto_relacionado": [
        "related_object__name",
        "related_object__epitope_relation",
        "related_object__object_type",
        "related_object__molecule_parent",
        "related_object__molecule_parent_iri",
        "related_object__source_molecule",
        "related_object__source_molecule_iri",
        "related_object__source_organism",
        "related_object__species",
        "related_object__synonyms",
        "related_object__starting_position",
        "related_object__ending_position",
    ],
    # The antigen administered in vivo or in vitro. Residual fill (0.29 % and
    # 0.67 %) and of little relevance in an elution assay, where the peptide was
    # eluted from the MHC and not administered. The block's core is kept for
    # symmetry with `tcell_export`, where it IS central.
    "antigeno_administrado": [
        "in_vivo_antigen__name",
        "in_vivo_antigen__object_type",
        "in_vivo_antigen__epitope_relation",
        "in_vivo_antigen__source_organism",
        "in_vivo_antigen__species",
        "in_vivo_antigen__route",
        "in_vivo_antigen__dose_schedule",
        "in_vivo_antigen__reference_name",
        "in_vitro_process__process_type",
        "in_vitro_process__name",
        "in_vitro_process__object_type",
        "in_vitro_process__epitope_relation",
        "in_vitro_process__source_organism",
        "in_vitro_process__species",
        "in_vitro_process__reference_name",
    ],
    # The complex's crystallographic structure, when it exists (0.11 %). Useful
    # for any future work on the binding groove.
    "estructura": [
        "assay__pdb_id",
    ],
}

# --------------------------------------------------------------------------- #
# Columns kept from `tcell_export`.
#
# A different vocabulary from `mhc_export`'s: here IMMUNOGENICITY is measured
# (ELISPOT, ICS, cytotoxicity), not presentation nor affinity.
# --------------------------------------------------------------------------- #
KEEP_TCELL: dict[str, list[str]] = {
    "claves": [
        "assay_id",
        "epitope__iedb_iri",
    ],
    "peptido": [
        "epitope__name",
        "epitope__reference_name",
        "epitope__modifications",
        "epitope__modified_residues",
        "epitope__epitope_comments",
    ],
    "proteina_madre": [
        "epitope__molecule_parent",
        "epitope__molecule_parent_iri",
        "epitope__source_molecule",
        "epitope__source_molecule_iri",
        "epitope__starting_position",
        "epitope__ending_position",
    ],
    "origen": [
        "epitope__source_organism",
        "epitope__species",
    ],
    # WHAT WAS REALLY TESTED IN THE ASSAY, which is not always the epitope.
    # `assay_antigen__name` differs from `epitope__name` in 9.30 % of H2-K's
    # rows: 519 rows have a whole `Organism` as the antigen, 271 a protein, 168
    # a tumour cell. Without `epitope_relation` (Epitope 14,165, Structurally
    # Related 387, Source Organism 276...) a peptide would be labelled with the
    # result of an assay that measured something else.
    "antigeno_del_ensayo": [
        "assay_antigen__name",
        "assay_antigen__epitope_relation",
        "assay_antigen__object_type",
        "assay_antigen__source_organism",
        "assay_antigen__species",
        "assay_antigen__molecule_parent",
        "assay_antigen__molecule_parent_iri",
        # 82.9 % fill over the 11 families: the specific molecule presented in
        # the assay. Leaving it out would leave the block lame.
        "assay_antigen__source_molecule",
        "assay_antigen__source_molecule_iri",
        "assay_antigen__starting_position",
        "assay_antigen__ending_position",
        "assay_antigen__reference_name",
    ],
    "alelo": [
        "mhc_restriction__name",
        "mhc_restriction__evidence_code",
    ],
    # `number_of_subjects_positive` / `_tested` / `response_frequency_` (11.9 %)
    # allow a graded label instead of a binary one, and the detection of a
    # "Positive" that is really 1 out of 10 subjects.
    "ensayo": [
        "assay__method",
        "assay__response_measured",
        "assay__qualitative_measurement",
        "assay__quantitative_measurement",
        "assay__units",
        "assay__measurement_inequality",
        "assay__number_of_subjects_positive",
        "assay__number_of_subjects_tested",
        "assay__response_frequency_",
        "assay__comments",
    ],
    # Effector and presenting cells. `effector_cell__tcr_name` (180 TCRs) is the
    # hook for any future work on recognition by the TCR.
    "celulas": [
        "effector_cell__name",
        "effector_cell__source_tissue",
        "effector_cell__culture_condition",
        "effector_cell__tcr_name",
        "antigen_presenting_cell__name",
        "antigen_presenting_cell__source_tissue",
        "antigen_presenting_cell__culture_condition",
        "in_vitro_responder_cell__name",
        "in_vitro_stimulator_cell__name",
    ],
    # Protocol. An adoptive transfer (317 rows) or an in vitro restimulation
    # (2,267) do not measure primary immunogenicity.
    "protocolo": [
        "adoptive_transfer__flag",
        "adoptive_transfer__comments",
        "in_vitro_process__process_type",
        "immunization__comments",
    ],
    # The immunogen. `first_immunogen__object_type` gives Organism 8,187 against
    # Linear peptide 2,995: immunising with an organism and measuring against a
    # peptide is natural immunogenicity; immunising with the peptide is induced
    # reactivity. They are different phenomena and today they are mixed.
    "inmunogeno": [
        "first_immunogen__name",
        "first_immunogen__object_type",
        "first_immunogen__epitope_relation",
        "first_immunogen__source_organism",
        "first_immunogen__species",
        "first_immunogen__route",
        "first_immunogen__adjuvants",
        "first_immunogen__dose_schedule",
        "first_immunogen__reference_name",
        "first_immunogen__source_molecule",
        "first_immunogen__source_molecule_iri",
        "first_immunogen__molecule_parent",
        "first_immunogen__molecule_parent_iri",
        "first_immunogen__starting_position",
        "first_immunogen__ending_position",
        "second_immunogen__name",
        "second_immunogen__object_type",
        "second_immunogen__epitope_relation",
        "second_immunogen__route",
        "second_immunogen__adjuvants",
        "second_immunogen__dose_schedule",
        "second_immunogen__reference_name",
        "second_immunogen__source_organism",
        "second_immunogen__species",
        "second_immunogen__molecule_parent",
        "second_immunogen__molecule_parent_iri",
        "second_immunogen__source_molecule",
        "second_immunogen__source_molecule_iri",
        "second_immunogen__starting_position",
        "second_immunogen__ending_position",
        # The in vitro immunogen is filled in 23-31 % of the rows, well above
        # H2-K's 17 %: it is the restimulation, and without its organism and its
        # molecule there is no knowing what it was restimulated against.
        "in_vitro_immunogen__name",
        "in_vitro_immunogen__object_type",
        "in_vitro_immunogen__epitope_relation",
        "in_vitro_immunogen__reference_name",
        "in_vitro_immunogen__source_organism",
        "in_vitro_immunogen__species",
        "in_vitro_immunogen__source_molecule",
        "in_vitro_immunogen__source_molecule_iri",
        "in_vitro_immunogen__molecule_parent",
        "in_vitro_immunogen__molecule_parent_iri",
        "in_vitro_immunogen__starting_position",
        "in_vitro_immunogen__ending_position",
    ],
    # The host's state. In `tcell` there are 121 values of `host__name` against
    # 13 in `mhc`: it includes transgenics and knockouts, and a TCR-transgenic
    # mouse does not measure population immunogenicity.
    "contexto": [
        "host__name",
        "host__age",
        "host__sex",
        "host__geolocation",
        "host__mhc_present",
        "first_in_vivo_process__process_type",
        "first_in_vivo_process__disease",
        "first_in_vivo_process__disease_stage",
        "second_in_vivo_process__process_type",
        "second_in_vivo_process__disease",
        "second_in_vivo_process__disease_stage",
    ],
    "publicacion": [
        "reference__pmid",
        "reference__date",
        "reference__type",
        "reference__journal",
        "reference__title",
        "reference__authors",
        "reference__submission_id",
        "assay__location_of_assay_data_in_reference",
    ],
    "objeto_relacionado": [
        "related_object__name",
        "related_object__epitope_relation",
        "related_object__object_type",
        "related_object__molecule_parent",
        "related_object__molecule_parent_iri",
        "related_object__source_molecule",
        "related_object__source_molecule_iri",
        "related_object__source_organism",
        "related_object__species",
        "related_object__synonyms",
        "related_object__starting_position",
        "related_object__ending_position",
    ],
    "estructura": [
        "complex__pdb_id",
    ],
}

# --------------------------------------------------------------------------- #
# THE CORE (`--columns core`, the default). ~20 columns per export: what is
# needed to count positives, to filter and to build the examples.
#
# The criterion: a column gets in if (a) it defines the example (peptide,
# allele, label), (b) it is a filter we are going to apply or to decide, or (c)
# it is needed for another column to be interpretable. Everything else stays in
# `--columns full`, which remains available without downloading again.
# --------------------------------------------------------------------------- #
CORE_MHC: dict[str, list[str]] = {
    "claves": [
        "assay_id",                             # unique; provenance and dedup
    ],
    "peptido": [
        "epitope__name",                        # the sequence
        # Since 27 Nov the chemical modification no longer filters rows, so the
        # column is now KEPT: without it an oxidised peptide would be
        # indistinguishable from the unmodified one. Filled in 188,412 rows
        # (6.3 %).
        "epitope__modifications",
    ],
    "proteina_madre": [
        "epitope__molecule_parent_iri",         # UniProt accession: windows and decoys
        "epitope__starting_position",
        "epitope__ending_position",
    ],
    "origen": [
        # After the own-species filter this column only tells strains apart
        # (Mus musculus, C57BL/6, NOD, domesticus). `epitope__species` falls out
        # for being constant within each file.
        "epitope__source_organism",
    ],
    "alelo": [
        "mhc_restriction__name",                # the literal allele
    ],
    "ensayo": [
        "assay__method",                        # assay type
        "assay__qualitative_measurement",       # THE LABEL
    ],
    "publicacion": [
        "reference__pmid",                      # leakage axis
        "reference__date",                      # temporal split
    ],
}

CORE_TCELL: dict[str, list[str]] = {
    "claves": [
        "assay_id",
    ],
    "peptido": [
        "epitope__name",
        "epitope__modifications",
    ],
    "antigeno_del_ensayo": [
        "assay_antigen__name",                  # what was really tested
        "assay_antigen__epitope_relation",      # finding S: a filter to decide
    ],
    "proteina_madre": [
        "epitope__molecule_parent_iri",
        "epitope__starting_position",
        "epitope__ending_position",
    ],
    "origen": [
        "epitope__species",
        "epitope__source_organism",
    ],
    "alelo": [
        "mhc_restriction__name",
        "mhc_restriction__evidence_code",       # 26,7 % 'MHC binding prediction'
    ],
    "ensayo": [
        # Withdrawn on 27 Nov by Laura's decision: `assay__method` (20 values)
        # and `assay__response_measured` (77). They were 100 % filled and were
        # the only thing separating immunogenicity from binding inside `tcell`
        # —there are 4,006 rows of `qualitative binding` and 3,963 of
        # `multimer/tetramer`, which measure binding and not a functional
        # response—, so once they are gone those rows are indistinguishable. A
        # conscious decision: they are not filtered on and they are not kept.
        # Recoverable by re-extracting from the raw CSV or with `--columns full`.
        "assay__qualitative_measurement",
        # Also withdrawn: `assay__number_of_subjects_positive` (27.7 % fill) and
        # `__tested` (29.1 %): they were the graded label and it is not used.
    ],
    "contexto": [
        "host__name",
        "first_immunogen__object_type",         # natural vs induced immunogenicity
    ],
    "publicacion": [
        "reference__pmid",
        # `reference__submission_id` withdrawn: 0.4 % fill (103 rows).
        "reference__date",
    ],
}

# --------------------------------------------------------------------------- #
# ROW FILTERING. The only filter this script applies, and only because there is
# no scientific decision to take: an object that is not a linear peptide cannot
# be an example of this problem.
#
#   * `epitope__object_type`: it is already 100 % 'Linear peptide' because the
#     query to IEDB filters it at source. Here it works as an ASSERTION: if
#     something else appeared, the download is not the one we believe.
#   * `assay_antigen__object_type` (only `tcell_export`): this one DOES bite. In
#     H2-K there are 519 rows whose antigen is a whole `Organism`, 271 a protein
#     and 168 a tumour cell. Counting those rows as peptide positives falsifies
#     the count.
#
# What is NOT filtered, on purpose, because it is an open decision (§0.6.8.3):
# `assay_antigen__epitope_relation` (9.30 % is not `Epitope`) and the
# qualitative value. The negatives are kept: they are needed to count how many
# positives each assay type contributes, and elution produces none.
#
# NOR is there any filtering by assay type. `assay__method` is kept so positives
# can be counted by type, and `assay__response_measured` is dropped: it was the
# cleanest discriminator between presentation and binding, but Laura's decision
# of 25 Nov is not to distinguish what is measured for now.
# --------------------------------------------------------------------------- #
LINEAR_PEPTIDE = "Linear peptide"
# Laura's decision of 27 Nov: the condition is the SAME in both exports,
# `epitope__object_type == "Linear peptide"`, and nothing else.
#
# `assay_antigen__object_type` IS WITHDRAWN from `tcell`, where it filtered
# until 27 Nov. It removed the rows whose assay antigen is a whole organism, a
# protein or a tumour cell (187 of 1,303 in H2-IE; 10,482 over the whole). The
# column is kept in `full` and the decision stays open along with
# `assay_antigen__epitope_relation`, which measures the same thing in more
# detail (finding S).
FILTER_OBJECT_TYPE: dict[str, list[str]] = {
    "mhc": ["epitope__object_type"],
    "tcell": ["epitope__object_type"],
}

# The 20 canonical amino acids. An `epitope__name` with any other letter is not
# a simple peptide: there are entries of the form `GPPGPAGPAGERGEQG + HYL(P3)`
# that no sequence representation can handle.
CANONICAL_AA = set("ACDEFGHIKLMNPQRSTVWY")

# The species proper to each branch of the directory tree. It is compared
# against `epitope__species`, which is the aggregated taxon and therefore groups
# the strains.
SELF_SPECIES = {"human": "Homo sapiens", "mouse": "Mus musculus"}

# --------------------------------------------------------------------------- #
# Artificial alleles. A point mutant such as `HLA-B*27:05 C67S mutant` or
# `HLA-A*02:01 K66A mutant` is a molecule built in a laboratory to study the
# groove: it exists in no person and in no mouse. And the mutation is precisely
# at the positions that decide the specificity, because that is the experiment's
# purpose, so its repertoire is deliberately different from the wild type's.
#
# Measured over this dataset: 86.3 % of the peptides of HLA-B*27:09's C67S
# mutant are NOT in the wild type's repertoire, and they would be 37 % of that
# allele's data if they were merged. Since the mutant has no pseudosequence of
# its own in NetMHCpan's table, it would inherit the wild type's: the model
# would be taught that B*27:09 presents peptides it does not present. That is
# not noise, it is active corruption of the label.
#
# It costs 6,930 rows, 0.35 %, and 98.9 % of them are two alleles from a single
# study each. Laura's decision of 25 Nov.
#
# The low-resolution labels are NOT filtered, on the other hand (bare `HLA-DR`,
# `HLA-A2`, `HLA-DRB1`, `H2-k class I`): they are 211,598 rows, 10.76 %, heavily
# concentrated in class II (HLA-DR would lose 45.14 %), and they are real data
# even if the allele is not resolved. Laura's decision of 25 Nov: keep them.
# --------------------------------------------------------------------------- #
RE_MUTANT_ALLELE = re.compile(r"\bmutant\b", re.IGNORECASE)

# Columns exempt from the completeness requirement. `reference__pmid` is empty
# in the direct submissions to IEDB, which have no associated publication: they
# are legitimate data and the absence of a reference does not disqualify the
# measurement. Laura's decision of 25 Nov. The remaining columns DO have to be
# filled: an epitope with no coordinates in its protein cannot be placed, and we
# have the accession precisely in order to place it.
COMPLETENESS_EXEMPT = {"reference__pmid"}

# --------------------------------------------------------------------------- #
# The core's row filters (`--columns core`), decided by Laura on 25 Nov after
# reviewing H2-D. Each removes rows that cannot be a valid example:
#
#   1. `epitope__modifications` non-empty -> OUT. An oxidised or acetylated
#      peptide is not the same molecule, and its amino-acid sequence does not
#      capture the difference: it would enter as if it were the unmodified
#      peptide. The column is used to filter and is NOT kept.
#   2. `epitope__name` non-canonical      -> OUT. It is not a simple peptide.
#   3. `epitope__molecule_parent_iri` empty -> OUT. Without the accession the
#      parent protein cannot be retrieved nor decoys generated from the same
#      proteome.
#   4. `epitope__species` is not the proper one -> OUT. Only `Homo sapiens` is
#      kept in the human families and `Mus musculus` in the murine ones. It
#      costs little: in eluted ligand only 0.50 % of the positives came from
#      another organism (finding V).
#
# These four are NOT applied with `--columns full`, which remains the complete
# unfiltered inventory.
# --------------------------------------------------------------------------- #

# --------------------------------------------------------------------------- #
# The columns dropped, with the reason. It is recorded in the manifest so the
# decision is documented and reviewable, not just executed. The reason strings
# stay in Spanish: they are written into the manifest.
# --------------------------------------------------------------------------- #
DROP_REASONS: dict[str, str] = {
    # Constant by the query's construction.
    "epitope__object_type": (
        "constante 'Linear peptide': la consulta ya filtra "
        "epitope__object_type=eq.Linear peptide en los dos perfiles"
    ),
    "mhc_restriction__class": (
        "constante ('I' o 'II'): la fija la consulta y se deriva del directorio"
    ),
    # IRI duplicates of a readable column that IS kept. The molecule and parent
    # molecule IRIs are kept, on the other hand, because they carry the
    # UniProt/NCBI accession, which is information and not an ontology
    # identifier.
    "assay__iri": "IRI de ontologia; se conserva assay__method / __response_measured",
    "assay_id__iedb_iri": "URL derivable de assay_id",
    "epitope__iri": "vacia en todas las familias comprobadas",
    "epitope__source_organism_iri": "IRI NCBITaxon; se conserva epitope__source_organism",
    "epitope__species_iri": "IRI NCBITaxon; se conserva epitope__species",
    "host__iri": "IRI de ontologia; se conserva host__name",
    "mhc_restriction__iri": "IRI MRO; se conserva mhc_restriction__name",
    "mhc_restriction__evidence_iri": "IRI ECO; se conserva mhc_restriction__evidence_code",
    "reference__iedb_iri": "URL derivable de reference__pmid / __submission_id",
    "antigen_presenting_cell__iri": "IRI CL; se conserva antigen_presenting_cell__name",
    "antigen_presenting_cell__source_tissue_iri": "IRI UBERON; se conserva __source_tissue",
    "effector_cell__iri": "IRI CL; se conserva effector_cell__name",
    "effector_cell__source_tissue_iri": "IRI UBERON; se conserva __source_tissue",
    "in_vitro_responder_cell__iri": "IRI CL; se conserva __name",
    "in_vitro_stimulator_cell__iri": "IRI CL; se conserva __name",
    "in_vivo_process__disease_iri": "IRI DOID; se conserva in_vivo_process__disease",
    "first_in_vivo_process__disease_iri": "IRI DOID; se conserva __disease",
    "second_in_vivo_process__disease_iri": "IRI DOID; se conserva __disease",
    "epitope__synonyms": "vacia en todas las familias comprobadas",
    "host__geolocation_iri": "IRI de geolocalizacion; se conserva host__geolocation",
}
_DROP_SUFFIX_REASON = (
    "IRI de ontologia o taxon, redundante con la columna legible homonima que si se conserva"
)
_DROP_BLOCK_REASON = (
    "bloque de antigeno administrado con relleno residual (<1,5 %) y sin uso previsto; "
    "recuperable re-descargando, el CSV crudo se conserva"
)
# Whole blocks not kept in mhc_export: they describe the antigen administered
# in vivo or in vitro, which in an elution assay is irrelevant (the peptide was
# eluted from the MHC, it was not administered).
DROP_PREFIXES_MHC = ("in_vivo_antigen__", "in_vitro_process__")


def _git_commit(repo: Path) -> str | None:
    """The commit AND the tree's state: §19 asks for both.

    Returning the bare hash with a modified tree points at code that is not the
    one that ran, and whoever reproduces from that commit will not see the
    changes.
    """
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=10,
        )
        h = out.stdout.strip()
        if not h:
            return None
        dirty = subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain",
             "--untracked-files=no"],
            capture_output=True, text=True, timeout=10,
        )
        return h + ("-sucio" if dirty.stdout.strip() else "")
    except Exception:
        return None


def _sha256(path: Path, buf: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(buf):
            h.update(chunk)
    return h.hexdigest()


def _flatten(groups: dict[str, list[str]]) -> list[str]:
    """Flattens the blocks into an ordered list, aborting if there are duplicates."""
    seen: dict[str, str] = {}
    out: list[str] = []
    for block, cols in groups.items():
        for col in cols:
            if col in seen:
                raise SystemExit(
                    f"duplicated column in the curated list: {col!r} "
                    f"in blocks {seen[col]!r} and {block!r}"
                )
            seen[col] = block
            out.append(col)
    return out


def _column_block(groups: dict[str, list[str]]) -> dict[str, str]:
    return {col: block for block, cols in groups.items() for col in cols}


def _drop_reason(col: str, kind: str) -> str:
    if col in DROP_REASONS:
        return DROP_REASONS[col]
    if col.endswith("_iri"):
        return _DROP_SUFFIX_REASON
    if kind == "mhc" and col.startswith(DROP_PREFIXES_MHC):
        return _DROP_BLOCK_REASON
    return (
        "no incluida en la lista curada: sin uso previsto y recuperable "
        "re-descargando; el CSV crudo se conserva"
    )


def _count_csv_rows(path: Path) -> int:
    """Counts data rows, honouring quotes and embedded newlines."""
    n = 0
    for chunk in pd.read_csv(
        path, usecols=[0], dtype=str, chunksize=200_000, low_memory=False
    ):
        n += len(chunk)
    return n


def slim_one(
    src: Path,
    dst_dir: Path,
    kind: str,
    out_format: str,
    chunksize: int,
    profile: str = "core",
    filter_linear: bool = True,
    self_species: str | None = None,
    only_positives: bool = True,
    require_complete: bool = False,
    drop_modified: bool = False,
    only_canonical: bool = False,
    require_accession: bool = False,
    drop_mutant_alleles: bool = False,
    proteomes: dict[str, str] | None = None,
) -> dict:
    """Projects a raw CSV onto the curated list of the `profile`.

    With `--columns core` it also applies the core's THREE row filters, the same
    in `mhc` and in `tcell`: object `Linear peptide` (an assertion), a positive
    qualitative value and an epitope species equal to the proper one. The other
    five are optional and come switched off. How many rows each condition
    removes, and with which values, is recorded.
    """
    if profile == "core":
        groups = CORE_MHC if kind == "mhc" else CORE_TCELL
    else:
        groups = KEEP_MHC if kind == "mhc" else KEEP_TCELL
    wanted = _flatten(groups)
    blocks = _column_block(groups)

    header = pd.read_csv(src, nrows=0).columns.tolist()
    header_set = set(header)

    keep = [c for c in wanted if c in header_set]
    missing = [c for c in wanted if c not in header_set]

    # Columns needed in order to filter even though they are not kept.
    filt_cols = (
        [c for c in FILTER_OBJECT_TYPE[kind] if c in header_set]
        if filter_linear else []
    )
    core_filter_cols = (
        [c for c in ("epitope__modifications", "epitope__species") if c in header_set]
        if profile == "core" else []
    )
    read_cols = keep + [
        c for c in filt_cols + core_filter_cols if c not in keep
    ]
    dropped = [c for c in header if c not in set(keep)]

    n_in = _count_csv_rows(src)

    frames = []
    for chunk in pd.read_csv(
        src, usecols=read_cols, dtype=str, chunksize=chunksize, low_memory=False
    ):
        frames.append(chunk)
    df = (
        pd.concat(frames, ignore_index=True)
        if frames else pd.DataFrame(columns=read_cols)
    )
    del frames

    if len(df) != n_in:
        raise SystemExit(
            f"ABORTED: {src} had {n_in} rows and the read gave {len(df)}. "
            "The column projection must not alter the number of rows."
        )

    # Row filtering: a non-peptide object.
    filters: dict[str, dict] = {}
    for col in filt_cols:
        vc = df[col].fillna("(vacio)").value_counts()
        mask = df[col] == LINEAR_PEPTIDE
        filters[col] = {
            "condicion": f'== "{LINEAR_PEPTIDE}"',
            "filas_antes": int(len(df)),
            "filas_eliminadas": int((~mask).sum()),
            "valores_eliminados": {
                k: int(v) for k, v in vc.items() if k != LINEAR_PEPTIDE
            },
        }
        df = df[mask]

    def _apply(name: str, mask: pd.Series, col: str | None, condition: str) -> None:
        """Applies a row filter and records what it removed and with which values."""
        nonlocal df
        removed = int((~mask).sum())
        reg: dict = {
            "condicion": condition,
            "filas_antes": int(len(df)),
            "filas_eliminadas": removed,
        }
        if col is not None and removed:
            vc = df.loc[~mask, col].fillna("(vacio)").value_counts()
            reg["valores_eliminados"] = {str(k): int(v) for k, v in vc.head(25).items()}
        filters[name] = reg
        df = df[mask]

    if profile == "core":
        # --- Optional, switched off by default since 27 Nov 2026. ---
        if drop_modified and "epitope__modifications" in df.columns:
            _apply(
                "epitope__modifications", df["epitope__modifications"].isna(),
                "epitope__modifications", "vacio (sin modificacion quimica)",  # noqa: E501
            )
        if only_canonical and "epitope__name" in df.columns:
            _apply(
                "epitope__name", df["epitope__name"].map(
                    lambda p: isinstance(p, str) and bool(p) and set(p) <= CANONICAL_AA
                ),
                None, "solo los 20 aminoacidos canonicos",
            )
        if require_accession and "epitope__molecule_parent_iri" in df.columns:
            _apply(
                "epitope__molecule_parent_iri",
                df["epitope__molecule_parent_iri"].notna(),
                None, "no vacio (hay accession de proteina madre)",
            )
        # --- The core: the proper species. ---
        if self_species and "epitope__species" in df.columns:
            _apply(
                "epitope__species",
                df["epitope__species"].fillna("").str.contains(
                    self_species, case=False, regex=False
                ),
                "epitope__species", f'contiene "{self_species}"',
            )
        # Optional: artificial alleles out.
        if drop_mutant_alleles and "mhc_restriction__name" in df.columns:
            _apply(
                "mhc_restriction__name",
                ~df["mhc_restriction__name"].fillna("").str.contains(
                    RE_MUTANT_ALLELE
                ),
                "mhc_restriction__name", "no es un mutante puntual de laboratorio",
            )
        # --- `tcell`'s core: the peptide that was really measured. ---------
        #
        # In `tcell_export` the sequence annotated in `epitope__name` is not
        # always the one that was tested: `assay_antigen__epitope_relation` says
        # what the relation between the two is. Measured over the 11 families,
        # 23.4 % of the rows are NOT `Epitope`. Two real examples from H2-D:
        #
        #   rel=Structurally Related  epitope__name=FQDENYLYL  antigen=YFIENYLEL
        #   rel=Source Antigen        epitope__name=FSHHNIIRL  antigen=Eph receptor A2
        #
        # In the first ANOTHER peptide was measured; in the second, the whole
        # protein. Taking `epitope__name` as the sequence tested labels a
        # peptide with the result of an experiment that measured something else.
        #
        # Laura's decision of 27 Nov: do not simply discard, but CORRECT the
        # sequence where possible. If `assay_antigen__name` is a canonical
        # peptide sequence, it becomes the row's peptide; if it is the name of a
        # protein or of an organism, the row cannot be a peptide example and it
        # is discarded. It recovers 1,829 of the 5,556 rows affected and raises
        # what is kept from 76.6 % to 84.3 %.
        if kind == "tcell" and "assay_antigen__epitope_relation" in df.columns:
            rel = df["assay_antigen__epitope_relation"].fillna("")
            antigen = df.get("assay_antigen__name", pd.Series("", index=df.index))
            clean = antigen.fillna("").str.strip().str.upper()
            is_peptide = clean.map(
                lambda s: bool(s) and 5 <= len(s) <= 60 and set(s) <= CANONICAL_AA
            )
            correctable = (rel != "Epitope") & is_peptide
            df["peptido_origen"] = np.where(
                rel == "Epitope", "epitope__name",
                np.where(correctable, "assay_antigen__name", "descartada"),
            )
            n_corr = int(correctable.sum())
            df.loc[correctable, "epitope__name"] = clean[correctable]
            # When the sequence changes, the annotated coordinates stop
            # corresponding: a structurally related peptide is not at the same
            # position. Dragging them along would place the peptide where it is
            # not, which is worse than not having them. But neither should they
            # be thrown away: if the new peptide IS in the same parent protein,
            # its coordinates are RECOMPUTED. Measured over the 11 families: of
            # 1,829
            # corrected peptides, 441 are located in their parent protein and
            # 1,352 are not (structural variants that are not in that protein).
            # The ones not located are left with no coordinates and fall
            # afterwards through the core's coordinate filter.
            recomputed = 0
            has_coords = all(
                c in df.columns for c in
                ("epitope__starting_position", "epitope__ending_position")
            )
            if has_coords:
                df.loc[correctable, "epitope__starting_position"] = None
                df.loc[correctable, "epitope__ending_position"] = None
                if proteomes and "epitope__molecule_parent_iri" in df.columns:
                    for i in df.index[correctable]:
                        iri = df.at[i, "epitope__molecule_parent_iri"]
                        if not isinstance(iri, str):
                            continue
                        seq = proteomes.get(iri.rsplit("/", 1)[-1])
                        if not seq:
                            continue
                        pep = df.at[i, "epitope__name"]
                        p = seq.find(pep)
                        if p < 0:
                            continue
                        # IEDB's coordinates: 1-based and inclusive.
                        df.at[i, "epitope__starting_position"] = str(p + 1)
                        df.at[i, "epitope__ending_position"] = str(p + len(pep))
                        recomputed += 1
            _apply(
                "assay_antigen__epitope_relation",
                (rel == "Epitope") | correctable,
                "assay_antigen__epitope_relation",
                ('== "Epitope", o la secuencia se corrige con assay_antigen__name '
                 "cuando este es un peptido canonico"),
            )
            filters["assay_antigen__epitope_relation"].update({
                "peptidos_corregidos": n_corr,
                "coordenadas_recalculadas": recomputed,
                "nota": ("al corregir la secuencia las coordenadas se recalculan "
                         "localizando el peptido nuevo en su proteina madre; si no "
                         "esta, quedan vacias y la fila cae por el filtro de "
                         "coordenadas"),
            })

        # --- The core: positives only. The negatives are not used in this
        #     project. It admits `Positive` and its High / Intermediate / Low
        #     variants without distinguishing them.
        if only_positives and "assay__qualitative_measurement" in df.columns:
            _apply(
                "assay__qualitative_measurement",
                df["assay__qualitative_measurement"].fillna("").str.startswith(
                    "Positive"
                ),
                "assay__qualitative_measurement", 'empieza por "Positive"',
            )
        # --- The core: the epitope has to be PLACED in its protein. ---------
        #
        # Laura's decision of 27 Nov: `epitope__starting_position` and
        # `__ending_position` cannot be empty. A row that does not say where the
        # epitope is cannot be turned into a window nor centred in a fragment,
        # so it is not a usable example.
        #
        # It costs little in `mhc`: 1,263 rows of 2,154,251 (0.1 %), with H2-L
        # (9.1 %) and H2-IE (3.9 %) the only families where it shows. In `tcell`
        # it costs more (12.9 %) because it drags along the corrected peptides
        # that could not be relocated.
        coord_cols = [
            c for c in ("epitope__starting_position", "epitope__ending_position")
            if c in df.columns
        ]
        if coord_cols:
            _apply(
                "_coordenadas",
                ~df[coord_cols].isna().any(axis=1),
                None,
                "epitope__starting_position y __ending_position no vacias",
            )

        # Optional: no empty cell. Switched off since 27 Nov, and do NOT use it
        # with `tcell`: there it takes 100 % of the rows, because
        # `epitope__modifications` is empty by construction after the
        # modification filter and `reference__submission_id` is the alternative
        # to the `pmid` (the two are never both there). Measured in H2-IE:
        # 115 of 115.
        if require_complete:
            present = [
                c for c in keep
                if c in df.columns and c not in COMPLETENESS_EXEMPT
            ]
            incomplete = df[present].isna().any(axis=1)
            empty_per_col = {
                c: int(df.loc[incomplete, c].isna().sum())
                for c in present
                if int(df.loc[incomplete, c].isna().sum())
            }
            _apply(
                "_completitud", ~incomplete, None,
                "ninguna columna conservada vacia, salvo "
                + ", ".join(sorted(COMPLETENESS_EXEMPT)),
            )
            if empty_per_col:
                filters["_completitud"]["vacios_por_columna"] = empty_per_col

    # A stable order, the curated list's. `peptido_origen` does not come from
    # IEDB: it is generated by `tcell`'s sequence correction, and it goes last so
    # the order of IEDB's columns does not depend on whether it was applied.
    out_cols = keep + [c for c in ("peptido_origen",) if c in df.columns]
    df = df.reset_index(drop=True)[out_cols]

    dst_dir.mkdir(parents=True, exist_ok=True)
    stem = src.stem + "_slim"
    # The Parquet is the working artefact (typed, columnar, ~10x smaller). The
    # CSV is the hand-inspectable copy, and it is emitted whenever `out_format`
    # asks for it, because reading the data with one's eyes is part of deciding
    # the filters that remain open.
    written: list[Path] = []
    if out_format in ("parquet", "both"):
        d = dst_dir / f"{stem}.parquet"
        df.to_parquet(d, index=False, compression="zstd")
        written.append(d)
    if out_format in ("csv", "both"):
        d = dst_dir / f"{stem}.csv"
        df.to_csv(d, index=False)
        written.append(d)
    dst = written[0]

    n = len(df)
    cols_info = {
        c: {
            "bloque": blocks[c],
            "relleno_pct": round(100.0 * df[c].notna().sum() / n, 4) if n else 0.0,
            "distintos": int(df[c].nunique(dropna=True)),
        }
        for c in keep
    }

    return {
        "entrada": str(src),
        "salida": str(dst),
        "tipo": kind,
        "perfil_columnas": profile,
        "filas_entrada": n_in,
        "filas_salida": n,
        "filas_eliminadas": n_in - n,
        "filtros_de_fila": filters,
        "columnas_entrada": len(header),
        "columnas_salida": len(keep),
        "columnas_conservadas": cols_info,
        "columnas_descartadas": {c: _drop_reason(c, kind) for c in dropped},
        "columnas_curadas_ausentes_en_el_fichero": missing,
        "sha256_entrada": _sha256(src),
        "sha256_salida": _sha256(dst),
        "bytes_entrada": src.stat().st_size,
        "bytes_salida": dst.stat().st_size,
        "salidas": {
            str(d): {"sha256": _sha256(d), "bytes": d.stat().st_size}
            for d in written
        },
    }


def census(out: Path, manifest: dict, max_card: int = 80) -> dict:
    """Census of the categorical columns' values, aggregated over the 11 families.

    It is what is needed to decide the filters that remain open: there is no
    choosing between presentation, binding and immunogenicity without seeing how
    many rows each `assay__method` has, nor excluding the circular labels
    without seeing the distribution of `mhc_restriction__evidence_code`.
    """
    agg: dict[str, dict[str, dict[str, int]]] = {"mhc": {}, "tcell": {}}
    tot: dict[str, int] = {"mhc": 0, "tcell": 0}
    for info in manifest["ficheros"].values():
        kind = info["tipo"]
        df = pd.read_parquet(info["salida"])
        tot[kind] += len(df)
        for c in df.columns:
            if df[c].nunique(dropna=True) > max_card:
                continue
            vc = df[c].fillna("(vacio)").value_counts()
            d = agg[kind].setdefault(c, {})
            for k, v in vc.items():
                d[str(k)] = d.get(str(k), 0) + int(v)

    report: dict = {}
    for kind in ("mhc", "tcell"):
        if not tot[kind]:
            continue
        cols = {}
        for c, d in agg[kind].items():
            if len(d) > max_card:
                continue
            cols[c] = dict(sorted(d.items(), key=lambda kv: -kv[1]))
        report[kind] = {"filas": tot[kind], "columnas": cols}
        print(f"\n===== census {kind}_export  (n={tot[kind]:,}) =====")
        for c, d in cols.items():
            print(f"\n[{c}]  {len(d)} values")
            for k, v in list(d.items())[:25]:
                print(f"    {k[:62]:62s} {v:12,}  {100.0*v/tot[kind]:6.2f} %")
            if len(d) > 25:
                print(f"    ... and {len(d)-25} more values (the manifest has them all)")
    return report


def audit_dropped(raw: Path, sources: list[Path]) -> dict:
    """Measures the fill of the DROPPED columns over ALL the families.

    It is this script's safety check: a column empty in H2-K may be filled in
    HLA-A or in class II, so looking at a single file is not enough to decide
    what gets dropped. Any dropped column with an appreciable fill is a curation
    error and has to be recovered.
    """
    agg: dict[str, dict[str, int]] = {"mhc": {}, "tcell": {}}
    tot: dict[str, int] = {"mhc": 0, "tcell": 0}
    for src in sources:
        kind = "tcell" if "tcell" in src.name else "mhc"
        groups = KEEP_MHC if kind == "mhc" else KEEP_TCELL
        kept = set(_flatten(groups))
        header = pd.read_csv(src, nrows=0).columns.tolist()
        dropped = [c for c in header if c not in kept]
        if not dropped:
            continue
        print(f"  auditing {src.relative_to(raw)} ... ", end="", flush=True)
        n = 0
        for ch in pd.read_csv(
            src, usecols=dropped, dtype=str, chunksize=300_000, low_memory=False
        ):
            n += len(ch)
            for c in dropped:
                agg[kind][c] = agg[kind].get(c, 0) + int(ch[c].notna().sum())
        tot[kind] += n
        print(f"{n:,} rows")

    report: dict = {}
    for kind in ("mhc", "tcell"):
        N = tot[kind]
        if not N:
            continue
        rows = sorted(agg[kind].items(), key=lambda kv: -kv[1])
        report[kind] = {
            "filas_auditadas": N,
            "columnas": {
                c: {"relleno_pct": round(100.0 * v / N, 4), "filas_no_nulas": v}
                for c, v in rows
            },
        }
        print(f"\n### {kind}_export — dropped columns (n={N:,})")
        alive = [(c, v) for c, v in rows if v > 0]
        dead = [c for c, v in rows if v == 0]
        for c, v in alive:
            print(f"  {c:54s} {100.0*v/N:8.3f} %  {v:12,}")
        print(f"  empty in ALL the families ({len(dead)}): {', '.join(dead)}")
    return report


def main() -> int:
    ap = argparse.ArgumentParser(
        description=(
            "Projects IEDB's raw CSVs onto a curated list of columns. "
            "With --columns full it removes no row and applies no scientific filter."
        )
    )
    ap.add_argument("--raw", type=Path, default=None,
                    help=("the raw download's directory (with manifest.json). Not needed "
                          "with --emit-csv or --census, which work on the output already "
                          "written."))
    ap.add_argument("--out", required=True, type=Path,
                    help="output directory; replicates the species/class/family structure")
    ap.add_argument("--only", action="append", default=None,
                    help="limit to one family, e.g. mouse/mhc-I/H2-K (repeatable)")
    ap.add_argument("--format", choices=("parquet", "csv", "both"), default="parquet",
                    help=("output format. Only Parquet by default: it is the working "
                          "artefact. The CSV is the hand-inspectable copy and is asked "
                          "for explicitly."))
    ap.add_argument("--chunksize", type=int, default=200_000)
    ap.add_argument("--force", action="store_true",
                    help="reprocess files already present in the output manifest")
    ap.add_argument("--columns", choices=("core", "full"), default="core",
                    help=("'core' (the default) leaves ~20 columns per export: what is "
                          "needed to count positives, filter and build examples. 'full' "
                          "leaves the wide curated list (75 and 126 columns)."))
    ap.add_argument("--keep-nonpeptide", action="store_true",
                    help=("do NOT filter the rows whose object is not 'Linear peptide'. "
                          "By default they are filtered, because an organism or a tumour "
                          "cell is not an example of this problem."))
    ap.add_argument("--keep-negatives", action="store_true",
                    help=("keep the negative assays. By default they are filtered out: "
                          "they are not used in this project and elution produces none."))
    ap.add_argument("--require-complete", action="store_true",
                    help=("require every kept column to be filled in every row (except "
                          "reference__pmid). Switched off since 27 Nov. Do NOT use it "
                          "with 'tcell': it takes 100 %% of the rows."))
    ap.add_argument("--allow-incomplete", action="store_true",
                    help="obsolete: completeness is no longer applied by default. Ignored.")
    ap.add_argument("--drop-modified", action="store_true",
                    help=("remove the rows with a chemical modification in the epitope "
                          "(188,412 rows, 6.3 %%). Withdrawn from the core on 27 Nov."))
    ap.add_argument("--only-canonical", action="store_true",
                    help=("remove the epitope__name with letters outside the 20 canonical "
                          "amino acids (43 rows). Withdrawn on 27 Nov."))
    ap.add_argument("--require-accession", action="store_true",
                    help=("require a parent-protein accession (removes 503,288 rows, of "
                          "them 445,756 from HLA-DR). Withdrawn from the core on 27 Nov: "
                          "the window step needs it and applies it there."))
    ap.add_argument("--proteins", type=Path, default=None,
                    help=("the parent-protein store (parent_proteins.parquet). Used only "
                          "in 'tcell': it allows the coordinates of the corrected peptides "
                          "to be RECOMPUTED by locating them in their parent protein, "
                          "instead of losing them to the coordinate filter."))
    ap.add_argument("--drop-mutant-alleles", action="store_true",
                    help=("remove the laboratory mutant alleles (6,930 rows, 0.35 %%). "
                          "Withdrawn from the core on 27 Nov."))
    ap.add_argument("--kind", choices=("mhc", "tcell", "ambos"), default="mhc",
                    help=("which export to process. Only 'mhc' by default. Since 27 Nov "
                          "'tcell' uses the same three filters as 'mhc' and is usable."))
    ap.add_argument("--emit-csv", action="store_true",
                    help=("write the equivalent CSV beside each Parquet already there, "
                          "without re-reading the raw CSVs. To add the inspectable copy to "
                          "an output that was generated in Parquet only."))
    ap.add_argument("--census", action="store_true",
                    help=("after writing, census the categorical columns' values over the "
                          "11 families and record it in the manifest"))
    ap.add_argument("--audit-dropped", action="store_true",
                    help=("measure the fill of the dropped columns over ALL the families "
                          "and record it in the manifest; it is the check that the curated "
                          "list throws away nothing that is filled in another family"))
    args = ap.parse_args()

    out: Path = args.out.resolve()
    raw: Path = (args.raw or args.out).resolve()
    if not raw.is_dir():
        print(f"ERROR: {raw} does not exist", file=sys.stderr)
        return 2
    if args.raw is not None and out == raw:
        print("ERROR: --out cannot be the same directory as --raw", file=sys.stderr)
        return 2

    repo = Path(__file__).resolve().parents[3]
    out.mkdir(parents=True, exist_ok=True)
    man_path = out / "manifest_slim.json"
    if man_path.exists():
        manifest = json.loads(man_path.read_text())
    else:
        manifest = {
            "generado_por": "data_pipeline/scripts/clean/slim_raw_export.py",
            "descarga_origen": str(raw),
            "formato": args.format,
            "perfil_columnas": args.columns,
            "filtro_linear_peptide": not args.keep_nonpeptide,
            "nota": (
                "Perfil 'core' (27 nov 2026): proyeccion de columnas mas TRES filtros "
                "de fila, los mismos en mhc y en tcell: objeto 'Linear peptide' "
                "(asercion, no quita filas), valor cualitativo positivo, y especie del "
                "epitopo igual a la propia de la rama. assay__method NO se filtra. "
                "Retirados del nucleo y disponibles como opciones: modificacion "
                "quimica, peptido canonico, accession de proteina madre, alelo mutante "
                "y completitud. Las decisiones que siguen abiertas "
                "(assay_antigen__epitope_relation, mhc_restriction__evidence_code, "
                "tipo de ensayo) se toman rio abajo y sus columnas se conservan."
            ),
            "filtros_del_nucleo": [
                "epitope__object_type == 'Linear peptide' (asercion)",
                "assay__qualitative_measurement empieza por 'Positive'",
                "epitope__species es la propia de la rama del arbol",
            ],
            "filtros_opcionales_activos": sorted(
                n for n, v in {
                    "epitope__modifications vacio": args.drop_modified,
                    "epitope__name canonico": args.only_canonical,
                    "accession de proteina madre": args.require_accession,
                    "sin alelos mutantes": args.drop_mutant_alleles,
                    "ninguna celda vacia": args.require_complete,
                }.items() if v
            ),
            "ficheros": {},
        }
    manifest["fecha_utc"] = datetime.now(timezone.utc).isoformat()
    manifest["commit_git"] = _git_commit(repo)

    sources = sorted(raw.rglob("*_export_full.csv")) + sorted(raw.rglob("*_export.csv"))
    if not sources:
        # The modes that work on the output already written do not need the raw
        # CSVs, which are archived and compressed.
        if not (args.emit_csv or args.census):
            print(f"ERROR: no *_export*.csv under {raw}", file=sys.stderr)
            return 2
        print(f"(no raw CSVs under {raw}: working only on the output already "
              f"written)")

    proteomes: dict[str, str] | None = None
    if args.proteins is not None:
        if not args.proteins.exists():
            print(f"ERROR: {args.proteins} does not exist", file=sys.stderr)
            return 2
        _p = pd.read_parquet(args.proteins, columns=["accession", "secuencia"])
        proteomes = dict(zip(_p["accession"], _p["secuencia"].astype(str).str.upper()))
        print(f"protein store: {len(proteomes):,} sequences")

    tot_in = tot_out = 0
    tot_rows = 0
    for src in sources:
        rel = src.relative_to(raw)
        family = str(rel.parent)
        if args.only and family not in args.only:
            continue
        key = str(rel)
        if key in manifest["ficheros"] and not args.force:
            print(f"[skip ] {key} (already in the manifest; --force to redo)")
            continue

        kind = "tcell" if "tcell" in src.name else "mhc"
        if args.kind != "ambos" and kind != args.kind:
            continue
        # The proper species comes from the directory tree: human/... or mouse/...
        self_species = SELF_SPECIES.get(rel.parts[0])
        print(f"[{kind:5s}] {key} ... ", end="", flush=True)
        info = slim_one(
            src, out / rel.parent, kind, args.format, args.chunksize,
            profile=args.columns, filter_linear=not args.keep_nonpeptide,
            self_species=self_species,
            only_positives=not args.keep_negatives,
            require_complete=args.require_complete,
            drop_modified=args.drop_modified,
            only_canonical=args.only_canonical,
            require_accession=args.require_accession,
            drop_mutant_alleles=args.drop_mutant_alleles,
            proteomes=proteomes,
        )
        manifest["ficheros"][key] = info
        man_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))

        red = 100.0 * (1 - info["bytes_salida"] / info["bytes_entrada"])
        removed = info["filas_eliminadas"]
        mark = f" (-{removed:,} filtered)" if removed else ""
        print(
            f"{info['filas_salida']:>9,} rows{mark}  "
            f"{info['columnas_entrada']}→{info['columnas_salida']} cols  "
            f"{info['bytes_entrada']/1e6:7.1f}→{info['bytes_salida']/1e6:6.1f} MB  "
            f"(-{red:.1f} %)"
        )
        tot_in += info["bytes_entrada"]
        tot_out += info["bytes_salida"]
        tot_rows += info["filas_salida"]

    if args.emit_csv:
        print("\n--- emitting CSV from the Parquet already written ---")
        for key, info in manifest["ficheros"].items():
            pq = Path(info["salida"])
            if pq.suffix != ".parquet" or not pq.exists():
                print(f"[skip ] {key}: there is no Parquet at {pq}")
                continue
            csvp = pq.with_suffix(".csv")
            df = pd.read_parquet(pq)
            df.to_csv(csvp, index=False)
            info.setdefault("salidas", {})[str(csvp)] = {
                "sha256": _sha256(csvp), "bytes": csvp.stat().st_size,
            }
            print(f"[csv  ] {key} -> {csvp}  {csvp.stat().st_size/1e6:.1f} MB")
        man_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))

    if args.census:
        manifest["censo_de_valores"] = census(out, manifest)
        man_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))

    if args.audit_dropped:
        print("\n--- audit of the dropped columns ---")
        selected = [
            s for s in sources
            if not args.only or str(s.relative_to(raw).parent) in args.only
        ]
        manifest["auditoria_columnas_descartadas"] = audit_dropped(raw, selected)
        man_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))

    if tot_in:
        print(
            f"\nTOTAL  {tot_rows:,} rows  "
            f"{tot_in/1e6:,.1f} → {tot_out/1e6:,.1f} MB "
            f"(-{100.0*(1-tot_out/tot_in):.1f} %)"
        )
    print(f"Manifest: {man_path}")
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

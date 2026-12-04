"""Data preparation tests of the CURRENT pipeline.

Trimmed on 27 Nov 2026. This file also tested `data_splitting`,
`data_shuffling`, `fetch_parent_proteins_fastas` and `check_group_splits`,
whose scripts were deleted in the pruning of commit b986ee1 without updating
the tests: since then the suite had run with 15 of 18 tests in error, not
because of regressions but because they tested code that no longer exists. The
two classes whose dependencies are still alive are kept.
"""
import unittest

from data_pipeline.scripts.data_augmentation.augment_blosum62 import (
    best_substitute,
    load_blosum62,
    repo_variants,
)


class AugmentationTests(unittest.TestCase):
    """Method `repo` of augment_blosum62: deterministic, one variant per position.

    Replaces the tests of generate_blosum62_variants.py, retired on 27 Nov
    2026. The logic is the same; what changes is that `repo_variants` does NOT
    include the original in its output (the caller writes it as row 0) and also
    returns the mutated position and the two amino acids, so the
    variant-original relation is verifiable without realigning.
    """

    @classmethod
    def setUpClass(cls):
        cls.best = best_substitute(load_blosum62())

    def test_known_highest_scoring_blosum_substitutions(self):
        self.assertEqual(
            [v[0] for v in repo_variants('ADW', self.best)],
            ['SDW', 'AEW', 'ADY'],
        )

    def test_one_substitution_per_position_and_metadata_matches(self):
        sequence = 'ACDEFGHIKLMNPQRSTVWYACDEF'
        variants = repo_variants(sequence, self.best)
        self.assertEqual(len(variants), 25)
        for position, (variant, pos, aa0, aa1, _) in enumerate(variants):
            differ = [i for i, (a, b) in enumerate(zip(sequence, variant)) if a != b]
            self.assertEqual(differ, [position])
            self.assertEqual(pos, position)
            self.assertEqual(aa0, sequence[position])
            self.assertEqual(aa1, variant[position])
            self.assertEqual(len(variant), 25)
            self.assertTrue(set(variant) <= set('ACDEFGHIKLMNPQRSTVWY'))

    def test_substitution_never_returns_the_same_aminoacid(self):
        for aa in 'ACDEFGHIKLMNPQRSTVWY':
            self.assertNotEqual(self.best[aa], aa)


class ClassificationTests(unittest.TestCase):
    def test_epitope_match_uses_one_based_exact_coordinates(self):
        from data_pipeline.scripts.data_classification.epitope_classification import validate_exact_match
        protein = 'ACDEFGHIKLMNPQRSTVWY'
        self.assertTrue(validate_exact_match(protein, 'DEF', 3, 5))
        for start, end in [(4, 6), (0, 2), (19, 21)]:
            self.assertFalse(validate_exact_match(protein, 'DEF', start, end))

    def test_epitopes_at_both_window_boundaries_match_exactly(self):
        from data_pipeline.scripts.data_classification.epitope_classification import validate_exact_match
        window = 'ACDEFGHIKLMNPQRSTVWYACDEF'
        self.assertTrue(validate_exact_match(window, 'ACD', 1, 3))
        self.assertTrue(validate_exact_match(window, 'DEF', 23, 25))
        self.assertTrue(validate_exact_match(window, window, 1, 25))

    def test_position_score_is_centered_and_symmetric(self):
        from data_pipeline.scripts.data_classification.epitope_classification import compute_epitope_position_score
        centered = compute_epitope_position_score(1, 25, 10, 16, 25)
        left = compute_epitope_position_score(1, 25, 1, 7, 25)
        right = compute_epitope_position_score(1, 25, 19, 25, 25)
        self.assertEqual(centered, 0)
        self.assertLess(left, 0)
        self.assertAlmostEqual(left, -right)

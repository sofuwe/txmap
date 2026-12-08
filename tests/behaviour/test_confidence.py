"""4. Confidence in the draft: every row says how sure the chain is and which model answered.

Draft columns: Bank,TransactionID,MerchantName,Confidence,SourceModel,Source. Sort the
draft by Confidence and check the low rows first. A prediction is uncertain when its
confidence is below `--min-confidence` (default 0.7); `map` counts those on stderr.
"""

import re

from .helpers import DRAFT_HEADER, BehaviourTest, cmd, draft, rows

MODEL = "nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json"
KNOWN = ("td", "DOLLARAMA #1348   _F")
UNKNOWN = ("td", "ZQXW HOLDINGS   _F")
NEAR_MISS = ("td", "SHOPPERS DRUG MRT _F")


def uncertain_count(stderr):
    """The number in `map`'s stderr warning, or 0 when there is no warning."""
    found = re.search(r"(\d+) distinct descriptors below confidence", stderr)
    return int(found.group(1)) if found else 0


class Confidence(BehaviourTest):
    def setUp(self):
        super().setUp()
        cmd(
            "uv run txmap normalize tests/behaviour/data/raw/td.csv tests/behaviour/data/raw/meridiancu.csv -o tests/behaviour/data/normalized/all.csv"
        )
        cmd(
            "uv run txmap train tests/behaviour/data/out/labels.csv -o tests/behaviour/data/models/nearest_neighbour.json"
        )

    def map_all(self):
        return cmd(
            "uv run txmap map tests/behaviour/data/normalized/all.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json -o tests/behaviour/data/out/draft.csv"
        )

    def test_every_row_has_confidence_source_model_and_source(self):
        self.map_all()

        header, *body = rows("tests/behaviour/data/out/draft.csv")
        self.assertEqual(header, DRAFT_HEADER)
        for _, _, _, conf, model, src in body:
            self.assertRegex(conf, r"^[01]\.\d\d$", "2 decimals")
            self.assertTrue(model and src)

    def test_a_known_descriptor_is_confident_and_an_unknown_one_is_not(self):
        self.map_all()

        names = draft("tests/behaviour/data/out/draft.csv")
        self.assertGreaterEqual(names[KNOWN][1], 0.7)
        self.assertLess(names[UNKNOWN][1], 0.7)

    def test_source_model_is_the_model_value_as_typed_or_fallback(self):
        self.map_all()

        names = draft("tests/behaviour/data/out/draft.csv")
        self.assertEqual(names[KNOWN][2], MODEL)
        self.assertEqual(names[UNKNOWN][2:], ("fallback", "fallback"))

    def test_source_model_names_the_second_model_when_it_answers(self):
        cmd("uv run txmap train tests/behaviour/data/out/labels-eval.csv -o tests/behaviour/data/models/second.json")

        cmd(
            "uv run txmap map tests/behaviour/data/normalized/all.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json --model nearest-neighbour:tests/behaviour/data/models/second.json -o tests/behaviour/data/out/draft.csv"
        )

        names = draft("tests/behaviour/data/out/draft.csv")
        self.assertEqual(names[KNOWN][2], MODEL)
        self.assertEqual(
            names[UNKNOWN][:1] + names[UNKNOWN][2:3],
            ("Mystery Co", "nearest-neighbour:tests/behaviour/data/models/second.json"),
        )

    def test_review_flag_is_gone(self):
        result = cmd(
            "uv run txmap map tests/behaviour/data/normalized/all.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json -o tests/behaviour/data/out/draft.csv --review tests/behaviour/data/out/review.csv",
            fails=True,
        )

        self.assertEqual(result.returncode, 2)
        self.assertIn("--review", result.stderr)
        self.assertEqual(rows("tests/behaviour/data/normalized/all.csv")[0][0], "Bank")  # the input is untouched
        with self.assertRaises(FileNotFoundError):
            rows("tests/behaviour/data/out/draft.csv")

    def test_uncertain_descriptors_are_counted_on_stderr_once_each(self):
        """ZQXW HOLDINGS appears twice in the TD export, but it's one descriptor to check."""
        result = self.map_all()

        names = draft("tests/behaviour/data/out/draft.csv")
        self.assertEqual(uncertain_count(result.stderr), sum(conf < 0.7 for _, conf, *_ in names.values()))
        self.assertIn("Confidence", result.stderr)

    def test_min_confidence_moves_the_warning_but_not_the_draft(self):
        """At 1, anything short of a sure match is counted; at 0, nothing is. The draft is the same either way."""
        default = self.map_all()
        names = draft("tests/behaviour/data/out/draft.csv")
        strict = cmd(
            "uv run txmap map tests/behaviour/data/normalized/all.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json -o tests/behaviour/data/out/draft-strict.csv --min-confidence 1"
        )
        lax = cmd(
            "uv run txmap map tests/behaviour/data/normalized/all.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json -o tests/behaviour/data/out/draft-lax.csv --min-confidence 0"
        )

        self.assertGreater(uncertain_count(strict.stderr), uncertain_count(default.stderr))
        self.assertLess(names[NEAR_MISS][1], 1)
        self.assertEqual(uncertain_count(lax.stderr), 0)
        self.assertEqual(draft("tests/behaviour/data/out/draft-strict.csv"), names)
        self.assertEqual(draft("tests/behaviour/data/out/draft-lax.csv"), names)


class Round(BehaviourTest):
    """One round of the loop: map, fix the draft, eval with the same model, train on the fixed draft, map again.

    labels-fixed-draft.csv is this setup's draft after a human fixed two rows: ZQXW HOLDINGS is
    really "Mystery Co", and MOBILE DEPOSIT (confidently mapped to Mobil) is "Mobile Deposit".
    Its Confidence, SourceModel and Source columns are left stale, as they would be.
    """

    def setUp(self):
        super().setUp()
        cmd(
            "uv run txmap normalize tests/behaviour/data/raw/td.csv tests/behaviour/data/raw/meridiancu.csv -o tests/behaviour/data/normalized/all.csv"
        )
        cmd(
            "uv run txmap train tests/behaviour/data/out/labels.csv -o tests/behaviour/data/models/nearest_neighbour.json"
        )

    def test_eval_on_the_fixed_draft_counts_the_fixes_as_misses(self):
        result = cmd(
            "uv run txmap eval tests/behaviour/data/out/labels-fixed-draft.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json -v"
        )

        _, *fixed = rows("tests/behaviour/data/out/labels-fixed-draft.csv")
        self.assertIn(f"{len(fixed) - 3}/{len(fixed)}", result.stdout)  # 3 rows were fixed
        self.assertIn("Mystery Co", result.stdout)
        self.assertIn("Mobile Deposit", result.stdout)

    def test_training_on_the_fixed_draft_teaches_the_fixes(self):
        cmd(
            "uv run txmap train tests/behaviour/data/out/labels-fixed-draft.csv -o tests/behaviour/data/models/round-1.json"
        )

        cmd(
            "uv run txmap map tests/behaviour/data/normalized/all.csv --model nearest-neighbour:tests/behaviour/data/models/round-1.json -o tests/behaviour/data/out/draft.csv"
        )

        names = draft("tests/behaviour/data/out/draft.csv")
        self.assertEqual(names[UNKNOWN][0], "Mystery Co")
        self.assertEqual(names["td", "MOBILE DEPOSIT"][0], "Mobile Deposit")
        self.assertTrue(all(conf >= 0.7 for _, conf, *_ in names.values()), "nothing left to check")

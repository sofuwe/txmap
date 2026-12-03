"""5. Eval: `txmap eval` scores a chain of models on a labels CSV. It never trains.

Pass the same `--model` values you use with `map`, and labels the models weren't
trained on: eval then measures exactly what `map` will do on new transactions.

Here the model is trained on labels.csv, and labels-eval.csv is labels.csv plus
two rows. "Mystery Co" can't be guessed from its description, so there's always
at least one miss to show.
"""

from .helpers import BehaviourTest, cmd, merchants, rows


class Eval(BehaviourTest):
    def setUp(self):
        super().setUp()
        cmd(
            "uv run txmap train tests/behaviour/data/out/labels.csv -o tests/behaviour/data/models/nearest_neighbour.json"
        )

    def test_reports_accuracy_over_every_labelled_row(self):
        result = cmd(
            "uv run txmap eval tests/behaviour/data/out/labels-eval.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json"
        )

        _, *labels = rows("tests/behaviour/data/out/labels-eval.csv")
        self.assertIn("accuracy", result.stdout)
        self.assertRegex(result.stdout, rf"\b\d+/{len(labels)}\b")

    def test_verbose_lists_each_miss_with_expected_and_actual(self):
        quiet = cmd(
            "uv run txmap eval tests/behaviour/data/out/labels-eval.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json"
        )
        verbose = cmd(
            "uv run txmap eval tests/behaviour/data/out/labels-eval.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json -v"
        )

        self.assertNotIn("Mystery Co", quiet.stdout)
        self.assertIn("Mystery Co", verbose.stdout)
        self.assertIn("ZQXW HOLDINGS", verbose.stdout)

    def test_results_are_reproducible(self):
        first = cmd(
            "uv run txmap eval tests/behaviour/data/out/labels-eval.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json -v"
        )
        second = cmd(
            "uv run txmap eval tests/behaviour/data/out/labels-eval.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json -v"
        )

        self.assertEqual(first.stdout, second.stdout)

    def test_misses_are_exactly_the_rows_map_gets_wrong(self):
        """eval scores what map runs: same --model, same names."""
        result = cmd(
            "uv run txmap eval tests/behaviour/data/out/labels-eval.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json -v"
        )
        cmd(
            "uv run txmap map tests/behaviour/data/out/labels-eval.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json -o tests/behaviour/data/out/draft.csv"
        )

        names = merchants("tests/behaviour/data/out/draft.csv")
        _, *labels = rows("tests/behaviour/data/out/labels-eval.csv")
        wrong = [raw.strip() for bank, raw, truth in labels if names[bank, raw].casefold() != truth.casefold()]
        listed = [line.split("'")[1] for line in result.stdout.splitlines() if "expected" in line]
        self.assertEqual(listed, wrong)
        self.assertTrue(wrong)

    def test_model_is_required(self):
        result = cmd("uv run txmap eval tests/behaviour/data/out/labels-eval.csv", fails=True)

        self.assertEqual(result.returncode, 2)
        self.assertIn("--model is required", result.stderr)

    def test_labels_are_required(self):
        result = cmd(
            "uv run txmap eval --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json",
            fails=True,
        )

        self.assertEqual(result.returncode, 2)

    def test_eval_does_not_cross_validate(self):
        """There are no folds to choose: eval scores the models it's given."""
        result = cmd(
            "uv run txmap eval tests/behaviour/data/out/labels-eval.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json --folds 5",
            fails=True,
        )

        self.assertEqual(result.returncode, 2)
        self.assertIn("--folds", result.stderr)

    def test_a_labels_file_with_no_rows_is_an_error(self):
        result = cmd(
            "uv run txmap eval tests/behaviour/data/out/labels-empty.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json",
            fails=True,
        )

        self.assertEqual(result.returncode, 1)
        self.assertIn(
            "error: tests/behaviour/data/out/labels-empty.csv has no labelled rows to evaluate", result.stderr
        )

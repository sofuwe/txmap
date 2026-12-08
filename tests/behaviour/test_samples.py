"""6. Shipped samples: the *.example.* files in txmap/data/ agree with each other and back up the README demo.

These read the committed samples and write only to tests/behaviour/data/.
"""

from .helpers import BehaviourTest, cmd, merchants, predictions, rows


class Samples(BehaviourTest):
    def test_normalizing_the_sample_exports_reproduces_the_sample_standard_csv(self):
        cmd(
            "uv run txmap normalize txmap/data/raw/meridiancu.example.csv txmap/data/raw/td.example.csv -o tests/behaviour/data/normalized/samples.csv"
        )

        self.assertEqual(
            rows("tests/behaviour/data/normalized/samples.csv"), rows("txmap/data/normalized/all.example.csv")
        )

    def test_sample_model_is_up_to_date_with_the_sample_labels(self):
        """nearest_neighbour.example.json names things exactly as a model freshly trained on labels.example.csv does."""
        cmd("uv run txmap train txmap/data/out/labels.example.csv -o tests/behaviour/data/models/fresh.json")

        cmd(
            "uv run txmap map txmap/data/normalized/all.example.csv --model nearest-neighbour:txmap/data/models/nearest_neighbour.example.json -o tests/behaviour/data/out/draft-shipped.csv"
        )
        cmd(
            "uv run txmap map txmap/data/normalized/all.example.csv --model nearest-neighbour:tests/behaviour/data/models/fresh.json -o tests/behaviour/data/out/draft-fresh.csv"
        )

        self.assertEqual(
            predictions("tests/behaviour/data/out/draft-shipped.csv"),
            predictions("tests/behaviour/data/out/draft-fresh.csv"),
        )

    def test_readme_demo_mobil_from_both_banks(self):
        """README: TD's `MOBIL@  - 4361    _F` and Meridian's `POS Purchase Mobil 4361 Toronto Onca` are both Mobil."""
        cmd(
            "uv run txmap map txmap/data/normalized/all.example.csv --model nearest-neighbour:txmap/data/models/nearest_neighbour.example.json -o tests/behaviour/data/out/draft.csv"
        )

        names = merchants("tests/behaviour/data/out/draft.csv")
        self.assertEqual(names["td", "MOBIL@  - 4361    _F"], "Mobil")
        self.assertEqual(names["meridiancu", "POS Purchase Mobil 4361 Toronto Onca"], "Mobil")

    def test_readme_demo_eval_on_the_held_out_sample(self):
        """eval.example.csv holds descriptions the sample model wasn't trained on: some match closely, some miss."""
        result = cmd(
            "uv run txmap eval txmap/data/out/eval.example.csv --model nearest-neighbour:txmap/data/models/nearest_neighbour.example.json -v"
        )

        self.assertRegex(result.stdout, r"similar [1-9]")
        self.assertIn("expected", result.stdout)

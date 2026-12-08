"""7. Models: `map` and `eval` run the models named by `--model KIND:ARG`, in order.

A value is always `<kind>:<argument>`: `nearest-neighbour:<model file>` or
`llm:<Claude model>`. Each model either answers or passes; the first answer wins.
Bad values are usage errors (exit 2) caught before anything is read or sent,
and the message names the bad value and how to fix it.

Fixtures: tests/behaviour/data/models/fixture-without-kind.json is a model file
from before files said their kind; fixture-other-kind.json claims a kind this
txmap doesn't know. labels-conflict.csv names Dollarama differently from labels.csv.
"""

from .helpers import REPO, BehaviourTest, cmd, merchants, predictions

DRAFT = REPO / "tests/behaviour/data/out/draft.csv"
SUPPORTED = "claude-fable-5-2, claude-haiku-5-5, claude-opus-5-5, claude-sonnet-5-5"

# (command, text the error must contain). Every command is run once for `map` and once for `eval`.
INVALID = [
    (
        "--model tests/behaviour/data/models/nearest_neighbour.json",
        (
            "unknown model kind 'tests/behaviour/data/models/nearest_neighbour.json'. Write it as <kind>:<argument>, "
            "where <kind> is one of ['llm', 'nearest-neighbour']; "
            "e.g. --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json"
        ),
    ),
    ("--model nn:tests/behaviour/data/models/nearest_neighbour.json", "unknown model kind 'nn'"),
    (
        "--model llm",
        f"--model llm: no Claude model given. Write it as llm:<model>, where <model> is one of: {SUPPORTED}",
    ),
    ("--model llm:", "--model llm:: no Claude model given."),
    (
        "--model llm:claude-haku-5-5",
        f"--model llm:claude-haku-5-5: 'claude-haku-5-5' is not a supported Claude model. Use one of: {SUPPORTED}",
    ),
    ("--model llm:path/to/file.json", "'path/to/file.json' is not a supported Claude model."),
    (
        "--model nearest-neighbour",
        (
            "--model nearest-neighbour: no model file given. Write it as nearest-neighbour:<path>, "
            "and train one with `txmap train LABELS -o nearest_neighbour.json`"
        ),
    ),
    ("--model nearest-neighbour:", "--model nearest-neighbour:: no model file given."),
    (
        "--model llm:claude-haiku-5-5 --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json",
        "--model llm:claude-haiku-5-5 must come after every other model.",
    ),
]


class Models(BehaviourTest):
    def setUp(self):
        super().setUp()
        cmd(
            "uv run txmap normalize tests/behaviour/data/raw/td.csv tests/behaviour/data/raw/meridiancu.csv -o tests/behaviour/data/normalized/all.csv"
        )
        cmd(
            "uv run txmap train tests/behaviour/data/out/labels.csv -o tests/behaviour/data/models/nearest_neighbour.json"
        )
        cmd(
            "uv run txmap train tests/behaviour/data/out/labels-conflict.csv -o tests/behaviour/data/models/conflict.json"
        )

    def test_the_first_model_to_answer_wins(self):
        cmd(
            "uv run txmap map tests/behaviour/data/normalized/all.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json --model nearest-neighbour:tests/behaviour/data/models/conflict.json -o tests/behaviour/data/out/draft.csv"
        )
        self.assertEqual(merchants("tests/behaviour/data/out/draft.csv")["td", "DOLLARAMA #1348   _F"], "Dollarama")

        cmd(
            "uv run txmap map tests/behaviour/data/normalized/all.csv --model nearest-neighbour:tests/behaviour/data/models/conflict.json --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json -o tests/behaviour/data/out/draft.csv"
        )
        names = merchants("tests/behaviour/data/out/draft.csv")
        self.assertEqual(names["td", "DOLLARAMA #1348   _F"], "Dollarama Canada")
        self.assertEqual(names["td", "MOBIL@  - 4361    _F"], "Mobil")  # only the second model knows Mobil

    def test_invalid_model_values_are_rejected_before_anything_runs(self):
        for command in ("map tests/behaviour/data/normalized/all.csv", "eval tests/behaviour/data/out/labels-eval.csv"):
            for flags, message in INVALID:
                line = f"uv run txmap {command} {flags} -o tests/behaviour/data/out/draft.csv"
                if command.startswith("eval"):
                    line = line.removesuffix(" -o tests/behaviour/data/out/draft.csv")
                with self.subTest(line):
                    result = cmd(line, fails=True)

                    self.assertEqual(result.returncode, 2)
                    self.assertIn(f"txmap {command.split()[0]}: error: ", result.stderr)
                    self.assertIn(message, result.stderr)
                    self.assertFalse(DRAFT.exists())

    def test_removed_flags_are_rejected(self):
        for line in (
            "uv run txmap map tests/behaviour/data/normalized/all.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json --llm",
            "uv run txmap map tests/behaviour/data/normalized/all.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json --llm-model claude-haiku-5-5",
            "uv run txmap map tests/behaviour/data/normalized/all.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json --labels tests/behaviour/data/out/labels.csv",
            "uv run txmap eval tests/behaviour/data/out/labels-eval.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json --llm",
            "uv run txmap eval tests/behaviour/data/out/labels-eval.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json --llm-model claude-haiku-5-5",
            "uv run txmap eval tests/behaviour/data/out/labels-eval.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json --folds 5",
        ):
            with self.subTest(line):
                result = cmd(line, fails=True)

                self.assertEqual(result.returncode, 2)
                self.assertIn("unrecognized arguments", result.stderr)

    def test_a_model_file_from_before_files_said_their_kind_still_works(self):
        cmd(
            "uv run txmap map tests/behaviour/data/normalized/all.csv --model nearest-neighbour:tests/behaviour/data/models/fixture-without-kind.json -o tests/behaviour/data/out/draft-old.csv"
        )
        cmd(
            "uv run txmap map tests/behaviour/data/normalized/all.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json -o tests/behaviour/data/out/draft.csv"
        )

        self.assertEqual(
            predictions("tests/behaviour/data/out/draft-old.csv"), predictions("tests/behaviour/data/out/draft.csv")
        )

    def test_a_file_of_another_kind_is_rejected_with_the_value_to_use(self):
        result = cmd(
            "uv run txmap map tests/behaviour/data/normalized/all.csv --model nearest-neighbour:tests/behaviour/data/models/fixture-other-kind.json",
            fails=True,
        )

        self.assertEqual(result.returncode, 1)
        self.assertIn(
            "error: tests/behaviour/data/models/fixture-other-kind.json is a 'some-future-model' model, "
            "not 'nearest-neighbour'; pass it as "
            "--model some-future-model:tests/behaviour/data/models/fixture-other-kind.json",
            result.stderr,
        )

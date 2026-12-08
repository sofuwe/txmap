import csv
import json
import os
import tempfile
import unittest

from txmap.banks import clean, detect
from txmap.cli import main
from txmap.models.chain import Chain
from txmap.models.nearest_neighbour import NearestNeighbour

EXAMPLE_LABELS = os.path.join(os.path.dirname(__file__), "..", "txmap", "data", "out", "labels.example.csv")
EXAMPLE_MODEL = os.path.join(
    os.path.dirname(__file__), "..", "txmap", "data", "models", "nearest_neighbour.example.json"
)

TD_RAW = '"2026-07-10","MADINA SPICE      _F","5.88",,"16670.38"\n"2026-07-11","MOBILE DEPOSIT",,"100.00","16770.38"\n'

MERIDIAN_RAW = (
    " ID, Date, Account Name, Description1, Description2, Description3, Amount, Balance\n"
    '1,2026-11-05 12:00:00 AM,123-Chequing - 0,"POS Purchase Mobil 4361 Toronto Onca",'
    '"Other Reference # 117061","",-4.92,2253.32\n'
    '2,2026-11-06 12:00:00 AM,123-Chequing - 0,"e-Transfer Out","Service Charge 1.00",'
    '"Other Reference # 1",-901,1352.32\n'
)


class CleanTD(unittest.TestCase):
    def test_normalization(self):
        cases = {
            "DOLLARAMA #1348   _F": "DOLLARAMA",
            "QURANHIVE-    9.00_V": "QURANHIVE",
            "E-TRANSFER ***vtg": "E TRANSFER",
            "UP224 TFR-TO C/C": "UP224 TFR TO C C",  # digits inside a token are kept
            "VESTA  *CHATR     _V": "CHATR",
            "           Wise  MSP": "WISE",
            "TD ATM W/D    005413": "TD ATM W D",
        }
        for raw, want in cases.items():
            self.assertEqual(clean("td", raw), want, raw)


class CleanMeridian(unittest.TestCase):
    def test_normalization(self):
        cases = {
            "POS Purchase Mobil 4361 Toronto Onca": "MOBIL",  # city stripped
            "POS Purchase Bulk Barn 476 Mississ": "BULK BARN",  # cut-off city stripped
            "POS Purchase Truck 1 North York Onca": "TRUCK",  # two-word city
            "POS Purchase Sh Vending Richmond H": "SH VENDING",
            "Bill Payment CITY OF TORONTO": "CITY OF TORONTO",  # "OF <city>" kept
            "POS Purchase Islamic Society Of Mar": "ISLAMIC SOCIETY OF MAR",  # too short to strip
            "Pre-Authorized I3 INSTITUTE": "I3 INSTITUTE",
            "Bill Payment WYSE METER SOLUTIONS": "WYSE METER SOLUTIONS",
            "e-Transfer Out": "E TRANSFER OUT",
        }
        for raw, want in cases.items():
            self.assertEqual(clean("meridiancu", raw), want, raw)


class ModelTest(unittest.TestCase):
    def test_exact_variants_and_fallback(self):
        chain = Chain([NearestNeighbour.train([("td", "DOLLARAMA #1348   _F", "Dollarama")])])

        merchant_actual, *_ = chain.predict("td", "DOLLARAMA #9999   _F")
        self.assertEqual(merchant_actual, "Dollarama")

        actual = chain.predict("td", "ZZZ UNKNOWN   _F")
        self.assertEqual(actual, ("Zzz Unknown", 0.0, "fallback", "fallback"))

    def test_nearest_neighbour_abstains_below_threshold(self):
        from txmap.models import Context

        nn = NearestNeighbour.train([("td", "DOLLARAMA #1348   _F", "Dollarama")])
        self.assertIsNone(nn.predict(Context("td", "ZZZ UNKNOWN   _F", "ZZZ UNKNOWN")))

    def test_saved_file_has_kind_and_loads_back(self):
        nn = NearestNeighbour.train([("td", "DOLLARAMA #1348   _F", "Dollarama")])
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "nn.json")
            nn.save(path)
            with open(path) as f:
                self.assertEqual(next(iter(json.load(f))), "kind")  # "kind" comes first
            self.assertEqual(NearestNeighbour.load(path).entries, nn.entries)

    def test_file_without_kind_loads_and_other_kinds_are_rejected(self):
        entries = [{"bank": "td", "key": "DOLLARAMA", "merchant": "Dollarama"}]
        with tempfile.TemporaryDirectory() as d:
            old, other = os.path.join(d, "model.json"), os.path.join(d, "other.json")
            with open(old, "w") as f:
                json.dump({"entries": entries}, f)
            with open(other, "w") as f:
                json.dump({"kind": "llm", "entries": entries}, f)
            self.assertEqual(NearestNeighbour.load(old).entries, entries)
            with self.assertRaises(SystemExit) as cm:
                NearestNeighbour.load(other)
            self.assertEqual(
                cm.exception.code,
                f"error: {other} is a 'llm' model, not 'nearest-neighbour'; pass it as --model llm:{other}",
            )

    def test_first_answer_wins(self):
        first = NearestNeighbour.train([("td", "DOLLARAMA #1348   _F", "Dollarama Inc")])
        second = NearestNeighbour.train(
            [("td", "DOLLARAMA #1348   _F", "Dollarama"), ("td", "MOBIL@  - 4361    _F", "Mobil")]
        )
        chain = Chain([first, second], ["nearest-neighbour:first.json", "nearest-neighbour:second.json"])
        self.assertEqual(
            chain.predict("td", "DOLLARAMA #1   _F"), ("Dollarama Inc", 1.0, "exact", "nearest-neighbour:first.json")
        )
        self.assertEqual(
            chain.predict("td", "MOBIL@  - 1    _F"), ("Mobil", 1.0, "exact", "nearest-neighbour:second.json")
        )

    def test_two_models_that_both_know_a_descriptor_report_the_first(self):
        nn = NearestNeighbour.train([("td", "DOLLARAMA #1348   _F", "Dollarama")])
        chain = Chain([nn, nn], ["nearest-neighbour:a.json", "nearest-neighbour:b.json"])
        self.assertEqual(chain.predict("td", "DOLLARAMA #1   _F").source_model, "nearest-neighbour:a.json")

    def test_from_specs_reports_entries_exactly_as_typed(self):
        from txmap.models import parse_chain

        typed = f"nearest-neighbour:{EXAMPLE_MODEL}"
        chain = Chain.from_specs(parse_chain([typed]))
        self.assertEqual(chain.predict("td", "MOBIL@  - 1    _F").source_model, typed)


MODELS = "claude-fable-5-2, claude-haiku-5-5, claude-opus-5-5, claude-sonnet-5-5"


class ModelValueTest(unittest.TestCase):
    """`--model <kind>:<argument>` parsing and chain validation (SPEC-02, Invalid values)."""

    def assertRejected(self, values, message):
        from txmap.models import ModelSpecError, parse_chain

        with self.assertRaises(ModelSpecError) as cm:
            parse_chain(values)
        self.assertEqual(str(cm.exception), message)

    def test_valid_values(self):
        from txmap.models import ModelSpec, parse_chain

        self.assertEqual(
            parse_chain(["nearest-neighbour:out/nn.json", "llm:claude-haiku-5-5"]),
            [
                ModelSpec("nearest-neighbour", "out/nn.json", "nearest-neighbour:out/nn.json"),
                ModelSpec("llm", "claude-haiku-5-5", "llm:claude-haiku-5-5"),
            ],
        )

    def test_splits_on_first_colon_so_paths_can_contain_one(self):
        from txmap.models import parse_model_value

        self.assertEqual(parse_model_value("nearest-neighbour:a:b.json").argument, "a:b.json")

    def test_model_is_required(self):
        self.assertRejected(
            [],
            "--model is required, e.g. --model nearest-neighbour:nearest_neighbour.json "
            "(train one with `txmap train LABELS -o nearest_neighbour.json`)",
        )

    def test_bare_path_is_an_unknown_kind_with_a_suggestion(self):
        self.assertRejected(
            ["out/nn.json"],
            "--model out/nn.json: unknown model kind 'out/nn.json'. Write it as <kind>:<argument>, "
            "where <kind> is one of ['llm', 'nearest-neighbour']; e.g. --model nearest-neighbour:out/nn.json",
        )

    def test_unknown_kind(self):
        self.assertRejected(
            ["nn:out/nn.json"],
            "--model nn:out/nn.json: unknown model kind 'nn'. Write it as <kind>:<argument>, "
            "where <kind> is one of ['llm', 'nearest-neighbour']",
        )

    def test_llm_without_a_claude_model(self):
        for value in ("llm", "llm:"):
            self.assertRejected(
                [value],
                f"--model {value}: no Claude model given. Write it as llm:<model>, "
                f"where <model> is one of: {MODELS} (e.g. --model llm:claude-haiku-5-5)",
            )

    def test_unsupported_claude_model(self):
        for bad in ("claude-haku-5-5", "path/to/file.json"):
            self.assertRejected(
                [f"llm:{bad}"],
                f"--model llm:{bad}: '{bad}' is not a supported Claude model. "
                f"Use one of: {MODELS} (e.g. --model llm:claude-haiku-5-5)",
            )

    def test_nearest_neighbour_without_a_file(self):
        for value in ("nearest-neighbour", "nearest-neighbour:"):
            self.assertRejected(
                [value],
                f"--model {value}: no model file given. Write it as nearest-neighbour:<path>, "
                "and train one with `txmap train LABELS -o nearest_neighbour.json`",
            )

    def test_values_are_checked_before_order(self):
        self.assertRejected(
            ["llm:claude-haiku-5-5", "nn.json"],
            "--model nn.json: unknown model kind 'nn.json'. Write it as <kind>:<argument>, "
            "where <kind> is one of ['llm', 'nearest-neighbour']; e.g. --model nearest-neighbour:nn.json",
        )

    def test_llm_must_come_last(self):
        self.assertRejected(
            ["llm:claude-haiku-5-5", "nearest-neighbour:nn.json", "llm:claude-opus-5-5"],
            "--model llm:claude-haiku-5-5 must come after every other model.\n"
            "The LLM answers every descriptor at confidence 0.5, so the models after it would never be asked,\n"
            "even for exact matches at 1.0 (and every row would be sent to the Anthropic API).\n"
            "Move it to the end: --model nearest-neighbour:nn.json --model llm:claude-haiku-5-5 "
            "--model llm:claude-opus-5-5",
        )

    def test_several_llms_at_the_end_or_alone_are_fine(self):
        from txmap.models import parse_chain

        parse_chain(["nearest-neighbour:nn.json", "llm:claude-haiku-5-5", "llm:claude-opus-5-5"])
        parse_chain(["llm:claude-haiku-5-5", "llm:claude-opus-5-5"])


def run_cli(content, *args, name="in.csv"):
    """Write content to a temp file, run `txmap <args> <file> -o <out>`, return output rows."""
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, name), os.path.join(d, "out.csv")
        with open(src, "w") as fo:
            fo.write(content)
        main([*args, src, "-o", out])
        with open(out, newline="") as fi:
            return list(csv.reader(fi))


class NormalizeTest(unittest.TestCase):
    def test_detect(self):
        self.assertEqual(detect(list(csv.reader(TD_RAW.splitlines()))), "td")
        self.assertEqual(detect(list(csv.reader(MERIDIAN_RAW.splitlines()))), "meridiancu")
        self.assertIsNone(detect([["something", "else"]]))

    def test_td(self):
        rows = run_cli(TD_RAW, "normalize")
        self.assertEqual(
            rows,
            [
                ["Bank", "TransactionID", "Date", "Amount"],
                ["td", "MADINA SPICE      _F", "2026-07-10", "-5.88"],
                ["td", "MOBILE DEPOSIT", "2026-07-11", "100.00"],
            ],
        )

    def test_meridiancu(self):
        rows = run_cli(MERIDIAN_RAW, "normalize")
        self.assertEqual(
            rows,
            [
                ["Bank", "TransactionID", "Date", "Amount"],
                ["meridiancu", "POS Purchase Mobil 4361 Toronto Onca", "2026-11-05", "-4.92"],
                ["meridiancu", "e-Transfer Out", "2026-11-06", "-901"],
            ],
        )

    def test_unknown_bank_exits(self):
        with self.assertRaises(SystemExit):
            run_cli("a,b\n1,2\n", "normalize")


class MapTest(unittest.TestCase):
    def test_labels_draft(self):
        normalized = (
            "Bank,TransactionID,Date,Amount\n"
            "td,METRO  728        _F,2026-01-01,-9.99\n"
            "meridiancu,POS Purchase Mobil 4361 Toronto Onca,2026-11-05,-4.92\n"
        )
        with tempfile.TemporaryDirectory() as d:
            model = os.path.join(d, "nn.json")
            main(["train", EXAMPLE_LABELS, "-o", model])
            rows = run_cli(normalized, "map", "--model", f"nearest-neighbour:{model}")
        self.assertEqual(
            rows,
            [
                ["Bank", "TransactionID", "MerchantName", "Confidence", "SourceModel", "Source"],
                ["td", "METRO  728        _F", "Metro", "1.00", f"nearest-neighbour:{model}", "exact"],
                [
                    "meridiancu",
                    "POS Purchase Mobil 4361 Toronto Onca",
                    "Mobil",
                    "1.00",
                    f"nearest-neighbour:{model}",
                    "exact",
                ],
            ],
        )

    def test_rejects_raw_export(self):
        with self.assertRaises(SystemExit):
            run_cli(TD_RAW, "map", "--model", "nearest-neighbour:txmap/data/models/nearest_neighbour.example.json")


if __name__ == "__main__":
    unittest.main()


class _FakeBlock:
    type = "text"

    def __init__(self, text):
        self.text = text


class _FakeClient:
    """Stands in for anthropic.Anthropic(); records prompts and returns a fixed merchant."""

    def __init__(self, merchant):
        self.merchant, self.prompts = merchant, []
        self.stop_reason = "end_turn"
        self.beta = self
        self.messages = self

    def create(self, **kw):
        self.prompts.append(kw["messages"][0]["content"])
        resp = type("R", (), {})()
        resp.stop_reason = self.stop_reason
        resp.content = [_FakeBlock(json.dumps({"merchant": self.merchant}))] if self.stop_reason == "end_turn" else []
        return resp


class LLMFallback(unittest.TestCase):
    def setUp(self):
        from txmap.models.llm import LLMCache, LLMModel

        self.tmp = tempfile.mkdtemp()
        self.client = _FakeClient("Fresh Palace Supermarket")
        self.cache = LLMCache(os.path.join(self.tmp, "cache.json"))
        self.llm = LLMModel("claude-opus-5-5", self.cache, client=self.client)
        self.nn = NearestNeighbour.train([("meridiancu", "POS Purchase Bulk Barn 476 Mississ", "Bulk Barn")])
        self.chain = Chain([self.nn, self.llm])

    def test_unmatched_descriptor_goes_to_llm_with_examples(self):
        got = self.chain.predict("meridiancu", "POS Purchase Fresh Palace Supermark")
        self.assertEqual(got, ("Fresh Palace Supermarket", 0.5, "llm", "llm"))
        self.assertIn("BULK BARN -> Bulk Barn", self.client.prompts[0])

    def test_matched_descriptor_skips_llm(self):
        got = self.chain.predict("meridiancu", "POS Purchase Bulk Barn 476 Mississ")
        self.assertEqual(got[2], "exact")
        self.assertEqual(self.client.prompts, [])

    def test_refusal_abstains_to_fallback(self):
        self.client.stop_reason = "refusal"
        got = self.chain.predict("meridiancu", "POS Purchase Fresh Palace Supermark")
        self.assertEqual(got, ("Fresh Palace Supermark", 0.0, "fallback", "fallback"))

    def test_llm_only_chain_sends_no_examples(self):
        Chain([self.llm]).predict("meridiancu", "POS Purchase Fresh Palace Supermark")
        self.assertIn("(none)", self.client.prompts[0])

    def test_answers_are_cached(self):
        from txmap.models.llm import LLMCache, LLMModel

        self.chain.predict_all([("meridiancu", "POS Purchase Fresh Palace Supermark")])  # saves the cache
        again = LLMModel("claude-opus-5-5", LLMCache(self.cache.path), client=self.client)
        Chain([self.nn, again]).predict("meridiancu", "POS Purchase Fresh Palace Supermark")
        self.assertEqual((len(self.client.prompts), again.calls), (1, 0))

    def test_llm_entries_share_one_cache(self):
        from txmap.models.llm import LLMModel

        haiku_client = _FakeClient("Fresh Palace")
        haiku = LLMModel("claude-haiku-5-5", self.cache, client=haiku_client)
        haiku_client.stop_reason = "refusal"  # haiku abstains, so opus is asked next
        Chain([self.nn, haiku, self.llm]).predict_all([("meridiancu", "POS Purchase Fresh Palace Supermark")])
        with open(self.cache.path) as f:
            saved = json.load(f)
        self.assertEqual(list(saved.values()), ["Fresh Palace Supermarket"])
        self.assertEqual((haiku.calls, self.llm.calls), (1, 1))

    def test_missing_api_key_exits_with_message(self):
        def no_key(**kw):
            raise TypeError('"Could not resolve authentication method. Expected one of api_key, ..."')

        self.client.create = no_key
        with self.assertRaises(SystemExit) as cm:
            self.chain.predict("meridiancu", "POS Purchase Fresh Palace Supermark")
        self.assertIn("ANTHROPIC_API_KEY", str(cm.exception.code))

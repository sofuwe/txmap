"""Turn raw exports from financial institutions (FIs) into merchant names.

Pipeline:
  normalize  raw export(s)                -> normalized CSV (Bank,TransactionID,Date,Amount)
  map        normalized CSV               -> draft (Bank,TransactionID,MerchantName)
  train      merchant names file          -> nearest-neighbour model file
  eval       merchant names file + models -> accuracy of the chain of models
"""

import argparse
import contextlib
import csv
import sys
from collections import Counter

from .banks import BANKS, STANDARD_COLUMNS, detect
from .constants import LLM, LLM_MODELS, NEAREST_NEIGHBOUR
from .models import ModelSpecError, parse_chain
from .models.chain import Chain
from .models.nearest_neighbour import NearestNeighbour

MODEL_HELP = (
    "a model to run, as KIND:ARG, where KIND is the model type; repeat to chain them (first answer wins). "
    f"{NEAREST_NEIGHBOUR}:PATH is a file from `txmap train`; "
    f"{LLM}:CLAUDE_MODEL asks Claude ({', '.join(LLM_MODELS)}) and sends descriptors to the Anthropic API. "
    "LLM entries go last"
)
MAP_COLUMNS = ["Bank", "TransactionID", "MerchantName"]


def read_labels(path):
    with open(path, newline="") as f:
        return [(r["Bank"], r["TransactionID"], r["MerchantName"]) for r in csv.DictReader(f)]


def read_normalized(path):
    """Yield standard rows from a normalized CSV."""
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        missing = {"Bank", "TransactionID"} - set(reader.fieldnames or [])
        if missing:
            sys.exit(f"error: {path} is missing {sorted(missing)}; run `txmap normalize` on raw exports first")
        yield from reader


def _open_out(path):
    """Open the output file, or stdout (left open) when no path is given."""
    return open(path, "w", newline="") if path else contextlib.nullcontext(sys.stdout)


def cmd_normalize(args):
    if args.bank and args.bank not in BANKS:
        sys.exit(f"error: unknown bank {args.bank!r}; known: {sorted(BANKS)}")
    with _open_out(args.output) as out:
        w = csv.DictWriter(out, fieldnames=STANDARD_COLUMNS)
        w.writeheader()
        for path in args.inputs:
            with open(path, newline="") as f:
                rows = list(csv.reader(f))
            bank = args.bank or detect(rows)
            if not bank:
                sys.exit(f"error: can't tell which bank {path} is from; pass --bank one of {sorted(BANKS)}")
            n = 0
            for row in BANKS[bank]["parse"](rows):
                w.writerow(row)
                n += 1
            print(f"{path}: {n} transactions ({bank})", file=sys.stderr)


def load_chain(args):
    """Parse and check every --model value (a usage error, before any file is read), then load the models."""
    try:
        specs = parse_chain(args.model)
    except ModelSpecError as e:
        args.parser.error(str(e))
    return Chain.from_specs(specs)


def cmd_map(args):
    chain = load_chain(args)
    rows = list(read_normalized(args.input))
    preds = chain.predict_all([(r["Bank"], r["TransactionID"]) for r in rows])
    review = {}
    with _open_out(args.output) as out:
        w = csv.DictWriter(out, fieldnames=MAP_COLUMNS)
        w.writeheader()
        for row, (merchant, conf, src) in zip(rows, preds):
            bank, raw = row["Bank"], row["TransactionID"]
            w.writerow({"Bank": bank, "TransactionID": raw, "MerchantName": merchant})
            if conf < args.min_confidence:
                review[(bank, raw.strip())] = (merchant, conf, src)
    if review:
        print(
            f"{len(review)} distinct descriptors below confidence {args.min_confidence}; "
            f"check them before adding to your labels.",
            file=sys.stderr,
        )
        if args.review:
            with open(args.review, "w", newline="") as f:
                rw = csv.writer(f)
                rw.writerow(["Bank", "TransactionID", "MerchantName", "Confidence"])
                for (bank, raw), (m, c, _) in sorted(review.items()):
                    rw.writerow([bank, raw, m, f"{c:.2f}"])


def cmd_train(args):
    NearestNeighbour.train(read_labels(args.labels)).save(args.output)
    print(f"saved model to {args.output}", file=sys.stderr)


def cmd_eval(args):
    """Score a chain of models on a labelled file. Never trains: pass labels the models weren't trained on."""
    chain = load_chain(args)
    rows = read_labels(args.labels)
    if not rows:
        sys.exit(f"error: {args.labels} has no labelled rows to evaluate")
    preds = chain.predict_all([(b, r) for b, r, _ in rows])
    correct = 0
    misses = []
    by_src, ok_by_src = Counter(), Counter()
    for (bank, raw, truth), (pred, _, src) in zip(rows, preds):
        by_src[src] += 1
        if pred.casefold() == truth.casefold():
            correct += 1
            ok_by_src[src] += 1
        else:
            misses.append((raw.strip(), truth, pred, src))
    distinct = len({(b, r.strip()) for b, r, _ in rows})
    print(f"accuracy: {correct}/{len(rows)} = {correct / len(rows):.1%} ({distinct} distinct descriptors)")
    print("  by source: " + ", ".join(f"{s} {ok_by_src[s]}/{n}" for s, n in by_src.most_common()))
    for llm in chain.llms:
        print(f"  LLM: {llm.calls} API calls ({llm.claude_model}); the rest came from the cache")
    if args.verbose:
        for raw, truth, pred, src in misses:
            print(f"  {raw!r}: expected {truth!r}, got {pred!r} [{src}]")


def main(argv=None):
    p = argparse.ArgumentParser(prog="txmap", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    # COMMAND: `normalize`
    #
    n = sub.add_parser(
        "normalize", help="convert raw export(s) into one normalized CSV (Bank,TransactionID,Date,Amount)"
    )
    n.add_argument("inputs", nargs="+", help="raw export CSV(s); the FI is detected from each file's shape")
    n.add_argument("-o", "--output")
    n.add_argument("--bank", help=f"force the FI for all inputs ({', '.join(sorted(BANKS))})")
    n.set_defaults(fn=cmd_normalize)

    # COMMAND: `map`
    #
    m = sub.add_parser("map", help="add MerchantName to a normalized CSV, producing a draft")
    m.add_argument("input", help="normalized CSV from `txmap normalize`")
    m.add_argument("-o", "--output")
    m.add_argument("--model", action="append", metavar="KIND:ARG", help=MODEL_HELP)
    m.add_argument("--review", help="write uncertain predictions here for review")
    m.add_argument("--min-confidence", type=float, default=0.7)
    m.set_defaults(fn=cmd_map, parser=m)

    # COMMAND: `train`
    #
    t = sub.add_parser("train", help="train a model from a merchant names file (Bank,TransactionID,MerchantName)")
    t.add_argument("labels")
    t.add_argument("-o", "--output", default="nearest_neighbour.json")
    t.set_defaults(fn=cmd_train)

    # COMMAND: `eval`
    #
    e = sub.add_parser("eval", help="accuracy of a chain of models on a merchant names file (it never trains)")
    e.add_argument("labels", help="merchant names file to score; use rows the models were not trained on")
    e.add_argument("--model", action="append", metavar="KIND:ARG", help=MODEL_HELP)
    e.add_argument("-v", "--verbose", action="store_true", help="list every miss")
    e.set_defaults(fn=cmd_eval, parser=e)

    args = p.parse_args(argv)
    args.fn(args)
    return 0

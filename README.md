# txmap

`txmap` turns messy transaction descriptors into clean merchant names.

Exports from a financial institution (FI) show cryptic text like
`MOBIL@  - 4361    _F` or `POS Purchase Bulk Barn 476 Mississ`. `txmap` maps
each one to a readable merchant name such as `Mobil` or `Bulk Barn`. It learns
from a small set of merchant names that you have checked. It first strips out
FI-specific noise like store numbers, dates and reference codes, then finds the
closest match among the merchant names it knows. The core is pure Python and has
no dependencies. You can also add Claude as a second model
(`--model llm:<claude-model>`) to name descriptors that have no close match.

Supported FIs: **TD Canada Trust** (`td`) and **Meridian Credit Union** (`meridiancu`).

## Demo

![txmap demo: normalize, map and eval on the sample data](docs/demo.gif)

The demo runs the whole pipeline on the sample files that ship with the repo:

1. **`normalize`** reads a TD export and a Meridian export, which have
   different formats, and combines them into one normalized CSV.
2. **`train`** turns the sample merchant names into a nearest-neighbour model file.
3. **`map`** gives each transaction a merchant name using that model, with a
   confidence and the model that answered. For example, `MOBIL@  - 4361    _F`
   from TD and `POS Purchase Mobil 4361 Toronto Onca` from Meridian both become
   `Mobil`.
4. **`eval`** scores the same model on held-out merchant names it wasn't trained
   on (`eval.example.csv`), broken down by how each name was found. `-v` lists
   each miss.

The sample model gets 11 of the 14 held-out rows right (78.6%). The three misses
are merchants it has never seen, which is where adding
`--model llm:<claude-model>` helps. To re-record the demo, run
`uv run --with pillow python scripts/make_demo_gif.py . docs/demo.gif` (macOS).

## How it works

```
raw exports ──normalize──▶ normalized CSV ──map──▶ draft ──(you fix it)──▶ merchant names file
                                              ▲                                      │
                                              └── nearest_neighbour.json ◀──train────┘

(Your fixed draft is a merchant names file, such as `labels.csv`.)
```

### 1. `normalize`: raw exports to a normalized CSV

**Input:** one or more raw exports straight from your FI. Every FI uses
different columns. `txmap` recognises the FI from the file's shape, or you can
pass `--bank`.

| FI | Export format |
|---|---|
| `td` | No header: `Date, Description, Out, In, Balance` |
| `meridiancu` | Header: `ID, Date, Account Name, Description1, Description2, Description3, Amount, Balance` |

Keep raw exports in `txmap/data/raw/`. Git ignores that folder, except for
`*.example.csv` files.

**Output:** one CSV with the same columns for every FI:

```csv
Bank,TransactionID,Date,Amount
td,MOBIL@  - 4361    _F,2026-09-28,-45.10
meridiancu,POS Purchase Bulk Barn 476 Mississ,2026-11-05,-4.92
```

- `TransactionID` is the raw descriptor from the FI. It is not a unique ID.
- `Amount` is negative for money going out.
- `Date` is `YYYY-MM-DD`.

### 2. `train`: merchant names to a model file

**Input:** a merchant names file (see [Merchant names file](#merchant-names-file)).

**Output:** a nearest-neighbour model file, `nearest_neighbour.json` by default.
Training is deterministic: the same merchant names always give the same file.

### 3. `map`: normalized CSV to a draft

**Input:** the normalized CSV from `normalize`, and one or more models given with
`--model KIND:ARG`:

| `--model` | What it does |
|---|---|
| `nearest-neighbour:PATH` | Matches against your merchant names, using a file from `txmap train`. |
| `llm:CLAUDE_MODEL` | Asks Claude (`claude-fable-5-2`, `claude-haiku-5-5`, `claude-opus-5-5` or `claude-sonnet-5-5`). Sends descriptors to the Anthropic API. |

The models run in the order given. Each one either answers or abstains, and the
first answer wins. Both parts of a value are always required, and `llm` entries
must come last. See [ARCHITECTURE.md](./ARCHITECTURE.md#the-chain-of-models) for
how the chain of models works.

**Output:** a draft with one row per transaction: its FI and descriptor, the
predicted `MerchantName`, and how it was predicted:

```csv
Bank,TransactionID,MerchantName,Confidence,SourceModel,Source
td,MOBIL@  - 4361    _F,Mobil,1.00,nearest-neighbour:nearest_neighbour.json,exact
td,ZQXW HOLDINGS   _F,Zqxw Holdings,0.00,fallback,fallback
```

- `Confidence` (0.00–1.00) is how sure the models are that the name is right.
- `SourceModel` is the `--model` value that answered, exactly as you typed it,
  or `fallback` when no model had an answer and the name was made from the
  descriptor itself.
- `Source` is how it was matched: `exact`, `exact-other-bank`, `similar`, `llm`
  or `fallback`.

Sort the draft by `Confidence` and check the low rows first. `map` also counts the
descriptors below `--min-confidence` (default `0.7`) on stderr. The draft is a
merchant names file as it is (`train` and `eval` ignore the extra columns), so
after fixing it you can train on it directly. See
[Improving the model, round by round](#improving-the-model-round-by-round).
`txmap` never writes to `labels.csv` itself.

### 4. `eval`: how well a chain of models does

`eval` runs the same `--model` chain as `map` on a merchant names file and
reports how many predicted names match the merchant names in the file. It never
trains, so **give it rows the models weren't trained on**, such as next month's
merchant names before you add them. Scored on its own training data, a model
looks nearly perfect and the number means nothing. `txmap/data/out/eval.example.csv` is a held-out sample for the shipped
model.

### Improving the model, round by round

Each round, usually after adding a new month's exports to your normalized CSV:

```sh
# 1. Map with the current model
uv run txmap map normalized.csv --model nearest-neighbour:model.json -o merchantmap.csv
# 2. Fix merchantmap.csv: sort by Confidence and check the low rows first
# 3. Score the model that made the draft against your fixes
uv run txmap eval merchantmap.csv --model nearest-neighbour:model.json
# accuracy: X% = the share of rows you didn't have to fix
# 4. Teach the model your fixes
uv run txmap train merchantmap.csv -o model.json
```

Then start the next round. Accuracy should go up from round to round.

- **Run `eval` before `train`.** Once the model has been trained on
  `merchantmap.csv`, scoring it on that same file gives nearly 100% and tells you nothing.
- **Train on everything you've fixed so far.** `train` replaces the model, so
  keep your normalized CSV cumulative (all months). Then the draft, and the
  model trained on it, cover every round.
- With a cumulative CSV, earlier rounds' rows are exact matches, so the accuracy
  measures this round's labelling effort, not how the model does on merchants it
  has never seen. Use a held-out file such as `eval.example.csv` for that.

### Merchant names file

A merchant names file is CSV rows of `Bank,TransactionID,MerchantName`. Any extra
columns are ignored.

- `txmap/data/out/labels.example.csv` is a small sample that is committed to git.
- Your own merchant names go in `txmap/data/out/labels.csv`. Git ignores this
  file, so your transaction history stays private.

To start your own file, copy the sample and add rows:

```sh
cp txmap/data/out/labels.example.csv txmap/data/out/labels.csv
```

Commands take the merchant names file as a path, so pass whichever file you mean.

> **Older wording in the CLI.** These docs use the terms in
> [spec/GLOSSARY.md](./spec/GLOSSARY.md). The CLI's help text and messages
> haven't been renamed yet, so the terminal still says "labels" for the merchant
> names file (for example the `labels` argument of `train`, "adding to your
> labels", "no labelled rows"), "bank" for the financial institution (FI)
> (`--bank`, "unknown bank"), and "kind" for the model type (`KIND:ARG`). They
> mean the same things.

## Architecture

See [ARCHITECTURE.md](./ARCHITECTURE.md)

## Day-to-day commands

Set up the environment (installs Python 3.13 if needed):

```sh
uv sync                     # core (no runtime dependencies)
uv sync --extra llm         # adds `anthropic` for --model llm:<claude-model>
```

Normalize raw exports. Pass several files to combine them:

```sh
uv run txmap normalize txmap/data/raw/td-2026-11.csv txmap/data/raw/meridiancu-2026-11.csv -o txmap/data/normalized/all.csv
```

Train a model from your merchant names (re-run this whenever you add some):

```sh
uv run txmap train txmap/data/out/labels.csv -o txmap/data/models/nearest_neighbour.json
```

Map transactions to merchant names (every row gets a `Confidence`, so sort by it to find the ones to check):

```sh
uv run txmap map txmap/data/normalized/all.csv \
  --model nearest-neighbour:txmap/data/models/nearest_neighbour.json \
  -o txmap/data/out/draft.csv
```

Add Claude after it to name descriptors with no close match (needs
`uv sync --extra llm` and `ANTHROPIC_API_KEY`):

```sh
uv run txmap map txmap/data/normalized/all.csv \
  --model nearest-neighbour:txmap/data/models/nearest_neighbour.json \
  --model llm:claude-haiku-5-5 \
  -o txmap/data/out/draft.csv
```

Check accuracy on merchant names the model wasn't trained on (`-v` lists the misses):

```sh
uv run txmap eval txmap/data/out/eval.example.csv \
  --model nearest-neighbour:txmap/data/models/nearest_neighbour.example.json -v
```

Run the tests:

```sh
# Run all tests
uv run python -m unittest
# Run specific tests
uv run python -m unittest discover -s tests/behaviour -t . -v     # behaviour spec only, readable output
uv run python -m unittest tests.test_txmap.CleanMeridian          # one class
uv run python -m unittest tests.test_txmap.LLMFallback.test_answers_are_cached  # one test
```

Lint and format with [ruff](https://docs.astral.sh/ruff/) (installed by `uv sync`
as a dev dependency; settings are under `[tool.ruff]` in `pyproject.toml`):

```sh
uv run ruff check .
uv run ruff check --fix .   # apply the safe automatic fixes
uv run ruff format
```

Add a dependency:

```sh
uv add <package>
```

## Adding an FI

In `txmap/banks.py`:

1. Write a parser that turns the FI's export rows into normalized rows.
2. Write a cleaner that strips the FI's noise from descriptors.
3. Register both in `BANKS`.
4. Teach `detect()` to recognise the FI's export.

Add a sample export as `txmap/data/raw/<bank>.example.csv` and a few rows to
`txmap/data/out/labels.example.csv`. Then regenerate the sample model with
`uv run txmap train txmap/data/out/labels.example.csv -o txmap/data/models/nearest_neighbour.example.json`,
and add a few held-out rows to `txmap/data/out/eval.example.csv`.

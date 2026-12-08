# Spec: txmap Public Interface — V3

Status: shipped. V1 described the code at `cccb5d5`. V2 folds in
[SPEC-02-model-chain.md](./SPEC-02-model-chain.md) (`--model KIND:ARG` chains for
`map` and `eval`; neither trains). V3 folds in
[SPEC-03-draft-confidence.md](./SPEC-03-draft-confidence.md) (`--review` removed;
every draft row has `Confidence`, `SourceModel` and `Source`).

## Objective

Write down what `txmap` promises its users today, as one reference. It does not
propose any change. Later changes get delta specs against this file (for
example [SPEC-02-model-chain.md](./SPEC-02-model-chain.md)). Once a change ships,
it is folded back in here.

This spec serves [MISSION.md](./MISSION.md). It records the stable, tested
public contract that the mission's fourth principle relies on.

**Who it's for:**

- The maintainer, who needs to tell an intended change from an accidental break.
- A contributor, who needs to know what they must keep stable.
- Anyone writing a delta spec, who needs the "Current Behavior" section to link to.

**What counts as public interface:**

1. The `txmap` command: subcommands, arguments, defaults, stdout and stderr,
   exit codes, and the full `--help` text of `txmap` and every subcommand
   (descriptions, help sentences and metavars, not only flag names).
   Behaviour tests don't cover `--help` yet; adding them is planned.
2. The file formats it reads and writes: raw exports from financial
   institutions (FIs), the normalized CSV, merchant names files, the draft, the
   model file and the LLM cache.
3. Default file locations and environment variables.
4. The `--model KIND:ARG` values: the model type names and the supported Claude models.
5. What an `llm:` entry sends to the Anthropic API.

**Not public:** all Python code. That includes every module, function and
constant (`Chain`, `NearestNeighbour`, `clean`, `BANKS`, `detect`, `THRESHOLD`, …)
and the way FIs are added. `txmap/constants.py` is internal too, even though
the names it holds are public through item 4. It is internal and can change
freely as long as items 1–5 hold.

Where today's behaviour is surprising or rough, this spec still records it as a
promise, under [Edge-case behaviour](#edge-case-behaviour). Changing any of it
is a behaviour change and needs its own delta spec.

## Tech Stack

- Python ≥ 3.13 (`.python-version`), packaged with hatchling and run with `uv`.
- Core: standard library only, with no runtime dependencies.
- Optional extra `llm`: `anthropic` (`uv sync --extra llm`).
- Dev: `ruff` (line length 120, target py313).

## Commands

```sh
uv sync                                   # core
uv sync --extra llm                       # adds anthropic for --model llm:<claude-model>
uv run txmap --help                       # or: uv run python -m txmap --help
uv run python -m unittest                 # all tests (unit + behaviour)
uv run python -m unittest discover -s tests/behaviour -t . -v   # behaviour contract only
uv run ruff check . && uv run ruff format --check
```

## Project Structure

```
txmap/cli.py        → the CLI (entry point `txmap = txmap.cli:main`; also `python -m txmap`)
txmap/banks.py      → FI parsers, cleaners, export detection (internal)
txmap/constants.py  → model type names and supported Claude models (internal)
txmap/models/       → the chain, the nearest-neighbour model and the Claude model (internal)
txmap/data/raw/         → raw exports            (git-ignored except *.example.csv)
txmap/data/normalized/  → normalized CSVs        (git-ignored except all.example.csv)
txmap/data/out/         → merchant names files and drafts (git-ignored except labels.example.csv, eval.example.csv)
txmap/data/models/      → model files, llm-cache.json (git-ignored except nearest_neighbour.example.json)
tests/test_txmap.py     → unit tests of internals
tests/behaviour/        → black-box tests of this contract (see spec/SPEC-01-behaviour-tests.md)
spec/                   → specs, numbered in order: this file (the base spec) and SPEC-NN-<change>.md delta specs
tasks/                  → plans and task lists that implement a spec
```

---

## Interface

### Entry points and global conventions

| Convention | Current behaviour |
|---|---|
| Invocation | `txmap <command> …` or `python -m txmap <command> …`. There is no `--version`. |
| Commands | `normalize`, `map`, `train`, `eval`. A command is required. |
| Data output | Goes to `-o/--output` when given. `normalize` and `map` write to stdout when it's omitted. `eval` always writes its report to stdout. |
| Status and diagnostics | Always go to stderr, so piping stdout gives clean CSV. |
| Exit code 0 | Success. |
| Exit code 1 | A handled error. The message starts with `error:` and says how to fix it. Unhandled exceptions (see [Edge-case behaviour](#edge-case-behaviour)) also exit 1, with a traceback. |
| Exit code 2 | Usage error: unknown command or flag, a missing required argument, or an invalid `--model` value or order (see [Model values](#model-values---model-kindarg)). Printed by argparse, after the usage line, as `txmap[ <command>]: error: …`. |
| CSV files | Read and written with Python's `csv` module, using the default system encoding and `newline=""`. The header row is required wherever columns are named. |
| Paths | Taken relative to the current directory, except the LLM cache, which is relative to the installed `txmap/` package. No command has a default merchant names file. |

### `txmap normalize`

Converts one or more raw exports into one normalized CSV.

```
txmap normalize INPUT [INPUT ...] [-o OUTPUT] [--bank {meridiancu,td}]
```

| Argument | Meaning |
|---|---|
| `INPUT…` | One or more raw export CSVs. Each file's FI is detected on its own. |
| `-o, --output` | Output path (default: stdout). |
| `--bank` | Treat **every** input as this FI and skip detection. |

**Behaviour**

- Writes one header, `Bank,TransactionID,Date,Amount`, then each file's rows,
  in the order the files were given and the order rows appear within each file.
- After each file, prints `<path>: <n> transactions (<bank>)` to stderr.
- Blank lines in an export are skipped.
- An unknown `--bank` value exits 1 before reading anything, with
  `error: unknown bank '<x>'; known: ['meridiancu', 'td']`.
- A file whose FI can't be detected (and no `--bank`) exits 1 with
  `error: can't tell which bank <path> is from; pass --bank one of ['meridiancu', 'td']`.

### Model values (`--model KIND:ARG`)

`map` and `eval` both run a chain of models, given with a repeatable
`--model` in the order they run. Every value is `KIND:ARG`, where `KIND` is the
model type and `ARG` is its argument, split on the **first** `:` (so a path can contain `:`). Both parts are always required:
there are no bare model types and no defaults.

| Value | Meaning |
|---|---|
| `nearest-neighbour:<path>` | A model file from `txmap train`. |
| `llm:<claude-model>` | Claude, where `<claude-model>` is one of `claude-fable-5-2`, `claude-haiku-5-5`, `claude-opus-5-5`, `claude-sonnet-5-5`. Sends data to the Anthropic API (see [LLM](#llm---model-llmclaude-model)). |

The model type is never guessed from a file. These are usage errors (exit 2), all
checked before any input, merchant names or model file is read and before any
request is made. The checks run in this order: model type, then argument, then
chain order.
`<value>` is the value as typed.

| Case | Message after `txmap <command>: error: ` |
|---|---|
| No `--model` | `--model is required, e.g. --model nearest-neighbour:nearest_neighbour.json (train one with `txmap train LABELS -o nearest_neighbour.json`)` |
| Unknown model type, including a bare path | `--model <value>: unknown model kind '<kind>'. Write it as <kind>:<argument>, where <kind> is one of ['llm', 'nearest-neighbour']`, plus `; e.g. --model nearest-neighbour:<value>` when `<value>` has no `:` |
| `llm` or `llm:` | `--model <value>: no Claude model given. Write it as llm:<model>, where <model> is one of: claude-fable-5-2, claude-haiku-5-5, claude-opus-5-5, claude-sonnet-5-5 (e.g. --model llm:claude-haiku-5-5)` |
| `llm:<x>`, `<x>` not supported | `--model <value>: '<x>' is not a supported Claude model. Use one of: claude-fable-5-2, claude-haiku-5-5, claude-opus-5-5, claude-sonnet-5-5 (e.g. --model llm:claude-haiku-5-5)` |
| `nearest-neighbour` or `nearest-neighbour:` | `--model <value>: no model file given. Write it as nearest-neighbour:<path>, and train one with `txmap train LABELS -o nearest_neighbour.json`` |
| An `llm` entry before any other model | Four lines: `--model <first misplaced llm value> must come after every other model.`, then why (the LLM answers everything at 0.5, so later models would never be asked and every row would be sent to the API), then `Move it to the end: ` followed by the same `--model` flags with the non-`llm` entries first and the `llm` entries last, each group in its original order. |

Several `llm` entries at the end are allowed, and so is a chain of only `llm`
entries. A model file whose `"kind"` isn't the model type given exits 1 with
`error: <path> is a '<file kind>' model, not 'nearest-neighbour'; pass it as --model <file kind>:<path>`.

### `txmap map`

Gives every row of a normalized CSV a `MerchantName`, producing a draft. It never trains.

```
txmap map INPUT --model KIND:ARG [--model KIND:ARG ...] [-o OUTPUT] [--min-confidence F]
```

| Argument | Default | Meaning |
|---|---|---|
| `INPUT` | — | Normalized CSV. Must have `Bank` and `TransactionID` columns. Other columns are ignored. |
| `--model` | — (required) | The models to run, in order. See [Model values](#model-values---model-kindarg). |
| `-o, --output` | stdout | Draft path. |
| `--min-confidence` | `0.7` | Predictions with confidence **strictly below** this count as uncertain. It only affects the stderr summary, never the draft. |

**Behaviour**

- The draft has the columns `Bank,TransactionID,MerchantName,Confidence,SourceModel,Source`
  and exactly one row per input row, in input order, whatever its confidence.
  `Bank` and `TransactionID` are copied through unchanged, whitespace and
  duplicates included. A draft is a valid merchant names file: `train` and
  `eval` ignore the last three columns.
- Every row gets a non-empty name. See [Prediction contract](#prediction-contract).
- `Confidence` is the prediction's confidence with 2 decimals. `SourceModel` is
  the `--model` value of the entry that answered, exactly as typed, or
  `fallback`. `Source` is the prediction's source.
- **Uncertain predictions** are those with confidence < `--min-confidence`
  (unrounded). They are grouped by `(Bank, TransactionID with surrounding
  whitespace removed)`. If any exist, stderr gets:
  `<n> distinct descriptors below confidence <F>; sort the draft by Confidence to check them.`
- `--review` was removed in V3 and is an unknown-argument usage error (exit 2).
- An input without `Bank` or `TransactionID` (for example a raw export) exits 1 with
  `error: <path> is missing [...]; run `txmap normalize` on raw exports first`.
  This is checked after the model files are loaded.
- `map` never writes `txmap/data/out/labels.csv`.

### `txmap train`

Trains a nearest-neighbour model from a merchant names file and saves it.

```
txmap train LABELS [-o OUTPUT]
```

| Argument | Default | Meaning |
|---|---|---|
| `LABELS` | — (required) | Merchant names file. |
| `-o, --output` | `nearest_neighbour.json` in the current directory | Model path. |

**Behaviour:** writes the model file and prints `saved model to <path>` to stderr.
Training is deterministic: the same merchant names always give a byte-identical file.
After training, every descriptor in the merchant names file maps back to its own
merchant name. The one exception is conflicting merchant names; see
[Merchant names file](#merchant-names-file-banktransactionidmerchantname).

### `txmap eval`

Scores a chain of models on a merchant names file. It **never trains** and holds nothing
out, so the result is only meaningful on rows the models weren't trained on.

```
txmap eval LABELS --model KIND:ARG [--model KIND:ARG ...] [-v]
```

| Argument | Default | Meaning |
|---|---|---|
| `LABELS` | — (required) | Merchant names file to score. |
| `--model` | — (required) | The models to run, in order, exactly as for `map`. |
| `-v, --verbose` | off | List every miss. |

**Behaviour**

- Every row is predicted exactly as `map` would predict it with the same
  `--model` values. A prediction counts as correct when it matches
  `MerchantName` ignoring case.
- Without `llm` entries, the output is the same on every run.
- A merchant names file with no rows exits 1 with `error: <path> has no labelled rows to evaluate`.
- The report goes to stdout:

  ```
  accuracy: <correct>/<rows> = <p>% (<distinct> distinct descriptors)
    by source: <source> <ok>/<n>, ...            # most frequent source first
    LLM: <calls> API calls (<claude-model>); the rest came from the cache    # once per llm entry, in chain order
    '<raw>': expected '<truth>', got '<pred>' [<source>]                    # only with -v, one per miss, in file order
  ```

  `<distinct>` counts distinct `(Bank, TransactionID with surrounding whitespace
  removed)`. `<source>` is one of `exact`, `exact-other-bank`, `similar`, `llm` or
  `fallback`. `<raw>` has surrounding whitespace removed. Accuracy figures are
  tuning results, not part of the contract. The format of the report is.

---

### File formats

#### Raw exports (input to `normalize`)

| FIID | Detected when | Columns | How rows become normalized rows |
|---|---|---|---|
| `td` (TD Canada Trust) | The first row has exactly 5 cells and the first cell is `YYYY-MM-DD`. | No header: `Date, Description, Out, In, Balance` | `TransactionID` = Description, unchanged. `Date` = Date with surrounding whitespace removed. `Amount` = `-<Out>` if Out is non-empty, otherwise `In`. Values are copied as text and not reformatted. |
| `meridiancu` (Meridian Credit Union) | The first row contains `description1` and `account name` (matching ignores case and surrounding whitespace). | Header: `ID, Date, Account Name, Description1, Description2, Description3, Amount, Balance` | Columns are found by header name, ignoring case and spaces. `TransactionID` = Description1 with surrounding whitespace removed. `Date` = the first word of Date (`2026-11-06 12:00:00 AM` → `2026-11-06`). `Amount` = Amount with surrounding whitespace removed (already signed). |

The Meridian check runs before the TD check.

#### Normalized CSV (output of `normalize`, input to `map`)

```csv
Bank,TransactionID,Date,Amount
td,MOBIL@  - 4361    _F,2026-09-28,-45.10
```

`Bank` is an FIID (financial institution ID). `TransactionID` is the raw descriptor, not an ID.
`Amount` is negative for money going out. `map` only reads `Bank` and `TransactionID`.

#### Merchant names file (`Bank,TransactionID,MerchantName`)

- Input to `train` and `eval`. The three columns are required
  and any extra columns are ignored. The draft from `map` has this format.
- `Bank` is matched ignoring case. An FI that isn't registered is accepted, and
  its descriptors are cleaned with the generic cleaner.
- Rows with the same `(FI, cleaned descriptor)` (conflicting merchant names) are
  merged by majority vote.
  A tie goes to the merchant that appears first in the file.

#### Draft

Described under [`txmap map`](#txmap-map).

#### Model file (`nearest_neighbour.json`)

```json
{"kind": "nearest-neighbour", "entries": [{"bank": "td", "key": "MOBIL", "merchant": "Mobil"}, ...]}
```

`"kind"` comes first. Each entry is one distinct `(bank, cleaned key)` with its
winning merchant. Entries are sorted by `(bank, key)` and the file is written
with `indent=1`. `key` is the output of the FI's cleaner. A saved model is
therefore only correct for the cleaner version that produced it (see
[Edge-case behaviour](#edge-case-behaviour)).

- The model type used is always the one from `--model`. The file's `"kind"` is
  only checked against it.
- A file without `"kind"` (a V1 `model.json`) loads as `nearest-neighbour`.
- `nearest_neighbour.example.json` is equal to `train labels.example.csv`.

#### Held-out sample (`txmap/data/out/eval.example.csv`)

Merchant names in the usual format whose descriptors aren't in `labels.example.csv`,
for `eval` against `nearest_neighbour.example.json`. Its report shows at least
one `similar` hit and at least one miss.

#### LLM cache (`txmap/data/models/llm-cache.json`)

This is a JSON object that maps `v<PROMPT_VERSION>|<claude-model>|<bank>|<raw, whitespace removed>`
to a merchant name or `null`. It is written with sorted keys. It is internal,
but it is a file on the user's disk, so where it lives and what it contains
matter for privacy.

---

### Prediction contract

For each `(FI, descriptor)`, the chain asks its models in the order given.
Each one **answers** with a merchant name, a confidence in `[0, 1]` and a
source, or **abstains**. The first answer wins, and later models aren't asked.
If every model abstains, the chain's fallback answers. The answer and abstain
rules and the confidence *bands* are part of the contract, because users sort
and check the draft by them. The exact scores and the cleaning rules are tuning:

| Model | Source | When | Confidence |
|---|---|---|---|
| `nearest-neighbour` | `exact` | The cleaned key and FI match a known merchant name. | `1.0` |
| | `exact-other-bank` | The cleaned key matches a known merchant name from another FI. | `0.95` |
| | `similar` | The best similarity score is at least `0.7`. | That score, capped at `0.99` |
| | — | Otherwise it abstains. | |
| `llm` | `llm` | Claude returns a non-empty name. A refusal, truncation or empty answer abstains. | `0.5`, always below the default `--min-confidence` |
| (chain) | `fallback` | Every model abstained. | `0.0`; the name is the cleaned key in title case, or the stripped raw descriptor if the key is empty |

Promises that follow from this:

- Noise such as store numbers, dates, amounts, reference codes, processor
  prefixes and Meridian city suffixes doesn't change the match.
- The same merchant is recognised across FIs.
- At the default `--min-confidence`, an exact match is never uncertain, and
  a prediction from the LLM or the fallback always is.
- `--min-confidence 0` counts nothing as uncertain. `--min-confidence 1` counts
  everything except `exact` matches.
- `SourceModel` tells which entry answered. When two entries could answer, it is
  always the first.
- `--model nearest-neighbour:F --model llm:M` gives the same answers as V1's
  `--model F --llm --llm-model M`.

### LLM (`--model llm:<claude-model>`)

- **Requirements:** the `anthropic` package and `ANTHROPIC_API_KEY`.
- **What is sent:** only for descriptors that reach an `llm` entry. Each request
  sends the FI, the raw descriptor (whitespace removed), the cleaned key,
  and the 10 nearest merchant names as `bank | key -> merchant`. They come from
  the first `nearest-neighbour` model before it in the chain. In a chain of only
  `llm` entries, none are sent. Nothing is sent without an `llm:` entry.
- **Concurrency:** up to 8 rows at a time when the chain has an `llm` entry.
- **Caching:** each `(prompt version, Claude model, FI, raw descriptor)` is sent
  at most once, and later runs reuse the cached answer. Refusals and truncated
  answers aren't cached and abstain. An empty answer is cached as `null`. Every
  `llm` entry in a chain shares the one cache file.
- **Cache write:** when `map` or `eval` finishes with an `llm` entry in the chain,
  the cache is always written to `txmap/data/models/llm-cache.json`, even if no
  request was made. It is also written when the run fails partway. There is no
  option to choose another path.
- **Errors (exit 1).** `<entry>` is the `--model` value, e.g. `llm:claude-haiku-5-5`:
  - Missing package: `error: --model <entry> needs the anthropic package; run `uv sync --extra llm``
  - Missing key: `error: --model <entry> needs an Anthropic API key. Set ANTHROPIC_API_KEY …`
  - Rejected key (401): `error: the Anthropic API rejected your API key (401). Check ANTHROPIC_API_KEY.`

  Any other API error exits with a traceback.

### Supported FIs

The FIIDs `td` and `meridiancu`, and the export layouts above, are public.
How an FI is implemented is internal. Adding an FI adds a new valid `--bank`
value and `Bank` value. It must not change how the existing FIs are detected,
parsed or matched.

### Edge-case behaviour

These are promises like everything else in this spec, even where they look
rough. Changing any of them needs a delta spec.

1. `normalize` writes output as it goes. If file 2 of 3 can't be detected, the
   `-o` file is left holding only the rows from file 1.
2. *(Removed in V3: there is no review file.)*
3. *(Removed in V2: `map` no longer takes `--labels`.)*
4. Unhandled tracebacks (exit 1) occur for: a missing input, model or merchant
   names file; a model file that isn't valid JSON or has no `entries`; a
   merchant names file without the three columns; and API errors other than authentication.
5. Model files store cleaned keys. If a cleaner changes, models saved earlier
   stop matching exactly, and nothing warns about it.
6. A TD `Out` value is prefixed with `-` as text, without checking it. Dates are
   assumed to be ISO already and are not validated. Unparseable dates or
   amounts pass through as they are.
7. `-o` defaults to `nearest_neighbour.json` in the current directory for
   `train`, not to `txmap/data/models/`.

---

## Code Style

This spec changes no code. Existing conventions are recorded here for anyone
writing a delta spec. Errors are one line on stderr that starts with `error:`
and names the fix (usage errors go through argparse instead, see exit code 2):

```python
sys.exit(f"error: can't tell which bank {path} is from; pass --bank one of {sorted(BANKS)}")
```

Status messages go to stderr and data goes to stdout or `-o`. Ruff runs at line
length 120.

## Testing Strategy

- `tests/behaviour/` asserts most of this contract through the CLI.
  [SPEC-01-behaviour-tests.md](./SPEC-01-behaviour-tests.md) lists what it
  covers, and `test_models.py` covers [Model values](#model-values---model-kindarg)
  (every invalid value, chain order, old model files). A valid `llm:` entry
  through the CLI is still untested there, because of the cache side effect.
  `tests/test_txmap.py` covers the internals: cleaner tables, `--model` parsing,
  the chain, and `LLMModel` with a fake client.
- Verification is a review: each claim above can be traced to `txmap/cli.py`,
  `banks.py` and `txmap/models/`. Where a behaviour test exists, it must agree.
- Contract items that no behaviour test covers yet (candidates for a later delta):
  the exact stderr status lines, `exact-other-bank`, majority vote on conflicting
  merchant names, the exact `eval` report format, everything a valid `llm:` entry does,
  the edge-case behaviour list, and the `--help` text of `txmap` and every subcommand.

## Boundaries

- **Always:** keep this file in line with the code. When a delta spec ships,
  fold its outcome in here and bump the version (V2, …).
- **Ask first:** making any Python code public; dropping a promise, including
  an edge-case one; adding public surface (new flags, formats, env vars).
- **Never:** change code as part of this spec; describe planned behaviour as if
  it were current (planned items go in their own delta spec).

## Success Criteria

- [x] Every subcommand, argument, default, output format, stderr message and
      exit code in `txmap/cli.py` appears in this spec, and nothing appears here
      that the code doesn't do.
- [x] Every file format the tool reads or writes is described, including where
      it lives by default.
- [x] What an `llm:` entry sends off the machine, and what it writes to disk, is stated exactly.
- [x] Nothing here contradicts a passing behaviour test, and there are no
      expected-failure tests left.
- [x] No code changed by this spec itself. V1 changed only `spec/`, `CLAUDE.md`
      and `tasks/`. V2's code changes belong to SPEC-02, and V3's to SPEC-03.

## Out of Scope (Deferred)

- **Changing any edge-case behaviour.** Each change is a behaviour change and
  needs a delta spec.
- **Other ideas in `.claude/prompts.md`:** `--version`, renaming `labels` to
  `merchants`, and an option for the cache path.
- **From SPEC-02:** new model types, `train --kind`, model type aliases (e.g. `nn`),
  a way to hold out merchant names for `eval` (e.g. `txmap split`), and checking Claude
  model ids against the API.
- **A stable Python API.** Modules stay internal for now.
- **README and ARCHITECTURE cross-links to this file.** Adding them is a docs
  edit and can follow now that this spec has shipped.

## Decisions

1. **Location.** This spec is `spec/SPEC-00-interface.md`, the base spec. All
   specs live in `spec/`, and future `spec/SPEC-NN-<change>.md` deltas (numbered in order) point here.
2. **Python code is internal.** No module, function, constant or extension
   point is public, including how FIs are added.
3. **Edge cases are promises.** Every item under
   [Edge-case behaviour](#edge-case-behaviour) is part of the contract.
4. **Confidence.** Each model's answer and abstain rules and the confidence bands
   (1.0 / 0.95 / ≥0.7 / 0.5 / 0.0) are part of the contract. The exact
   similarity scores and the cleaning rules are tuning.
5. **Chains (V2, from SPEC-02).** `map` and `eval` run the `--model` chain in
   order and never train. `llm` entries go last. Model type names and the supported
   Claude models are public, and are defined only in `txmap/constants.py`.
6. **`--help` is contract (decided 2026-12-04).** The full `--help` text of
   `txmap` and every subcommand is public interface (descriptions, help
   sentences and metavars), so changing its wording needs a delta spec.
   Behaviour tests for it are planned.
7. **Confidence in the draft (V3, from SPEC-03).** `--review` is gone. Every
   draft row carries `Confidence`, `SourceModel` (the answering `--model` value
   as typed, or `fallback`) and `Source`, and `--min-confidence` only sets the
   stderr warning.

## Open Questions

None.

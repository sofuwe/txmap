# Spec Delta: Model Chain — explicit `--model KIND:ARG` for `map` and `eval`

Status: shipped

Delta against [SPEC-00-interface.md](./SPEC-00-interface.md) (V1). Also ships the
planned `map --model`-required contract from
[SPEC-01-behaviour-tests.md](./SPEC-01-behaviour-tests.md), whose two
expected-failure tests in `tests/behaviour/test_map.py` become normal tests.

## Objective

Today the order of prediction is fixed inside one class: nearest-neighbour
matching, then the LLM switched on by `--llm`, then a title-case fallback. `map` can quietly
train a model, and `eval` always trains its own models through k-fold
cross-validation.

This change turns each predictor into a **model**. `map` and `eval` both run an
**ordered chain of models**, named explicitly with a repeatable
`--model KIND:ARG`, where `KIND` is the model type. Neither command trains. `train` is the only command
that trains.

```sh
uv run txmap train txmap/data/out/labels.csv -o txmap/data/models/nearest_neighbour.json

uv run txmap map txmap/data/normalized/all.csv \
  --model nearest-neighbour:txmap/data/models/nearest_neighbour.json \
  --model llm:claude-haiku-5-5 \
  -o txmap/data/out/draft.csv --review txmap/data/out/review.csv

uv run txmap eval txmap/data/out/eval.csv \
  --model nearest-neighbour:txmap/data/models/nearest_neighbour.json \
  --model llm:claude-haiku-5-5
```

Why:

- It makes room for more models later, each with its own module and file.
- Nothing is implicit. The model type, the file and the Claude model are always written out.
- `eval` scores **the exact chain that `map` will run**, not a stand-in retrained
  per fold.

**Who it's for:** the maintainer, who wants to add and compare models without
editing the order of prediction, and CLI users, who get one way to say which models run.

### Mission fit

- **Labelling effort:** unchanged for the `[nearest-neighbour, llm]` chain,
  which gives the same names and confidences as today's `--llm`. `eval` now
  measures what will actually run in `map`, which makes it a better guide for
  cutting review work.
- **Honest confidence:** every model keeps its confidence band. The LLM still
  answers at `0.5` and the fallback at `0.0`, so both always land in review at
  the default review threshold. A model that isn't sure **abstains** instead of
  answering at a confidence it doesn't trust.
  An `llm` entry can't hide better models behind it (see
  [`llm` entries go last](#llm-entries-go-last)).
- **Local by default, LLM opt-in:** the network is used only when an
  `llm:<model>` entry is given. What it sends is unchanged.
- **Public contract:** this changes it on purpose. That is why this is a delta
  spec; the behaviour tests, README and demo change with it.
- **Engine vs interface:** the chain, the abstain rule and the fallback live in
  the engine (`txmap/models/`). The CLI only parses `--model` values, builds the
  chain, and writes or scores the results.
- **Trade-off:** `eval` no longer guarantees the descriptors are unseen. The user supplies a held-out merchant names file, and scoring a model on its own
  training data gives a meaningless near-100%. The README says so, and a sample
  held-out file ships with the repo. A built-in way to split a merchant names file
  is deferred.

## Current Behavior

See SPEC-00: [`txmap map`](./SPEC-00-interface.md#txmap-map),
[`txmap train`](./SPEC-00-interface.md#txmap-train),
[`txmap eval`](./SPEC-00-interface.md#txmap-eval),
[Model file](./SPEC-00-interface.md#model-file-nearest_neighbourjson),
[Prediction contract](./SPEC-00-interface.md#prediction-contract),
[LLM](./SPEC-00-interface.md#llm---model-llmclaude-model) and edge cases 3, 4 and 7.

In short: `map` takes at most one `--model`, or trains from `--labels` on the
fly. `eval` trains with k-fold cross-validation. The LLM is switched on with
`--llm` and `--llm-model`. `train` writes `model.json`.

## New Behavior

### `--model` values

Every `--model` value has the form **`KIND:ARG`**, where `KIND` is the model type,
and **both parts are always required**. The same values work in `map` and `eval`.

| Value | Meaning |
|---|---|
| `nearest-neighbour:<path>` | A trained nearest-neighbour model file, e.g. `nearest-neighbour:txmap/data/models/nearest_neighbour.json` |
| `llm:<claude-model>` | Claude, using that model, e.g. `llm:claude-haiku-5-5` |

- The value is split on the **first** `:`. Everything after it is the argument,
  so a path can contain `:`.
- `--model` is **required** and can be repeated. The models run **in the order
  given**.
- The model type is never guessed from a file's contents or extension, and there are
  no defaults: no bare `llm`, no bare `nearest-neighbour`, and no default Claude model.

**Names live in one place.** `txmap/constants.py` defines the model type names (`NEAREST_NEIGHBOUR = "nearest-neighbour"`, `LLM = "llm"`) and the supported
Claude models (`LLM_MODELS`: `claude-fable-5-2`, `claude-haiku-5-5`,
`claude-opus-5-5`, `claude-sonnet-5-5`). The CLI, the model file's `"kind"`
field, the LLM module (including its server-side-fallback set) and the error
messages all read from there. Aliases will be added there later (see Deferred).

#### Invalid values

Each of these is a **usage error**: exit 2, with the argparse usage line, then
`txmap <command>: error: …`. All of them are checked before any input, merchant names or model file is read and before any API request is made. `<value>` is the value
exactly as the user typed it. The checks run in this order: model type, then argument,
then chain order.

| Case | Message after `error: ` |
|---|---|
| No `--model` at all | `--model is required, e.g. --model nearest-neighbour:nearest_neighbour.json (train one with `txmap train LABELS -o nearest_neighbour.json`)` |
| Unknown model type, including a bare path such as `out/nn.json` | `--model <value>: unknown model kind '<kind>'. Write it as <kind>:<argument>, where <kind> is one of ['llm', 'nearest-neighbour']` and, when `<value>` has no `:`, `; e.g. --model nearest-neighbour:<value>` |
| `llm` or `llm:` (no Claude model) | `--model <value>: no Claude model given. Write it as llm:<model>, where <model> is one of: claude-fable-5-2, claude-haiku-5-5, claude-opus-5-5, claude-sonnet-5-5 (e.g. --model llm:claude-haiku-5-5)` |
| `llm:<x>` where `<x>` isn't in `LLM_MODELS` (a typo, a retired model, a path) | `--model <value>: '<x>' is not a supported Claude model. Use one of: claude-fable-5-2, claude-haiku-5-5, claude-opus-5-5, claude-sonnet-5-5 (e.g. --model llm:claude-haiku-5-5)` |
| `nearest-neighbour` or `nearest-neighbour:` (no file) | `--model <value>: no model file given. Write it as nearest-neighbour:<path>, and train one with `txmap train LABELS -o nearest_neighbour.json`` |
| An `llm` entry before any other model | see [`llm` entries go last](#llm-entries-go-last) |

The `LLM_MODELS` list is checked locally, with no network call, so the check is
fast, works offline and is easy to test. Supporting a new Claude model means
adding one line to `constants.py`.

A model file whose `"kind"` doesn't match the model type on the command line exits 1
with `error: <path> is a '<file kind>' model, not 'nearest-neighbour'; pass it as --model <file kind>:<path>`.
This happens when the file is read, so it isn't a usage error.

### Chain semantics (the prediction contract)

For each `(FI, descriptor)`, the models are asked in order. Each one either
**answers** with `(merchant, confidence, source)` or **abstains**. The first
answer wins, and later models are not asked. If every model abstains, the
chain's **fallback** answers: the cleaned key in title case (or the stripped raw descriptor when the key is empty), with confidence `0.0` and source `fallback`.

| Model | Answers when | Source | Confidence |
|---|---|---|---|
| nearest-neighbour | same key and FI in its model file | `exact` | `1.0` |
| | same key, another FI | `exact-other-bank` | `0.95` |
| | best similarity ≥ `0.7` | `similar` | that score, capped at `0.99` |
| | otherwise | — abstains — | |
| llm | Claude returns a non-empty name | `llm` | `0.5` |
| | refusal, truncation or empty answer | — abstains — | |
| (chain fallback) | every model abstained | `fallback` | `0.0` |

So `--model nearest-neighbour:nn.json --model llm:X` gives exactly today's
`--model nn.json --llm --llm-model X` output, and `--model nearest-neighbour:nn.json`
alone gives exactly today's `--model nn.json` output.

**Nearest merchant names.** The LLM is shown the 10 nearest merchant names, taken
from the **first nearest-neighbour model before it** in the chain. They are sent
in the same `bank | key -> merchant` form as today. A chain made only of `llm`
entries sends none.

<a id="llm-entries-go-last"></a>**`llm` entries go last.** An `llm` entry
before any other type of model is a usage error (exit 2, after the argparse
usage line), in both `map` and `eval`:

```
txmap map: error: --model llm:<claude-model> must come after every other model.
The LLM answers every descriptor at confidence 0.5, so the models after it would never be asked,
even for exact matches at 1.0 (and every row would be sent to the Anthropic API).
Move it to the end: --model <other models> --model llm:<claude-model>
```

Several `llm` entries in a row at the end are allowed, and so is a chain of only
`llm` entries.

### `txmap map`

```
txmap map INPUT --model KIND:ARG [--model KIND:ARG ...] [-o OUTPUT] [--review REVIEW] [--min-confidence F]
```

- `--labels`, `--llm` and `--llm-model` are **removed**. Passing one is an
  unknown-argument usage error (exit 2). Edge case 3 (`--labels` silently
  ignored) no longer exists.
- `map` never trains. Nothing else about `map` changes: the draft, the review file, the stderr summary and `--min-confidence`.
- Rows run in parallel (8 at a time) whenever the chain contains an `llm` entry.

### `txmap eval`

```
txmap eval LABELS --model KIND:ARG [--model KIND:ARG ...] [-v]
```

`eval` scores the given chain on a merchant names file. It **never trains**.

- `LABELS` is **required**. It is a merchant names file (`Bank,TransactionID,MerchantName`)
  of rows to score, ideally ones the models were not trained on.
- `--folds`, `--llm` and `--llm-model` are **removed** (exit 2).
- Every row is predicted exactly as `map` would predict it with the same
  `--model` values. A prediction is correct when it matches `MerchantName`,
  ignoring case.
- An empty `LABELS` file (header only) exits 1 with
  `error: <path> has no labelled rows to evaluate`. This replaces the
  division-by-zero traceback in edge case 4.
- Without `llm` entries, the output is the same on every run.
- The report goes to stdout:

  ```
  accuracy: <correct>/<rows> = <p>% (<distinct> distinct descriptors)
    by source: <source> <ok>/<n>, ...            # most frequent source first
    LLM: <calls> API calls (<claude-model>); the rest came from the cache    # once per llm entry, in chain order
    '<raw>': expected '<truth>', got '<pred>' [<source>]                    # only with -v, one per miss, in file order
  ```

  `<distinct>` counts distinct `(Bank, TransactionID with surrounding whitespace
  removed)`, the same grouping the review file uses. The first line no longer
  says "unseen-descriptor", because `eval` can't know what the models were
  trained on.

### `txmap train`

```
txmap train LABELS [-o OUTPUT]
```

- The default `-o` is now `nearest_neighbour.json` in the current directory
  (edge case 7 still holds, under the new name).
- The status line is unchanged: `saved model to <path>`.
- It still trains only the nearest-neighbour model. There is no `--kind` flag yet,
  because there is only one trainable model type.

### Default merchant names file

**Removed.** No command needs a default merchant names file any more: `train` and `eval`
both require `LABELS`, and `map` doesn't read one. The
`labels.csv`-else-`labels.example.csv` lookup goes away.

### Model file (`nearest_neighbour.json`)

```json
{"kind": "nearest-neighbour", "entries": [{"bank": "td", "key": "MOBIL", "merchant": "Mobil"}, ...]}
```

- `"kind"` comes first. Everything else is unchanged: entries sorted by
  `(bank, key)`, `indent=1`, and training is byte-for-byte deterministic.
- The model type used is always the one from `--model`. The file's `"kind"` is only
  checked against it.
- **Old files still load.** A file with `entries` and no `"kind"` (today's
  `model.json`) passes the check when given as `nearest-neighbour:<path>`.
- The shipped sample is renamed `txmap/data/models/model.example.json` →
  `txmap/data/models/nearest_neighbour.example.json`, and it still equals
  `train labels.example.csv`.

### Sample held-out merchant names (`txmap/data/out/eval.example.csv`)

This is a new committed file in the merchant names file format. It holds rows whose
descriptors are **not** in `labels.example.csv`, written to look like a later
month's export (new store numbers, other spellings, new merchants). Every row of
the sample exports is already in `labels.example.csv`, so they can't supply any. This keeps
`eval` on the shipped sample meaningful. It includes at least one
`similar` hit and at least one miss. `.gitignore` gets an exception for it and
for `nearest_neighbour.example.json`.

### LLM

What is sent, the cache file, its key format and the concurrency (8) stay the
same. Error messages that mention `--llm` now name the entry. For example,
`error: --model llm:<claude-model> needs the anthropic package; run `uv sync --extra llm``,
and likewise for a missing or rejected API key. `PROMPT_VERSION` doesn't change,
because the prompt doesn't, so existing cache entries are still used. Every
`llm` entry in a chain shares the one cache file.

## Project Structure (delta)

```
txmap/constants.py                 → new: model type names and LLM_MODELS (full names; future home of aliases)
txmap/models/__init__.py           → Model protocol (predict → answer or None); parse and validate --model values; load a model
txmap/models/chain.py              → Chain: ask models in order, first answer wins, then the title-case fallback
txmap/models/nearest_neighbour.py  → was txmap/model.py; abstains instead of falling back; exposes nearest merchant names
txmap/models/llm.py                → was txmap/llm.py; wraps LLMNamer as a model; no default Claude model
txmap/model.py, txmap/llm.py       → removed (internal, per SPEC-00; no shims)
txmap/data/models/nearest_neighbour.example.json → was model.example.json
txmap/data/out/eval.example.csv    → new: held-out sample merchant names for eval and the demo
```

## Code Style

The model interface is small and internal. Sketch:

```python
class Model(Protocol):
    def predict(self, ctx: Context) -> Prediction | None:  # ctx: bank, raw, cleaned key, neighbours(k)
        """Answer, or None to abstain so the next model in the chain is asked."""


# cli.py stays thin: parse values, build the chain, run it. map and eval share this.
specs = [parse_model_value(v) for v in args.model]  # raises a usage error on bad values
chain = Chain.from_specs(specs)  # validates order, then loads files
merchant, confidence, source = chain.predict(bank, raw)
```

The `Context` is how the LLM gets examples from the nearest-neighbour model
before it. Errors follow the existing `error: … <how to fix>` convention.

## Testing Strategy

- **Behaviour tests** (`tests/behaviour/`, still with no `txmap` imports):
  - **Renames.** Every `model.json` in arrange steps becomes
    `nearest_neighbour.json`, and `model.example.json` becomes
    `nearest_neighbour.example.json`. Every `--model <file>` becomes
    `--model nearest-neighbour:<file>`.
  - **Expected failures.** Remove `@unittest.expectedFailure` from the two
    `test_map.py` tests. They must pass as written.
  - **`test_eval.py` is rewritten.** Its arrange step trains on `labels.csv`, and
    its act step is
    `uv run txmap eval tests/behaviour/data/out/labels-eval.csv --model nearest-neighbour:tests/behaviour/data/models/nearest_neighbour.json`.
    It keeps today's three tests (every row scored, `-v` lists `Mystery Co`,
    reproducible) and adds:
    - `eval` without `--model`, or without `LABELS`, exits 2.
    - `--folds` is rejected.
    - A header-only merchant names file exits 1 with its message.
    - The misses listed by `-v` are exactly the rows where `map` with the same
      `--model` disagrees with the merchant name, which pins "eval scores what map runs".
  - **Chain.** Two models trained separately from two different merchant names files:
    the first model's answer wins on a shared descriptor, and the second answers
    what the first abstains on.
  - **Rejected values.** One test per row of [Invalid values](#invalid-values),
    each run against both `map` and `eval`:
    - a bare path and an unknown model type
    - bare `llm` and `llm:`
    - a misspelt `llm:claude-haku-5-5` and `llm:path/to/file.json`
    - bare `nearest-neighbour` and `nearest-neighbour:`
    - `llm:claude-haiku-5-5` before `nearest-neighbour:<file>`

    Each exits 2 with a message that names the bad value and a fix, and writes no output.
  - **Removed flags and model files.** `--llm`, `--llm-model` and `--labels`
    (for `map`) are rejected. An old `model.json` without `"kind"` still maps.
    `train` writes `"kind"`.
  - **No network.** None of the above needs it: invalid `llm` values are
    rejected before any client is created. Chains with a valid `llm` entry
    through the CLI stay deferred (cache side effect, network), as in SPEC-01.
- **Unit tests** (`tests/test_txmap.py`):
  - `--model` value parsing: splitting on the first `:`, a path that contains
    `:`, and every invalid case.
  - The tests of the old fixed prediction order move to the chain, with abstain
    cases for both models.
  - The LLM gets its nearest merchant names from the first nearest-neighbour model
    before it, and
    none in an LLM-only chain.
  - `[nn, llm]` gives the same predictions and sources as the old
    `Model.predict(namer=…)` on the existing fixtures (fake client).
  - Call sites that use `map --labels` switch to train-then-`--model`.
- **Equivalence check, done once by hand before merging:** `map` with the old
  and new model files gives byte-identical drafts and reviews on the behaviour
  and example data.

## Success Criteria

- [x] `map` and `eval` both require `--model`, and every value is
      `KIND:ARG` with both parts. The cases in
      [Invalid values](#invalid-values), including bare `llm` and bare
      `nearest-neighbour`, each exit 2 with their message, before any file is
      read or any request is made.
- [x] `map --labels …`, `map --llm`, `eval --llm` and `eval --folds` exit 2.
- [x] `--model A --model B`: A's answer wins whenever A answers, B is asked only
      when A abstains, and the fallback is used only when both abstain.
- [x] `map --model nearest-neighbour:nn.json [--model llm:X]` gives byte-identical
      output to today's `map --model nn.json [--llm --llm-model X]` on the
      behaviour and example data (`llm` checked with the fake client).
- [x] `eval LABELS --model …` never trains. It scores each row exactly as `map`
      would and prints the report format above. `-v` lists the same rows that
      `map` gets wrong.
- [x] Model type names and `LLM_MODELS` come only from `txmap/constants.py`. Searching
      `txmap/` for `"nearest-neighbour"` or a Claude model id finds no other
      definitions, and there is no default Claude model.
- [x] `train` writes `"kind": "nearest-neighbour"`, still deterministically, to
      `nearest_neighbour.json` by default. A `model.json` without `kind` still loads.
- [x] The default merchant names file lookup is gone from the code and the docs.
- [x] Nothing reaches the network unless an `llm:<model>` entry is given.
- [x] `txmap/model.py` and `txmap/llm.py` are gone, and `txmap/models/` holds the
      chain and both models.
- [x] `eval.example.csv` and `nearest_neighbour.example.json` are committed.
      `eval txmap/data/out/eval.example.csv --model nearest-neighbour:txmap/data/models/nearest_neighbour.example.json`
      runs, and its output shows at least one `similar` hit and one miss.
- [x] README, ARCHITECTURE.md, CLAUDE.md and `scripts/make_demo_gif.py` use the
      new commands. The demo goes train → map → eval on the held-out sample. No
      `--llm`, `--labels` (for `map`), `--folds`, default merchant names file or `model.json`
      remains, except where the old-file compatibility is described. The README
      warns that scoring a model on its own training data is meaningless.
- [x] `docs/demo.gif` is re-recorded with
      `uv run --with pillow python scripts/make_demo_gif.py . docs/demo.gif`, and
      the README's demo text, including the accuracy figure, matches it.
- [x] `uv run python -m unittest` and `uv run ruff check . && uv run ruff format --check` pass.
- [x] After shipping, SPEC-00 is bumped to V2 with this folded in, and this file's
      status is set to `shipped`.

## Boundaries (delta)

- **Always:**
  - Keep the confidence bands and source names exactly as they are.
  - Keep the core free of dependencies (`anthropic` is still imported lazily).
  - Keep every doc and demo (README, ARCHITECTURE.md, CLAUDE.md, `docs/demo.gif`)
    in line with the code in the same change.
- **Ask first:** changing what the LLM sends; changing the cache key or `PROMPT_VERSION`.
- **Never:**
  - Add a new model type in this change.
  - Let `map` or `eval` train.
  - Make the LLM run without an explicit `llm:<model>` entry.
  - Add an implicit default for any `--model` part.

## Decisions

1. **Ordered chain of models, first answer wins.** Models abstain rather than
   answer at a confidence they don't trust.
   Running every model and keeping the highest confidence was rejected: it would
   call the LLM on every row, which costs more and sends more data off the machine.
2. **Every `--model` value is `KIND:ARG`, with both parts required.** The model
   type is never guessed from a file, and there are no defaults. For
   `nearest-neighbour` the argument is a file path, and for `llm` it is a Claude
   model id.
3. **`--llm`/`--llm-model` are removed**, with no deprecation period. The CLI has
   no external users yet.
4. **`map --model` is required, and `--labels` is gone from `map`.** This closes
   the planned SPEC-01 change.
5. **The fallback belongs to the chain, not to a model**, so every chain always
   names every row (SPEC-00's "every row gets a non-empty name").
6. **An LLM-only chain is allowed and sends no examples.** It sends less data
   and keeps the LLM usable on its own.
7. **`eval` scores a given chain and never trains.** It takes the same
   `--model` values as `map`, so what you measure is what you run. k-fold
   cross-validation and `--folds` are removed. Holding data out is the user's job,
   helped by the shipped `eval.example.csv` and a README note.
8. **`llm` must be last.** An `llm` entry before another model is rejected,
   because the models after it could never answer (honest confidence, and less
   data sent).
9. **Full model type names only, defined in `txmap/constants.py`.** Aliases such as
   `nn` come later and will be added there.
10. **Claude model ids are checked against a local list** (`LLM_MODELS` in
    `constants.py`), not by asking the API. The check is offline, instant and
    testable, and a typo fails before anything is sent. The cost is that a new
    Claude model needs a one-line change.
11. **Docs and the demo GIF are updated in this change.** Docs and demos are
    never left stale.
12. **The default merchant names file is removed.** Nothing needs it once `map` and `eval`
    stop training.

## Out of Scope (Deferred)

- **New model types** (the "add one or more models" idea). Each one gets its own spec.
- **`train --kind`**, until there is a second trainable model type.
- **A way to hold out merchant names for `eval`**, e.g. `txmap split LABELS` or
  `eval --cross-validate`. This would restore the "unseen descriptors"
  guarantee that k-fold gave.
- **Warning when `eval` rows were in a model's training data.** The `exact`
  count in "by source" shows this for now.
- **Checking Claude model ids against the API** (`models.list`) instead of a
  local list. It would need the network and a key just to validate a flag.
- **Model type aliases** (e.g. `nn` for `nearest-neighbour`). They will go in
  `txmap/constants.py` alongside the full names.
- **A `--cache` path option for the LLM.** Already deferred in SPEC-00.
- **Renaming `labels` to `merchants` and `normalized` to `standardized`.** These
  are separate items in `.claude/prompts.md`.
- **Friendly errors for a missing model or merchant names file** (the rest of edge case 4).

## Open Questions

None.

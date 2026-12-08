# Spec Delta: Confidence in the draft — remove `--review`

Status: shipped (accepted and implemented 2026-12-08; folded into SPEC-00 V3)

Delta against [SPEC-00-interface.md](./SPEC-00-interface.md) (V2).

## Objective

Today `map` writes the draft (`Bank,TransactionID,MerchantName`) and, only with
`--review`, a second file that lists the uncertain distinct descriptors with
their confidence. So users have two files to keep track of, and the draft (the
file they actually fix and train on) doesn't say which rows need checking.

This change removes `--review`. Instead, **every draft row says how sure the
chain is and which model answered**:

```csv
Bank,TransactionID,MerchantName,Confidence,SourceModel,Source
td,MOBIL@  - 4361    _F,Mobil,1.00,nearest-neighbour:model.json,exact
td,ZZQ HOLDINGS 0042,Zzq Holdings,0.00,fallback,fallback
```

- `Confidence`: how likely it is that the merchant name is right, in `[0, 1]`.
- `SourceModel`: the model that answered, written as the `--model` value
  exactly as it was typed, or `fallback` when every model abstained.
- `Source`: how that model matched it (`exact`, `exact-other-bank`, `similar`,
  `llm`, `fallback`), the same values as the `eval` report's "by source".

The draft is still a valid merchant names file, because `train` and `eval`
already ignore extra columns. That gives one file per round and a simple loop:

```sh
# Each round, usually with a new month's transactions added to normalized.csv:
uv run txmap map normalized.csv --model nearest-neighbour:model.json -o merchantmap.csv
# Fix merchantmap.csv: sort by Confidence and check the low rows first.
uv run txmap eval merchantmap.csv --model nearest-neighbour:model.json
# accuracy: X%. This is the share of rows that didn't need fixing.
uv run txmap train merchantmap.csv -o model.json
# Next round: map again with the retrained model. Accuracy should go up.
```

**Who it's for:** CLI users who map, fix and retrain each month. They get
one file to work in, and the rows that need checking are easy to find.

### Mission fit

- **Low labelling effort (1):** one file instead of two, sorted by
  confidence. `eval` on the fixed draft, run with the model that made it, gives
  the share of rows that didn't need fixing in this round. That number is a
  direct measure of labelling effort.
- **Honest confidence (2):** confidence is now on **every** row, not only the
  uncertain ones, so nothing is hidden. The stderr warning about uncertain
  predictions stays. A row's confidence and source can't be dropped by
  forgetting a flag.
- **Local by default (3):** unchanged. Nothing new is sent anywhere.
  `SourceModel` can hold a local model file path, which stays in a local file.
- **Public contract (4):** this changes it on purpose (the draft columns, a
  removed flag, a stderr line and edge case 2), so it is a delta spec. The
  behaviour tests, README and demo GIF change with it.
- **Engine vs interface:** the chain already returns confidence and source.
  It also needs to say which entry answered. The CLI only writes the columns.

## Current Behavior

See SPEC-00: [`txmap map`](./SPEC-00-interface.md#txmap-map),
[Draft and review file](./SPEC-00-interface.md#draft-and-review-file),
[Prediction contract](./SPEC-00-interface.md#prediction-contract) and
[edge case 2](./SPEC-00-interface.md#edge-case-behaviour).

In short: the draft has three columns. `--review PATH` writes the uncertain
distinct descriptors with `Confidence` (2 decimals) to a separate file, and
leaves an old review file alone when nothing is uncertain. Stderr counts the
uncertain descriptors whether or not `--review` is given.

## New Behavior

### `txmap map`

```
txmap map INPUT --model KIND:ARG [--model KIND:ARG ...] [-o OUTPUT] [--min-confidence F]
```

- `--review` is **removed**. Passing it is an unknown-argument usage error
  (exit 2). There's no deprecation period, because the CLI has no external users yet
  (the same reasoning as SPEC-02).
- `--min-confidence` stays, with the default `0.7`. It now only sets the
  threshold for the stderr warning. It doesn't change the draft.

### The draft

Columns, in this order:

```
Bank,TransactionID,MerchantName,Confidence,SourceModel,Source
```

- There is still exactly one row per input row, in input order. `Bank` and
  `TransactionID` are copied through unchanged, as today.
- `Confidence` is the winning prediction's confidence, formatted with 2
  decimals (`1.00`, `0.95`, `0.50`, `0.00`). The confidence bands are unchanged.
  The uncertainty check (`< --min-confidence`) uses the unrounded value.
- `SourceModel` is the `--model` value of the entry that answered, **exactly
  as typed** (for example `nearest-neighbour:txmap/data/models/nearest_neighbour.json`
  or `llm:claude-haiku-5-5`), or `fallback` when every model abstained. If the
  same value is given twice, the first one answers, so its value is the one shown.
- `Source` is the prediction's [source](./GLOSSARY.md#source): `exact`,
  `exact-other-bank`, `similar`, `llm` or `fallback`.
- Every row is written whatever its confidence. Nothing is filtered or sorted.
- The draft is still a valid merchant names file. `train` and `eval` ignore
  `Confidence`, `SourceModel` and `Source`, as they ignore any extra column.
  When a user fixes a `MerchantName`, the other columns on that row go stale,
  and that is harmless.

### Stderr summary

If any prediction is uncertain, stderr gets:

```
<n> distinct descriptors below confidence <F>; sort the draft by Confidence to check them.
```

`<n>` still counts distinct `(Bank, TransactionID with surrounding whitespace
removed)`. Only the wording after `;` changes, because there is no review file to
point to.

### `--help` text

`--help` is contract (SPEC-00 decision 6), so these wording changes are part
of this spec:

- `txmap --help` pipeline line: `map        standard CSV        -> labels draft (Bank,TransactionID,MerchantName,Confidence,SourceModel,Source)`.
- `map` description: `add MerchantName, Confidence, SourceModel and Source to a normalized CSV, producing a labels draft`.
- `--review` and its help line are gone. `--min-confidence` gets a help line:
  `warn on stderr about descriptors whose Confidence is below this (default: 0.7)`.

### Edge cases

- Edge case 2 (an old review file is left in place) **no longer exists**.
- Nothing else changes. In particular, `eval`'s report, `train` and the model
  file are untouched.

### Iteration (documented, not new behaviour)

The README's day-to-day section shows the round from the
[Objective](#objective): `map` → fix → `eval` with the same model → `train` on
the fixed draft → `map` again. It explains:

- **Run `eval` before `train`.** Scored with the model that made the draft,
  accuracy is the share of rows that didn't need fixing. Scored after `train` on
  the same file, it is nearly 100% and means nothing (the README warning still
  applies).
- **Train on everything fixed so far.** `train` replaces the model, so the
  merchant names file it's given must hold every fixed row, not only this
  round's. Keeping `normalized.csv` cumulative (all months), so that the draft
  covers every round, does this.
- With a cumulative `normalized.csv`, rows from earlier rounds are exact matches,
  so the accuracy measures this round's labelling effort, not how well the model
  does on new merchants. Saving each round as a version is deferred.

## Project Structure (delta)

```
txmap/models/chain.py   → predictions also carry the --model value of the entry that answered (or "fallback")
txmap/cli.py            → map: drop --review; write the six draft columns; new stderr wording
tests/behaviour/test_review.py → replaced by draft-column tests (see Testing Strategy)
```

`Prediction` and how `SourceModel` is threaded through are internal. One way to
do it is to have `Chain` attach the entry's value to the winning prediction, so
each model doesn't need to know its own `--model` value.

## Testing Strategy

- **Behaviour tests** (`tests/behaviour/`, still with no `txmap` imports):
  - `test_review.py` becomes `test_confidence.py` (pipeline step 4 in SPEC-01):
    - The draft has exactly the columns
      `Bank,TransactionID,MerchantName,Confidence,SourceModel,Source`.
    - An exact match has `Confidence` ≥ `0.70` and an unknown descriptor has
      less than that (assert the bands, not exact numbers, as today).
    - `Confidence` always has 2 decimals.
    - `SourceModel` is the `--model` value as typed. In a two-model chain, a
      row that only the second model knows names the second entry. A row that
      no model knows says `fallback` in both `SourceModel` and `Source`.
    - `--review` exits 2 and writes no output.
    - The stderr line still appears when something is uncertain, and
      `--min-confidence 0` removes it.
  - `test_map.py`: column assertions move to six columns. The round trip
    (train on the draft, map again, same names) still holds and now runs
    **directly on the draft with its extra columns**, which pins "the draft is
    a merchant names file".
  - A new test walks one round of the loop: map → change one `MerchantName` in
    the draft → `eval` reports one miss → `train` on the draft → map again
    gives the fixed name.
- **Unit tests** (`tests/test_txmap.py`): the chain reports the answering
  entry's value, including in a chain that has the same file twice and in an
  LLM entry answered with the fake client.
- SPEC-01 is updated to match: step 4 "Review" becomes "Confidence in the
  draft", and the review-file and review-helper mentions go.

## Success Criteria

- [x] `map` writes `Bank,TransactionID,MerchantName,Confidence,SourceModel,Source`
      on every row, with `Confidence` to 2 decimals and `SourceModel` exactly
      as typed (or `fallback`).
- [x] `map --review …` exits 2.
- [x] The stderr summary uses the new wording and still honours `--min-confidence`.
- [x] `train` and `eval` on a draft give the same results as on its first three
      columns alone.
- [x] Names and confidences are byte-identical to today's draft and review file
      on the behaviour and example data. Only the columns change.
- [x] README (including the iteration loop and the `eval`-before-`train`
      note), ARCHITECTURE.md, CLAUDE.md, `scripts/make_demo_gif.py` and
      `.claude/agents/security-privacy-reviewer.md` no longer mention
      `--review` or the review file.
- [x] `docs/demo.gif` is re-recorded and the README's demo text matches it.
- [x] GLOSSARY: [Draft](./GLOSSARY.md#draft) lists the new columns.
      [Review file](./GLOSSARY.md#review-file) is deprecated.
      [Uncertain prediction](./GLOSSARY.md#uncertain-prediction) and
      [Review threshold](./GLOSSARY.md#review-threshold) no longer mention the
      review file. "Source model" is added.
- [x] `uv run python -m unittest` and `uv run ruff check . && uv run ruff format --check` pass.
- [x] After shipping, SPEC-00 is bumped to V3 with this folded in, and this
      file's status is set to `shipped`.

## Boundaries (delta)

- **Always:** keep the confidence bands and source names exactly as they are;
  keep docs and the demo GIF in line in the same change.
- **Ask first:** sorting or filtering the draft; changing `eval`'s report to
  use `SourceModel`.
- **Never:** let `train` or `eval` read `Confidence`, `SourceModel` or `Source`;
  write `labels.csv`.

## Decisions

1. **Remove `--review` and put confidence in the draft** (maintainer request,
   2026-12-08). One file per round is easier to use, and confidence on every
   row is more honest than on a filtered subset.
2. **`SourceModel` is the `--model` value as typed** (decided 2026-12-08). It
   tells two nearest-neighbour models apart, which the model type can't do.
   `fallback` when every model abstained.
3. **`Source` is kept as a third new column**, so `exact` vs `similar` isn't
   lost. It is the glossary's existing term, with the same values `eval` reports.
4. **`--min-confidence` stays** for the stderr warning. Removing it would hide
   uncertainty (Principle 2) for no gain.
5. **Confidence keeps 2 decimals**, the same as the review file it replaces.

## Out of Scope (Deferred)

- **Versions** of the model and merchant names per round (maintainer: "forget
  it for now").
- Sorting the draft by confidence, or a `--uncertain-only` filter.
- Reporting accuracy by `SourceModel` in `eval`.
- Warning when `eval` rows were in a model's training data (already deferred in SPEC-02).

## Open Questions

None. (`SourceModel` was confirmed by the maintainer when accepting this spec,
and "Source model" is adopted in the glossary.)

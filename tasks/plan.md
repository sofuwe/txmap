# Plan: Model Chain

Implements [SPEC-02-model-chain.md](../spec/SPEC-02-model-chain.md) (approved). Tasks: [todo.md](./todo.md).
Earlier work: [done/](./done/).

## Approach

Refactor the internals first, while the CLI stays exactly as it is, so the
existing behaviour tests prove nothing broke. Then change the contract one
command at a time, each slice landing together with its behaviour tests. Docs,
the demo and the SPEC-00 fold-in come last, once the commands are final.

## Components and dependencies

```
0. baseline outputs (old CLI) ─────────────────────────────────────────────┐
1. constants + txmap/models/ (internal refactor, CLI unchanged)            │
        │                                                                  │
2. --model value parsing + chain-order validation (engine, unit-tested)    │
        │                                                                  │
3. train: "kind" field, nearest_neighbour.json, example rename             │
        │                                                                  │
4. map: chain CLI, --model required, old flags removed ───── equivalence ◀─┘
        │
5. eval: scores a chain, never trains; eval.example.csv; default labels removed
        │
6. behaviour tests for invalid values and chains (map + eval)
        │
7. docs + demo script + re-recorded GIF
        │
8. fold into SPEC-00 V2, mark SPEC-02 implemented, final verification
```

- **1 must come first.** Every later slice builds on `txmap/models/`.
  Because the CLI doesn't change in 1, the whole current suite is the safety net.
- **2 is engine-only.** The parser and validation are unit-tested before any CLI
  uses them, so slices 4 and 5 just call them.
- **3 comes before 4** because the renamed model files and the `"kind"` check
  are what `map` loads.
- **4 and 5 are sequential.** They're nearly independent, but both edit
  `cli.py`, and 5 removes `DEFAULT_LABELS`, which `map` stops using in 4.
- **6 could run alongside 5,** but it needs both commands in their final shape,
  so it goes after.
- **7 needs the final CLI.** The demo GIF is recorded from real runs.

## Key design points (decided up front)

- **`Prediction`** is a small NamedTuple, `(merchant, confidence, source)`, so
  call sites that unpack three values keep working.
- **`Model.predict(bank, raw, context) -> Prediction | None`.** `context` carries
  the cleaned key and a `neighbours(k)` callable, bound to the first
  nearest-neighbour model before the current position. `None` means the model abstains.
- **`ModelSpec(kind, argument, value)`** is what parsing returns. `value` is the
  raw string, kept for error messages. Validation raises `ModelSpecError(message)`,
  and the CLI turns it into `parser.error(message)`, giving exit 2 with the usage line.
- **Order of checks:** each value's kind, then its argument, then the chain order
  (`llm` last). All of this happens before any file is opened.
- **One `LLMCache`** (path, lock, dict) is shared by every `llm` entry. Each
  entry keeps its own `calls` counter for the per-entry `LLM:` report line. The
  cache key format is unchanged.
- **Parallelism:** a `run_chain(chain, pairs)` helper uses 8 threads when the
  chain has an `llm` entry, and saves the cache in a `finally`. `map` and `eval` share it.
- **`eval`** reads the labels, runs the chain on `(bank, raw)` and compares
  case-insensitively. Distinct descriptors are counted as
  `(Bank, TransactionID.strip())`.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| The refactor quietly changes predictions | Task 0 saves drafts and reviews from the current CLI. Tasks 1 and 4 diff against them byte for byte. Unit equivalence test for `[nn, llm]` vs the old `Model.predict(namer=…)` using the fake client. |
| Old `model.json` files stop loading | A behaviour test maps with a committed-format file that has no `"kind"`. |
| A cache race between several `llm` entries | One shared cache object with one lock. A unit test with two `llm` entries writes both answers. |
| `eval` numbers look worse or better than before, and that's mistaken for a regression | The report wording changes to `accuracy:`, and README explains held-out data. The numbers aren't comparable with k-fold, and the spec says so. |
| `eval.example.csv` gives a dull demo (all hits, or all misses) | Build it from sample-export rows that aren't in `labels.example.csv`. Check that it gives at least one `similar` hit and one miss before recording. |
| GIF recording is macOS-only | Recording runs on this machine (darwin). The script and README text are updated first, so the GIF is the last step. |
| Tests touch the network | Invalid `llm` values are rejected before any client exists. Valid `llm` chains are only exercised in unit tests with the fake client. |

## Verification checkpoints

- **After 1:** full suite passes unchanged, and the drafts from task 0 match byte for byte.
- **After 4:** `test_map.py` has no expected failures left, and the equivalence diff is clean with the new syntax.
- **After 6:** behaviour suite green, and `grep -rn "import txmap\|from txmap" tests/behaviour` is empty.
- **After 8:** every Success Criteria box in SPEC-02 is ticked.

**Shorthand used in todo.md:**

- `ALL` = `uv run python -m unittest && uv run ruff check . && uv run ruff format --check`
- `BT` = `uv run python -m unittest discover -s tests/behaviour -t . -v`

# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

`txmap` maps messy transaction descriptors (e.g. `MOBIL@  - 4361    _F`) from a financial institution (FI) to clean merchant names using a small nearest-neighbour model trained on your merchant names. README.md has the full user-facing docs and pipeline diagram, and ARCHITECTURE.md explains the chain of models; read them before changing behaviour.

## Commands

See [README.md](./README.md)

## Architecture

Pipeline: raw export → `normalize` → normalized CSV (`Bank,TransactionID,Date,Amount`) → `map` → draft (`Bank,TransactionID,MerchantName,Confidence,SourceModel,Source`; a valid merchant names file, since `train`/`eval` ignore extra columns). `TransactionID` is the raw descriptor, not an ID. `train` turns a merchant names file into a model file; `map` and `eval` never train.

- `txmap/banks.py` — the only FI-specific code. `BANKS` registers a `(parser, cleaner)` per FI; `detect()` sniffs the export format. A *cleaner* reduces a raw descriptor to a stable uppercase *key* (strips store numbers, dates, amounts, prefixes, city suffixes). Cleaning quality drives everything downstream; the `CleanTD`/`CleanMeridian` tests are a table of raw → key cases — extend them when changing a cleaner.
- `txmap/constants.py` — the only place model type names (`nearest-neighbour`, `llm`) and supported Claude models (`LLM_MODELS`) are defined. Model type aliases will go here too. A new Claude model means adding it here.
- `txmap/models/` — the engine. `map`/`eval` take a repeatable `--model KIND:ARG` (`nearest-neighbour:<file>`, `llm:<claude-model>`, both parts required; `KIND` is the model type). `parse_chain()` in `__init__.py` validates every value and the order (`llm` entries last) and raises `ModelSpecError`, which the CLI turns into an exit-2 usage error before any file is read. `chain.py`'s `Chain` asks models in order; each returns a `Prediction(merchant, confidence, source)` or `None` to abstain, the first answer wins (the chain stamps `source_model` with that entry's `--model` value as typed), and the chain's own fallback is the title-cased key (0.0, `source_model` `fallback`). `Chain.predict_all()` runs rows on 8 threads when an LLM is present and always saves the LLM cache.
  - `nearest_neighbour.py` — `NearestNeighbour`: exact key+FI (1.0) → exact key any FI (0.95) → char-trigram TF-IDF cosine ≥ `THRESHOLD` with `SAME_BANK_BONUS` (same-FI bonus, capped at 0.99) → abstain. Saved as `{"kind": "nearest-neighbour", "entries": [...]}`; files without `"kind"` (old `model.json`) still load.
  - `llm.py` — `LLMModel`, the optional model that asks Claude, answering at `CONFIDENCE` 0.5 (deliberately below the default 0.7 `--min-confidence` so LLM predictions are always flagged as uncertain). Its examples are the 10 nearest merchant names from the first nearest-neighbour model before it in the chain (`Context.neighbours`). Lazily imports `anthropic` so the core stays dependency-free. Uses structured JSON output at low effort, plus the server-side fallback beta for `LLM_MODELS_WITH_FALLBACK`. All LLM entries share one `LLMCache` (`txmap/data/models/llm-cache.json`, keyed by `PROMPT_VERSION|model|bank|raw`, guarded by a lock; `bank` holds the FI id) — **bump `PROMPT_VERSION` whenever the prompt or `SYSTEM` changes.** A refusal/non-`end_turn` abstains. Missing/rejected API keys become a `SystemExit` naming the `--model` entry.
- `txmap/cli.py` — argparse subcommands (`normalize`, `map`, `train`, `eval`). Thin: parses `--model`, builds the chain, writes or scores the results.

`spec/MISSION.md` states the product mission, principles in priority order, and non-goals. Read it before writing or changing a spec, and keep specs in line with it.

`tests/behaviour/` is a black-box spec of the CLI contract, written up in `spec/SPEC-01-behaviour-tests.md` (the `--model` contract is in `spec/SPEC-02-model-chain.md`). Every arrange and act step is a pasteable `cmd("uv run txmap ...")` line, inputs are committed under `tests/behaviour/data/`, and outputs there are git-ignored. Nothing under `tests/behaviour/` may import `txmap`. If one of these tests fails after a refactor, a user-facing behaviour broke. If the contract changed on purpose, update the test together with README.md.

Tests never hit the network: `LLMModel` accepts an injected `client` (see `_FakeClient` in `tests/test_txmap.py`, which mimics `client.beta.messages.create`) and an `LLMCache` at a temp path. Behaviour tests never run a valid `llm:` entry, because the cache is always saved to `txmap/data/models/llm-cache.json`.

For more details, see [ARCHITECTURE.md](./ARCHITECTURE.md)

## Subagents

Role-based subagents live in `.claude/agents/`. Typical flow: `po-fe` (PRD/spec) → `senior-swe` (implementation and `--help` text, pairs with the maintainer) + `qa-engineer` (black-box behaviour tests) → `tech-writer` (docs drift, before review) → `tech-lead-reviewer` and, when data/LLM/I/O is touched, `security-privacy-reviewer`. `ml-engineer` owns model/threshold/cleaner experiments; `release-engineer` owns CI, versioning and packaging.

`spec/GLOSSARY.md` is the team's dictionary of terms, maintained by `po-fe`. Use its terms in code, flags, columns, docs and tests, and ask `po-fe` to name new concepts.

## Data and privacy

`txmap/data/{raw,normalized,out,models}/` are git-ignored except `*.example.*` files. Your real merchant names file is `txmap/data/out/labels.csv`; no command reads it by default, so pass paths explicitly. `eval` scores whatever merchant names file it's given, so it's only meaningful on rows the models weren't trained on (`eval.example.csv` is the held-out sample for `labels.example.csv`). The tool never writes `labels.csv` itself. Don't commit real transaction data; add samples only as `*.example.csv`.

## Adding an FI

In `banks.py`: write a parser and cleaner, register them in `BANKS`, teach `detect()` the export shape. Then add `txmap/data/raw/<bank>.example.csv` and a few rows to `txmap/data/out/labels.example.csv`, regenerate `txmap/data/models/nearest_neighbour.example.json` with `txmap train`, and add held-out rows to `txmap/data/out/eval.example.csv`.

# Architecture

High-level pipeline: raw export from a financial institution (FI) → `normalize` → normalized CSV (`Bank,TransactionID,Date,Amount`) → `map` → draft (`Bank,TransactionID,MerchantName,Confidence,SourceModel,Source`). `TransactionID` is the raw descriptor, not an ID.

`train` turns your merchant names file into a model file. `map` runs a chain of
models named with `--model KIND:ARG`, in the order given. `eval` scores the same
chain of models on a merchant names file. Neither `map` nor `eval` trains.

```mermaid
flowchart TD
    raw["Raw exports<br/>data/raw/*.csv"] -->|"normalize<br/>(banks.py parsers)"| std["Normalized CSV<br/>Bank, TransactionID, Date, Amount"]
    std -->|map| cleanStep

    subgraph chain ["Chain of models (models/chain.py), one --model each, in order"]
        cleanStep["Clean the descriptor<br/>(banks.py cleaners)<br/>MOBIL@ - 4361 _F → MOBIL"] --> nn
        subgraph nn ["--model nearest-neighbour:FILE (models/nearest_neighbour.py)"]
            exact{"Same key, same FI<br/>in the model file?"}
            exact -->|no| exactAny{"Same key,<br/>any FI?"}
            exactAny -->|no| similar{"Char-trigram TF-IDF<br/>similarity ≥ 0.7?"}
        end
        similar -->|"no: abstain"| llmOn{"--model llm:CLAUDE_MODEL<br/>given?"}
        llmOn -->|yes| claude["Claude (models/llm.py)<br/>shown the 10 nearest merchant names"]
        llmOn -->|no| fallback["Fallback:<br/>title-case the cleaned key"]
        claude -.->|"refusal: abstain"| fallback
    end

    exact -->|"yes · 1.0"| out
    exactAny -->|"yes · 0.95"| out
    similar -->|"yes · score"| out
    claude -->|"0.5"| out
    fallback -->|"0.0"| out

    cache[("llm-cache.json")] <-.-> claude
    out["MerchantName, Confidence,<br/>SourceModel, Source"] --> draft["draft.csv<br/>(every row; sort by Confidence)"]
    draft -->|"you fix it"| labels["fixed draft<br/>(merchant names file)"]
    labels -->|"txmap train"| model[("nearest_neighbour.json")]
    model -.->|"--model nearest-neighbour:FILE"| nn
```

## The chain of models

`map` sends each transaction through the models given with `--model`, in order.
Each model either **answers** with a merchant name and a confidence, or
**abstains** so the next model is asked. The first answer wins. If every model
abstains, the fallback names the row. Every draft row records the
`Confidence`, the `SourceModel` (the `--model` value that answered, as typed, or
`fallback`) and the `Source`. The chain sets `Prediction.source_model`, so models
don't need to know their own `--model` value. `map` counts the distinct
descriptors below `--min-confidence` (default `0.7`) on stderr.

A typical chain is `--model nearest-neighbour:nearest_neighbour.json --model llm:claude-haiku-5-5`:

1. **Clean.** The FI's cleaner in `banks.py` removes noise that changes
   between transactions at the same merchant: store numbers, dates, amounts,
   reference codes, transaction-type prefixes (`POS Purchase`) and city
   suffixes. What's left is a stable *key*, for example `MOBIL`.
2. **Nearest-neighbour model** (`nearest-neighbour:FILE`):
   - **Exact match.** If a known merchant name has the same key from the same FI,
     use it (confidence `1.0`). Otherwise try the same key from any FI (`0.95`).
   - **Similar match.** Compare the key with every known key using cosine
     similarity over character trigrams, weighted by TF-IDF. Keys from the same
     FI get a small bonus. If the best score is at least `0.7`, use that
     merchant, with the score as the confidence.
   - Otherwise it abstains.
3. **LLM** (`llm:CLAUDE_MODEL`, optional). Send the raw descriptor and the
   cleaned key to Claude, along with the 10 nearest merchant names from the
   nearest-neighbour model before it, so it follows your naming style. Claude
   finishes words the FI cut off (`SUPERMARK` → `Supermarket`) and recognises
   brands (`GOOGLE *YouTube` → `YouTube`). Its answers get confidence `0.5`, so
   they are always below the default `--min-confidence`. If Claude refuses, it abstains.
4. **Fallback.** Title-case the cleaned key (confidence `0.0`).

The nearest-neighbour model can only return merchants that already appear in
your merchant names file. Most merchants appear only once, so on a new export
many descriptors reach the LLM or the fallback. That is why the LLM makes the
biggest difference.

**Rules for `--model`:**

- Every value is `<model type>:<argument>`, and both parts are required. There
  are no defaults and no bare model types.
- `llm` entries must come last. An LLM answers everything, so a model after it
  would never be asked.
- Bad values exit 2 before any file is read or any request is sent.
- Model type names and supported Claude models are defined in `txmap/constants.py`.

## Modules

| File | Role |
|---|---|
| `txmap/banks.py` | Per-FI parsers (export → normalized rows), cleaners (descriptor → key) and export detection. |
| `txmap/constants.py` | Model type names and supported Claude models. The only place they're defined. |
| `txmap/models/__init__.py` | `Prediction`, `Context`, the model interface, and parsing and validating `--model` values. |
| `txmap/models/chain.py` | The chain of models: in order, first answer wins, fallback, parallel rows when an LLM is present. |
| `txmap/models/nearest_neighbour.py` | The nearest-neighbour model: training from a merchant names file, matching, saving and loading `nearest_neighbour.json`. |
| `txmap/models/llm.py` | The LLM: prompt, structured JSON answer, shared on-disk cache. Imports `anthropic` only when used. |
| `txmap/cli.py` | The `normalize`, `map`, `train` and `eval` commands. Parses `--model` and hands the rest to the chain of models. |

## The LLM

- **Privacy.** With an `llm:` entry, the raw descriptors that reach it and their
  10 nearest merchant names are sent to the Anthropic API. Nothing is sent without one.
- **Cache.** Answers are stored in `txmap/data/models/llm-cache.json` (ignored
  by git), keyed by prompt version, Claude model, FI and raw descriptor. Each
  descriptor is sent once per Claude model. Every `llm` entry in a chain shares
  the file. Change
  `PROMPT_VERSION` in `txmap/models/llm.py` to ignore old answers after editing
  the prompt.
- **Model.** Name it in the entry, e.g. `--model llm:claude-haiku-5-5` for lower
  cost or `--model llm:claude-opus-5-5` for the strongest naming.
- **Setup.** Run `uv sync --extra llm` and set `ANTHROPIC_API_KEY`.

## Measuring it

`txmap eval LABELS --model …` runs the same chain of models `map` would, on every
row of a merchant names file, and compares each predicted name with the merchant
name in the file (ignoring case). The output
breaks accuracy down by source (`exact`, `exact-other-bank`, `similar`, `llm`,
`fallback`), and `-v` lists each miss.

`eval` doesn't train or hold anything out. Score rows the models **weren't**
trained on, such as a newer month's merchant names, or the result is meaningless
(every trained merchant name maps back to itself). `txmap/data/out/eval.example.csv`
is a held-out sample for the shipped model.

```sh
uv run txmap eval txmap/data/out/eval.example.csv \
  --model nearest-neighbour:txmap/data/models/nearest_neighbour.example.json -v
```

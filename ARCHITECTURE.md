# Architecture

High-level pipeline: raw bank export → `normalize` → standard CSV (`Bank,TransactionID,Date,Amount`) → `map` → labels draft (`Bank,TransactionID,MerchantName`). `TransactionID` is the raw bank description, not an ID.

`train` turns your labels into a model file. `map` runs a **chain** of models
named with `--model KIND:ARG`, in the order given. `eval` scores the same chain
on labelled rows. Neither `map` nor `eval` trains.

```mermaid
flowchart TD
    raw["Raw bank exports<br/>data/raw/*.csv"] -->|"normalize<br/>(banks.py parsers)"| std["Standard CSV<br/>Bank, TransactionID, Date, Amount"]
    std -->|map| cleanStep

    subgraph chain ["Chain (models/chain.py), one --model per step, in order"]
        cleanStep["Clean the descriptor<br/>(banks.py cleaners)<br/>MOBIL@ - 4361 _F → MOBIL"] --> nn
        subgraph nn ["--model nearest-neighbour:FILE (models/nearest_neighbour.py)"]
            exact{"Same key, same bank<br/>in the labels?"}
            exact -->|no| exactAny{"Same key,<br/>any bank?"}
            exactAny -->|no| similar{"Char-trigram TF-IDF<br/>similarity ≥ 0.7?"}
        end
        similar -->|"no: abstain"| llmOn{"--model llm:CLAUDE_MODEL<br/>given?"}
        llmOn -->|yes| claude["Claude (models/llm.py)<br/>shown the 10 nearest labels"]
        llmOn -->|no| fallback["Chain fallback:<br/>title-case the cleaned key"]
        claude -.->|"refusal: abstain"| fallback
    end

    exact -->|"yes · 1.0"| out
    exactAny -->|"yes · 0.95"| out
    similar -->|"yes · score"| out
    claude -->|"0.5"| out
    fallback -->|"0.0"| out

    cache[("llm-cache.json")] <-.-> claude
    out["MerchantName + confidence"] --> draft["draft.csv<br/>(every row)"]
    out -->|"confidence < 0.7"| review["review.csv<br/>(rows to check)"]
    draft -->|"you review and fix"| labels["labels.csv"]
    review --> labels
    labels -->|"txmap train"| model[("nearest_neighbour.json")]
    model -.->|"--model nearest-neighbour:FILE"| nn
```

## The chain

`map` sends each transaction through the models given with `--model`, in order.
Each model either **answers** with a merchant name and a confidence score, or
**abstains** so the next model is asked. The first answer wins. If every model
abstains, the chain's fallback names the row. Anything below `--min-confidence`
(default `0.7`) goes to the review file.

A typical chain is `--model nearest-neighbour:nearest_neighbour.json --model llm:claude-haiku-5-5`:

1. **Clean.** The bank's cleaner in `banks.py` removes noise that changes
   between transactions at the same merchant: store numbers, dates, amounts,
   reference codes, transaction-type prefixes (`POS Purchase`) and city
   suffixes. What's left is a stable *key*, for example `MOBIL`.
2. **Nearest-neighbour model** (`nearest-neighbour:FILE`):
   - **Exact match.** If a label has the same key from the same bank, use its
     merchant (confidence `1.0`). Otherwise try the same key from any bank (`0.95`).
   - **Similar match.** Compare the key with every labelled key using cosine
     similarity over character trigrams, weighted by TF-IDF. Keys from the same
     bank get a small bonus. If the best score is at least `0.7`, use that
     merchant, with the score as the confidence.
   - Otherwise it abstains.
3. **LLM model** (`llm:CLAUDE_MODEL`, optional). Send the raw and cleaned
   descriptor to Claude, along with the 10 most similar labels from the
   nearest-neighbour model before it, so it follows your naming style. Claude
   finishes words the bank cut off (`SUPERMARK` → `Supermarket`) and recognises
   brands (`GOOGLE *YouTube` → `YouTube`). Its answers get confidence `0.5`, so
   they always land in the review file. If Claude refuses, it abstains.
4. **Fallback.** Title-case the cleaned key (confidence `0.0`).

The nearest-neighbour model can only return merchants that already appear in
your labels. Most merchants appear only once, so on a new export many
descriptions reach the LLM or the fallback. That is why the LLM model makes the
biggest difference.

**Rules for `--model`:**

- Every value is `<kind>:<argument>`, and both parts are required. There are no
  defaults and no bare kinds.
- `llm` entries must come last. An LLM answers everything, so a model after it
  would never be asked.
- Bad values exit 2 before any file is read or any request is sent.
- Kind names and supported Claude models are defined in `txmap/constants.py`.

## Modules

| File | Role |
|---|---|
| `txmap/banks.py` | Per-bank parsers (export → standard rows), cleaners (descriptor → key) and export detection. |
| `txmap/constants.py` | Model kind names and supported Claude models. The only place they're defined. |
| `txmap/models/__init__.py` | `Prediction`, `Context`, the model interface, and parsing and validating `--model` values. |
| `txmap/models/chain.py` | The chain: models in order, first answer wins, fallback, parallel rows when an LLM is present. |
| `txmap/models/nearest_neighbour.py` | The nearest-neighbour model: training from labels, matching, saving and loading `nearest_neighbour.json`. |
| `txmap/models/llm.py` | The Claude model: prompt, structured JSON answer, shared on-disk cache. Imports `anthropic` only when used. |
| `txmap/cli.py` | The `normalize`, `map`, `train` and `eval` commands. Parses `--model` and hands the rest to the chain. |

## The LLM model

- **Privacy.** With an `llm:` entry, the raw descriptors that reach it and their
  10 nearest labels are sent to the Anthropic API. Nothing is sent without one.
- **Cache.** Answers are stored in `txmap/data/models/llm-cache.json` (ignored
  by git), keyed by Claude model and descriptor. Each descriptor is sent once
  per Claude model. Every `llm` entry in a chain shares the file. Change
  `PROMPT_VERSION` in `txmap/models/llm.py` to ignore old answers after editing
  the prompt.
- **Model.** Name it in the entry, e.g. `--model llm:claude-haiku-5-5` for lower
  cost or `--model llm:claude-opus-5-5` for the strongest naming.
- **Setup.** Run `uv sync --extra llm` and set `ANTHROPIC_API_KEY`.

## Measuring it

`txmap eval LABELS --model …` runs the same chain `map` would, on every row of
a labels file, and compares each name with the label (ignoring case). The output
breaks accuracy down by source (`exact`, `exact-other-bank`, `similar`, `llm`,
`fallback`), and `-v` lists each miss.

`eval` doesn't train or hold anything out. Score rows the models **weren't**
trained on, such as a newer month's labels, or the result is meaningless
(every trained label maps back to itself). `txmap/data/out/eval.example.csv`
is a held-out sample for the shipped model.

```sh
uv run txmap eval txmap/data/out/eval.example.csv \
  --model nearest-neighbour:txmap/data/models/nearest_neighbour.example.json -v
```

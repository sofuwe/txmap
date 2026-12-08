# txmap Glossary

Status: draft

This is the team's dictionary of terms. Use these words in code, CLI flags,
file and column names, docs, specs and tests. It serves
[MISSION.md](./MISSION.md): one clear word per concept keeps the public contract
([SPEC-00](./SPEC-00-interface.md)) readable for the fintech developers who will
build on it. The product owner (`po-fe`) maintains it. To ask "what do we call
X?", look here first. If X is missing, ask `po-fe`, who adds it as `proposed`.

**How to read an entry**

- **Term** is the heading: the word users see.
- **Status** is `adopted` (use it), `proposed` (not yet agreed, or it would
  change the public contract and needs a delta spec first), or
  `deprecated → <replacement>`. An adopted term whose code names haven't been
  renamed yet says so. Use the term in prose and docs now, and keep the
  current code names until the delta spec ships.
- **Financial context** gives the industry term when it differs from ours. It
  reflects common industry usage, not sourced research.
- Examples use only rows from the `*.example.csv` sample files or invented
  descriptors.

**Rules**

- One term per concept, and one concept per term.
- A rename that touches flags, CSV columns, file or folder names, or command
  names needs an accepted delta spec before the code changes. See
  [Open terminology decisions](#open-terminology-decisions).

---

## Abstain

- **Definition:** A model abstains when it has no answer it trusts. The next
  model is then asked.
- **Code name:** a model's `predict()` returns `None`.
- **Avoid:** "skip" or "pass" (they sound like the row is dropped; it isn't),
  "fail" (nothing went wrong).
- **Financial context:** none.
- **Example:** the nearest-neighbour model abstains on an invented
  `ZZQ HOLDINGS 0042` because no known merchant name is similar enough.
- **Status:** adopted

## Accuracy

- **Definition:** The share of rows in an `eval` run whose predicted merchant
  name matches the expected merchant name, ignoring case.
- **Code name:** the `accuracy:` line of the `eval` report.
- **Avoid:** using it as the main success measure. Principle 1 measures
  labelling effort, so pair it with [review rate](#review-rate) and
  [wrong-but-confident rate](#wrong-but-confident-rate). Avoid "score" (too
  vague).
- **Financial context:** none.
- **Example:** `accuracy: 11/14 = 78.6% (14 distinct descriptors)` (illustrative).
- **Status:** adopted

## Amount

- **Definition:** The signed value of a transaction, seen from the account
  holder. Negative means money went out of the account.
- **Code name:** `Amount` column.
- **Avoid:** "debit" and "credit" (their meaning flips between the account
  holder's view and the FI's ledger view, and they also name card types);
  "Out"/"In" (TD's export columns, not ours).
- **Financial context:** account-holder sign convention. The normalized CSV has
  no currency column, so the amount is in the account's currency.
- **Example:** `-45.10` for a fuel purchase, `250.00` for a deposit.
- **Status:** adopted

## Answer

- **Definition:** A model answers when it returns a prediction. The first answer
  wins.
- **Code name:** a model's `predict()` returns a `Prediction`.
- **Avoid:** "match" as the general verb (a match is one way the
  nearest-neighbour model answers; the LLM doesn't match anything).
- **Financial context:** none.
- **Example:** the nearest-neighbour model answers `Mobil` at `1.0`.
- **Status:** adopted

## API service

- **Definition:** The future paid service through which fintech and budgeting
  apps will send raw descriptors and get merchant names back.
- **Code name:** none yet.
- **Avoid:** "API" alone for the CLI contract (call that the
  [public contract](#public-contract)). Say "Anthropic API" when you mean
  Claude's API.
- **Financial context:** a "merchant enrichment API".
- **Example:** "The API service will return a confidence with every merchant
  name."
- **Status:** adopted

## Cleaner

- **Definition:** FI-specific code that cleans a raw descriptor by removing the
  parts that change between transactions at the same merchant (store numbers,
  dates, reference codes, prefixes, city suffixes). "Clean" is the verb.
  Unregistered FIs use the generic cleaner.
- **Code name:** `clean(bank, raw)`; `BANKS[bank]["clean"]`; `_generic`.
- **Avoid:** "normalize" for this step (that is the `normalize` command);
  "sanitize"; "parse".
- **Financial context:** "descriptor cleansing" or "string normalization" in
  enrichment products.
- **Example:** TD's cleaner turns `DOLLARAMA #1348   _F` into `DOLLARAMA`.
- **Status:** adopted

## Confidence

- **Definition:** A number from 0 to 1 attached to every prediction, saying how
  much to trust it. It decides whether a row is uncertain. It is
  part of the contract (Principle 2).
- **Code name:** `Prediction.confidence`; `Confidence` column (2 decimals) in the
  draft.
- **Avoid:** "probability" and "likelihood" (the values are rule-based bands,
  not calibrated probabilities); "accuracy" (that is an `eval` result); "score"
  alone (see [similarity score](#similar-match)).
- **Financial context:** "match confidence" or "confidence score" in enrichment
  APIs.
- **Example:** `1.0` for an exact match, `0.5` for an LLM answer.
- **Status:** adopted

## Confidence band

- **Definition:** The fixed confidence each source gives: `exact` 1.0,
  `exact-other-bank` 0.95, `similar` 0.7 to 0.99, `llm` 0.5, `fallback` 0.0. The
  bands are contract; exact similarity scores are tuning.
- **Code name:** none (values in `nearest_neighbour.py`, `llm.CONFIDENCE`,
  `chain.py`).
- **Avoid:** "tier", "level".
- **Financial context:** none.
- **Example:** an LLM answer is always in the 0.5 band, below the default review
  threshold.
- **Status:** adopted

## Conflicting merchant names

- **Definition:** Two or more rows in a merchant names file with the same FI and
  cleaned descriptor but different merchant names. `train` keeps the most
  common one; a tie goes to the one that appears first.
- **Code name:** majority vote in `NearestNeighbour.train`.
- **Avoid:** "conflicting labels" (see [Merchant name](#merchant-name));
  "duplicates" (duplicates with the same merchant name don't conflict).
- **Financial context:** none.
- **Example:** invented: `td,GOOGLE *SERVICE   _V,Google` and
  `td,GOOGLE *SERVICE   _V,Google Cloud` in one merchant names file.
- **Status:** adopted

## Core engine

- **Definition:** Cleaning and the models. The lasting asset that both the CLI
  and the future API service wrap.
- **Code name:** `txmap/banks.py` (cleaners) and `txmap/models/`.
- **Avoid:** "backend", "library".
- **Financial context:** none.
- **Example:** "This belongs in the core engine, not in `cli.py`."
- **Status:** adopted

## Delta spec

- **Definition:** A spec that changes the public contract, written against
  SPEC-00 and folded back into it once shipped.
- **Code name:** `spec/SPEC-<NN>-<slug>.md`.
- **Avoid:** "RFC", "design doc".
- **Financial context:** none.
- **Example:** `SPEC-02-model-chain.md`.
- **Status:** adopted

## Descriptor

- **Definition:** The raw text an FI shows for a transaction, exactly as
  exported. It is what txmap maps to a merchant name. Say "raw descriptor" when
  you need to contrast it with the cleaned form.
- **Code name:** today the `TransactionID` column (see
  [Open terminology decisions](#open-terminology-decisions), item 1); `raw` in
  code; already "descriptors" in the `map` stderr summary and the `eval` report.
- **Avoid:** "description" (it is the FI's column name, `Description` or
  `Description1`, not our concept; use it only when quoting an export);
  "transaction ID" (see [Transaction ID](#transaction-id)); "memo", "narrative".
- **Financial context:** "merchant descriptor" or "statement descriptor". For
  card transactions it is set by the merchant and acquirer and is often
  truncated to about 22 to 25 characters, which is why names get cut off.
- **Example:** `MOBIL@  - 4361    _F`; `POS Purchase Bulk Barn 123 Toronto Onca`.
- **Status:** adopted

## Distinct descriptor

- **Definition:** A unique `(FIID, descriptor)` pair, after removing surrounding
  whitespace. The `map` stderr summary and the `eval` report count these.
- **Code name:** "distinct descriptors" in stderr and the `eval` report.
- **Avoid:** "unique transaction" (many transactions share one descriptor).
- **Financial context:** none.
- **Example:** two `MOBIL@  - 4361    _F` rows from `td` are one distinct
  descriptor.
- **Status:** adopted

## Draft

- **Definition:** The output of `map`: every input row with a predicted merchant
  name, its confidence, its source model and its source. It is a valid merchant
  names file (the extra columns are ignored), so a human can fix it and train on it.
- **Code name:** `map -o`; `draft.csv`; columns
  `Bank,TransactionID,MerchantName,Confidence,SourceModel,Source` (`MAP_COLUMNS`).
- **Avoid:** "output", "results", "predictions file" (too generic); "labels
  draft" (see [Merchant name](#merchant-name)).
- **Financial context:** none.
- **Example:** `td,MOBIL@  - 4361    _F,Mobil,1.00,nearest-neighbour:nearest_neighbour.json,exact`.
- **Status:** adopted

## Eval

- **Definition:** The command that runs the given models on a merchant names
  file the models were not trained on, and reports accuracy by source. It
  never trains.
- **Code name:** `txmap eval LABELS --model … [-v]`.
- **Avoid:** "test" (that is the test suite), "benchmark", "cross-validate"
  (removed in SPEC-02).
- **Financial context:** none.
- **Example:** `uv run txmap eval txmap/data/out/eval.example.csv --model nearest-neighbour:txmap/data/models/nearest_neighbour.example.json -v`.
- **Status:** adopted

## Exact match

- **Definition:** The nearest-neighbour model finds a known merchant name whose
  cleaned descriptor is identical. Same FI gives source `exact` (1.0); another
  FI gives `exact-other-bank` (0.95).
- **Code name:** sources `exact`, `exact-other-bank`.
- **Avoid:** "perfect match", "hit" (hit is ambiguous with cache hit).
- **Financial context:** none.
- **Example:** Meridian `POS Purchase Mobil 4361 Toronto Onca` cleans to `MOBIL`,
  which is already mapped for `meridiancu`, so it is `exact`.
- **Status:** adopted

## Financial Institution (FI)

- **Definition:** The bank, credit union or other institution whose export a
  transaction came from. Write "financial institution (FI)" on first use in a
  document, then "FI".
- **Code name:** today `Bank` column, `--bank`, `BANKS` (internal). Renaming
  them is a contract change that needs a delta spec (see
  [Open terminology decisions](#open-terminology-decisions), item 2).
- **Avoid:** "bank" as the general term (Meridian is a credit union, not a
  bank); "issuer" (only right for card transactions); "institution" alone.
- **Financial context:** "financial institution (FI)" is the standard industry
  term.
- **Example:** TD Canada Trust; Meridian Credit Union.
- **Status:** adopted (term); code names not renamed yet

## Financial Institution ID (FIID)

- **Definition:** The short lowercase id txmap uses for a supported FI.
- **Code name:** today the values of the `Bank` column and `--bank`: `td`,
  `meridiancu`. Renaming the column and flag is part of
  [Open terminology decisions](#open-terminology-decisions), item 2.
- **Avoid:** "bank id"; "bank code" (in Canada that suggests the 3-digit
  institution number, for example `004` for TD).
- **Financial context:** not the institution number or the routing/transit
  number.
- **Example:** `meridiancu`.
- **Status:** adopted (term); code names not renamed yet

## LLM

- **Definition:** The optional model that asks Claude for a merchant name. It
  answers at 0.5, so its answers always go to review.
- **Code name:** model type `llm`; `LLMModel` (`txmap/models/llm.py`).
- **Avoid:** "LLM model" (redundant), "LLM step", "LLM fallback", "AI".
- **Financial context:** none.
- **Example:** `--model llm:claude-haiku-5-5` names `GOOGLE *YouTube   _V` as
  `YouTube`.
- **Status:** adopted

## Map

- **Definition:** The command that runs the given models over a normalized CSV
  and writes a draft. "Map" is also the general verb for what txmap does.
- **Code name:** `txmap map INPUT --model …`.
- **Avoid:** "predict" on user surfaces (internal verb), "enrich" (broader; see
  [Merchant mapping](#merchant-mapping)), "classify", "categorise".
- **Financial context:** see [Merchant mapping](#merchant-mapping).
- **Example:** `uv run txmap map all.csv --model nearest-neighbour:nearest_neighbour.json -o draft.csv`.
- **Status:** adopted

## Merchant

- **Definition:** The business (or other counterparty) a transaction was with.
- **Code name:** `merchant` in the model file and `Prediction`.
- **Avoid:** "vendor", "store", "payee" (payee is specific to bill payments).
- **Financial context:** "merchant" or "counterparty". The merchant of record can
  differ from the brand the user knows (for example Google for YouTube).
- **Example:** Bulk Barn.
- **Status:** adopted

## Merchant mapping

- **Definition:** The whole product: turning a raw descriptor into the right
  merchant name.
- **Code name:** none.
- **Avoid:** "categorisation" (a non-goal), "classification".
- **Financial context:** "merchant enrichment", "merchant identification" or
  "transaction enrichment". Enrichment often also means categories and logos,
  which txmap does not do today.
- **Example:** `WP*WORDPRESS 94   _V` → `WordPress`.
- **Status:** adopted

## Merchant name

- **Definition:** The clean, readable name a person would recognise for the
  merchant. It is what `map` predicts. A **merchant names file** pairs raw
  descriptors with their checked merchant names. It is the training data for
  `train` and the expected answers for `eval`.
- **Code name:** `MerchantName` column. The merchant names file is today
  `labels.csv` / `labels.example.csv` and the `LABELS` argument, with columns
  `Bank,TransactionID,MerchantName`. Renaming those is a contract change (see
  [Open terminology decisions](#open-terminology-decisions), item 3).
- **Avoid:** "label" and "labels" (replaced by this term); "clean name",
  "display name"; "merchants" for the file (suggests one row per merchant);
  "training data" in user docs; "mappings".
- **Financial context:** the brand or DBA ("doing business as") name, not the
  legal entity name and not the descriptor. For non-merchant rows such as fees
  and transfers it holds a plain name for the transaction. A merchant names
  file is "ground truth" or "labelled transactions" in ML terms.
- **Example:** `Shoppers Drug Mart` for `SHOPPERS DRUG M   _F`;
  `Interac e-Transfer` for `SEND E-TFR ***abc`; a merchant names file row
  `td,DOLLARAMA #1348   _F,Dollarama`.
- **Status:** adopted (term); file and argument names not renamed yet

## Model

- **Definition:** One step that, given a descriptor, answers with a prediction
  or abstains. `map` and `eval` ask the given models in order. Each model has a
  model type.
- **Code name:** `Model` protocol; `--model`.
- **Avoid:** "predictor", "namer" (old `LLMNamer`), "step".
- **Financial context:** none.
- **Example:** the nearest-neighbour model loaded from
  `nearest_neighbour.json`.
- **Status:** adopted

## Model file

- **Definition:** The JSON file `train` writes and a `nearest-neighbour` model
  loads. Each of its entries is one known merchant name for one FI.
- **Code name:** `nearest_neighbour.json`; `{"kind": "nearest-neighbour", "entries": [...]}`.
  "Entry" means one row of this file.
- **Avoid:** "model.json" (V1 name, still loads), "weights", "index".
- **Financial context:** none.
- **Example:** `{"bank": "td", "key": "MOBIL", "merchant": "Mobil"}`.
- **Status:** adopted

## Model type

- **Definition:** The type of a model, written before the `:` in a `--model`
  value.
- **Code name:** today `KIND` in `--model KIND:ARG`; `KINDS`,
  `NEAREST_NEIGHBOUR`, `LLM` in `txmap/constants.py`; `"kind"` in the model
  file. Values: `nearest-neighbour`, `llm`. Renaming `KIND` in help text and
  error messages is a contract change (see
  [Open terminology decisions](#open-terminology-decisions), item 4).
- **Avoid:** "kind"; "type" alone (collides with transaction type);
  "algorithm", "backend".
- **Financial context:** none.
- **Example:** `nearest-neighbour`.
- **Status:** adopted (term); code names not renamed yet

## Nearest merchant names

- **Definition:** The 10 known merchant names whose descriptors are most similar
  to the one being mapped, taken from the first nearest-neighbour model before
  the LLM. They are sent to Claude so it follows the user's naming style.
- **Code name:** `Context.neighbours(k)`; `NUM_EXAMPLES`.
- **Avoid:** "nearest labels"; "examples" or "few-shot examples" (collides with
  sample files); "neighbours" in user docs.
- **Financial context:** none.
- **Example:** `td | MOBIL -> Mobil`.
- **Status:** adopted

## Normalize

- **Definition:** The command that reads raw exports from any supported FI and
  writes one normalized CSV.
- **Code name:** `txmap normalize INPUT… [-o] [--bank]`.
- **Avoid:** "standardize" and "parse" (see Open decision 5); "normalize" for
  cleaning descriptors (that is [Cleaner](#cleaner)); "import".
- **Financial context:** "normalization" is the usual term for mapping many
  institutions' formats into one schema.
- **Example:** `uv run txmap normalize td.example.csv meridiancu.example.csv -o all.csv`.
- **Status:** adopted (rename proposed in the backlog; not recommended)

## Normalized CSV

- **Definition:** The one CSV format `normalize` writes for every FI. `map`
  reads it.
- **Code name:** columns `Bank,TransactionID,Date,Amount` (`STANDARD_COLUMNS`);
  folder `txmap/data/normalized/`; `read_normalized`.
- **Avoid:** "standard CSV" (it doesn't match the command or folder, and could
  be read as "any RFC 4180 CSV"); "standard rows"; "parsed CSV".
- **Financial context:** a "normalized transaction" format.
- **Example:** `td,MOBIL@  - 4361    _F,2026-09-28,-45.10`.
- **Status:** adopted

## Parser

- **Definition:** FI-specific code that turns one FI's export rows into
  normalized rows. It is an internal step of `normalize`.
- **Code name:** `BANKS[bank]["parse"]`, `_parse_td`, `_parse_meridiancu`.
- **Avoid:** "reader", "importer".
- **Financial context:** none.
- **Example:** the TD parser turns `Out` = `45.10` into `Amount` = `-45.10`.
- **Status:** adopted

## Precision at the review threshold

- **Definition:** Of the predictions at or above the review threshold, the share
  that are correct, measured on a merchant names file the models were not
  trained on. It shows whether "skip review" is safe.
- **Code name:** none yet (suggested `precision_at_threshold`).
- **Avoid:** "accuracy" (that counts every row).
- **Financial context:** standard precision, at an operating threshold.
- **Example:** 30 rows at ≥ 0.7, 29 correct → 96.7%.
- **Status:** proposed (new metric term for PRDs; not reported by `eval` yet)

## Prediction

- **Definition:** A model's answer for one descriptor, or the default when every
  model abstains: a merchant name, a confidence and a source.
- **Code name:** `Prediction(merchant, confidence, source)`.
- **Avoid:** "guess" (it implies low confidence, but exact matches are 1.0);
  "result".
- **Financial context:** none.
- **Example:** `("Mobil", 1.0, "exact")`.
- **Status:** adopted

## Processor prefix

- **Definition:** A short code at the start of a descriptor that names the
  payment processor or platform, not the merchant. Cleaners remove it.
- **Code name:** `_PREFIX` in `txmap/banks.py` (`SQ`, `TST`, `PAYPAL`, `VESTA`,
  `WWW`).
- **Avoid:** "vendor prefix", "noise prefix".
- **Financial context:** a payment facilitator (PayFac) or aggregator prefix,
  such as Square's `SQ *` or `PAYPAL *`. Platforms that are the merchant of
  record (`GOOGLE *`) are kept, because they can be the right answer.
- **Example:** invented `SQ *CORNER CAFE` → `CORNER CAFE`.
- **Status:** adopted

## Prompt version

- **Definition:** A number that changes whenever the LLM prompt changes, so old
  cached answers are ignored.
- **Code name:** `PROMPT_VERSION` in `txmap/models/llm.py`; `v<N>|` in cache keys.
- **Avoid:** "model version" (that is the Claude model).
- **Financial context:** none.
- **Example:** `v1`.
- **Status:** adopted

## Public contract

- **Definition:** Everything users can rely on: commands, flags, defaults,
  stdout and stderr, exit codes, file formats, default locations, `--model`
  values and what the LLM sends. Defined in SPEC-00. Python code is not part of
  it.
- **Code name:** `spec/SPEC-00-interface.md`; tested in `tests/behaviour/`.
- **Avoid:** "API" (reserved for the [API service](#api-service)), "interface"
  alone.
- **Financial context:** none.
- **Example:** renaming a CSV column is a contract change.
- **Status:** adopted

## Raw export

- **Definition:** A CSV file exactly as downloaded from an FI. It is the input
  to `normalize`.
- **Code name:** `INPUT` of `normalize`; folder `txmap/data/raw/`.
- **Avoid:** "statement" (a periodic document, often a PDF), "bank file",
  "feed" (suggests a live connection, a non-goal).
- **Financial context:** "transaction export" or "account activity download".
- **Example:** `txmap/data/raw/td.example.csv`.
- **Status:** adopted

## Review file

- **Definition:** The CSV `map --review` used to write (removed in SPEC-03). It
  listed each uncertain distinct descriptor once, with its predicted merchant
  name and confidence. Every draft row now carries its confidence instead.
- **Code name:** `--review`; `review.csv`; columns
  `Bank,TransactionID,MerchantName,Confidence`.
- **Avoid:** "review CSV" (use one term), "review queue", "low-confidence
  file".
- **Financial context:** a "manual review queue" in enrichment operations.
- **Example:** `td,ZZQ HOLDINGS 0042,Zzq Holdings,0.00` (invented).
- **Status:** deprecated → [Draft](#draft) (sort it by `Confidence`)

## Review rate

- **Definition:** The share of distinct descriptors in a `map` run that are
  uncertain. Lower means less labelling effort (Principle 1).
- **Code name:** none yet (suggested `review_rate`).
- **Avoid:** "error rate" (review rows are often right).
- **Financial context:** "manual review rate" or "straight-through rate" (its
  complement).
- **Example:** 12 of 80 distinct descriptors → 15%.
- **Status:** proposed (new metric term for PRDs; not reported yet)

## Review threshold

- **Definition:** The confidence below which a prediction is uncertain and
  should be checked. Default 0.7; a prediction exactly at the threshold is not
  uncertain.
- **Code name:** `--min-confidence` (default `0.7`).
- **Avoid:** "threshold" alone (collides with the
  [similarity threshold](#similarity-threshold), also 0.7); "cutoff".
- **Financial context:** an "operating threshold" or "auto-accept threshold".
- **Example:** `--min-confidence 1` counts everything except `exact` matches as
  uncertain.
- **Status:** adopted

## Sample file

- **Definition:** A small committed file that shows a format and powers the demo.
  Its name contains `.example.`.
- **Code name:** `*.example.*` under `txmap/data/`.
- **Avoid:** "example" alone (collides with
  [nearest merchant names](#nearest-merchant-names)), "fixture" (that means
  `tests/behaviour/data/`).
- **Financial context:** none.
- **Example:** `txmap/data/out/labels.example.csv`.
- **Status:** adopted

## Similar match

- **Definition:** The nearest-neighbour model finds a known merchant name whose
  cleaned descriptor has a similarity score at or above the similarity
  threshold. Confidence is the score, capped at 0.99. Matches from the same FI
  get a small bonus.
- **Code name:** source `similar`; `SAME_BANK_BONUS` (internal).
- **Avoid:** "fuzzy match" (vague), "close match".
- **Financial context:** none.
- **Example:** invented `DOLLARAM #2210   _F` (cut off) cleans to `DOLLARAM`,
  which is similar to the known `DOLLARAMA`.
- **Status:** adopted

## Similarity threshold

- **Definition:** The lowest similarity score the nearest-neighbour model accepts
  before it abstains. It is tuning, not contract.
- **Code name:** `THRESHOLD` (0.7) in `txmap/models/nearest_neighbour.py`.
- **Avoid:** "threshold" alone, "review threshold" (a different setting that
  happens to share the value 0.7).
- **Financial context:** none.
- **Example:** a best score of 0.62 → abstain.
- **Status:** adopted

## Source

- **Definition:** How a prediction was made: `exact`, `exact-other-bank`,
  `similar`, `llm` or `fallback`.
- **Code name:** `Prediction.source`; "by source" in the `eval` report.
- **Avoid:** "method", "match type", "tier".
- **Financial context:** none.
- **Example:** `by source: exact 8/8, similar 3/3, fallback 0/3`.
- **Status:** adopted

## Source model

- **Definition:** The model in the chain that answered a prediction, written as
  its `--model` value exactly as typed, or `fallback` when every model
  abstained. Not the same as [source](#source), which says *how* that model
  matched.
- **Code name:** `SourceModel` column in the draft; `Prediction.source_model`.
- **Avoid:** "model" alone (ambiguous with the model type), "provider".
- **Financial context:** none.
- **Example:** `nearest-neighbour:txmap/data/models/nearest_neighbour.example.json`.
- **Status:** adopted (SPEC-03)

## Train

- **Definition:** The command that turns a merchant names file into a model
  file. It is the only command that trains.
- **Code name:** `txmap train LABELS [-o]`.
- **Avoid:** "fit", "build", "learn".
- **Financial context:** none.
- **Example:** `uv run txmap train labels.example.csv -o nearest_neighbour.json`.
- **Status:** adopted

## Transaction

- **Definition:** One movement of money on an account: one row of a raw export or
  normalized CSV.
- **Code name:** "transactions" in `normalize`'s stderr line.
- **Avoid:** "record", "entry", "line item".
- **Financial context:** a posted transaction. Whether exports include pending
  ones is not recorded.
- **Example:** `td,MOBIL@  - 4361    _F,2026-09-28,-45.10`.
- **Status:** adopted

## Transaction ID

- **Definition:** Reserved for a real unique reference to one transaction, which
  txmap does not use today. Do not use it for the descriptor.
- **Code name:** none. (Meridian's `ID` column is likely one; `normalize` drops it.)
- **Avoid:** using it for the descriptor, as the `TransactionID` column does
  today.
- **Financial context:** a reference number from the FI, or for cards an
  acquirer reference number (ARN).
- **Example:** invented `REF 7F3K9Q`.
- **Status:** proposed (reserved; see Open decision 1)

## Transaction-type prefix

- **Definition:** Words an FI puts before the merchant to say what kind of
  transaction it was. Cleaners remove them.
- **Code name:** `_MERIDIAN_PREFIX` (`POS Purchase`, `Pre-Authorized`,
  `Bill Payment`).
- **Avoid:** "type code" (TD's `_F`/`_V` are suffix codes; their meaning isn't
  recorded).
- **Financial context:** POS = point of sale (card present); pre-authorized
  debit (PAD) is a Canadian recurring pull payment.
- **Example:** `POS Purchase` in `POS Purchase Bulk Barn 123 Toronto Onca`.
- **Status:** adopted

## Uncertain prediction

- **Definition:** A prediction with confidence strictly below the review
  threshold. `map` counts these on stderr; sort the draft by `Confidence` to find them.
- **Code name:** "below confidence <F>" in the `map` stderr summary.
- **Avoid:** "low-confidence" (relative, names no threshold); "uncertain
  guess".
- **Financial context:** "needs review".
- **Example:** any `llm` or `fallback` prediction at the default threshold.
- **Status:** adopted

## Wrong-but-confident rate

- **Definition:** The share of all scored rows that are wrong and at or above the
  review threshold. These skip review, so this is the worst outcome
  (Principle 2).
- **Code name:** none yet (suggested `wrong_confident_rate`).
- **Avoid:** "false positive rate" (it has a different denominator).
- **Financial context:** a silent error rate.
- **Example:** 1 of 50 rows wrong at 0.85 → 2%.
- **Status:** proposed (new metric term for PRDs; not reported yet)

---

## Follow-ups for adopted terms

When a doc, help string or docstring still uses a word the glossary says to
avoid, list it here with the adopted term and where it appears.

| Adopted term | Still says | Where |
|---|---|---|
| Normalized CSV; merchant names file | "standard CSV", "labels" | Python docstrings and comments in `txmap/cli.py` (e.g. `read_labels`), and docstrings in `tests/behaviour/` (not public contract; behaviour-test wording is owned by `qa-engineer`) |
| All adopted terms | older words | `.claude/agents/*.md` (agent instructions) |

Owner: `tech-writer` for docs and `senior-swe` for docstrings and comments.
`--help` text and CLI messages are public contract, so their wording is listed
under [Open terminology decisions](#open-terminology-decisions) (item 7), not
here.

Shipped delta specs (for example SPEC-02) are historical records. They keep the
terms of their time, with a note pointing here, and are not reworded. This
applies only to delta specs. Living specs (MISSION, SPEC-00, SPEC-01) are kept
up to date and use the current terms.

Once this glossary is accepted, all docs and code will be brought in line with
it; until then, entries here are tracked but not urgent.

## Open terminology decisions

Every rename that would change the public contract, and every `proposed` item.
A contract change needs a delta spec before its code names change.

| # | Current term | Recommended / decided | Contract impact | What would change |
|---|---|---|---|---|
| 1 | `TransactionID` column | PO recommends a `Descriptor` column; reserve "transaction ID" for a real unique reference. **Not decided.** | **Yes.** Columns in the normalized CSV, merchant names file and draft; the `map` missing-columns error | Readers in `txmap/cli.py` (accept `TransactionID` as an alias for a while, so users' existing files keep working); writers in `cli.py` and `banks.py`; all `*.example.csv` sample files; `tests/behaviour/` data and asserts; `tests/test_txmap.py`; README, ARCHITECTURE, CLAUDE.md, SPEC-00, SPEC-01; demo GIF |
| 2 | "Bank", `Bank` column, `--bank`, "bank id" | **Decided by the maintainer (2026-12-04):** Financial Institution (FI) and Financial Institution ID (FIID). Code names still to choose in the delta spec | **Yes.** `Bank` column in every CSV, `--bank` flag, error messages naming the bank | Column and flag names (accept the old ones as aliases for a while), `banks.py` internals, sample files, behaviour tests, all docs, demo GIF |
| 3 | Labels, `labels.csv`, `LABELS` argument | **Decided by the maintainer (2026-12-04):** merchant name / merchant names file. File and argument names still to choose in the delta spec | **Yes.** `LABELS` argument, `labels.csv`, `labels.example.csv`, stderr text ("adding to your labels"), `eval` error text | File names, help text, error messages, `.gitignore`, behaviour tests, all docs, demo GIF |
| 4 | Kind, `KIND` in `--model KIND:ARG` | **Decided by the maintainer (2026-12-04):** model type. Whether to rename `"kind"` inside model files is for the delta spec | **Yes** for help text and error messages; model files only if the JSON key changes (old files must still load) | `--model` help and errors, `constants.py` names, behaviour tests, docs |
| 5 | `normalize` / `normalized` → `standardize`/`standardized` or `parse`/`parsed` (backlog) | PO recommends **keeping `normalize`**; call the output "normalized CSV" everywhere instead of "standard CSV". **Not decided.** | Yes, if done: command name, `txmap/data/normalized/` folder, `--help`, the "run `txmap normalize`" error | If accepted: CLI, folder and `.gitignore`, behaviour tests, all docs, demo GIF |
| 6 | (none) | PO recommends adopting the metric terms [review rate](#review-rate), [precision at the review threshold](#precision-at-the-review-threshold) and [wrong-but-confident rate](#wrong-but-confident-rate). **Not decided.** | None while they are only used in PRDs. Adding them to the `eval` report would be a contract change | A PRD that uses them; later, a delta spec for the `eval` report |
| 7 | `--help` text and CLI messages: "standard CSV", "labels draft", "labels CSV", "low-confidence descriptors", "for labelling", "bank" | Use the glossary's terms. **Decided by the maintainer (2026-12-04):** `--help` text is public contract, so this needs a delta spec | **Yes.** `txmap --help` and every subcommand's `--help`, stderr and error messages | Help strings and messages in `txmap/cli.py` (owner: `senior-swe`); new behaviour tests for every `--help` text (owner: `qa-engineer`); README's "Older wording in the CLI" note can then go. The delta spec should also name one `--model` value (today "`llm` entries"; "entry" already means a model file row) |

**Reasoning (PO)**

- **1. `TransactionID` → `Descriptor`.** The column holds the raw descriptor, not
  an ID. Every doc has to warn about this ("not an ID"). Fintech developers will
  read `TransactionID` as a unique key and may dedupe or join on it, which
  silently breaks. The API service will probably need a real transaction ID
  next to the descriptor, and then one name would mean two things.
  "Descriptor" is the industry word and is already in our stderr and `eval`
  output. Cost: high, but cheapest now, before external users. Principles: 4
  (a clear contract) wins over the one-off cost; reading the old header keeps
  Principle 1 safe.
- **5. Keep `normalize`.** "Normalization" is the usual industry word for
  mapping many institutions' formats into one schema. "Parse" is too narrow and
  already names an internal step (each FI's parser). "Standardize" is no
  clearer and costs a contract change. The real problem is that "normalize" is
  also used for cleaning, and that the CLI calls the output "standard CSV".
  Fix the wording instead (item 7).
- **6. Metric terms.** Principle 1 measures success in labelling effort saved.
  PRDs need these words to state goals. No code change is needed until `eval`
  reports them.

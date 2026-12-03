"""The LLM model: Claude names descriptors that the models before it in the chain abstained on.

The prompt includes the nearest labels from the first nearest-neighbour model earlier in the
chain, so Claude follows your naming style. Answers are cached on disk, so each descriptor is
sent to the API once per Claude model.

Requires the `anthropic` package (`uv sync --extra llm`) and an API key in
ANTHROPIC_API_KEY. Sends the raw descriptor, its cleaned key and the nearest labels to the
Anthropic API.
"""

import json
import os
import threading

from ..constants import LLM, LLM_MODELS_WITH_FALLBACK
from . import Context, Prediction

CACHE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data/models/llm-cache.json")
PROMPT_VERSION = 1  # bump when the prompt changes so old cached answers are ignored
NUM_EXAMPLES = 10  # nearest labels shown to Claude
CONFIDENCE = 0.5  # below the default review threshold, so LLM guesses get reviewed

SYSTEM = """\
You turn bank transaction descriptors into clean merchant names for a personal budgeting \
tool. The account holder lives in the Greater Toronto Area, Canada.

Descriptors are noisy: often uppercase, cut off mid-word, with store numbers, city or \
branch names, and payment-processor prefixes (SQ, TST, PAYPAL, GOOGLE *, WP*).

Return the name a person would write for the merchant:
- Finish words that were cut off when you're confident ("FRESH PALACE SUPERMARK" -> \
"Fresh Palace Supermarket", "ISLAMIC SOCIETY OF MAR" -> "Islamic Society Of Markham").
- Use the brand's real spelling and capitalization ("DICKEYS BARBEQU" -> \
"Dickey's Barbecue Pit").
- Drop store numbers, branch names and city suffixes.
- For app-store or processor charges, name the actual service ("GOOGLE *YouTube" -> "YouTube").
- Bank fees and transfers are named after the bank, like the examples show.

The labelled examples are the account holder's own labels. When an example shows how \
they name something, follow it over the rules above. If you can't tell what the merchant \
is, return the descriptor in title case with the noise removed. Don't invent a business."""

SCHEMA = {
    "type": "object",
    "properties": {"merchant": {"type": "string"}},
    "required": ["merchant"],
    "additionalProperties": False,
}


def _exit_if_auth_error(e, entry):
    """Turn the SDK's missing/invalid-credential errors into a one-line exit message.
    `entry` is the --model value, e.g. `llm:claude-haiku-5-5`."""
    # A missing key fails before any request, as a TypeError from the SDK's header check.
    if isinstance(e, TypeError) and "authentication method" in str(e):
        raise SystemExit(
            f"error: --model {entry} needs an Anthropic API key. Set ANTHROPIC_API_KEY (e.g. in ~/.zshrc, "
            "then open a new terminal or run `source ~/.zshrc`)."
        ) from None
    if type(e).__name__ == "AuthenticationError":  # 401: key is set but rejected
        raise SystemExit("error: the Anthropic API rejected your API key (401). Check ANTHROPIC_API_KEY.") from None


class LLMCache:
    """Answers on disk, shared by every LLM model in a chain. Keyed by prompt version, model, bank, raw."""

    def __init__(self, path=CACHE_PATH):
        self.path = path
        self.lock = threading.Lock()
        try:
            with open(path) as f:
                self.answers = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.answers = {}

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with self.lock, open(self.path, "w") as f:
            json.dump(self.answers, f, indent=1, sort_keys=True)


class LLMModel:
    kind = LLM

    def __init__(self, claude_model, cache, client=None):
        self.claude_model = claude_model
        self.cache = cache
        self._client = client
        self.calls = 0

    @property
    def entry(self):
        """This model as a --model value, for messages."""
        return f"{self.kind}:{self.claude_model}"

    @property
    def client(self):
        if self._client is None:
            try:
                import anthropic
            except ImportError as e:
                raise SystemExit(
                    f"error: --model {self.entry} needs the anthropic package; run `uv sync --extra llm`"
                ) from e
            self._client = anthropic.Anthropic()
        return self._client

    def predict(self, ctx: Context) -> Prediction | None:
        merchant = self.name(ctx.bank, ctx.raw, ctx.key, ctx.neighbours(NUM_EXAMPLES))
        return Prediction(merchant, CONFIDENCE, "llm") if merchant else None

    def _key(self, bank, raw):
        return f"v{PROMPT_VERSION}|{self.claude_model}|{bank}|{raw.strip()}"

    def name(self, bank, raw, key, examples):
        """examples: [(bank, cleaned_key, merchant)] nearest labels. Returns a name or None."""
        ck = self._key(bank, raw)
        with self.cache.lock:
            if ck in self.cache.answers:
                return self.cache.answers[ck]
        shots = "\n".join(f"{b} | {k} -> {m}" for b, k, m in examples) or "(none)"
        prompt = (
            f"Closest labelled examples (bank | cleaned descriptor -> merchant):\n{shots}\n\n"
            f"Name this one.\nBank: {bank}\nRaw descriptor: {raw.strip()}\n"
            f"Cleaned descriptor: {key}"
        )
        extra = {}
        if self.claude_model in LLM_MODELS_WITH_FALLBACK:
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        try:
            resp = self.client.beta.messages.create(
                model=self.claude_model,
                max_tokens=1024,
                system=SYSTEM,
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
                messages=[{"role": "user", "content": prompt}],
                **extra,
            )
        except Exception as e:
            _exit_if_auth_error(e, self.entry)
            raise
        self.calls += 1
        if resp.stop_reason != "end_turn":
            return None  # refusal or truncation: abstain, so the chain falls through
        text = next((b.text for b in resp.content if b.type == "text"), "")
        merchant = json.loads(text)["merchant"].strip() or None
        with self.cache.lock:
            self.cache.answers[ck] = merchant
        return merchant

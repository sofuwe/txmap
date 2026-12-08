"""Models that name merchants, and the chain that runs them in order.

A model answers with a `Prediction` or abstains with `None`. The `Chain` asks its models in
order, the first answer wins, and the chain's own fallback names anything left over.
"""

from typing import NamedTuple, Protocol

from ..constants import KINDS, LLM, LLM_EXAMPLE_MODEL, LLM_MODELS, NEAREST_NEIGHBOUR

_EXAMPLE_LLM = f"{LLM}:{LLM_EXAMPLE_MODEL}"
_TRAIN_HINT = "txmap train LABELS -o nearest_neighbour.json"


class ModelSpecError(ValueError):
    """A --model value or chain that can't be used. The message is for the user, without `error:`."""


class ModelSpec(NamedTuple):
    kind: str
    argument: str  # a model file path for nearest-neighbour, a Claude model id for llm
    value: str  # exactly as the user typed it, for messages


def parse_model_value(value: str) -> ModelSpec:
    """Parse `<kind>:<argument>`, split on the first `:`. Never touches files or the network."""
    kind, sep, argument = value.partition(":")
    if kind not in KINDS:
        msg = (
            f"--model {value}: unknown model kind '{kind}'. "
            f"Write it as <kind>:<argument>, where <kind> is one of {list(KINDS)}"
        )
        if not sep:
            msg += f"; e.g. --model {NEAREST_NEIGHBOUR}:{value}"
        raise ModelSpecError(msg)
    models = ", ".join(LLM_MODELS)
    if kind == LLM and not argument:
        raise ModelSpecError(
            f"--model {value}: no Claude model given. Write it as llm:<model>, "
            f"where <model> is one of: {models} (e.g. --model {_EXAMPLE_LLM})"
        )
    if kind == LLM and argument not in LLM_MODELS:
        raise ModelSpecError(
            f"--model {value}: '{argument}' is not a supported Claude model. "
            f"Use one of: {models} (e.g. --model {_EXAMPLE_LLM})"
        )
    if kind == NEAREST_NEIGHBOUR and not argument:
        raise ModelSpecError(
            f"--model {value}: no model file given. Write it as {NEAREST_NEIGHBOUR}:<path>, "
            f"and train one with `{_TRAIN_HINT}`"
        )
    return ModelSpec(kind, argument, value)


def parse_chain(values) -> list[ModelSpec]:
    """Parse and validate every --model value in order: each kind, then each argument, then the order."""
    if not values:
        raise ModelSpecError(
            f"--model is required, e.g. --model {NEAREST_NEIGHBOUR}:nearest_neighbour.json "
            f"(train one with `{_TRAIN_HINT}`)"
        )
    specs = [parse_model_value(v) for v in values]
    validate_chain(specs)
    return specs


def validate_chain(specs: list[ModelSpec]) -> None:
    """`llm` entries must come after every other model: they answer everything, so nothing after them runs."""
    first_llm = next((i for i, s in enumerate(specs) if s.kind == LLM), None)
    if first_llm is None or all(s.kind == LLM for s in specs[first_llm:]):
        return
    llm = specs[first_llm].value
    fixed = [s for s in specs if s.kind != LLM] + [s for s in specs if s.kind == LLM]
    raise ModelSpecError(
        f"--model {llm} must come after every other model.\n"
        "The LLM answers every descriptor at confidence 0.5, so the models after it would never be asked,\n"
        "even for exact matches at 1.0 (and every row would be sent to the Anthropic API).\n"
        "Move it to the end: " + " ".join(f"--model {s.value}" for s in fixed)
    )


class Prediction(NamedTuple):
    merchant: str
    confidence: float
    source: str  # exact | exact-other-bank | similar | llm | fallback
    source_model: str = ""  # the answering --model value as typed, or "fallback"; set by the chain


class Context:
    """One descriptor being predicted, shared by every model in the chain.

    `neighbours(k)` returns the k nearest labels as [(bank, key, merchant)] from the first
    nearest-neighbour model earlier in the chain, or [] if there is none.
    """

    def __init__(self, bank: str, raw: str, key: str):
        self.bank, self.raw, self.key = bank, raw, key
        self.neighbour_source = None  # set by the chain once a model that has neighbours has run
        self._ranked = None

    def neighbours(self, k: int) -> list[tuple[str, str, str]]:
        if self.neighbour_source is None:
            return []
        if self._ranked is None:
            self._ranked = self.neighbour_source.ranked(self.bank, self.key)
        return [(e["bank"], e["key"], e["merchant"]) for _, e in self._ranked[:k]]

    def ranked(self, model):
        """`model.ranked(bank, key)`, computed once per descriptor when `model` is the neighbour source."""
        if model is self.neighbour_source and self._ranked is not None:
            return self._ranked
        ranked = model.ranked(self.bank, self.key)
        if model is self.neighbour_source:
            self._ranked = ranked
        return ranked


class Model(Protocol):
    kind: str

    def predict(self, ctx: Context) -> Prediction | None:
        """Answer, or None to abstain so the next model in the chain is asked."""
        ...

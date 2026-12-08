"""The chain: ask models in order, first answer wins, then title-case the cleaned key."""

from concurrent.futures import ThreadPoolExecutor

from ..banks import clean
from ..constants import NEAREST_NEIGHBOUR
from . import Context, ModelSpec, Prediction

WORKERS = 8  # concurrent rows when the chain calls the LLM


FALLBACK = "fallback"


class Chain:
    def __init__(self, models, entries=None):
        """`entries` are the --model values as typed, one per model, reported as each answer's
        `source_model`. They default to each model's kind."""
        self.models = list(models)
        self.entries = list(entries) if entries is not None else [m.kind for m in self.models]

    @classmethod
    def from_specs(cls, specs: list[ModelSpec], cache=None):
        """Load each parsed `--model` value, in order. Every LLM entry shares one cache."""
        models = []
        for spec in specs:
            if spec.kind == NEAREST_NEIGHBOUR:
                from .nearest_neighbour import NearestNeighbour

                models.append(NearestNeighbour.load(spec.argument))
            else:
                from .llm import LLMCache, LLMModel

                cache = cache or LLMCache()
                models.append(LLMModel(spec.argument, cache))
        return cls(models, [spec.value for spec in specs])

    @property
    def llms(self):
        return [m for m in self.models if hasattr(m, "cache")]

    def predict(self, bank: str, raw: str) -> Prediction:
        bank = bank.lower()
        key = clean(bank, raw)
        ctx = Context(bank, raw, key)
        for model, entry in zip(self.models, self.entries):
            if ctx.neighbour_source is None and hasattr(model, "ranked"):
                ctx.neighbour_source = model
            answer = model.predict(ctx)
            if answer is not None:
                return answer._replace(source_model=entry)
        return Prediction(key.title() or raw.strip(), 0.0, FALLBACK, FALLBACK)

    def predict_all(self, pairs):
        """Predict [(bank, raw)] in order. LLM calls are slow, so rows run in parallel when there are any.
        LLM caches are saved afterwards, even if a row fails."""
        llms = self.llms
        if not llms:
            return [self.predict(b, r) for b, r in pairs]
        try:
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                return list(pool.map(lambda p: self.predict(*p), pairs))
        finally:
            for cache in {id(m.cache): m.cache for m in llms}.values():
                cache.save()

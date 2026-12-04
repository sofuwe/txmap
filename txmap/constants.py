"""Public names: model kinds and supported Claude models. The only place they are defined.

Aliases for kind names (e.g. `nn`) will be added here too.
"""

# Model kinds, as written in `--model <kind>:<argument>` and in a model file's "kind" field.
NEAREST_NEIGHBOUR = "nearest-neighbour"
LLM = "llm"
KINDS = (LLM, NEAREST_NEIGHBOUR)  # sorted, for error messages

# Claude models accepted in `--model llm:<model>`, sorted.
LLM_MODELS = ("claude-fable-5-2", "claude-haiku-5-5", "claude-opus-5-5", "claude-sonnet-5-5")
# The subset that supports the server-side refusal fallback beta (see the Anthropic API docs).
LLM_MODELS_WITH_FALLBACK = frozenset({"claude-fable-5-2", "claude-opus-5-5", "claude-sonnet-5-5"})
# The model used in "e.g. --model llm:..." hints in error messages.
LLM_EXAMPLE_MODEL = "claude-haiku-5-5"

"""Model profiles: named, fingerprintable bundles of model id, settings and output mode.

See documentation/design/core/ai-nodes.md, AI nodes (guard rails), Model profiles. AI nodes look their
profile up in a `ProfileRegistry` passed as `services["profiles"]`; the profile's fingerprint
is part of the AI node's memo key (`AINode.memo_salt`).
"""

import os
from collections.abc import Iterable, Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from pydantic_ai.usage import UsageLimits

from .hashing import content_hash

_ENV_PREFIX = "env:"


class UsageCaps(BaseModel):
    """Per-call ceilings on model requests and tokens; converts to pydantic-ai `UsageLimits`.

    A small frozen model rather than `UsageLimits` itself, so a profile stays pydantic-first,
    frozen and hashable by `ProfileRegistry.fingerprint`. `None` means no ceiling.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    request_limit: int | None = None
    input_tokens_limit: int | None = None
    output_tokens_limit: int | None = None
    total_tokens_limit: int | None = None

    def to_limits(self) -> UsageLimits:
        """The equivalent pydantic-ai `UsageLimits`."""
        return UsageLimits(**self.model_dump())


class LLMProfile(BaseModel):
    """One named way of calling an LLM: which model, with which settings, in which output mode.

    Args:
        name: the profile name nodes select, e.g. `dev`.
        model: a pydantic-ai model string (`anthropic:claude-haiku-5-5`), or `env:VAR` to read
            the model string from environment variable `VAR` when the profile is resolved.
        settings: pydantic-ai `ModelSettings` (e.g. `{"thinking": "low", "max_tokens": 2500}`);
            `max_tokens` caps one response, thinking included.
        output_mode: how the structured answer is requested. `tool` suits API models;
            `prompted` suits local models with weak tool calling.
        max_retries: how often the guard rail may send the model back to fix its answer.
        usage_limits: ceilings for one call (all its retries). Exceeding one raises
            pydantic-ai's `UsageLimitExceeded`, which fails the node; there is no fallback.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    model: str
    settings: dict[str, Any] = {}
    output_mode: Literal["tool", "native", "prompted"] = "tool"
    max_retries: int = 2
    usage_limits: UsageCaps | None = None


LOCAL_MODEL_ENV = "LENSGRAPH_LOCAL_MODEL"
"""Environment variable naming the local (Ollama) model, e.g. `ollama:qwen3:8b`."""

def _caps(retries: int, tokens: int | None = None, output: int | None = None) -> UsageCaps:
    """Default ceilings: the first request plus `max_retries` (2) retries and one spare.

    `output` caps output tokens (thinking included) over all attempts of one call.
    """
    return UsageCaps(request_limit=retries + 2, total_tokens_limit=tokens, output_tokens_limit=output)


DEFAULT_PROFILES: dict[str, LLMProfile] = {
    "dev": LLMProfile(
        name="dev",
        model="anthropic:claude-haiku-5-5",
        settings={"thinking": "low", "max_tokens": 2_500},
        usage_limits=_caps(2, tokens=75_000, output=6_000),
    ),
    "quality": LLMProfile(
        name="quality",
        model="anthropic:claude-sonnet-5-5",
        settings={"thinking": "medium", "max_tokens": 4_000},
        usage_limits=_caps(2, tokens=50_000, output=10_000),
    ),
    "local": LLMProfile(
        name="local",
        model=f"{_ENV_PREFIX}{LOCAL_MODEL_ENV}",
        settings={"max_tokens": 2_500},
        output_mode="prompted",
        usage_limits=_caps(2, output=6_000),
    ),
}
"""Built-in profiles. `dev` is the cheapest and the default everywhere.

`dev` allows 75k total tokens per call: a normal call is about 10k input tokens and each retry
resends them, so three attempts reach 35-46k and some more.

Output is capped twice: `max_tokens` per response and `output_tokens_limit` per call (all
retries). Anthropic's adaptive thinking (Haiku 5.5, Sonnet 5.5) sends no fixed `budget_tokens`,
so thinking just shares `max_tokens`; a response that hits it is truncated and fails schema
validation. See documentation/design/core/ai-nodes.md, Model profiles.
"""


PROVIDER_KEY_ENV: dict[str, str] = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "google-gla": "GOOGLE_API_KEY",
}
"""Environment variable holding the API key of each hosted provider (the `<provider>:` prefix of a
model string). A provider not listed (e.g. `ollama`, a local endpoint) is assumed to need none."""


class MissingCredentialsError(ValueError):
    """A profile's hosted provider has no API key in the environment; the message names the variable."""


def _env_model(var: str) -> str | None:
    """The model string named by `var`; the local model is read through `Settings`."""
    if var == LOCAL_MODEL_ENV:
        from .config import Settings  # lazy: config imports run, which imports the AI nodes

        return Settings().local_model
    return os.environ.get(var)


def describe_model(model: Any) -> str:
    """A human-readable id for a model string or a pydantic-ai `Model` instance (provenance)."""
    if isinstance(model, str):
        return model
    return str(getattr(model, "model_name", type(model).__qualname__))


class ProfileRegistry:
    """Looks up profiles by name and resolves them to models; tests inject model instances.

    Args:
        profiles: replaces `DEFAULT_PROFILES` entirely when given.
        model_overrides: profile name -> pydantic-ai `Model` instance used instead of the
            profile's model string (how tests plug in `FunctionModel`/`TestModel`).
    """

    def __init__(
        self,
        profiles: Mapping[str, LLMProfile] | None = None,
        model_overrides: Mapping[str, Any] | None = None,
    ) -> None:
        self._profiles = dict(DEFAULT_PROFILES if profiles is None else profiles)
        self._overrides = dict(model_overrides or {})

    def get(self, name: str) -> LLMProfile:
        """The profile `name`, with any `env:VAR` model resolved.

        Raises `KeyError` for an unknown name and `ValueError` naming the variable when an
        `env:` model is unset (and no override stands in for it).
        """
        try:
            profile = self._profiles[name]
        except KeyError:
            raise KeyError(f"unknown model profile {name!r}; known: {sorted(self._profiles)}") from None
        if profile.model.startswith(_ENV_PREFIX) and name not in self._overrides:
            var = profile.model.removeprefix(_ENV_PREFIX)
            value = _env_model(var)
            if not value:
                raise ValueError(f"profile {name!r} needs a model: set environment variable {var}")
            return profile.model_copy(update={"model": value})
        return profile

    def require_credentials(self, names: Iterable[str]) -> None:
        """Fail fast when a profile in `names` needs a provider API key that is not set.

        Called by the CLIs before any work, so a missing key is an error rather than every AI node
        failing inside a run (which looks like a valid all-rejected result). A profile with a model
        override, or a provider with no entry in `PROVIDER_KEY_ENV`, needs no key. Raises
        `MissingCredentialsError` naming each profile and variable, `KeyError` or `ValueError`
        as `get` does. See documentation/design/core/ai-nodes.md, Model profiles.
        """
        missing: list[str] = []
        for name in sorted(set(names)):
            if name in self._overrides:
                continue
            model = self.get(name).model
            var = PROVIDER_KEY_ENV.get(model.partition(":")[0])
            if var and not os.environ.get(var):
                missing.append(f"profile {name!r} uses {model} and needs environment variable {var}")
        if missing:
            raise MissingCredentialsError("; ".join(missing) + " (set it, or put it in a .env file in the working directory)")

    def model_for(self, name: str) -> Any:
        """The override instance for `name` if any, else the profile's model string."""
        if name in self._overrides:
            return self._overrides[name]
        return self.get(name).model

    def fingerprint(self, name: str) -> str:
        """Hash of what changes a call's answer: model id (or override type), settings, output mode.

        `usage_limits` are left out: a cap only decides whether a call succeeds, and failed calls are
        never memoized, so a cap cannot make a cached answer stale.
        """
        profile = self.get(name)
        if name in self._overrides:
            model_id = f"override:{type(self._overrides[name]).__qualname__}"
        else:
            model_id = profile.model
        return content_hash([model_id, profile.settings, profile.output_mode])

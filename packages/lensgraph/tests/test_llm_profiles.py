"""Model profiles: defaults, local-model env resolution, overrides and fingerprints."""

import pytest
from lensgraph.llm import (
    DEFAULT_PROFILES,
    LLMProfile,
    MissingCredentialsError,
    ProfileRegistry,
    UsageCaps,
)
from toy.safety_lens import SafetyLens


def test_dev_profile_is_default_and_cheapest():
    assert SafetyLens().profile == "dev"
    assert DEFAULT_PROFILES["dev"].model == "anthropic:claude-haiku-5-5"
    assert DEFAULT_PROFILES["dev"].settings["thinking"] == "low"


def test_quality_profile_uses_sonnet_with_medium_thinking():
    quality = DEFAULT_PROFILES["quality"]
    assert quality.model == "anthropic:claude-sonnet-5-5"
    assert quality.settings["thinking"] == "medium"


def test_default_profiles_cap_output_tokens():
    """Per response (`max_tokens`) and per call over all retries (`output_tokens_limit`)."""
    caps = {"dev": (2_500, 6_000), "quality": (4_000, 10_000), "local": (2_500, 6_000)}
    for name, (per_response, per_call) in caps.items():
        profile = DEFAULT_PROFILES[name]
        assert profile.settings["max_tokens"] == per_response, name
        assert profile.usage_limits is not None
        assert profile.usage_limits.output_tokens_limit == per_call, name
    assert DEFAULT_PROFILES["dev"].settings["thinking"] == "low"  # caps sit beside, not replace


def test_local_profile_requires_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("LENSGRAPH_LOCAL_MODEL", raising=False)
    registry = ProfileRegistry()
    with pytest.raises(ValueError, match="LENSGRAPH_LOCAL_MODEL"):
        registry.get("local")
    monkeypatch.setenv("LENSGRAPH_LOCAL_MODEL", "ollama:qwen3:8b")
    local = registry.get("local")
    assert local.model == "ollama:qwen3:8b"
    assert local.output_mode == "prompted"
    assert registry.model_for("local") == "ollama:qwen3:8b"


def test_unknown_profile_raises_keyerror_listing_known_names():
    with pytest.raises(KeyError, match="dev"):
        ProfileRegistry().get("nope")


def test_model_override_wins_over_model_string():
    sentinel = object()
    registry = ProfileRegistry(model_overrides={"dev": sentinel})
    assert registry.model_for("dev") is sentinel
    assert ProfileRegistry().model_for("dev") == "anthropic:claude-haiku-5-5"


def test_override_does_not_need_local_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("LENSGRAPH_LOCAL_MODEL", raising=False)
    registry = ProfileRegistry(model_overrides={"local": object()})
    assert registry.model_for("local") is not None
    assert registry.fingerprint("local")


def test_custom_profiles_replace_defaults():
    profile = LLMProfile(name="x", model="test")
    registry = ProfileRegistry({"x": profile})
    assert registry.get("x") is profile
    with pytest.raises(KeyError):
        registry.get("dev")


def _fp(**kwargs) -> str:
    profile = LLMProfile(name="t", model="m", **kwargs)
    return ProfileRegistry({"t": profile}).fingerprint("t")


def test_fingerprint_is_stable_and_sensitive_to_settings_and_output_mode():
    assert _fp() == _fp()
    assert _fp(settings={"thinking": "low"}) != _fp(settings={"thinking": "high"})
    assert _fp(output_mode="tool") != _fp(output_mode="prompted")


def test_fingerprint_differs_by_model_id_and_override_type():
    profile = LLMProfile(name="t", model="m")
    other = LLMProfile(name="t", model="n")
    assert ProfileRegistry({"t": profile}).fingerprint("t") != ProfileRegistry({"t": other}).fingerprint("t")
    overridden = ProfileRegistry({"t": profile}, model_overrides={"t": object()})
    assert overridden.fingerprint("t") != ProfileRegistry({"t": profile}).fingerprint("t")


def test_default_usage_limits():
    expected_tokens = {"dev": 75_000, "quality": 50_000}
    for name in ("dev", "quality"):
        profile = DEFAULT_PROFILES[name]
        assert profile.usage_limits is not None
        assert profile.usage_limits == UsageCaps(
            request_limit=profile.max_retries + 2,
            total_tokens_limit=expected_tokens[name],
            output_tokens_limit=profile.usage_limits.output_tokens_limit,
        )
    local = DEFAULT_PROFILES["local"].usage_limits
    assert local is not None and local.total_tokens_limit is None
    assert local.request_limit == DEFAULT_PROFILES["local"].max_retries + 2



def test_usage_caps_convert_to_pydantic_ai_limits():
    limits = UsageCaps(request_limit=3, output_tokens_limit=7).to_limits()
    assert (limits.request_limit, limits.output_tokens_limit, limits.input_tokens_limit) == (3, 7, None)


def _keyed(*names: str) -> ProfileRegistry:
    """A registry of fake profiles whose models name hosted providers (never called)."""
    models = {"cloud": "anthropic:fake", "other": "openai:fake", "local": "ollama:fake"}
    return ProfileRegistry({n: LLMProfile(name=n, model=models[n]) for n in names})


def test_missing_provider_key_names_profile_and_variable(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(MissingCredentialsError) as err:
        _keyed("cloud", "other").require_credentials(["cloud", "other"])
    message = str(err.value)
    assert "'cloud'" in message and "ANTHROPIC_API_KEY" in message
    assert "'other'" in message and "OPENAI_API_KEY" in message


def test_provider_key_set_or_not_needed_passes(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    _keyed("cloud", "other", "local").require_credentials(["cloud", "local"])  # `other` is not used


def test_model_override_needs_no_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    registry = ProfileRegistry(
        {"cloud": LLMProfile(name="cloud", model="anthropic:fake")}, model_overrides={"cloud": object()}
    )
    registry.require_credentials(["cloud"])


def test_dev_profile_token_cap():
    dev = DEFAULT_PROFILES["dev"]
    assert dev.usage_limits is not None and dev.usage_limits.total_tokens_limit == 75_000
    assert dev.model == "anthropic:claude-haiku-5-5"
    assert dev.settings == {"thinking": "low", "max_tokens": 2_500}


def test_fingerprint_ignores_usage_limits():
    base = _fp(usage_limits=UsageCaps(request_limit=3))
    assert base == _fp(usage_limits=UsageCaps(request_limit=4, total_tokens_limit=10))
    assert base == _fp()
    assert base != _fp(settings={"max_tokens": 1})

"""AINode: an LLM-backed lens whose answer must pass schema and citation guard rails.

See documentation/design/core.md, AI nodes (guard rails). The model never produces numbers
used in scoring; its structured answer is validated against the closed set of citable ids and
retried by pydantic-ai, or the node fails (no placeholder fallback).
"""

import json
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, ClassVar, Literal, Self

from jinja2 import Environment, StrictUndefined
from pydantic import BaseModel, Field, PrivateAttr, create_model, model_validator
from pydantic_ai import Agent, ModelRetry, NativeOutput, PromptedOutput, ToolOutput
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import ModelMessage, ModelRequest, RetryPromptPart, ToolReturnPart
from pydantic_ai.settings import ModelSettings

from .context import render_context, unavailable_inputs
from .glossary import Glossary, GlossaryError, contract_model, model_fields
from .hashing import content_hash
from .lens import DepthRequirement, LensAssessment, LensNode
from .llm import ProfileRegistry, describe_model
from .node import NodeContext
from .types import Absent, CandidateRef
from .verdict import Claim, Conviction, Flag, Stance

_JINJA = Environment(undefined=StrictUndefined, keep_trailing_newline=True)


class AIAssessmentOut(BaseModel):
    """The LLM-facing answer schema: a subset of `LensVerdict`.

    The framework fills lens, status "failed", coverage, score and provenance itself.
    """

    status: Literal["ok", "abstained"]
    stance: Stance | None = None
    conviction: Conviction | None = None
    claims: list[Claim] = []
    flags: list[Flag] = []
    abstain_reason: str | None = None


def assessment_schema(max_claims: int, max_claim_chars: int) -> type[AIAssessmentOut]:
    """`AIAssessmentOut` with at most `max_claims` claims of at most `max_claim_chars` characters.

    The bounds live in the JSON schema the model sees and are enforced on its answer; an answer
    over them fails validation like any other malformed one. See core.md, Model profiles.
    """
    bounded_claim = create_model(
        "Claim",
        __base__=Claim,
        text=(str, Field(max_length=max_claim_chars)),
    )
    return create_model(
        "AIAssessmentOut",
        __base__=AIAssessmentOut,
        claims=(list[bounded_claim], Field(default=[], max_length=max_claims)),  # type: ignore[valid-type]
    )


# Shared by every AI lens (appended to its system prompt); templates must not restate it.
CITE_RULE = (
    "Citations: each piece of evidence has a heading `### [id]`. Cite the id inside the brackets, "
    "without the brackets (e.g. growth_rate, not [growth_rate]). Only ids of the headings shown can "
    "be cited. A heading's id covers everything shown under it, so never add a `.field` or column "
    "suffix to an id: cite exactly the heading id. Every claim needs at least one citation. "
    "Each claim's direction is +1 (supports a higher stance) or -1 (supports a lower one), never 0: "
    "a neutral fact is left out, not claimed with direction 0."
)
# Shared by every AI lens (appended after CITE_RULE); domain-neutral, templates must not restate it.
DATA_LIMIT_RULE = (
    "Data limits: short or stale history, missing fields, or a currency or period mismatch between "
    "inputs are not evidence about the candidate. They lower your conviction and may raise a "
    "data-quality flag (e.g. thin_history) where one is allowed, but they are never a claim and "
    "never move the stance."
)
REJECTION_CHARS = 300  # longest recorded rejection text; keeps provenance and the index small


def _rejection_text(part: RetryPromptPart | ToolReturnPart) -> str:
    """One retry as short text: a guard-rail message, or `field: message` per schema error."""
    content = part.content
    if isinstance(content, list):
        text = "; ".join(f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in content)
    else:
        text = str(content)
    return text[:REJECTION_CHARS]


def rejections_from(messages: Sequence[ModelMessage]) -> list[str]:
    """Why each retry happened, from the message history (`RetryPromptPart`s), in order.

    Covers schema validation errors and guard-rail `ModelRetry` messages. Output-tool modes
    report a retry as a `ToolReturnPart` with outcome "retried", other modes as a
    `RetryPromptPart`. See core.md, AI nodes.
    """
    return [
        _rejection_text(part)
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, RetryPromptPart)
        or (isinstance(part, ToolReturnPart) and part.outcome == "retried")
    ]


PROMPT_DUMP_SERVICE = "prompt_dump"
"""Service name of the opt-in prompt dump directory (a `Path`); `lensgraph run --dump-prompts`."""


def prompt_dump_stem(
    services: Mapping[str, Any], node_name: str, candidate: CandidateRef | None
) -> Path | None:
    """Where one AI call's prompt dump goes, or None when the run did not ask for dumps.

    The stem is `<dir>/<node>/<candidate id>` (`_shared` for shared-scope nodes); `call_structured`
    adds the suffixes. See documentation/design/core.md, AI nodes (prompt dump).
    """
    root = services.get(PROMPT_DUMP_SERVICE)
    if root is None:
        return None
    return Path(root) / node_name / (candidate.id if candidate is not None else "_shared")


def _write_dump(stem: Path, suffix: str, text: str) -> None:
    stem.parent.mkdir(parents=True, exist_ok=True)
    stem.with_name(f"{stem.name}.{suffix}").write_text(text)


def _output_spec(mode: str, output_type: type[BaseModel]) -> Any:
    """Wrap `output_type` for the profile's output mode."""
    wrapper = {"tool": ToolOutput, "native": NativeOutput, "prompted": PromptedOutput}[mode]
    return wrapper(output_type)


async def call_structured(
    *,
    registry: ProfileRegistry,
    profile_name: str,
    output_type: type[BaseModel],
    system_prompt: str,
    user_message: str,
    validate: Callable[[Any], Any],
    dump: Path | None = None,
) -> tuple[Any, dict[str, Any]]:
    """One guard-railed structured model call, shared by `AINode` and the dossier reviewer.

    Builds the agent from the named profile (output mode, retries, settings, usage limits),
    runs `validate` as the output validator (it raises `ModelRetry` to ask the model again) and
    returns the validated output plus provenance fields (model, settings, attempts, rejections, tokens).
    Callers add their own `prompt_hash` and `variant`. Exhausted retries raise
    `UnexpectedModelBehavior` naming the last rejection; there is no fallback.
    See documentation/design/core.md, AI nodes (guard rails).

    `dump` (a file stem, see `prompt_dump_stem`) writes the exact system prompt, user message and
    output JSON schema before the call (`.system.md`, `.user.md`, `.schema.json`), and the
    validated answer after it (`.output.json`). A debug aid only: it changes no output or cache key.
    """
    profile = registry.get(profile_name)
    model = registry.model_for(profile_name)
    agent: Agent[None, Any] = Agent(
        model,
        output_type=_output_spec(profile.output_mode, output_type),
        system_prompt=system_prompt,
        retries=profile.max_retries,
        model_settings=ModelSettings(**profile.settings),  # type: ignore[typeddict-item]
    )
    agent.output_validator(validate)
    if dump is not None:
        _write_dump(dump, "system.md", system_prompt)
        _write_dump(dump, "user.md", user_message)
        _write_dump(dump, "schema.json", json.dumps(output_type.model_json_schema(), indent=2))
    try:
        result = await agent.run(
            user_message,
            usage_limits=profile.usage_limits.to_limits() if profile.usage_limits else None,
        )
    except UnexpectedModelBehavior as exc:
        if exc.__cause__ is None:
            raise
        # Keep the last rejection (e.g. the unknown citation ids) in the node's error.
        raise UnexpectedModelBehavior(f"{exc.message}; last rejection: {exc.__cause__}") from exc
    if dump is not None:
        _write_dump(dump, "output.json", result.output.model_dump_json(indent=2))
    usage = result.usage
    return result.output, {
        "model": describe_model(model),
        "model_settings": profile.settings,
        "attempts": usage.requests,
        "rejections": rejections_from(result.all_messages()),
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
    }


def _cite_hint(cite: str, citables: frozenset[str]) -> str | None:
    """What the model should have written for one unknown id, or None when there is no clear fix.

    `[x]` with a valid `x` (the heading's brackets copied); `p.y...` where the longest dotted
    prefix `p` is valid (a field or column suffix added to a heading id).
    """
    if cite.startswith("[") and cite.endswith("]") and cite[1:-1] in citables:
        return f"cite '{cite[1:-1]}', without brackets"
    prefix = cite
    while "." in prefix:
        prefix = prefix.rsplit(".", 1)[0]
        if prefix in citables:
            return f"cite '{prefix}' (an id covers everything under its heading; no suffix)"
    return None


def _cite_hints(unknown: list[str], citables: frozenset[str]) -> str:
    """Hint text appended to the unknown-ids retry message ("" when no id has a clear fix).

    The ids stay rejected (ids match exactly); a hint only tells the model what to change.
    """
    hints = [h for c in unknown if (h := _cite_hint(c, citables))]
    return f". Hint: {'; '.join(hints)}" if hints else ""


def guard_rail(
    out: AIAssessmentOut, citables: frozenset[str], flag_codes: frozenset[str] | None
) -> AIAssessmentOut:
    """Check a model answer, raising `ModelRetry` with a precise message when it is unusable.

    Citation ids match exactly: never case-folded or trimmed.
    """
    cites = [c for claim in out.claims for c in claim.cites] + [
        c for flag in out.flags for c in flag.cites
    ]
    unknown = sorted({c for c in cites if c not in citables})
    if unknown:
        raise ModelRetry(
            f"Unknown citation ids: {unknown}. Valid ids: {sorted(citables)}{_cite_hints(unknown, citables)}"
        )
    if flag_codes is not None:
        bad = sorted({f.code for f in out.flags if f.code not in flag_codes})
        if bad:
            raise ModelRetry(f"Unknown flag codes: {bad}. Valid codes: {sorted(flag_codes)}")
    if out.status == "ok" and (out.stance is None or out.conviction is None):
        raise ModelRetry("An 'ok' answer needs both stance and conviction.")
    if any(not claim.cites for claim in out.claims):  # also enforced by the schema
        raise ModelRetry("Every claim needs at least one citation.")
    return out


class AINode(LensNode):
    """A lens that asks an LLM to judge, then enforces the guard rails on its answer.

    Subclasses set `prompt` (a Jinja2 template file, rendered as the static system prompt),
    optionally `variants` (named alternative templates, chosen with the `variant` param) and
    `flag_codes` (the closed list of flag codes the model may raise, if any). The model and
    settings come from the model profile named by `profile`, looked up in
    `ctx.services["profiles"]` (default: a plain `ProfileRegistry()`).

    `glossary` names the domain's glossary directory. The lens's data dictionary (the prompt
    note of every entry covering a field it sees, plus `glossary_concepts`) is derived from its
    inputs' output contracts in `bind_upstream`, which `build_plan` calls; a field without an
    entry fails the plan. The block is appended to the system prompt, after the template.
    `use_glossary=False` omits it (ablation only). See core.md, Glossary.

    `max_claims` and `max_claim_chars` bound what the model writes (output tokens cost money);
    they go into the output schema and the system prompt. See core.md, Model profiles.
    """

    prompt: ClassVar[Path]
    variants: ClassVar[dict[str, Path]] = {}
    flag_codes: ClassVar[frozenset[str] | None] = None
    glossary: ClassVar[Path | None] = None  # glossary directory; loaded in bind_upstream, never at import
    glossary_concepts: ClassVar[frozenset[str]] = frozenset()  # extra ids for non-field concepts the prompt uses
    resource = "llm"

    profile: str = "dev"  # model profile name; see llm.py
    variant: str = "default"  # "default" (the `prompt`) or a key of `variants`; else rejected
    max_claims: int = Field(default=5, ge=1)  # most claims the answer may carry (output schema + prompt)
    max_claim_chars: int = Field(default=300, ge=1)  # longest claim text, in characters (schema + prompt)
    use_glossary: bool = True  # include the data dictionary in the prompt; False is for ablation only

    _bound: bool = PrivateAttr(default=False)
    _dictionary: str = PrivateAttr(default="")  # the rendered block, "" when there are no terms
    _terms: list[str] = PrivateAttr(default_factory=list)  # ids in the block, sorted

    @model_validator(mode="after")
    def _check_variant(self) -> Self:
        """Reject a variant name that is neither "default" nor declared, so typos fail loudly."""
        if self.variant != "default" and self.variant not in type(self).variants:
            raise ValueError(
                f"unknown variant {self.variant!r}; known: {['default', *type(self).variants]}"
            )
        return self

    def _template_path(self) -> Path:
        return self.variants.get(self.variant, self.prompt)

    def bind_upstream(self, outputs: Mapping[str, Any]) -> None:
        """Derive the data dictionary from the inputs' output contracts (core.md, Glossary).

        Loads the glossary, resolves every field of every input (required and optional) to an
        entry and raises `GlossaryError` naming this lens, the input and the field when one has
        none; unknown `glossary_concepts` raise too. Runs even when `use_glossary` is off, so
        coverage is still checked; the block depends on classes only, never on values.
        """
        super().bind_upstream(outputs)
        self._bound = True
        if self.glossary is None:
            return
        glossary = Glossary.load(self.glossary)
        unknown = sorted(self.glossary_concepts - set(glossary.entries))
        if unknown:
            raise GlossaryError(f"{self.name}: unknown glossary_concepts ids: {unknown}")
        paths: dict[str, list[str]] = {}
        for input_name, output in outputs.items():
            model = contract_model(output)
            if model is None:
                continue
            for field in model_fields(model):
                term = glossary.term_for(model, field)
                if term is None:
                    raise GlossaryError(
                        f"{self.name}: input {input_name!r} field {field!r} ({model.__name__}) "
                        "has no glossary entry"
                    )
                paths.setdefault(term, []).append(f"{input_name}.{field}")
        terms = sorted({*paths, *self.glossary_concepts})
        if terms:
            self._dictionary = glossary.dictionary_block(paths, self.glossary_concepts)
            self._terms = terms

    def _check_bound(self) -> None:
        """An AI node with a glossary must have been through `build_plan`, else its prompt is incomplete."""
        if self.glossary is not None and not self._bound:
            raise GlossaryError(f"{self.name}: glossary not bound; build the node through build_plan")

    def _prompt_hash(self) -> str:
        """Hash of the rendered system prompt, so an edit to a used glossary entry changes it."""
        return content_hash(self._system_prompt())

    def memo_salt(self, services: Mapping[str, Any]) -> str:
        """Profile fingerprint, rendered-prompt hash and the units fingerprint; core.md, Memoization."""
        registry = _registry(services)
        limits = {
            name: self._history_limit(services, req)
            for name, req in sorted(self.depth.items())
            if req.source_dataset is not None
        }  # the depth note, hence the prompt, names a declared limit
        return content_hash(
            [registry.fingerprint(self.profile), self._prompt_hash(), super().memo_salt(services), limits]
        )

    @staticmethod
    def _history_limit(services: Mapping[str, Any], req: DepthRequirement) -> int | None:
        """The provider's declared history limit for the input's source dataset, if any."""
        store = services.get("sources")
        if req.source_dataset is None or store is None:
            return None
        return store.history_limit(req.source_dataset)

    def _system_prompt(self) -> str:
        """The static system prompt: the rendered template, then the data dictionary unless ablated."""
        self._check_bound()
        template = _JINJA.from_string(self._template_path().read_text())
        codes = sorted(self.flag_codes) if self.flag_codes is not None else None
        prompt = template.render(lens=self.lens_name, flag_codes=codes)
        prompt = (
            f"{prompt.rstrip()}\n\n{CITE_RULE}\n\n{DATA_LIMIT_RULE}\n\nAnswer limits: at most {self.max_claims} claims, each claim text "
            f"at most {self.max_claim_chars} characters."
        )
        if self.use_glossary and self._dictionary:
            prompt = f"{prompt.rstrip()}\n\n{self._dictionary}"
        return prompt

    def _depth_notes(self, inputs: Mapping[str, Any], services: Mapping[str, Any]) -> dict[str, str]:
        """Per input, "<name>: N of M desired items", plus the provider's declared limit if any."""
        def note(name: str, req: DepthRequirement) -> str:
            text = f"{name}: {len(inputs[name])} of {req.desired} desired items"
            limit = self._history_limit(services, req)
            return text if limit is None else f"{text}; the data source supplies at most {limit}"

        return {
            name: note(name, req)
            for name, req in self.depth.items()
            if name in inputs
            and not isinstance(inputs[name], Absent)
            and hasattr(inputs[name], "__len__")
        }

    async def assess(  # type: ignore[override]
        self, ctx: NodeContext, citables: frozenset[str], **inputs: Any
    ) -> LensAssessment:
        """One sampled model run, guard-railed; exhausted retries propagate and fail the node."""
        registry = _registry(ctx.services)
        usable = citables - unavailable_inputs(inputs)
        user_message = render_context(inputs, self._depth_notes(inputs, ctx.services), units=self._units)
        dump = prompt_dump_stem(ctx.services, self.name, ctx.candidate)
        return await self._sample(registry, usable, user_message, dump)

    async def _sample(
        self,
        registry: ProfileRegistry,
        citables: frozenset[str],
        user_message: str,
        dump: Path | None = None,
    ) -> LensAssessment:
        """A single model call: one run is one call, so repeated sampling can wrap it."""
        out, extra = await call_structured(
            registry=registry,
            profile_name=self.profile,
            output_type=assessment_schema(self.max_claims, self.max_claim_chars),
            system_prompt=self._system_prompt(),
            user_message=user_message,
            validate=lambda out: guard_rail(out, citables, self.flag_codes),
            dump=dump,
        )
        return LensAssessment(
            status=out.status,
            stance=out.stance,
            conviction=out.conviction,
            claims=out.claims,
            flags=out.flags,
            abstain_reason=out.abstain_reason,
            provenance_extra={
                "model": extra["model"],
                "model_settings": extra["model_settings"],
                "prompt_hash": self._prompt_hash(),
                "glossary_terms": self._terms if self.use_glossary else [],
                "variant": self.variant,
                "attempts": extra["attempts"],
                "rejections": extra["rejections"],
                "input_tokens": extra["input_tokens"],
                "output_tokens": extra["output_tokens"],
            },
        )


def _registry(services: Mapping[str, Any]) -> ProfileRegistry:
    """The injected `ProfileRegistry`, else the defaults."""
    return services.get("profiles") or ProfileRegistry()

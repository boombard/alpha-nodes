"""AINode: an LLM-backed lens whose answer must pass schema and citation guard rails.

See documentation/design/core/ai-nodes.md, AI nodes (guard rails). The model never produces numbers
used in scoring; its structured answer is validated against the closed set of citable ids and
retried by pydantic-ai, or the node fails (no placeholder fallback).
"""

import asyncio
import json
import re
import statistics
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Annotated, Any, ClassVar, Literal, Self

from jinja2 import Environment, StrictUndefined
from pydantic import BaseModel, Field, PrivateAttr, create_model, field_validator, model_validator
from pydantic_ai import (
    Agent,
    ModelRetry,
    NativeOutput,
    PromptedOutput,
    ToolOutput,
    capture_run_messages,
)
from pydantic_ai.exceptions import UnexpectedModelBehavior, UsageLimitExceeded
from pydantic_ai.messages import (
    BinaryContent,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    RetryPromptPart,
    ToolReturnPart,
)
from pydantic_ai.settings import ModelSettings

from .context import render_context, unavailable_inputs
from .glossary import GlossaryError, bind_dictionary
from .hashing import content_hash
from .lens import DepthRequirement, LensAssessment, LensNode
from .llm import ProfileRegistry, describe_model
from .node import NodeContext
from .types import Absent, CandidateRef, FailureMeta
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
    data_notes: list[str] = []
    abstain_reason: str | None = None


THIN_HISTORY = "thin_history"
"""Flag code the framework raises for shallow inputs (`AINode._depth_flags`); a model may never emit it."""


def assessment_schema(
    max_claims: int, max_claim_chars: int, max_data_notes: int = 3
) -> type[AIAssessmentOut]:
    """`AIAssessmentOut` with at most `max_claims` claims and `max_data_notes` data notes.

    Claims and notes are each at most `max_claim_chars` characters. Too many notes fails validation
    with an actionable retry text (merge or drop to the limit); the answer is never truncated.

    The bounds live in the JSON schema the model sees and are enforced on its answer; an answer
    over them fails validation like any other malformed one. See design/core/ai-nodes.md, Model profiles.
    """
    bounded_claim = create_model(
        "Claim",
        __base__=Claim,
        text=(str, Field(max_length=max_claim_chars)),
    )

    def _check_notes(cls: type[BaseModel], notes: list[str]) -> list[str]:
        if len(notes) > max_data_notes:
            raise ValueError(_data_notes_hint(len(notes), max_data_notes))
        return notes

    return create_model(
        "AIAssessmentOut",
        __base__=AIAssessmentOut,
        __validators__={"_check_notes": field_validator("data_notes")(_check_notes)},
        claims=(list[bounded_claim], Field(default=[], max_length=max_claims)),  # type: ignore[valid-type]
        data_notes=(
            list[Annotated[str, Field(max_length=max_claim_chars)]],
            # The limit is checked by `_check_notes` (a readable retry text), and kept in the JSON schema.
            Field(default=[], json_schema_extra={"maxItems": max_data_notes}),
        ),
    )


def _data_notes_hint(got: int, limit: int) -> str:
    """Retry text for an answer with too many data notes: say what to do, never truncate."""
    return (
        f"too many data notes: {got}, at most {limit} allowed. "
        f"Merge related notes into one or drop the least important until there are {limit} or fewer"
    )


# Shared by every AI lens (appended to its system prompt); templates must not restate it.
CITE_RULE = (
    "Citations: each piece of evidence has a heading `### [id]`. Cite the id inside the brackets, "
    "without the brackets (e.g. growth_rate, not [growth_rate]). Only ids of the headings shown can "
    "be cited, exactly as shown: a heading shown as `input.field` is its own id and may be cited, "
    "but never add a field or column suffix to a heading that does not show one. A line "
    "`Cite a column as x.<column>: ...` under a table heading lists the column ids that may also be cited. "
    "A heading's id covers everything shown under it. Every claim needs at least one citation. "
    "Each claim's direction is +1 (supports a higher stance) or -1 (supports a lower one), never 0: "
    "a neutral fact is left out, not claimed with direction 0."
)
# Shared by every AI lens (appended after CITE_RULE); domain-neutral, templates must not restate it.
DATA_LIMIT_RULE = (
    "Data limits: short or stale history, missing fields, or a currency or period mismatch between "
    "inputs are not evidence about the candidate. They lower your conviction and never move the "
    "stance. State them as short plain sentences in `data_notes` (no citations); they are never a claim."
)
# Domain-neutral regexes (case-insensitive, searched in a claim's text) for claims that only state a
# data limit. Narrow on purpose: a fact about the company ("revenue fell in each of the last four
# years") must pass. A lens extends the list through `AINode.data_limit_patterns`.
DATA_LIMIT_PATTERNS: tuple[str, ...] = (
    r"\b(?:only|just)\s+(?:\w+\s+){1,3}?(?:periods?|data points|observations)\b",  # only four annual periods
    r"\b(?:only|just)\s+(?:\w+\s+){1,2}?(?:years?|quarters?)\s+of\s+(?:data|history)\b",
    r"\b(?:of|against|versus|vs\.?)\s+\w+\s+(?:desired|wanted|requested)\b",  # 4 of 8 desired
    r"\b(?:short|limited|thin|shallow|insufficient|sparse)\s+(?:(?:price|financial|data|fundamentals?)\s+)?data\b",
    r"\b(?:short|limited|thin|shallow|insufficient|sparse)\s+(?:price|financial|data|fundamentals?)\s+history\b",
    r"\b(?:price|financial|data|fundamentals?)\s+(?:history|data)\s+(?:is|are)\s+(?:short|limited|thin|sparse|insufficient)\b",
    r"\bdates?\s+(?:is|are)\s+(?:after|before|later than|earlier than)\b",  # price date after fundamentals
    r"\b(?:post-?dates?|pre-?dates?|predates?)\s+the\s+(?:latest|last|most recent)\b",
    r"\b(?:stale|out[- ]of[- ]date|outdated)\s+(?:\w+\s+)?(?:data|prices?|fundamentals?|inputs?|figures|numbers|filings?)\b",
    r"\b(?:data|prices?|fundamentals?|inputs?|figures|filings?)\s+(?:is|are)\s+(?:stale|out[- ]of[- ]date|outdated)\b",
    r"\b(?:null|nan|n/a)\b",
    r"\b(?:data|values?|fields?|inputs?|periods?|figures|fundamentals?|prices?|[A-Za-z_]*(?:roic|cover|debt|earnings|revenue|income|margin|equity|capex))\s+(?:is|are|was|were)\s+(?:missing|unavailable|not available|absent)\b",
    r"\b(?:missing|unavailable|absent)\s+(?:value|values|data|inputs?|fields?)\b",
    r"\b(?:currency|period)\s+mismatch\b",
)


def data_limit_hit(text: str, patterns: Sequence[str] = DATA_LIMIT_PATTERNS) -> str | None:
    """The first of `patterns` found in `text` (case-insensitive), else None."""
    return next((p for p in patterns if re.search(p, text, re.IGNORECASE)), None)


class AICallFailed(UnexpectedModelBehavior, FailureMeta):
    """A guard-railed call that exhausted its retries or a usage limit.

    `meta` (copied to the failed node's `NodeResult.meta`, see design/core/ai-nodes.md, AI nodes)
    has the success extras of `call_structured`: model, model_settings, attempts, rejections,
    input_tokens, output_tokens, plus `reason` ("retries_exhausted" or "usage_limit").
    """

    def __init__(self, message: str, meta: dict[str, Any]) -> None:
        UnexpectedModelBehavior.__init__(self, message)
        self.meta = meta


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
    `RetryPromptPart`. See design/core/ai-nodes.md, AI nodes.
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
    adds the suffixes. See documentation/design/core/ai-nodes.md, AI nodes (prompt dump).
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
    images: Sequence[tuple[bytes, str]] = (),
) -> tuple[Any, dict[str, Any]]:
    """One guard-railed structured model call, shared by `AINode` and the dossier reviewer.

    Builds the agent from the named profile (output mode, retries, settings, usage limits),
    runs `validate` as the output validator (it raises `ModelRetry` to ask the model again) and
    returns the validated output plus provenance fields (model, settings, attempts, rejections, tokens).
    Callers add their own `prompt_hash` and `variant`. Exhausted retries or a usage
    limit raise `AICallFailed` (an `UnexpectedModelBehavior`) naming the last rejection and carrying
    attempts, rejections and token usage in `meta`; there is no fallback.
    See documentation/design/core/ai-nodes.md, AI nodes (guard rails).

    `dump` (a file stem, see `prompt_dump_stem`) writes the exact system prompt, user message and
    output JSON schema before the call (`.system.md`, `.user.md`, `.schema.json`), and the
    validated answer after it (`.output.json`). A debug aid only: it changes no output or cache key.

    `images` are (bytes, media type) pairs sent after the text message as pydantic-ai `BinaryContent`,
    for a model that reads screenshots (design/core/ai-nodes.md, Image input). Generic: the caller's
    system prompt and validator decide what the images mean.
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
    with capture_run_messages() as messages:
        try:
            prompt: str | list[str | BinaryContent] = (
                [user_message, *(BinaryContent(data=data, media_type=media) for data, media in images)]
                if images
                else user_message
            )
            result = await agent.run(
                prompt,
                usage_limits=profile.usage_limits.to_limits() if profile.usage_limits else None,
            )
        except (UnexpectedModelBehavior, UsageLimitExceeded) as exc:
            if isinstance(exc, UnexpectedModelBehavior):
                reason, text = "retries_exhausted", exc.message
                if exc.__cause__ is not None:
                    # Keep the last rejection (e.g. the unknown citation ids) in the node's error.
                    text = f"{text}; last rejection: {exc.__cause__}"
            else:
                reason, text = "usage_limit", str(exc)
            responses = [m for m in messages if isinstance(m, ModelResponse)]
            meta = {
                "model": describe_model(model),
                "model_settings": profile.settings,
                "attempts": len(responses),
                "rejections": rejections_from(messages),
                "input_tokens": sum(r.usage.input_tokens for r in responses),
                "output_tokens": sum(r.usage.output_tokens for r in responses),
                "reason": reason,
            }
            raise AICallFailed(text, meta) from exc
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
    prefix `p` is valid (a field or column suffix added to a heading id); `p.<name>_rank` where the
    bare `<name>_rank` is itself citable (a rank id given an invented heading prefix).
    """
    if cite.startswith("[") and cite.endswith("]") and cite[1:-1] in citables:
        return f"cite '{cite[1:-1]}', without brackets"
    tail = cite.rsplit(".", 1)[-1]
    if "." in cite and tail.endswith("_rank") and tail in citables:
        return f"cite '{tail}' (a rank id stands alone, no heading prefix)"
    prefix = cite
    while "." in prefix:
        prefix = prefix.rsplit(".", 1)[0]
        if prefix in citables:
            children = sorted(c for c in citables if c.startswith(f"{prefix}."))
            if children:
                return f"cite '{prefix}' or one of its columns/fields: {', '.join(children)}"
            return f"cite '{prefix}' (an id covers everything under its heading; no suffix)"
    return None


def _cite_hints(unknown: list[str], citables: frozenset[str]) -> str:
    """Hint text appended to the unknown-ids retry message ("" when no id has a clear fix).

    The ids stay rejected (ids match exactly); a hint only tells the model what to change.
    """
    hints = [h for c in unknown if (h := _cite_hint(c, citables))]
    return f". Hint: {'; '.join(hints)}" if hints else ""


def guard_rail(
    out: AIAssessmentOut,
    citables: frozenset[str],
    flag_codes: frozenset[str] | None,
    data_limit_patterns: Sequence[str] = DATA_LIMIT_PATTERNS,
    computed_number_patterns: Sequence[str] = (),
    computed_flag_codes: frozenset[str] = frozenset(),
) -> AIAssessmentOut:
    """Check a model answer, raising `ModelRetry` with a precise message when it is unusable.

    Citation ids match exactly: never case-folded or trimmed. A claim whose text matches a
    data-limit pattern is rejected with a request to move it to `data_notes`; it is never
    edited or dropped silently. A claim matching `computed_number_patterns` (a lens's regexes for
    numbers the model worked out itself rather than quoted) is rejected with its own message. The framework-owned `thin_history` flag is always rejected, and so is any of the lens's `computed_flag_codes` (flags its code raises).
    See design/core/ai-nodes.md, AI nodes (guard rails).
    """
    cites = [c for claim in out.claims for c in claim.cites] + [
        c for flag in out.flags for c in flag.cites
    ]
    unknown = sorted({c for c in cites if c not in citables})
    if unknown:
        raise ModelRetry(
            f"Unknown citation ids: {unknown}. Valid ids: {sorted(citables)}{_cite_hints(unknown, citables)}"
        )
    for claim in out.claims:
        if data_limit_hit(claim.text, data_limit_patterns) is not None:
            raise ModelRetry(
                f"Claim states a data limit, not a fact about the candidate: {claim.text!r}. "
                "Move it to `data_notes` (no citations) or drop it; claims are only for evidence."
            )
        if data_limit_hit(claim.text, computed_number_patterns) is not None:
            raise ModelRetry(
                f"Claim states a number you computed: {claim.text!r}. "
                "Allowed: quote the cited field's value exactly (e.g. `<field>` 12.8), or drop the number."
            )
    computed = sorted({f.code for f in out.flags if f.code == THIN_HISTORY or f.code in computed_flag_codes})
    if computed:
        raise ModelRetry(f"Flag codes {computed} are computed by the framework; do not emit them.")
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
    `flag_codes` (the closed list of flag codes the model may raise, if any) and
    `computed_flag_codes` with `computed_flags` (flags the lens's code raises from its inputs, which
    the model may not emit; design/core/ai-nodes.md, Computed flags). The model and
    settings come from the model profile named by `profile`, looked up in
    `ctx.services["profiles"]` (default: a plain `ProfileRegistry()`).

    `glossary` names the domain's glossary directory. The lens's data dictionary (the prompt
    note of every entry covering a field it sees, plus `glossary_concepts`) is derived from its
    inputs' output contracts in `bind_upstream`, which `build_plan` calls; a field without an
    entry fails the plan. The block is appended to the system prompt, after the template.
    `use_glossary=False` omits it (ablation only). See design/core/glossary-units.md, Glossary.

    `max_claims` and `max_claim_chars` bound what the model writes (output tokens cost money);
    they go into the output schema and the system prompt. See design/core/ai-nodes.md, Model profiles.
    """

    prompt: ClassVar[Path]
    variants: ClassVar[dict[str, Path]] = {}
    flag_codes: ClassVar[frozenset[str] | None] = None
    # Flag codes raised deterministically by `computed_flags`; the guard rail rejects them from the model.
    computed_flag_codes: ClassVar[frozenset[str]] = frozenset()
    # Regexes for claims that only state a data limit (guard rail); a lens may extend the defaults.
    data_limit_patterns: ClassVar[tuple[str, ...]] = DATA_LIMIT_PATTERNS
    # Regexes for claims that state a number the model computed rather than quoted (guard rail); none by default.
    computed_number_patterns: ClassVar[tuple[str, ...]] = ()
    glossary: ClassVar[Path | None] = None  # glossary directory; loaded in bind_upstream, never at import
    glossary_concepts: ClassVar[frozenset[str]] = frozenset()  # extra ids for non-field concepts the prompt uses
    resource = "llm"

    profile: str = "dev"  # model profile name; see llm.py
    variant: str = "default"  # "default" (the `prompt`) or a key of `variants`; else rejected
    max_claims: int = Field(default=5, ge=1)  # most claims the answer may carry (output schema + prompt)
    max_claim_chars: int = Field(default=300, ge=1)  # longest claim text, in characters (schema + prompt)
    max_data_notes: int = Field(default=3, ge=0)  # most data notes the answer may carry (schema)
    samples: int = Field(default=1, ge=1)  # independent guarded runs per verdict; see design/core/ai-nodes.md, Repeated sampling
    use_glossary: bool = True  # include the data dictionary in the prompt; False is for ablation only

    _bound: bool = PrivateAttr(default=False)
    _dictionary: str = PrivateAttr(default="")  # the rendered block, "" when there are no terms
    _terms: list[str] = PrivateAttr(default_factory=list)  # ids in the block, sorted

    @model_validator(mode="after")
    def _check_computed_flag_codes(self) -> Self:
        """Reject a computed flag code the model may also raise: one code has one owner."""
        overlap = (type(self).flag_codes or frozenset()) & type(self).computed_flag_codes
        if overlap:
            raise ValueError(f"flag codes {sorted(overlap)} are both model and computed codes")
        return self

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
        """Derive the data dictionary from the inputs' output contracts (design/core/glossary-units.md, Glossary).

        Loads the glossary, resolves every field of every input (required and optional) to an
        entry and raises `GlossaryError` naming this lens, the input and the field when one has
        none; unknown `glossary_concepts` raise too. Runs even when `use_glossary` is off, so
        coverage is still checked; the block depends on classes only, never on values.
        """
        super().bind_upstream(outputs)
        self._bound = True
        if self.glossary is None:
            return
        self._dictionary, self._terms = bind_dictionary(
            self.name, self.glossary, outputs, self.glossary_concepts
        )

    def _check_bound(self) -> None:
        """An AI node with a glossary must have been through `build_plan`, else its prompt is incomplete."""
        if self.glossary is not None and not self._bound:
            raise GlossaryError(f"{self.name}: glossary not bound; build the node through build_plan")

    def _prompt_hash(self) -> str:
        """Hash of the rendered system prompt, so an edit to a used glossary entry changes it."""
        return content_hash(self._system_prompt())

    def memo_salt(self, services: Mapping[str, Any]) -> str:
        """Profile fingerprint, rendered-prompt hash and the units fingerprint; design/core/nodes.md, Memoization."""
        registry = _registry(services)
        limits = {
            name: self._history_limit(services, req)
            for name, req in sorted(self.depth.items())
            if req.source_dataset is not None
        }  # the depth note, hence the prompt, names a declared limit
        return content_hash(
            [
                registry.fingerprint(self.profile),
                self._prompt_hash(),
                super().memo_salt(services),
                limits,
                list(self.data_limit_patterns),
                list(self.computed_number_patterns),
                self.max_data_notes,
            ]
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
        prompt = template.render(lens=self.lens_name, flag_codes=codes, max_claims=self.max_claims)
        prompt = (
            f"{prompt.rstrip()}\n\n{CITE_RULE}\n\n{DATA_LIMIT_RULE}\n\nAnswer limits: at most {self.max_claims} claims, each claim text "
            f"at most {self.max_claim_chars} characters, at most "
            f"{self.max_data_notes} data notes."
        )
        if self.use_glossary and self._dictionary:
            prompt = f"{prompt.rstrip()}\n\n{self._dictionary}"
        return prompt

    def _depth_notes(self, inputs: Mapping[str, Any], services: Mapping[str, Any]) -> dict[str, str]:
        """Per input, "<name>: N of M desired items" plus the provider's declared limit if any.

        When N >= M the desired depth is met, so the note just says "<name>: N items". When N < M but
        N has reached the provider's declared limit, the note says it is the most the source supplies
        and not a shortfall (as `_depth_flags` does), so the model is not told to lower conviction for
        a known provider maximum. See design/core/ai-nodes.md, Input depth.
        """
        def note(name: str, req: DepthRequirement) -> str:
            if len(inputs[name]) >= req.desired:
                return f"{name}: {len(inputs[name])} items"
            limit = self._history_limit(services, req)
            if limit is not None and len(inputs[name]) >= limit:
                return (
                    f"{name}: {len(inputs[name])} items, the most the data source supplies "
                    f"({req.desired} desired); not a shortfall"
                )
            text = f"{name}: {len(inputs[name])} of {req.desired} desired items"
            return text if limit is None else f"{text}; the data source supplies at most {limit}"

        return {
            name: note(name, req)
            for name, req in self.depth.items()
            if name in inputs
            and not isinstance(inputs[name], Absent)
            and hasattr(inputs[name], "__len__")
        }

    def render_inputs(self, inputs: Mapping[str, Any], depth_notes: Mapping[str, str]) -> str:
        """The user message: the lens's inputs as citable evidence.

        Default: `render_context` with the bound units and frame indexes. A lens overrides it to
        lay some inputs out differently (e.g. a table); it must keep every citable id citable and
        mark unavailable inputs, since the guard rail validates against `citable_ids`, not this
        text. See design/core/ai-nodes.md, Context assembly.
        """
        return render_context(
            inputs, depth_notes, units=self._units, frame_index=self._frame_index
        )

    async def assess(  # type: ignore[override]
        self, ctx: NodeContext, citables: frozenset[str], **inputs: Any
    ) -> LensAssessment:
        """One sampled model run, guard-railed; exhausted retries propagate and fail the node."""
        registry = _registry(ctx.services)
        usable = citables - unavailable_inputs(inputs)
        user_message = self.render_inputs(inputs, self._depth_notes(inputs, ctx.services))
        dump = prompt_dump_stem(ctx.services, self.name, ctx.candidate)
        assessment = await self._sample_many(registry, usable, user_message, dump)
        return assessment.model_copy(
            update={
                "flags": [*assessment.flags, *self._depth_flags(inputs, ctx.services), *self.computed_flags(inputs)]
            }
        )

    def computed_flags(self, inputs: Mapping[str, Any]) -> list[Flag]:
        """Flags this lens raises in code from its inputs (codes in `computed_flag_codes`); none by default.

        Appended to every ok or abstained model answer, like `thin_history`. Use it for a flag whose
        trigger is a fixed threshold on an input field, so the model cannot miss or invent it.
        See design/core/ai-nodes.md, Computed flags.
        """
        return []

    def _depth_flags(self, inputs: Mapping[str, Any], services: Mapping[str, Any]) -> list[Flag]:
        """Framework `thin_history` flags: an input with a `DepthRequirement` shallower than it could be.

        Fires when the input has fewer items than `desired` and also fewer than the provider's
        declared history limit (`history_limit`); with no declared limit, fewer than `desired`.
        So depth the provider cannot supply raises no flag. Severity is `warn` at or below the
        requirement's `minimum`, else `info`. Coverage is unchanged. See design/core/ai-nodes.md, AI nodes.
        """
        flags: list[Flag] = []
        for name, req in self.depth.items():
            value = inputs.get(name)
            if value is None or isinstance(value, Absent) or not hasattr(value, "__len__"):
                continue
            size = len(value)
            limit = self._history_limit(services, req)
            if size < req.desired and (limit is None or size < limit):
                flags.append(
                    Flag(
                        severity="warn" if size <= req.minimum else "info",
                        code=THIN_HISTORY,
                        text=f"{name}: {size} of {req.desired} desired items",
                    )
                )
        return flags

    async def _sample_many(
        self,
        registry: ProfileRegistry,
        citables: frozenset[str],
        user_message: str,
        dump: Path | None = None,
    ) -> LensAssessment:
        """`samples` independent guarded runs, combined; one run is exactly `_sample`.

        The runs go out concurrently. Each must pass the guard rail on its own (a run that
        exhausts its retries fails the node). See design/core/ai-nodes.md, Repeated sampling.
        """
        if self.samples == 1:
            return await self._sample(registry, citables, user_message, dump)
        runs = await asyncio.gather(
            *(
                # Only the first run writes the prompt dump: the prompt is identical across samples.
                self._sample(registry, citables, user_message, dump if i == 0 else None)
                for i in range(self.samples)
            )
        )
        return combine_samples(runs)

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
            output_type=assessment_schema(self.max_claims, self.max_claim_chars, self.max_data_notes),
            system_prompt=self._system_prompt(),
            user_message=user_message,
            validate=lambda out: guard_rail(
                out,
                citables,
                self.flag_codes,
                self.data_limit_patterns,
                self.computed_number_patterns,
                self.computed_flag_codes,
            ),
            dump=dump,
        )
        return LensAssessment(
            status=out.status,
            stance=out.stance,
            conviction=out.conviction,
            claims=out.claims,
            flags=out.flags,
            data_notes=out.data_notes,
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


def combine_samples(runs: Sequence[LensAssessment]) -> LensAssessment:
    """Fold several sampled assessments of one lens into one (design/core/ai-nodes.md, Repeated sampling).

    If more than half the runs abstained the result is abstained (first abstain reason). Otherwise,
    over the ok runs: `stance` is the mode (a tie goes to the tied value nearest the median of
    the ok stances, then the lower one), `stance_mean` the mean, `stance_spread` the population
    standard deviation, and provenance `stance_samples` lists every ok stance in order. Claims,
    flags, data notes and conviction come from the first run whose stance is the mode. Tokens and
    attempts are summed over all runs, rejections concatenated.
    """
    ok = [r for r in runs if r.status == "ok"]
    first = runs[0].provenance_extra
    extra = {
        **first,
        "attempts": sum(r.provenance_extra["attempts"] for r in runs),
        "input_tokens": sum(r.provenance_extra["input_tokens"] for r in runs),
        "output_tokens": sum(r.provenance_extra["output_tokens"] for r in runs),
        "rejections": [x for r in runs for x in r.provenance_extra["rejections"]],
    }
    if (len(runs) - len(ok)) * 2 > len(runs):
        abstained = next(r for r in runs if r.status == "abstained")
        return abstained.model_copy(update={"provenance_extra": extra})
    stances = [r.stance for r in ok if r.stance is not None]
    counts = Counter(stances)
    top = max(counts.values())
    median = statistics.median(stances)
    mode = min((s for s, n in counts.items() if n == top), key=lambda s: (abs(s - median), s))
    chosen = next(r for r in ok if r.stance == mode)
    return chosen.model_copy(
        update={
            "stance_mean": statistics.fmean(stances),
            "stance_spread": statistics.pstdev(stances),
            "provenance_extra": {**extra, "stance_samples": stances},
        }
    )


def _registry(services: Mapping[str, Any]) -> ProfileRegistry:
    """The injected `ProfileRegistry`, else the defaults."""
    return services.get("profiles") or ProfileRegistry()

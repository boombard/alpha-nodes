"""Post-panel dossier reviewer: a guard-railed narrative read of a finished dossier.

See documentation/design/core/review.md, Assessment brief and post-panel review. The reviewer is a
separate tier from the panel: it reads the dossier (and the brief, which lenses never see),
produces a `DossierReview` with no stance and no score, and its output never feeds the
aggregator, so it can flag or demote a candidate but never promote one.
"""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, ClassVar

from pydantic import BaseModel, PrivateAttr
from pydantic_ai import ModelRetry

from .ai import _JINJA, _registry, call_structured, prompt_dump_stem
from .citations import citable_ids
from .context import render_context, unavailable_inputs
from .glossary import GlossaryError, bind_dictionary, contract_model, model_fields
from .hashing import content_hash
from .node import Node, NodeContext
from .units import Unit, frame_index_of, unit_of
from .verdict import AssessmentBrief, Dossier, DossierReview, Flag, Provenance, ReviewPoint

# Appended to every reviewer system prompt; templates must not restate it. The review-side
# counterpart of `ai.CITE_RULE` (see documentation/design/core/review.md, Assessment brief).
REVIEW_CITE_RULE = (
    "Citations: each piece of evidence has a heading `### [id]`. Cite the id inside the brackets, "
    "without the brackets (e.g. verdict.growth, not [verdict.growth]). The ids have three forms: "
    "`verdict.<lens>`, `verdict.<lens>.claim[<i>]` (the brackets around the claim index are part "
    "of the id, so keep them) and `flag.<lens>.<code>`; evidence ids add `<input>.<field>`. Copy "
    "an id exactly as listed in the context and never invent or extend one, for example by "
    "adding a sub-id or a `.field` suffix. "
    "Every point and flag needs at least one citation. When the context also has input "
    "blocks (headings like `### [<input>.<field>]`), cite those ids the same way, exactly as "
    "listed; an input marked NOT AVAILABLE cannot be cited."
)


class ReviewOut(BaseModel):
    """The LLM-facing answer schema of the reviewer: a `DossierReview` minus provenance."""

    summary: str
    fit: list[ReviewPoint] = []
    gaps: list[ReviewPoint] = []
    flags: list[Flag] = []


def review_citables(dossier: Dossier, evidence: Mapping[str, Any] | None = None) -> frozenset[str]:
    """Ids a review may cite: dossier ids plus the ids of its available `evidence` inputs.

    Dossier ids: `verdict.<lens>`, `verdict.<lens>.claim[<i>]`, `flag.<lens>.<code>` (failed and
    abstained verdicts are citable too; their error explains the gap). Evidence ids are those
    of `citable_ids` (`<input>.<field>`, as for lenses); unavailable inputs are not citable.
    """
    available = {n: v for n, v in (evidence or {}).items() if n not in unavailable_inputs(evidence or {})}
    ids: set[str] = set(citable_ids(available))
    for verdict in dossier.verdicts:
        ids.add(f"verdict.{verdict.lens}")
        ids.update(f"verdict.{verdict.lens}.claim[{i}]" for i in range(len(verdict.claims)))
        ids.update(f"flag.{verdict.lens}.{flag.code}" for flag in verdict.flags)
    return frozenset(ids)


def _block(cid: str, body: dict[str, Any]) -> str:
    return f"### [{cid}]\n{json.dumps(body, default=str)}"


def render_review_context(
    dossier: Dossier,
    *,
    show_stances: bool = True,
    evidence: Mapping[str, Any] | None = None,
    units: Mapping[str, Unit] | None = None,
    frame_index: Mapping[str, str] | None = None,
) -> str:
    """Render the dossier as the reviewer's user message, one `### [<id>]` block per citable id.

    With `show_stances=False` every stance-derived value (stance, stance_mean, direction,
    overall_stance, agreement) is omitted, leaving claims, flags, coverage and status: the
    anchoring guard from design/core/review.md, for a fit judgement that should not echo the lenses.

    `evidence` (input name -> value) is appended after the dossier through the lens renderer
    (`render_context`, with `units` and `frame_index`), so its blocks look exactly as a lens sees them.
    """
    overall: dict[str, Any] = {
        "candidate": dossier.candidate.id,
        "confidence": dossier.confidence,
        "coverage": dossier.coverage,
    }
    if show_stances:
        overall |= {
            "overall_stance": dossier.overall_stance,
            "direction": dossier.direction,
            "agreement": dossier.agreement,
        }
    blocks = ["### Dossier\n" + json.dumps(overall, default=str)]
    for verdict in dossier.verdicts:
        body: dict[str, Any] = {
            "status": verdict.status,
            "coverage": verdict.coverage,
            "error": verdict.error,
        }
        if show_stances:
            body |= {
                "stance": verdict.stance,
                "stance_mean": verdict.stance_mean,
                "conviction": verdict.conviction,
            }
        blocks.append(_block(f"verdict.{verdict.lens}", body))
        for i, claim in enumerate(verdict.claims):
            effect = "supports" if claim.direction == 1 else "undermines"
            blocks.append(
                _block(f"verdict.{verdict.lens}.claim[{i}]", {"text": claim.text, "effect": effect})
            )
        for flag in verdict.flags:
            blocks.append(
                _block(
                    f"flag.{verdict.lens}.{flag.code}",
                    {"severity": flag.severity, "text": flag.text},
                )
            )
    if evidence:
        blocks.append(render_context(evidence, units=units, frame_index=frame_index))
    return "\n\n".join(blocks)


class DossierReviewer(Node):
    """Reads a finished dossier against the brief and returns a cited `DossierReview`.

    Not a lens and never in a panel: `panel_registry` registers the class named by
    `Panel.reviewer` as node `review`, fed by the panel's aggregator. Subclasses set `prompt`
    (a Jinja2 template rendered with `brief` and `flag_codes` as the static system prompt).
    The brief is a node param, so it is part of the memo key and a new brief reruns only the
    review. Guard rails (`ModelRetry`): unknown cites, flag codes outside `flag_codes`,
    priorities outside the brief's, and `fit` points when there is no brief.

    Context inputs (the "evidence" mechanism): `Panel.reviewer_evidence` / `ReviewRule.evidence` name
    nodes that `panel_registry` wires as optional inputs (kwargs named after the nodes). They carry
    run-level context for the reviewer, such as a signal shared by all candidates, not raw candidate data (a domain may
    configure none). Their fields are citable as
    `<input>.<field>`, rendered with units like a lens's inputs, and described by the data
    dictionary when the reviewer sets `glossary`. They are node inputs, so their hashes are in
    the memo key. A failed input node shows as NOT AVAILABLE and is not citable.
    """

    name: ClassVar[str] = "review"
    output = DossierReview
    consumes_verdicts: ClassVar[bool] = True
    resource = "llm"
    inputs: ClassVar[dict[str, str]] = {"dossier": "dossier"}
    prompt: ClassVar[Path]
    flag_codes: ClassVar[frozenset[str]] = frozenset(
        {"brief_conflict", "evidence_gap", "lens_disagreement"}
    )  # only brief_conflict rejects in shipped configs; see design/core/review.md
    glossary: ClassVar[Path | None] = None  # glossary directory for the evidence fields; see design/core/glossary-units.md, Glossary

    brief: AssessmentBrief | None = None
    profile: str = "dev"  # model profile name; see llm.py
    show_stances: bool = True  # False: hide stances from the model (anchoring guard)

    _bound: bool = PrivateAttr(default=False)
    _dictionary: str = PrivateAttr(default="")  # data dictionary of the evidence fields, "" if none
    _units: dict[str, Unit] = PrivateAttr(default_factory=dict)  # "input.field" -> unit of evidence fields
    _frame_index: dict[str, str] = PrivateAttr(default_factory=dict)  # evidence frame input -> index column

    def bind_upstream(self, outputs: Mapping[str, Any]) -> None:
        """Bind the evidence inputs' units, frame indexes and glossary dictionary (the dossier is skipped).

        Mirrors `LensNode`/`AINode` binding for the evidence only; with a `glossary`, an
        evidence field without an entry raises `GlossaryError`. See design/core/glossary-units.md, Glossary and Units.
        """
        super().bind_upstream(outputs)
        evidence = {n: o for n, o in outputs.items() if n not in self.inputs}
        for input_name, output in evidence.items():
            model = contract_model(output)
            if model is None:
                continue
            if (index := frame_index_of(model)) is not None:
                self._frame_index[input_name] = index
            for field in model_fields(model):
                if (unit := unit_of(model, field)) is not None:
                    self._units[f"{input_name}.{field}"] = unit
        self._bound = True
        if self.glossary is not None:
            self._dictionary, _ = bind_dictionary(self.name, self.glossary, evidence)

    def _prompt_hash(self) -> str:
        return content_hash([self.prompt.read_text(), self._dictionary])

    def memo_salt(self, services: Mapping[str, Any]) -> str:
        """Profile fingerprint, prompt and dictionary hash, and the evidence unit map; design/core/nodes.md, Memoization."""
        presentation = [
            {p: u.model_dump() for p, u in sorted(self._units.items())},
            sorted(self._frame_index.items()),
        ]
        return content_hash([_registry(services).fingerprint(self.profile), self._prompt_hash(), presentation])

    def _system_prompt(self) -> str:
        """The rendered template, the cite rule, then the evidence data dictionary if any."""
        if self.glossary is not None and not self._bound:
            raise GlossaryError(f"{self.name}: glossary not bound; build the node through build_plan")
        template = _JINJA.from_string(self.prompt.read_text())
        prompt = template.render(brief=self.brief, flag_codes=sorted(self.flag_codes))
        prompt = f"{prompt.rstrip()}\n\n{REVIEW_CITE_RULE}"
        return f"{prompt}\n\n{self._dictionary}" if self._dictionary else prompt

    def _guard_rail(self, out: ReviewOut, citables: frozenset[str]) -> ReviewOut:
        """Raise `ModelRetry` with a precise message when the answer is unusable."""
        points = [*out.fit, *out.gaps]
        cites = [c for p in points for c in p.cites] + [c for f in out.flags for c in f.cites]
        unknown = sorted({c for c in cites if c not in citables})
        if unknown:
            raise ModelRetry(f"Unknown citation ids: {unknown}. Valid ids: {sorted(citables)}")
        bad_codes = sorted({f.code for f in out.flags if f.code not in self.flag_codes})
        if bad_codes:
            raise ModelRetry(
                f"Unknown flag codes: {bad_codes}. Valid codes: {sorted(self.flag_codes)}"
            )
        if self.brief is None and out.fit:
            raise ModelRetry("There is no brief, so `fit` must be empty.")
        allowed = self.brief.priorities if self.brief else []
        bad_priorities = sorted({p.priority for p in points if p.priority and p.priority not in allowed})
        if bad_priorities:
            raise ModelRetry(f"Unknown priority: {bad_priorities}. Valid priorities: {allowed}")
        return out

    async def run(  # type: ignore[override]
        self, ctx: NodeContext, dossier: Dossier, **evidence: Any
    ) -> DossierReview:
        """One guard-railed model call; exhausted retries fail the node (no fallback)."""
        citables = review_citables(dossier, evidence)
        out, extra = await call_structured(
            registry=_registry(ctx.services),
            profile_name=self.profile,
            output_type=ReviewOut,
            system_prompt=self._system_prompt(),
            user_message=render_review_context(
                dossier,
                show_stances=self.show_stances,
                evidence=evidence,
                units=self._units,
                frame_index=self._frame_index,
            ),
            validate=lambda o: self._guard_rail(o, citables),
            dump=prompt_dump_stem(ctx.services, self.name, ctx.candidate),
        )
        return DossierReview(
            summary=out.summary,
            fit=out.fit,
            gaps=out.gaps,
            flags=out.flags,
            provenance=Provenance(
                lens_version=self.code_version(),
                input_hashes=ctx.input_hashes,
                prompt_hash=self._prompt_hash(),
                **extra,
            ),
        )

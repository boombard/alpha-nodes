# Glossary and units

The glossary is the single home of per-term definitions and the always-on data dictionary in AI prompts. Units are declared once per field and formatted by one function.

## Glossary (user decisions: mechanism; then always on for AI nodes)

A domain ships a **glossary**: a directory of Markdown files, one per term, each with YAML
frontmatter. It is the single home of per-term definitions, and it has two readers:

- **Humans**: what a term means, how we compute it, why it matters, where it misleads.
- **AI nodes (always)**: the *data dictionary* of the lens's evidence. Almost every number we
  hand a model is our own version of a metric (its window, basis, sign, units and fallbacks),
  which no model knows from training. So a definition is part of the evidence, not optional
  coaching for weaker models: every field that reaches an AI lens must have an entry, and the
  lens's system prompt carries each entry's short prompt note. The note is interpretive only;
  the model never computes ([ai-nodes.md](ai-nodes.md)).

Design docs keep policy (why a convention was chosen) and link to entries; kernel and field
docstrings point to their entry. Prompt templates keep instructions (what to weigh, how to
judge) and refer to fields by name; what a field *means* lives only in its entry.

### Entry file

`<id>.md` (the file stem is the id, kebab-case):

```yaml
---
id: fcf                       # = file stem
name: Free cash flow
abbreviations: [FCF]
aliases: [free cash flow to equity (loosely)]
kind: money                   # free text, domain-defined (money, ratio, growth, count, date, ...)
fields: [CashGenerationResult.fcf]     # claims: "Model.field" or "Model"; see Claims
implemented_by: [alpha_nodes.nodes.fundamental_calcs._fcf]   # dotted paths; must import
related: [owner-earnings, fcf-conversion]                    # other ids; must exist
status: draft                 # draft (written from model knowledge) | verified (researched)
sources: []                   # required non-empty when status is verified
---
```

Frontmatter also carries `summary` (one human sentence, at most 30 words: the tooltip text) and
`category` (navigation group, domain-defined, e.g. profitability, leverage, valuation, price).

Body sections, in this order (`##` headings; required unless marked optional). Each heading maps
to a fixed section key, which is what code and the browser use; the heading text is display only:
Definition (`definition`) · How we calculate it (`calculation`) · Why it matters (`relevance`) ·
Shortcomings and pitfalls (`shortcomings`) · Provider notes (`provider_notes`, optional) ·
Similar terms (`similar`) · Sources (`sources`, optional while draft) · Prompt note (`prompt_note`).

The **Prompt note** (at most 60 words) says what the number is *in our data*: basis, window,
sign and fallbacks (not units: values arrive formatted with their unit, see Units), plus at most one
interpretive caution. A verbal definition is fine; a formula to apply is not (no `$` math;
a domain's tests may be stricter, e.g. no `=`).

### Claims

**Claims (fields to entries):**

- An entry's `fields` lists claims. `Model.field` claims one field; `Model` claims every field of
  that model, and is meant for window and metadata models (a price window, a listing profile).
  Never use a whole-model claim on a model with metric fields: a new metric field would be
  covered silently. `Model` is the class `__name__` of a pydantic model or a pandera
  `DataFrameModel` (frame columns are its fields).
- A field resolves by walking its output model's MRO from the model itself up: at the first
  class that declares the field (in its own annotations, not by inheritance), the claim
  `Class.field`, else `Class`, wins; if neither, the next class up. So a field inherited from a
  window base is claimed once, on the base; a subclass claim on an inherited field never
  matches and `unresolved_claims` reports it as stale.
- No claim appears twice (validated on load). `Glossary.term_for(model, field) -> str | None`
  is the resolver. `Glossary.unresolved_claims(models) -> list[str]` lists the claims that name
  no class or field among `models`; a domain test passes every node `output` of its registry
  and asserts `[]`, so a renamed or removed field can't leave a stale claim behind.

### Browser-ready format

So a glossary page and run-view links can be added without reformatting entries:
- Bodies are CommonMark only: no raw HTML (inside code spans it is fine), no templating, no
  images for now.
- Formulas use KaTeX-compatible math: inline `$...$`, display `$$...$$` (readable as plain text in
  an editor; rendered in the browser). Delimiters must balance (validated). A literal dollar sign is written `\$`.
- Links between entries are relative Markdown links, `[owner earnings](owner-earnings.md)`: they
  work in editors and on GitHub, and the browser rewrites `*.md` to its own route. Every link must
  resolve to an entry (validated).
- `Glossary.export() -> GlossaryExport` is the contract for the browser, the same pattern as
  RunView: a pydantic model (`schema_version`, `content_hash`, entries with sections as Markdown
  strings keyed by section key), serialised to `glossary.json`; its TS types are generated like
  RunView's. Field linking uses `Glossary.term_for` on each cited output's model.
- The browser view lives in the finance app (`alpha-nodes-ui`; [../frontend.md](../frontend.md), Views
  (Glossary)): a Glossary page, term links and tooltips on labelled metrics and cited fields, and
  per-campaign and per-run snapshots (stored as a blob plus a sidecar by the web server, not
  embedded in `run.json`), so an old report shows the definitions as they were when it ran.

### Data dictionary in AI prompts

**Data dictionary in AI prompts (lensgraph, domain-free):**

- An `AINode` names its glossary directory: `glossary: ClassVar[Path | None] = None` (None: the
  domain has no glossary and no dictionary is rendered). Nothing is loaded at import, so a broken
  entry cannot break importing a domain's lenses.
- **Binding at plan build.** `build_plan` calls `Node.bind_upstream(outputs)` on every node
  instance, with `{input name: upstream output contract}` taken from the resolved classes
  (replacements included). It is a no-op except on `AINode`, which loads its glossary and
  resolves every field of every input's contract, optional inputs included: pydantic model
  fields, pandera frame columns, and the item model of a `list[Model]` contract. Other
  contracts (a bare `list`, plain types) contribute no fields.
- The contract binding sees is `Node.contract()` (default: `output`); runtime validation still uses `output`.
  A dataset fetch node (`DatasetFetch`, `DatasetFetchMany`) sets `frame_schema` to the dataset's canonical
  columns and that is its contract, so a frame an AI lens reads directly (e.g. a profile) is covered
  column by column; the fact meta columns the slice also carries are not in the dictionary.
- **Strict.** A field with no claim fails the plan with a `GlossaryError` naming the lens, the
  input and the field, before any model call. So does an invalid entry, but only in plans that
  contain an AI lens using that glossary; a price-only run never loads it.
- `glossary_concepts: ClassVar[frozenset[str]] = frozenset()` adds ids for concepts the prompt
  uses that are not fields (e.g. a rubric term); unknown ids fail the plan.
- `Glossary.dictionary_block(paths, concepts) -> str` renders "## Data dictionary": one line per
  entry in id order, `- <paths> (<kind>): **<name> (<abbreviations>)**: <prompt note>`, then the
  concept entries without paths. Paths are the exact evidence paths (`input.field`, a frame
  column is `input.column`), compacted as `input.{a, b}`. Deterministic.
- The block is appended to the system prompt after the template's static content. It depends
  only on classes, never on values, so it is static per lens (prompt caching applies) and does
  not change when an input is NOT AVAILABLE for a candidate.
- **Ablation only:** param `use_glossary: bool = True`. False omits the block, set per node in a
  run config (`nodes: {quality_value: {use_glossary: false}}`), to measure what the dictionary is
  worth; coverage is still checked. Model profiles carry nothing about the glossary: changing
  the model must never change what the prompt says.
- **Hashing:** the prompt hash is the hash of the rendered system prompt (template + block). So
  editing a used entry's name, abbreviations, kind or prompt note, or adding a field to an input's
  output model, reruns that lens and nothing else; editing an entry's other sections reruns
  nothing. Provenance records `prompt_hash` and `glossary_terms` (every id in the block, sorted;
  empty when ablated).
- A reviewer with a `glossary` directory gets the same dictionary for its evidence fields ([review.md](review.md)).

### Loading

**Loading and CLI:**

- `GlossaryEntry` (pydantic) and `Glossary.load(directory)` validate everything above (id = stem,
  required headings, `related` ids exist, `sources` for `verified`, unique claims, prompt note
  length, no raw HTML, balanced math, resolvable links). Every failure is a `GlossaryError`
  naming the file. `implemented_by` resolution is checked by
  `Glossary.check_imports()` (a domain test calls it; loading never imports domain code).
- The `lensgraph glossary DIR` command lists entries and exits non-zero on a validation error
  ([../../operations.md](../../operations.md), CLI reference).

## Units (user decision)

A number's unit is a property of the **field**, declared once on the output contract, and every
place that shows a number formats it from that declaration: the AI evidence, deterministic claim
text and the run view. Values stay plain floats and ints everywhere they are computed, stored,
hashed and cached (kernels, frames, blobs, the source store, memo keys). There are no quantity
objects (pint was considered and rejected: dimension checking buys little when arithmetic runs in
numpy kernels on plain arrays, and the one mix that matters, currency, is guarded in the domain).

**`Unit`** (`lensgraph.units`): a frozen pydantic model, pure data, so it serialises into
provenance and the run view and needs no domain code to render:

```python
class Unit(BaseModel):                     # frozen, extra="forbid"
    id: str                                # stable label, e.g. "fraction", "money"; shown in headers
    style: Literal["percent", "points", "multiple", "number", "integer", "compact"]
    suffix: str = ""                       # e.g. "/yr", " bars", "/share"
    decimals: int | None = None            # number style: exactly this many decimals instead of 3 significant figures
    prefix_field: str | None = None        # sibling field / row column whose value prefixes it (e.g. a currency code)

def format_value(value: float | int | None, unit: Unit, row: Mapping[str, Any] | None = None,
                 *, signed: bool = False) -> str | None
def unit_of(model: type, field: str) -> Unit | None    # pydantic Annotated metadata or pandera Field metadata["unit"]
```

- Generic units ship with the core: `FRACTION` (percent), `FRACTION_PER_YEAR` (percent, "/yr"),
  `PERCENTAGE_POINTS` (points, " pp": a difference between two fractions, so 0.02 signed is "+2 pp"),
  `MULTIPLE` ("×"), `NUMBER`, `COUNT` (integer), `BARS`, `DAYS`, `YEARS`. A domain defines its own
  as plain `Unit` values (finance: money and per-share money with `prefix_field` naming the
  currency field); the core never names a domain unit.
- **Declaring:** pydantic fields use `Annotated[float | None, FRACTION]`; frame columns use
  `pa.Field(metadata={"unit": FRACTION})`. `unit_of` walks the MRO like glossary claims.
- **Formatting** (one function, the only formatter): 3 significant figures, never scientific
  notation, and a non-zero value never prints as zero (precision grows instead: 0.0004 is
  "0.04%"); `percent` multiplies by 100; `points` multiplies by 100 with no "%"; `decimals` (number style) fixes the decimal places (189.2 with 2 is "189.20"; a non-zero value that would round to zero falls back to significant figures); `compact` uses k/m/bn/tn; `integer` is exact; `prefix_field`
  prepends the sibling value ("USD 12.3bn"); None stays None (rendered `null`). `signed` adds "+".
- **Strict, at plan build.** `LensNode.bind_upstream` records the unit of every numeric field
  (int or float, not bool) of every input contract; one without a unit fails the plan with a
  `UnitError` naming the lens, the input and the field. AI lenses check every numeric field of
  every input; deterministic lenses check only their component sources (the only fields that
  reach their claims). Non-numeric fields (dates, text, codes) take no unit. A bare scalar output
  contract (e.g. `output = float`) has no field to annotate, so it is not unit-checked and its
  claims format as `NUMBER`; to give such a number a unit, wrap it in a model.
- **AI evidence** (`render_context`): a model field with a unit renders as its formatted string
  (`"roe_mean": "15.3%"`); frame cells of a unit column are formatted, with headers left as the
  column names, since they are citable ids. Prompt notes therefore never restate units (Glossary).
- **Deterministic claims:** `claim_template` is formatted with `name`, `value` (formatted),
  `signed` (formatted, with sign) and `raw` (the float). Default `"{name}: {value}"`.
- **Provenance:** a verdict records `cite_units` (each cited field path, or `input.column` for a
  cited frame, to its `Unit`), so the run view formats cited values from the index and blobs
  alone, with no domain import.
- **Memoization:** a lens's memo salt covers its bound unit map and the source of
  `lensgraph.units` and `lensgraph.context`, so changing a unit or the formatter reruns the lenses
  that show it, and nothing else. An AI lens's salt also covers the provider history limits its
  depth notes name, so a provider with a different limit does not reuse cached verdicts.

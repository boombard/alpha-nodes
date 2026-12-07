"""Glossary field-to-term map for the view builders; see documentation/design/frontend.md, Views.

The views carry term ids, not definitions: the app resolves an id against the glossary page's
data (`GlossaryExport`). Generic: it reads only the export, never a domain.
"""

from lensgraph.glossary import GlossaryExport


def field_terms(export: GlossaryExport) -> dict[str, str]:
    """Every claim an entry makes in its `fields` (`"<Model>.<field>"`) mapped to the entry's id.

    Passed to `build_run_view` / `cited_view` as `field_terms`, which fill `CitedView.terms` from
    it. Claims are unique across entries (the glossary checks that on load), so there is no
    precedence to decide.
    """
    return {claim: entry.id for entry in export.entries for claim in entry.fields}


def field_names(export: GlossaryExport) -> dict[str, str]:
    """`"<Model>.<field>"` mapped to the entry's name, for entries that claim exactly one field.

    An entry that covers several fields (a peak and a trough date) names none of them, so callers
    keep their own label for those; this is the label counterpart of `field_terms`.
    """
    return {claim: entry.name for entry in export.entries if len(entry.fields) == 1 for claim in entry.fields}

/**
 * A metric's label linked to its glossary entry. Used wherever the app labels a value that has a
 * glossary term (table headers, facts, statement lines, cited fields); see
 * documentation/design/frontend.md, Views (Glossary).
 */
import Link from "@mui/material/Link";
import Tooltip from "@mui/material/Tooltip";
import { glossaryHref, useGlossary } from "./GlossaryProvider";

/**
 * `label`, linked to the entry of `term` with the entry's summary as a tooltip, when `term`
 * resolves in the glossary in scope; plain text for a null, missing or unknown term.
 */
export function TermLabel({ label, term }: { label: string; term: string | null | undefined }) {
  const { entries, campaignId, runId } = useGlossary();
  const entry = term ? entries.get(term) : undefined;
  if (!entry) return <>{label}</>;
  return (
    <Tooltip title={entry.summary} describeChild>
      <Link
        href={glossaryHref(entry.id, campaignId, runId)}
        color="inherit"
        underline="always"
        sx={{ textDecorationStyle: "dotted" }}
        data-testid="term-link"
      >
        {label}
      </Link>
    </Tooltip>
  );
}

/** Compact label/value layout shared by the summary, verdict and review cards. */
import Box from "@mui/material/Box";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";
import { TermLabel } from "./glossary/TermLabel";

/** One labelled value; `term` is the label's glossary term id (linked when it resolves); `testId` marks the value element for tests. */
export interface Fact {
  label: string;
  term?: string | null;
  value: ReactNode;
  testId?: string;
  /** Show a long text value on one line, cut with an ellipsis, with the whole text in a tooltip. */
  clamp?: boolean;
}

/** A compact wrapping grid of labelled values. */
export function Facts({ facts }: { facts: Fact[] }) {
  return (
    <Box sx={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))", gap: 1.5 }}>
      {facts.map((f) => (
        <Box key={f.label} sx={{ minWidth: 0 }}>
          <Typography variant="caption" color="text.secondary" component="div"><TermLabel label={f.label} term={f.term} /></Typography>
          {f.clamp && typeof f.value === "string" ? (
            <Tooltip title={f.value}>
              <Typography variant="body2" component="div" noWrap data-testid={f.testId}>{f.value}</Typography>
            </Tooltip>
          ) : (
            <Typography variant="body2" component="div" data-testid={f.testId}>{f.value}</Typography>
          )}
        </Box>
      ))}
    </Box>
  );
}

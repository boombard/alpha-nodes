/** Compact label/value layout shared by the summary, verdict and review cards. */
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";
import { TermLabel } from "./glossary/TermLabel";

/** One labelled value; `term` is the label's glossary term id (linked when it resolves); `testId` marks the value element for tests. */
export interface Fact {
  label: string;
  term?: string | null;
  value: ReactNode;
  testId?: string;
}

/** A compact wrapping grid of labelled values. */
export function Facts({ facts }: { facts: Fact[] }) {
  return (
    <Box sx={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))", gap: 1.5 }}>
      {facts.map((f) => (
        <Box key={f.label}>
          <Typography variant="caption" color="text.secondary" component="div"><TermLabel label={f.label} term={f.term} /></Typography>
          <Typography variant="body2" component="div" data-testid={f.testId}>{f.value}</Typography>
        </Box>
      ))}
    </Box>
  );
}

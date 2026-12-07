/**
 * Small pieces every company section shares: `Gate` (a section's status text instead of an empty
 * table or chart) and `Anchored` (a target a claim's "show in <tab>" action scrolls to and
 * highlights). See documentation/design/frontend.md, Views (`CompanyView`) and App.
 */
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import type { ReactNode } from "react";
import type { SectionStatus, VerdictStrip as Strip } from "../../generic/types/contracts";
import { statusText } from "./status";

/** DOM id of an anchor: `<tab>-<anchor>` (`financials#revenue` is the element `financials-revenue`). */
export const anchorId = (tab: string, anchor: string) => `${tab}-${anchor}`;

/** A target element with a stable id; `highlight` (the id the user was sent to) marks it. */
export function Anchored({ id, highlight, children }: { id: string; highlight: string | null; children: ReactNode }) {
  return (
    <Box
      id={id}
      data-highlighted={highlight === id ? "true" : undefined}
      sx={{ "&[data-highlighted='true']": { outline: 2, outlineStyle: "solid", outlineColor: "warning.main", bgcolor: "action.hover" } }}
    >
      {children}
    </Box>
  );
}

/** A section's body when its status is `ok`; otherwise its status text and nothing else. */
export function Gate({ status, verdict, children }: { status: SectionStatus; verdict: Strip; children: ReactNode }) {
  const text = statusText(status, verdict);
  if (text === null) return <>{children}</>;
  return <Alert severity={status.state === "failed" ? "error" : "info"} icon={false}>{text}</Alert>;
}

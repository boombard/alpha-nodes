/**
 * The verdict strip under the company header: a headline (outcome chip and one sentence saying
 * where and why the campaign stopped), one compact row per lens (stance and confidence, or where
 * it would have run), and the overall stance and review flag count as two small facts. See
 * documentation/design/frontend.md, Views (`CompanyView`).
 */
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import Stack from "@mui/material/Stack";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import { Facts } from "../../generic/Facts";
import { fmt } from "../../generic/format";
import type { LensStance, VerdictStrip as Strip } from "../../generic/types/contracts";

/** "Passed at review: no rejecting flags", "Rejected at stage[1] by metric_gate: ..."; a rule named like its stage is said once. */
export function headline(v: Strip): string {
  if (!v.outcome) return "No decision yet";
  const rule = v.rule && v.rule !== v.stopped_at ? ` by ${v.rule}` : "";
  return `${v.outcome === "pass" ? "Passed" : "Rejected"} at ${v.stopped_at}${rule}${v.reason ? `: ${v.reason}` : ""}`;
}

function lensText(l: LensStance): string {
  if (l.status === "not_run") return `not run (${l.not_run_stage ?? "no stage"})`;
  if (l.status === "ok") return `stance ${fmt(l.stance, 0)}, confidence ${fmt(l.confidence)}`;
  return l.status;
}

/** The strip: what the campaign decided about this company, and why. */
export function VerdictStrip({ verdict }: { verdict: Strip }) {
  const outcome = verdict.outcome ?? "undecided";
  return (
    <Stack spacing={1} aria-label="Verdict strip" role="group">
      <Stack direction="row" spacing={1} useFlexGap sx={{ alignItems: "center", flexWrap: "wrap" }}>
        <Chip data-testid="outcome-chip" label={outcome} color={outcome === "pass" ? "success" : outcome === "reject" ? "error" : "default"} />
        <Typography variant="body1" data-testid="headline">{headline(verdict)}</Typography>
      </Stack>
      <Box sx={{ display: "flex", gap: 3, flexWrap: "wrap", alignItems: "flex-start" }}>
        <Table size="small" aria-label="Lenses" sx={{ width: "auto", minWidth: 280, "& th, & td": { py: 0.25, borderBottom: 1, borderColor: "divider" } }}>
          <TableBody>
            {verdict.lenses.map((l) => (
              <TableRow key={l.lens} data-testid={`lens-row-${l.lens}`}>
                <TableCell component="th" scope="row" sx={{ pl: 0 }}>{l.lens}</TableCell>
                <TableCell data-testid={`lens-${l.lens}`} sx={{ color: l.status === "failed" ? "error.main" : undefined }}>{lensText(l)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <Facts facts={[
          { label: "Overall stance", value: fmt(verdict.overall_stance), testId: "overall-stance" },
          { label: "Review flags", value: String(verdict.review_flags.length), testId: "review-flags" },
        ]} />
      </Box>
    </Stack>
  );
}

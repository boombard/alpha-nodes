/** Campaign batches & runs tab: the runs grouped by batch, each linking to its run page. */
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { fmtCost } from "../../generic/format";
import type { CampaignRunView } from "../../generic/types/contracts";
import { summaryHref } from "../../router";

/** Batches in order, each with its runs' stage, status and LLM cost (a run with no readable status shows "unknown"). */
export function CampaignRuns({ runs }: { runs: CampaignRunView[] }) {
  const batches = [...new Set(runs.map((r) => r.batch))].sort((a, b) => a - b);
  if (batches.length === 0) return <Typography color="text.secondary">No runs yet.</Typography>;
  return (
    <Stack spacing={2}>
      {batches.map((b) => (
        <Stack key={b} spacing={0.5} component="section">
          <Typography variant="h6" component="h2">Batch {b}</Typography>
          {runs.filter((r) => r.batch === b).map((r) => (
            <Stack key={r.run_id} direction="row" spacing={2} data-testid={`run-row-${r.run_id}`}>
              <Link href={summaryHref(r.run_id)} sx={{ minWidth: 220 }}>{r.run_id}</Link>
              <Typography variant="body2" sx={{ minWidth: 90 }}>{r.stage}</Typography>
              <Typography variant="body2" sx={{ minWidth: 90 }}>{r.status ?? "unknown"}</Typography>
              <Typography variant="body2">{fmtCost(r.llm_cost_usd)}</Typography>
            </Stack>
          ))}
        </Stack>
      ))}
    </Stack>
  );
}

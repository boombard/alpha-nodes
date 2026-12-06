/** Campaign cost tab: the campaign's LLM cost and each run's. */
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { Facts } from "../../generic/Facts";
import { fmtCost } from "../../generic/format";
import type { CampaignView } from "../../generic/types/contracts";

/** Total LLM cost ("unknown" if any call's price is unknown) and the per-run costs. */
export function Cost({ view }: { view: CampaignView }) {
  return (
    <Stack spacing={2}>
      <Facts
        facts={[
          { label: "LLM cost", value: fmtCost(view.llm_cost_usd), testId: "cost-total" },
          { label: "Runs", value: view.runs.length },
          { label: "Evaluated", value: view.evaluated },
        ]}
      />
      {view.runs.map((r) => (
        <Stack key={r.run_id} direction="row" spacing={2} data-testid={`cost-${r.run_id}`}>
          <Typography variant="body2" sx={{ minWidth: 220 }}>{r.run_id}</Typography>
          <Typography variant="body2" sx={{ minWidth: 90 }}>{r.stage}</Typography>
          <Typography variant="body2">{fmtCost(r.llm_cost_usd)}</Typography>
        </Stack>
      ))}
    </Stack>
  );
}

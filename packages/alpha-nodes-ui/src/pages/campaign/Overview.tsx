/**
 * Campaign overview tab: headline facts, brief and config, the stage funnel, shortfall, snapshot
 * and the sector x listing-country grid. See documentation/design/frontend.md, App.
 */
import Box from "@mui/material/Box";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useMemo } from "react";
import { Facts } from "../../generic/Facts";
import { fmtCost } from "../../generic/format";
import type { CampaignTable, CampaignView } from "../../generic/types/contracts";
import { Funnel } from "./Funnel";
import { StrataGrid } from "./StrataGrid";

/** `value` as YAML-like lines (nested maps indented, lists as `- item`), for reading the stored config. */
export function yamlLines(value: unknown, indent = 0): string[] {
  const pad = "  ".repeat(indent);
  if (Array.isArray(value)) {
    return value.flatMap((v) =>
      v !== null && typeof v === "object" ? [`${pad}-`, ...yamlLines(v, indent + 1)] : [`${pad}- ${String(v)}`],
    );
  }
  if (value !== null && typeof value === "object") {
    return Object.entries(value).flatMap(([k, v]) =>
      v !== null && typeof v === "object" && Object.keys(v).length > 0
        ? [`${pad}${k}:`, ...yamlLines(v, indent + 1)]
        : [`${pad}${k}: ${v !== null && typeof v === "object" ? (Array.isArray(v) ? "[]" : "{}") : String(v)}`],
    );
  }
  return [`${pad}${String(value)}`];
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Box component="section">
      <Typography variant="h6" component="h2" gutterBottom>{title}</Typography>
      {children}
    </Box>
  );
}

/** The overview of a campaign; `table` is null until the table has loaded (the grid waits for it). */
export function Overview({ view, table }: { view: CampaignView; table: CampaignTable | null }) {
  const accepted = useMemo(() => new Set(view.accepted), [view.accepted]);
  const brief = view.brief;
  return (
    <Stack spacing={3}>
      <Facts
        facts={[
          { label: "Status", value: view.status },
          { label: "Started", value: view.started_at ?? "—" },
          { label: "Finished", value: view.finished_at ?? "—" },
          { label: "Accepted", value: view.accepted.length },
          { label: "Evaluated", value: view.evaluated },
          { label: "LLM cost", value: fmtCost(view.llm_cost_usd) },
          { label: "Stop reason", value: view.stop_reason ?? "—", testId: "stop-reason" },
        ]}
      />
      <Section title="Brief">
        {brief ? (
          <Stack spacing={0.5}>
            <Typography>{brief.purpose}</Typography>
            {brief.horizon && <Typography variant="body2">Horizon: {brief.horizon}</Typography>}
            {brief.priorities && brief.priorities.length > 0 && (
              <Typography variant="body2">Priorities: {brief.priorities.join("; ")}</Typography>
            )}
            {brief.out_of_scope && brief.out_of_scope.length > 0 && (
              <Typography variant="body2">Out of scope: {brief.out_of_scope.join("; ")}</Typography>
            )}
          </Stack>
        ) : <Typography color="text.secondary">No brief.</Typography>}
      </Section>
      <Section title="Stage funnel"><Funnel funnel={view.funnel} /></Section>
      <Section title="Shortfall">
        {view.shortfall.length === 0 ? (
          <Typography color="text.secondary">Every stratum reached its target.</Typography>
        ) : (
          <Stack component="ul" spacing={0.5} sx={{ m: 0, pl: 3 }}>
            {view.shortfall.map((s) => (
              <Typography component="li" key={s.stratum} data-testid={`shortfall-${s.stratum}`}>
                {s.stratum}: {s.accepted} / {s.target} accepted ({s.reason})
              </Typography>
            ))}
          </Stack>
        )}
      </Section>
      <Section title="Snapshot">
        <Typography data-testid="snapshot">{view.members} members, {view.excluded} excluded</Typography>
        <Stack component="ul" sx={{ m: 0, pl: 3 }}>
          {view.snapshot_notes.map((n) => <Typography component="li" variant="body2" key={n}>{n}</Typography>)}
        </Stack>
      </Section>
      <Section title={`Accepted / evaluated by sector and listing country`}>
        {table ? <StrataGrid rows={table.rows} accepted={accepted} /> : <Typography>Loading…</Typography>}
      </Section>
      <Section title="Config">
        <Box component="pre" data-testid="config" sx={{ m: 0, p: 1, overflow: "auto", bgcolor: "action.hover", fontSize: 12 }}>
          {yamlLines(view.config).join("\n")}
        </Box>
      </Section>
    </Stack>
  );
}

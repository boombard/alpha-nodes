/**
 * Home (`#/`): every campaign, newest first, and under it, collapsed, the runs that belong to no
 * campaign. The pages render what the API carries. See documentation/design/frontend.md, App.
 */
import Accordion from "@mui/material/Accordion";
import AccordionDetails from "@mui/material/AccordionDetails";
import AccordionSummary from "@mui/material/AccordionSummary";
import Alert from "@mui/material/Alert";
import ExpandMore from "@mui/icons-material/ExpandMore";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import type { GridColDef } from "@mui/x-data-grid";
import { useMemo } from "react";
import { DataTable } from "../generic/DataTable";
import { CAMPAIGNS, RUNS } from "../generic/data/routes";
import { fmtCost } from "../generic/format";
import { useJson } from "../generic/live/useLiveView";
import { SourceChip } from "../generic/SourceChip";
import type { CampaignListItem, RunListItem } from "../generic/types/contracts";
import { backtestsHref, campaignHref, summaryHref } from "../router";

const dash = (v: string | null) => v ?? "—";

const CAMPAIGN_COLUMNS: GridColDef<CampaignListItem>[] = [
  {
    field: "campaign_id", headerName: "Campaign", flex: 1, minWidth: 140,
    renderCell: ({ row }) => <Link href={campaignHref(row.campaign_id)}>{row.campaign_id}</Link>,
  },
  { field: "purpose", headerName: "Purpose", flex: 3, minWidth: 220, valueGetter: (_v, row) => row.brief?.purpose ?? "—" },
  {
    field: "strata", headerName: "Strata", flex: 2, minWidth: 160, sortable: false,
    valueGetter: (_v, row) => (row.strata.length ? `${row.strata_attr ?? "strata"}: ${row.strata.join(", ")}` : "—"),
  },
  {
    field: "status", headerName: "Status", flex: 1.5, minWidth: 190,
    renderCell: ({ row }) => (
      <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
        <span>{row.status}</span>
        <SourceChip source={row.source} />
      </Stack>
    ),
  },
  {
    field: "accepted", headerName: "Accepted / target", type: "number", width: 150,
    valueFormatter: (_v, row: CampaignListItem) => (row.target_total == null ? `${row.accepted}` : `${row.accepted} / ${row.target_total}`),
  },
  { field: "evaluated", headerName: "Evaluated", type: "number", width: 100 },
  { field: "llm_cost_usd", headerName: "LLM cost", type: "number", width: 110, valueFormatter: (v: number | null) => fmtCost(v) },
  { field: "started_at", headerName: "Started", flex: 1.5, minWidth: 180, valueFormatter: dash },
];

const RUN_COLUMNS: GridColDef<RunListItem>[] = [
  {
    field: "run_id", headerName: "Run", flex: 2, minWidth: 220,
    renderCell: ({ row }) => <Link href={summaryHref(row.run_id)}>{row.run_id}</Link>,
  },
  { field: "status", headerName: "Status", width: 110 },
  { field: "started_at", headerName: "Started", flex: 1, valueFormatter: dash },
  { field: "candidates", headerName: "Candidates", type: "number", width: 110 },
  { field: "llm_cost_usd", headerName: "LLM cost", type: "number", width: 110, valueFormatter: (v: number | null) => fmtCost(v) },
  { field: "source", headerName: "Source", width: 140, sortable: false, renderCell: ({ row }) => <SourceChip source={row.source} /> },
];

/** The runs with no campaign, newest first; mounted only once the section is opened, so it fetches then. */
function StandaloneRuns() {
  const { data, error } = useJson<RunListItem[]>(RUNS);
  const rows = useMemo(
    () => (data ?? []).filter((r) => r.campaign_id == null).sort((a, b) => (b.started_at ?? "").localeCompare(a.started_at ?? "")),
    [data],
  );
  if (error) return <Alert severity="error">Could not load the runs: {error}</Alert>;
  if (!data) return <Typography>Loading…</Typography>;
  return <DataTable label="Runs outside campaigns" columns={RUN_COLUMNS} rows={rows.map((r) => ({ ...r, id: r.run_id }))} footer maxHeight={480} />;
}

/** The home page. */
export function HomePage() {
  const { data, error } = useJson<CampaignListItem[]>(CAMPAIGNS);
  const rows = useMemo(
    () => (data ?? []).slice().sort((a, b) => (b.started_at ?? "").localeCompare(a.started_at ?? "")).map((c) => ({ ...c, id: c.campaign_id })),
    [data],
  );
  return (
    <Stack spacing={2}>
      <Stack direction="row" sx={{ alignItems: "baseline", justifyContent: "space-between" }}>
        <Typography variant="h5" component="h1">Campaigns</Typography>
        <Link href={backtestsHref()}>Backtests</Link>
      </Stack>
      {error ? <Alert severity="error">Could not load the campaigns: {error}</Alert>
        : !data ? <Typography sx={{ p: 2 }}>Loading…</Typography>
        : <DataTable label="Campaigns" columns={CAMPAIGN_COLUMNS} rows={rows} footer maxHeight={640} />}
      <Accordion disableGutters slotProps={{ transition: { unmountOnExit: true } }}>
        <AccordionSummary expandIcon={<ExpandMore />}>Runs outside campaigns</AccordionSummary>
        <AccordionDetails><StandaloneRuns /></AccordionDetails>
      </Accordion>
    </Stack>
  );
}

/**
 * The runs list (`#/`, until TASK-103 makes the campaigns home page the landing page): one row
 * per run from `/api/runs`, linking to the run's summary.
 * See documentation/design/frontend.md, App.
 */
import Alert from "@mui/material/Alert";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import type { GridColDef } from "@mui/x-data-grid";
import { DataTable } from "../generic/DataTable";
import { fmtCost } from "../generic/format";
import { RUNS } from "../generic/data/routes";
import { useJson } from "../generic/live/useLiveView";
import { SourceChip } from "../generic/SourceChip";
import type { RunListItem } from "../generic/types/contracts";
import { summaryHref } from "../router";

const COLUMNS: GridColDef<RunListItem>[] = [
  {
    field: "run_id", headerName: "Run", flex: 2, minWidth: 220,
    renderCell: ({ row }) => <Link href={summaryHref(row.run_id)}>{row.run_id}</Link>,
  },
  { field: "status", headerName: "Status", width: 110 },
  { field: "campaign_id", headerName: "Campaign", flex: 1, valueFormatter: (v: string | null) => v ?? "—" },
  { field: "started_at", headerName: "Started", flex: 1, valueFormatter: (v: string | null) => v ?? "—" },
  { field: "candidates", headerName: "Candidates", type: "number", width: 110 },
  {
    field: "llm_cost_usd", headerName: "LLM cost", type: "number", width: 110,
    valueFormatter: (v: number | null) => fmtCost(v),
  },
  { field: "source", headerName: "Source", width: 140, sortable: false, renderCell: ({ row }) => <SourceChip source={row.source} /> },
];

/** Every run in the store; a busy store shows "store busy, retrying". */
export function RunsPage() {
  const { data, error, busy } = useJson<RunListItem[]>(RUNS);
  if (error) return <Alert severity="error">Could not load the runs: {error}</Alert>;
  if (!data) return <Typography sx={{ p: 2 }}>{busy ? "Store busy, retrying…" : "Loading…"}</Typography>;
  return (
    <Stack spacing={2}>
      <Typography variant="h5" component="h1">Runs</Typography>
      <DataTable
        label="Runs"
        columns={COLUMNS}
        rows={data.map((r) => ({ ...r, id: r.run_id }))}
        footer
        maxHeight={640}
        initialState={{ sorting: { sortModel: [{ field: "started_at", sort: "desc" }] } }}
      />
    </Stack>
  );
}

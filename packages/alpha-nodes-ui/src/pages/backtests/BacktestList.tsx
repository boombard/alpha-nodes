/**
 * The Backtests list (`#/backtests`): the stored backtest reports, newest first, each linking to its page. Also
 * `BacktestsShell`, the app bar both Backtests pages share. Read-only: it never runs a backtest.
 * See documentation/design/frontend.md, App and Views.
 */
import Alert from "@mui/material/Alert";
import AppBar from "@mui/material/AppBar";
import Box from "@mui/material/Box";
import Container from "@mui/material/Container";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Toolbar from "@mui/material/Toolbar";
import Typography from "@mui/material/Typography";
import type { GridColDef } from "@mui/x-data-grid";
import { useMemo, type ReactNode } from "react";
import { BACKTESTS } from "../../generic/data/routes";
import { DataTable } from "../../generic/DataTable";
import { useJson } from "../../generic/live/useLiveView";
import type { BacktestListItem, BacktestListView } from "../../generic/types/contracts";
import { backtestHref, backtestsHref, homeHref } from "../../router";

/** The app bar (home and Backtests links) and the page container the Backtests pages sit in. */
export function BacktestsShell({ children }: { children: ReactNode }) {
  return (
    <>
      <AppBar position="static" color="default" enableColorOnDark>
        <Toolbar variant="dense" sx={{ gap: 2 }}>
          <Typography variant="h6" component="div" sx={{ flexGrow: 1 }}>
            <Link href={homeHref()} color="inherit" underline="none">alpha-nodes</Link>
          </Typography>
          <Link href={backtestsHref()} color="inherit" underline="hover">Backtests</Link>
        </Toolbar>
      </AppBar>
      <Container maxWidth="xl" component="main">
        <Box sx={{ py: 2 }}>{children}</Box>
      </Container>
    </>
  );
}

const COLUMNS: GridColDef<BacktestListItem>[] = [
  {
    field: "id", headerName: "Backtest", flex: 1.5, minWidth: 160,
    renderCell: ({ row }) => <Link href={backtestHref(row.id)}>{row.id}</Link>,
  },
  { field: "config_name", headerName: "Config", flex: 1.5, minWidth: 140 },
  { field: "created_at", headerName: "Created", flex: 1.5, minWidth: 180 },
  { field: "arms", headerName: "Arms", flex: 2, minWidth: 180, sortable: false, valueGetter: (_v, row) => row.arms.join(", ") },
  { field: "start", headerName: "First month", width: 120 },
  { field: "end", headerName: "Last month", width: 120 },
];

/** The list page. */
export function BacktestListPage() {
  const { data, error } = useJson<BacktestListView>(BACKTESTS);
  const rows = useMemo(() => (data?.items ?? []).map((item) => ({ ...item })), [data]);
  return (
    <BacktestsShell>
      <Stack spacing={2}>
        <Typography variant="h5" component="h1">Backtests</Typography>
        {error ? <Alert severity="error">Could not load the backtests: {error}</Alert>
          : !data ? <Typography>Loading…</Typography>
          : rows.length === 0 ? <Alert severity="info">No stored backtests yet. Run <code>alpha-nodes backtest &lt;config&gt;</code> to create one.</Alert>
          : <DataTable label="Backtests" columns={COLUMNS} rows={rows} footer maxHeight={640} />}
      </Stack>
    </BacktestsShell>
  );
}

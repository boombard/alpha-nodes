/**
 * One stored backtest (`#/backtests/<id>`): the performance table, NAV (log scale toggle) and drawdown charts of
 * every arm and benchmark, one arm's holdings and trades for a chosen month, and the biases block (always shown).
 * Read-only. See documentation/design/frontend.md, App and Views (`BacktestView`).
 */
import Alert from "@mui/material/Alert";
import FormControlLabel from "@mui/material/FormControlLabel";
import MenuItem from "@mui/material/MenuItem";
import Slider from "@mui/material/Slider";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useTheme } from "@mui/material/styles";
import type { GridColDef } from "@mui/x-data-grid";
import { useMemo, useState } from "react";
import { BACKTEST } from "../../generic/data/routes";
import { routePath } from "../../generic/data/client";
import { DataTable } from "../../generic/DataTable";
import { EChart, type EChartOption } from "../../generic/EChart";
import { fmt } from "../../generic/format";
import { seriesColors } from "../../generic/LineChartView";
import { useJson } from "../../generic/live/useLiveView";
import type { BacktestView, HoldingsPosition, PerformanceRow } from "../../generic/types/contracts";
import { BacktestsShell } from "./BacktestList";

/** Series name -> (date, value) pairs; the generated contract types a pydantic tuple's items as `unknown`, so `seriesOption` converts them. */
type Points = Record<string, [unknown, unknown][]>;

const pct = (v: number | null | undefined, digits = 1) => (v == null ? "—" : `${fmt(v * 100, digits)}%`);

/** ECharts options for one line per series of `points` (date, value): a log y axis when `log`. */
export function seriesOption(points: Points, colors: string[], opts: { log?: boolean; percent?: boolean } = {}): EChartOption {
  const names = Object.keys(points);
  return {
    color: colors,
    legend: { top: 0, data: names },
    grid: { left: 8, right: 16, top: 32, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis" },
    xAxis: { type: "time" },
    yAxis: {
      type: opts.log ? "log" : "value", scale: true,
      axisLabel: { formatter: (v: number) => (opts.percent ? `${fmt(v * 100, 0)}%` : fmt(v, 2)) },
    },
    series: names.map((name) => ({
      name, type: "line" as const, showSymbol: false,
      data: points[name].map(([d, v]) => [new Date(String(d)).getTime(), Number(v)]),
    })),
  };
}

const PERFORMANCE_COLUMNS: GridColDef<PerformanceRow & { id: string }>[] = [
  { field: "series", headerName: "Series", flex: 1.5, minWidth: 140, valueGetter: (_v, r) => (r.versus ? `${r.series} vs ${r.versus}` : r.series) },
  { field: "months", headerName: "Months", type: "number", width: 90 },
  { field: "ann_return", headerName: "Ann. return", type: "number", width: 110, valueFormatter: (v: number) => pct(v) },
  { field: "ann_vol", headerName: "Ann. vol", type: "number", width: 100, valueFormatter: (v: number) => pct(v) },
  { field: "sharpe", headerName: "Sharpe", type: "number", width: 90, valueFormatter: (v: number | null) => (v == null ? "—" : fmt(v, 2)) },
  { field: "max_drawdown", headerName: "Max drawdown", type: "number", width: 120, valueFormatter: (v: number) => pct(v) },
  { field: "ann_turnover", headerName: "Turnover", type: "number", width: 100, valueFormatter: (v: number | null) => pct(v, 0) },
  { field: "ann_cost", headerName: "Cost", type: "number", width: 90, valueFormatter: (v: number | null) => pct(v, 2) },
  { field: "active_t", headerName: "Active t", type: "number", width: 90, valueFormatter: (v: number | null) => (v == null ? "—" : fmt(v, 2)) },
  { field: "holm_p", headerName: "Holm p", type: "number", width: 90, valueFormatter: (v: number | null) => (v == null ? "—" : fmt(v, 3)) },
  { field: "tier", headerName: "Tier", width: 110, valueGetter: (_v, r) => r.tier ?? "—" },
];

const HOLDINGS_COLUMNS: GridColDef<HoldingsPosition & { id: string }>[] = [
  { field: "symbol", headerName: "Symbol", flex: 1, minWidth: 110 },
  { field: "weight", headerName: "Weight", type: "number", width: 100, valueFormatter: (v: number) => pct(v, 2) },
  { field: "trade", headerName: "Trade", type: "number", width: 100, valueFormatter: (v: number) => `${v > 0 ? "+" : ""}${pct(v, 2)}` },
  { field: "region", headerName: "Region", flex: 1, minWidth: 110, valueGetter: (_v, r) => r.region ?? "—" },
  { field: "sector", headerName: "Sector", flex: 1, minWidth: 130, valueGetter: (_v, r) => r.sector ?? "—" },
];

/** One arm's holdings: an arm picker and a month slider over the arm's formation dates, then that month's positions. */
function Holdings({ holdings }: { holdings: BacktestView["holdings"] }) {
  const arms = Object.keys(holdings);
  const [arm, setArm] = useState(arms[0] ?? "");
  const [picked, setPicked] = useState<number | null>(null);
  const months = holdings[arm] ?? [];
  const index = Math.min(picked ?? months.length - 1, months.length - 1);
  const month = months[index];
  const rows = useMemo(() => (month?.positions ?? []).map((p) => ({ ...p, id: p.symbol })), [month]);
  if (arms.length === 0) return <Alert severity="info">No holdings stored.</Alert>;
  return (
    <Stack spacing={1}>
      <Stack direction="row" spacing={3} sx={{ alignItems: "center" }}>
        <TextField select size="small" label="Arm" value={arm} onChange={(e) => { setArm(e.target.value); setPicked(null); }} sx={{ minWidth: 160 }}>
          {arms.map((a) => <MenuItem key={a} value={a}>{a}</MenuItem>)}
        </TextField>
        <Slider
          aria-label="Month" value={index} min={0} max={Math.max(months.length - 1, 0)} step={1} marks
          onChange={(_e, v) => setPicked(v as number)} sx={{ flex: 1, maxWidth: 560 }}
        />
        <Typography>{month?.date ?? "—"}</Typography>
      </Stack>
      <DataTable label="Holdings" columns={HOLDINGS_COLUMNS} rows={rows} footer maxHeight={420} />
    </Stack>
  );
}

/** The page body for a loaded `BacktestView`. */
function BacktestBody({ view }: { view: BacktestView }) {
  const colors = seriesColors(useTheme());
  const [log, setLog] = useState(false);
  const navOption = useMemo(() => seriesOption(view.nav, colors, { log }), [view.nav, colors, log]);
  const ddOption = useMemo(() => seriesOption(view.drawdown, colors, { percent: true }), [view.drawdown, colors]);
  const performance = useMemo(() => view.performance.map((r, i) => ({ ...r, id: `${i}` })), [view.performance]);
  return (
    <Stack spacing={3}>
      <Typography variant="h5" component="h1">{view.config_name} <Typography component="span" color="text.secondary">{view.id} · {view.start} to {view.end}</Typography></Typography>
      <Alert severity="warning" aria-label="Biases and assumptions" icon={false}>
        <Typography variant="subtitle2">Biases and assumptions</Typography>
        <ul style={{ margin: 0, paddingLeft: 20 }}>{view.biases.map((b) => <li key={b}>{b}</li>)}</ul>
      </Alert>
      {view.notes.length > 0 && <Alert severity="info"><ul style={{ margin: 0, paddingLeft: 20 }}>{view.notes.map((n) => <li key={n}>{n}</li>)}</ul></Alert>}
      <DataTable label="Performance" columns={PERFORMANCE_COLUMNS} rows={performance} maxHeight={360} />
      <div>
        <Stack direction="row" sx={{ alignItems: "center", justifyContent: "space-between" }}>
          <Typography variant="subtitle2">Net NAV (from 1.0)</Typography>
          <FormControlLabel control={<Switch checked={log} onChange={(e) => setLog(e.target.checked)} />} label="Log scale" />
        </Stack>
        <EChart option={navOption} height={340} />
      </div>
      <div>
        <Typography variant="subtitle2">Drawdown</Typography>
        <EChart option={ddOption} height={260} />
      </div>
      <div>
        <Typography variant="subtitle2" sx={{ mb: 1 }}>Monthly holdings</Typography>
        <Holdings key={view.id} holdings={view.holdings} />
      </div>
    </Stack>
  );
}

/** The page of the stored backtest `id`. */
export function BacktestPage({ id }: { id: string }) {
  const { data, error } = useJson<BacktestView>(routePath(BACKTEST, { backtest_id: id }));
  return (
    <BacktestsShell>
      {error ? <Alert severity="error">Could not load the backtest: {error}</Alert>
        : !data ? <Typography>Loading…</Typography>
        : <BacktestBody view={data} />}
    </BacktestsShell>
  );
}

/**
 * Campaign portfolio tab: the latest stored `PortfolioView` (summary, weight charts, holdings,
 * trade list, accepted names not held, evidence, notes), or the build command when none is stored.
 * Fetched when the tab mounts (so on navigation and on a browser reload); portfolios have no live
 * update. A holding opens the company page. See documentation/design/frontend.md, App (Portfolio tab).
 */
import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import type { GridColDef } from "@mui/x-data-grid";
import { useMemo, useState } from "react";
import { DataTable } from "../../generic/DataTable";
import { EChart, type EChartOption } from "../../generic/EChart";
import { Facts } from "../../generic/Facts";
import { routePath } from "../../generic/data/client";
import { PORTFOLIO } from "../../generic/data/routes";
import { glossaryHref } from "../../generic/glossary/GlossaryProvider";
import { TermLabel } from "../../generic/glossary/TermLabel";
import { useJson } from "../../generic/live/useLiveView";
import type {
  EvidenceRow, NotHeldRow, PortfolioEmpty, PortfolioRow, PortfolioView, Shown, WeightGroup,
} from "../../generic/types/contracts";
import { companyHref } from "../../router";

/** The flag the expected returns set when a prior stood in for a measured IC; shown as a distinct chip. */
const PRIOR_FLAG = "prior_used";
const dash = (s: Shown) => s.display ?? "—";

/** The trades as broker-entry text, one "side, shares, symbol" line per held name that has an order. */
export function portfolioLines(rows: PortfolioRow[]): string {
  return rows.filter((r) => r.trade).map((r) => `${r.trade!.side}, ${r.trade!.shares_display}, ${r.symbol}`).join("\n");
}

/** A button that copies `text` to the clipboard and says so. */
function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
  };
  return (
    <Button size="small" variant="outlined" startIcon={<ContentCopyIcon />} onClick={() => void copy()} aria-label={label}>
      {copied ? "Copied" : label}
    </Button>
  );
}

/** A flag as a chip; `prior_used` is filled and links to its glossary entry, since it marks returns resting on a prior. */
function FlagChip({ flag, campaignId, term }: { flag: string; campaignId: string; term: string }) {
  const prior = flag === PRIOR_FLAG;
  return (
    <Chip
      size="small"
      label={flag}
      data-testid={`flag-${flag}`}
      data-prior={prior}
      color={prior ? "warning" : "default"}
      variant={prior ? "filled" : "outlined"}
      {...(prior ? { component: "a", href: glossaryHref(term, campaignId), clickable: true } : {})}
      sx={{ mr: 0.5 }}
    />
  );
}

const UNKNOWN_SECTOR = "Unknown";
/** Region bars are neutral grey, so they are not read as a sector colour. */
const REGION_COLOR = "#78909c";
const pct = (v: number) => `${(v * 100).toFixed(0)}%`;

/** Twelve distinct mid-tone colours (readable on light and dark backgrounds), enough for the 11 GICS sectors and "Unknown". */
export const SECTOR_PALETTE = [
  "#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948",
  "#b07aa1", "#ff9da7", "#9c755f", "#bab0ac", "#1b9e77", "#7570b3",
];

/** The i-th sector colour: the fixed palette first, then golden-angle hues, so no two sectors ever share one. */
export function sectorColor(i: number): string {
  return i < SECTOR_PALETTE.length ? SECTOR_PALETTE[i] : `hsl(${Math.round((i * 137.508) % 360)} 60% 55%)`;
}

/** One distinct colour per sector, shared by the names chart and the sector chart (sectors from both, in first-seen order). */
export function sectorColors(rows: PortfolioRow[], groups: WeightGroup[]): Map<string, string> {
  const labels = [...new Set([...rows.map((r) => r.sector ?? UNKNOWN_SECTOR), ...groups.map((g) => g.label)])];
  return new Map(labels.map((l, i) => [l, sectorColor(i)]));
}

/** Horizontal bars of weight per name: one stacked series per sector (so the legend names the colours). */
export function weightChart(rows: PortfolioRow[], colors: Map<string, string>): EChartOption {
  const sorted = [...rows].sort((a, b) => (a.weight.raw ?? 0) - (b.weight.raw ?? 0));
  const sectorOf = (r: PortfolioRow) => r.sector ?? UNKNOWN_SECTOR;
  const present = [...colors.keys()].filter((l) => rows.some((r) => sectorOf(r) === l));
  return {
    grid: { left: 90, right: 24, top: 32, bottom: 24 },
    legend: { show: true, top: 0 },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
    xAxis: { type: "value", axisLabel: { formatter: pct } },
    yAxis: { type: "category", data: sorted.map((r) => r.symbol) },
    series: present.map((label) => ({
      type: "bar" as const, name: label, stack: "weight", itemStyle: { color: colors.get(label) },
      data: sorted.map((r) => (sectorOf(r) === label ? (r.weight.raw ?? 0) : null)),
    })),
  };
}

/** Horizontal bars of weight per group (sector or region); `colors` colours a bar by its label, else the first palette colour. */
export function groupChart(groups: WeightGroup[], colors: Map<string, string>, fallback?: string): EChartOption {
  const sorted = [...groups].sort((a, b) => (a.weight.raw ?? 0) - (b.weight.raw ?? 0));
  return {
    grid: { left: 110, right: 24, top: 8, bottom: 24 },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
    xAxis: { type: "value", axisLabel: { formatter: pct } },
    yAxis: { type: "category", data: sorted.map((g) => g.label) },
    series: [{
      type: "bar",
      data: sorted.map((g) => ({ name: g.label, value: g.weight.raw ?? 0, itemStyle: { color: colors.get(g.label) ?? fallback } })),
    }],
  };
}

const chartHeight = (n: number) => Math.max(120, 36 * n + 40);

/** A signed small number: green for a positive contribution, red for a negative one. */
function Signed({ value }: { value: Shown }) {
  const color = (value.raw ?? 0) > 0 ? "success.main" : (value.raw ?? 0) < 0 ? "error.main" : "text.secondary";
  return <Typography variant="caption" color={color}>{(value.raw ?? 0) > 0 ? "+" : ""}{dash(value)}</Typography>;
}

function Holdings({ view, campaignId }: { view: PortfolioView; campaignId: string }) {
  const signals = useMemo(() => [...new Set(view.rows.flatMap((r) => r.contributions.map((c) => c.signal_id)))], [view.rows]);
  const head = (label: string, key: string) => () => <TermLabel label={label} term={view.terms[key]} />;
  const columns: GridColDef<PortfolioRow>[] = [
    {
      field: "symbol", headerName: "Symbol", minWidth: 100,
      renderCell: ({ row }) => <Link href={companyHref(campaignId, row.symbol)}>{row.symbol}</Link>,
    },
    { field: "name", headerName: "Name", flex: 1, minWidth: 140 },
    { field: "sector", headerName: "Sector", minWidth: 110 },
    { field: "region", headerName: "Region", minWidth: 100 },
    { field: "weight", headerName: "Weight", type: "number", minWidth: 90, renderHeader: head("Weight", "weight"), valueGetter: (_v, r) => r.weight.raw, renderCell: ({ row }) => dash(row.weight) },
    { field: "mu_annual", headerName: "μ (annual)", type: "number", minWidth: 100, renderHeader: head("μ (annual)", "mu"), valueGetter: (_v, r) => r.mu_annual.raw, renderCell: ({ row }) => dash(row.mu_annual) },
    { field: "composite", headerName: "Composite", type: "number", minWidth: 100, renderHeader: head("Composite", "composite"), valueGetter: (_v, r) => r.composite.raw, renderCell: ({ row }) => dash(row.composite) },
    ...signals.map<GridColDef<PortfolioRow>>((id) => {
      const of = (r: PortfolioRow) => r.contributions.find((c) => c.signal_id === id)?.value;
      return {
        field: `signal:${id}`, headerName: id, type: "number", minWidth: 100,
        valueGetter: (_v, r) => of(r)?.raw ?? null,
        renderCell: ({ row }) => { const v = of(row); return v ? <Signed value={v} /> : "—"; },
      };
    }),
    {
      field: "flags", headerName: "Flags", flex: 1, minWidth: 200, sortable: false,
      renderCell: ({ row }) => <>{row.flags.map((f) => <FlagChip key={f} flag={f} campaignId={campaignId} term={view.terms.prior} />)}</>,
    },
  ];
  return <DataTable label="Holdings" columns={columns} rows={view.rows} getRowId={(r) => r.symbol} maxHeight={520} />;
}

function Trades({ rows }: { rows: PortfolioRow[] }) {
  const traded = rows.filter((r) => r.trade);
  const columns: GridColDef<PortfolioRow>[] = [
    { field: "symbol", headerName: "Symbol", minWidth: 100 },
    { field: "side", headerName: "Side", minWidth: 70, valueGetter: (_v, r) => r.trade!.side },
    { field: "shares", headerName: "Shares", type: "number", minWidth: 100, valueGetter: (_v, r) => r.trade!.shares, renderCell: ({ row }) => row.trade!.shares_display },
    { field: "price", headerName: "Price", type: "number", minWidth: 100, valueGetter: (_v, r) => r.trade!.price.raw, renderCell: ({ row }) => `${dash(row.trade!.price)} ${row.trade!.currency}` },
    { field: "value", headerName: "Value", type: "number", minWidth: 120, valueGetter: (_v, r) => r.trade!.value.raw, renderCell: ({ row }) => dash(row.trade!.value) },
    { field: "cost", headerName: "Cost", type: "number", minWidth: 110, valueGetter: (_v, r) => r.trade!.cost.raw, renderCell: ({ row }) => dash(row.trade!.cost) },
  ];
  return (
    <Stack spacing={1}>
      <Stack direction="row" spacing={2} sx={{ alignItems: "center" }}>
        <Typography variant="h6" component="h2">Trade list</Typography>
        <CopyButton text={portfolioLines(rows)} label="Copy trades" />
      </Stack>
      <DataTable label="Trades" columns={columns} rows={traded} getRowId={(r) => r.symbol} />
    </Stack>
  );
}

function NotHeld({ rows }: { rows: NotHeldRow[] }) {
  if (rows.length === 0) return null;
  return (
    <Stack spacing={0.5}>
      <Typography variant="h6" component="h2">Accepted, not held</Typography>
      {rows.map((r) => (
        <Typography key={r.symbol} variant="body2" data-testid={`not-held-${r.symbol}`}>
          {r.symbol}{r.name ? ` (${r.name})` : ""}: {r.reason}
        </Typography>
      ))}
    </Stack>
  );
}

function Evidence({ rows, terms }: { rows: EvidenceRow[]; terms: Record<string, string> }) {
  const columns: GridColDef<EvidenceRow>[] = [
    { field: "signal_id", headerName: "Signal", flex: 1, minWidth: 130 },
    { field: "market", headerName: "Market", minWidth: 80 },
    {
      field: "status", headerName: "Status", minWidth: 110,
      renderCell: ({ row }) => <Chip size="small" label={row.status} color={row.status === "prior" ? "warning" : "default"} variant={row.status === "measured" ? "outlined" : "filled"} />,
    },
    { field: "ic", headerName: "IC", type: "number", minWidth: 90, renderHeader: () => <TermLabel label="IC" term={terms.ic} />, valueGetter: (_v, r) => r.ic.raw, renderCell: ({ row }) => dash(row.ic) },
    { field: "source", headerName: "Source", flex: 1, minWidth: 140 },
    { field: "window_end", headerName: "Window end", minWidth: 110 },
  ];
  return (
    <Stack spacing={1}>
      <Typography variant="h6" component="h2">Evidence</Typography>
      <DataTable label="Evidence" columns={columns} rows={rows} getRowId={(r) => `${r.signal_id}|${r.market}`} />
    </Stack>
  );
}

function PortfolioBody({ view, campaignId }: { view: PortfolioView; campaignId: string }) {
  const s = view.summary;
  const sectorMap = useMemo(() => sectorColors(view.rows, s.sector_weights), [view.rows, s.sector_weights]);
  const names = useMemo(() => weightChart(view.rows, sectorMap), [view.rows, sectorMap]);
  const sectors = useMemo(() => groupChart(s.sector_weights, sectorMap), [s.sector_weights, sectorMap]);
  const regions = useMemo(() => groupChart(s.region_weights, new Map(), REGION_COLOR), [s.region_weights]);
  return (
    <Stack spacing={3}>
      <Box data-testid="portfolio-summary">
        <Facts
          facts={[
            { label: "Formation date", value: s.formation_date },
            { label: "Policy", value: s.policy },
            { label: "Names held", value: s.names_held },
            { label: "Ex-ante volatility", term: view.terms.volatility, value: dash(s.ex_ante_vol) },
            { label: "Cash", value: dash(s.cash) },
            { label: "Account value", value: `${s.account_value.toLocaleString("en-GB")} ${s.base_currency}` },
            { label: "Total trade cost", value: dash(s.total_trade_cost) },
            { label: "Turnover", value: dash(s.turnover) },
            { label: "Binding constraints", value: s.binding.length ? s.binding.join(", ") : "none", clamp: true },
          ]}
        />
      </Box>
      <Box>
        <Typography variant="h6" component="h2">Weights by name (coloured by sector)</Typography>
        <EChart option={names} height={chartHeight(view.rows.length)} />
      </Box>
      <Stack direction={{ xs: "column", md: "row" }} spacing={2}>
        <Box sx={{ flex: 1 }}>
          <Typography variant="subtitle1" component="h2">Sector weights</Typography>
          <EChart option={sectors} height={chartHeight(s.sector_weights.length)} />
        </Box>
        <Box sx={{ flex: 1 }}>
          <Typography variant="subtitle1" component="h2">Region weights</Typography>
          <EChart option={regions} height={chartHeight(s.region_weights.length)} />
        </Box>
      </Stack>
      <Stack spacing={1}>
        <Typography variant="h6" component="h2">Holdings</Typography>
        <Holdings view={view} campaignId={campaignId} />
      </Stack>
      <Trades rows={view.rows} />
      <NotHeld rows={view.not_held} />
      <Evidence rows={view.evidence} terms={view.terms} />
      {view.notes.length > 0 && (
        <Stack spacing={0.5}>
          <Typography variant="h6" component="h2">Notes</Typography>
          {view.notes.map((n) => <Typography key={n} variant="body2">{n}</Typography>)}
        </Stack>
      )}
    </Stack>
  );
}

function Empty({ view }: { view: PortfolioEmpty }) {
  return (
    <Stack spacing={1} data-testid="portfolio-empty">
      <Typography>No portfolio has been built for this campaign yet. Build one with:</Typography>
      <Stack direction="row" spacing={2} sx={{ alignItems: "center" }}>
        <Box component="code" data-testid="portfolio-command" sx={{ fontFamily: "monospace", bgcolor: "action.hover", px: 1, py: 0.5, borderRadius: 1 }}>{view.command}</Box>
        <CopyButton text={view.command} label="Copy command" />
      </Stack>
    </Stack>
  );
}

/** The portfolio tab: loads the campaign's latest portfolio (or the empty state) once per visit. */
export function Portfolio({ campaignId }: { campaignId: string }) {
  const path = routePath(PORTFOLIO, { campaign_id: campaignId });
  const { data, error, busy } = useJson<PortfolioView | PortfolioEmpty>(path);
  if (error) return <Alert severity="error">Could not load the portfolio: {error}</Alert>;
  if (!data) return <Typography>{busy ? "Store busy, retrying…" : "Loading…"}</Typography>;
  return data.kind === "empty" ? <Empty view={data} /> : <PortfolioBody view={data} campaignId={campaignId} />;
}

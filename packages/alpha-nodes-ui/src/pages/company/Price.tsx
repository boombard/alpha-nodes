/**
 * Company Price tab: the price and total-return charts, the price facts (each an anchor
 * `price-<key>`), then the valuation block and its valuation history charts, each gated by its own
 * status. See documentation/design/frontend.md, Views (`CompanyView`, price).
 */
import Alert from "@mui/material/Alert";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { Facts } from "../../generic/Facts";
import { LineChartView } from "../../generic/LineChartView";
import type { CompanyView, Fact as CompanyFact, LineChart } from "../../generic/types/contracts";
import { statusText } from "./status";
import { Anchored, anchorId, Gate } from "./shared";

/** Non-null points of the series with the most (a line needs two to be drawn). */
function mostPoints(chart: LineChart): number {
  return Math.max(0, ...Object.values(chart.series).map((ys) => ys.filter((y) => y != null).length));
}

/** `<date>: <note>` for each point of the chart that has a note, in x order. */
function noteLines(chart: LineChart): string[] {
  return Object.values(chart.notes ?? {}).flatMap((notes) =>
    notes.flatMap((note, i) => (note ? [`${chart.x[i]}: ${note}`] : [])),
  );
}

/** The noted points listed under a chart, so reasons show even when no line is drawn. */
function PointNotes({ chart }: { chart: LineChart }) {
  const lines = noteLines(chart);
  if (lines.length === 0) return null;
  return (
    <Stack component="ul" data-testid="point-notes" sx={{ m: 0, pl: 3 }}>
      {lines.map((line) => <Typography key={line} component="li" variant="body2">{line}</Typography>)}
    </Stack>
  );
}

/**
 * The chart, or, when no series has two values to join, a note saying how few there are (never axes
 * alone); either way followed by the list of noted points.
 */
function ChartOrNote({ chart }: { chart: LineChart }) {
  const n = mostPoints(chart);
  return (
    <Stack spacing={1}>
      {n >= 2 ? (
        <LineChartView chart={chart} />
      ) : (
        <Alert severity="info" icon={false} data-testid="chart-note">
          {chart.title}: not enough values to draw a line ({n} of {chart.x.length} periods have one).
        </Alert>
      )}
      <PointNotes chart={chart} />
    </Stack>
  );
}

function FactBlock({ facts, view, highlight }: { facts: CompanyFact[]; view: CompanyView; highlight: string | null }) {
  return (
    <Facts
      facts={facts.map((f) => ({
        label: f.label,
        term: f.term,
        testId: `fact-${f.key}`,
        value: (
          <Anchored id={anchorId("price", f.key)} highlight={highlight}>
            {f.display ?? statusText(f.status, view.verdict) ?? "—"}
          </Anchored>
        ),
      }))}
    />
  );
}

/**
 * Says which price nodes the viewer computed because no stage of the campaign ran them (design F3:
 * derived deterministically from the run's stored prices, with today's code and the run's params).
 */
function DerivedNote({ nodes }: { nodes: string[] }) {
  if (nodes.length === 0) return null;
  return (
    <Typography variant="caption" color="text.secondary" data-testid="derived-note">
      Computed by the viewer from this run&apos;s stored prices ({nodes.join(", ")}); no stage of the campaign ran these.
    </Typography>
  );
}

/** The price tab; `highlight` is the DOM id a claim was sent to. */
export function Price({ view, highlight }: { view: CompanyView; highlight: string | null }) {
  const p = view.price;
  return (
    <Stack spacing={2}>
      <Gate status={p.status} verdict={view.verdict}>
        <DerivedNote nodes={p.status.derived} />
        {p.charts.map((c) => <ChartOrNote key={c.title} chart={c} />)}
        <FactBlock facts={p.facts} view={view} highlight={highlight} />
      </Gate>
      <Typography variant="h6" component="h2">Valuation</Typography>
      <Gate status={p.valuation_status} verdict={view.verdict}>
        <FactBlock facts={p.valuation_facts} view={view} highlight={highlight} />
        {p.valuation_charts.map((c) => <ChartOrNote key={c.title} chart={c} />)}
      </Gate>
    </Stack>
  );
}

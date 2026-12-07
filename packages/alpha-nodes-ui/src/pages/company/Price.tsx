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

/** The chart, or, when no series has two values to join, a note saying how few there are (never axes alone). */
function ChartOrNote({ chart }: { chart: LineChart }) {
  const n = mostPoints(chart);
  if (n >= 2) return <LineChartView chart={chart} />;
  return (
    <Alert severity="info" icon={false} data-testid="chart-note">
      {chart.title}: not enough values to draw a line ({n} of {chart.x.length} periods have one).
    </Alert>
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

/** The price tab; `highlight` is the DOM id a claim was sent to. */
export function Price({ view, highlight }: { view: CompanyView; highlight: string | null }) {
  const p = view.price;
  return (
    <Stack spacing={2}>
      <Gate status={p.status} verdict={view.verdict}>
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

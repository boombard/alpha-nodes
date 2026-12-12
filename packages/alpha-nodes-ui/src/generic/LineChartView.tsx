/**
 * A cited `LineChart` drawn with ECharts (via `EChart`): one line per series over a date
 * x-axis, with legend and tooltip. Generic: it knows nothing about what the series mean.
 * See documentation/design/frontend.md, App.
 */
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { useTheme, type Theme } from "@mui/material/styles";
import { useMemo } from "react";
import { EChart, type EChartOption } from "./EChart";
import type { LineChart } from "./types/contracts";

/**
 * Tooltip text for one series' point: the value, or "no value", followed by the point's note in
 * brackets when the chart has one (`chart.notes[series][dataIndex]`).
 */
export function pointText(chart: LineChart, name: string, dataIndex: number): string {
  const value = chart.series[name]?.[dataIndex];
  const text = value == null ? "no value" : String(value);
  const note = chart.notes?.[name]?.[dataIndex];
  return note ? `${text} (${note})` : text;
}

/** Series colours, in order, taken from the MUI palette. */
export function seriesColors(theme: Theme): string[] {
  const p = theme.palette;
  return [p.primary, p.secondary, p.success, p.warning, p.error, p.info].map((c) => c.main);
}

/** Name of the invisible series that makes the axis tooltip fire at every date (see below). */
const ANCHOR = "\u0000anchor";

const escapeHtml = (s: string) =>
  s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

/**
 * ECharts options for `chart`: gaps (null y values) break the line, every point shows its
 * note in the tooltip (nulls included, so a note explaining a missing value is visible).
 */
export function lineChartOptions(chart: LineChart, colors: string[]): EChartOption {
  const names = Object.keys(chart.series);
  return {
    color: colors,
    legend: { top: 0, data: names },
    grid: { left: 8, right: 16, top: 32, bottom: 8, containLabel: true },
    tooltip: {
      trigger: "axis",
      // Values are not passed through as-is: the note text lives outside the data. The anchor
      // series below always has a point, so `items` is never empty, even where every line is null.
      formatter: (params: unknown) => {
        const items = params as { seriesName: string; dataIndex: number; marker: string }[];
        if (items.length === 0) return "";
        const index = items[0].dataIndex;
        const date = chart.x[index];
        const rows = names.map((name) => {
          const marker = items.find((p) => p.seriesName === name)?.marker ?? "";
          return `${marker}${escapeHtml(name)}: ${escapeHtml(pointText(chart, name, index))}`;
        });
        return [escapeHtml(date), ...rows].join("<br/>");
      },
    },
    xAxis: { type: "time" },
    yAxis: [
      { type: "value", scale: true, name: chart.y_label ?? undefined, nameLocation: "end", nameTextStyle: { align: "left" } },
      { type: "value", show: false, min: 0, max: 1 },
    ],
    series: [
      ...names.map((name) => ({
      name,
      type: "line" as const,
      showSymbol: false,
      connectNulls: false,
      data: chart.x.map((d, i) => [new Date(d).getTime(), chart.series[name][i] ?? null]),
      })),
      {
        // Invisible, on its own hidden axis (so it cannot move the visible scale), not in the legend.
        name: ANCHOR,
        type: "line" as const,
        yAxisIndex: 1,
        silent: true,
        showSymbol: false,
        lineStyle: { opacity: 0 },
        data: chart.x.map((d) => [new Date(d).getTime(), 0]),
      },
    ],
  };
}

/** Draw `chart`: gaps (null y values) break the line; colours come from the MUI theme palette. */
export function LineChartView({ chart }: { chart: LineChart }) {
  const theme = useTheme();
  const option = useMemo(() => lineChartOptions(chart, seriesColors(theme)), [chart, theme]);
  return (
    <Box>
      <Typography variant="subtitle2">{chart.title}</Typography>
      <EChart option={option} height={300} />
    </Box>
  );
}

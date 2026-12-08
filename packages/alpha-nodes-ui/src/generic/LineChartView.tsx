/**
 * A cited `LineChart` drawn with MUI X Charts (community): one line per series over a date
 * x-axis, with legend and tooltip. Generic: it knows nothing about what the series mean.
 * See documentation/design/frontend.md, App.
 */
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { useTheme } from "@mui/material/styles";
import { LineChart as MuiLineChart } from "@mui/x-charts/LineChart";
import type { LineChart } from "./types/contracts";

/**
 * Tooltip text for one series' points: the value, or "no value", followed by the point's note in
 * brackets when the chart has one (`chart.notes[series][dataIndex]`).
 *
 * Null points need the formatter to run for them too, and it does in @mui/x-charts 9.18.1: the axis
 * tooltip passes `seriesToAdd.data[dataIndex] ?? null` to `valueFormatter`
 * (ChartsTooltip/useAxesTooltip.js:149-180) and shows the row for any string result
 * (ChartsTooltip/ChartsAxisTooltipContent.js:78). Recheck on a library upgrade.
 */
export function pointFormatter(chart: LineChart, name: string) {
  return (value: number | null, { dataIndex }: { dataIndex: number }): string => {
    const text = value == null ? "no value" : String(value);
    const note = chart.notes?.[name]?.[dataIndex];
    return note ? `${text} (${note})` : text;
  };
}

/** Draw `chart`: gaps (null y values) break the line; colours come from the MUI theme palette. */
export function LineChartView({ chart }: { chart: LineChart }) {
  const theme = useTheme();
  const colors = [
    theme.palette.primary.main,
    theme.palette.secondary.main,
    theme.palette.success.main,
    theme.palette.warning.main,
    theme.palette.error.main,
    theme.palette.info.main,
  ];
  return (
    <Box>
      <Typography variant="subtitle2">{chart.title}</Typography>
      <MuiLineChart
        height={300}
        colors={colors}
        xAxis={[{ scaleType: "time", data: chart.x.map((d) => new Date(d)) }]}
        yAxis={[{ label: chart.y_label ?? undefined }]}
        series={Object.entries(chart.series).map(([name, data]) => ({
          id: name,
          label: name,
          data,
          showMark: false,
          connectNulls: false,
          valueFormatter: pointFormatter(chart, name),
        }))}
      />
    </Box>
  );
}

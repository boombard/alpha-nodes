import { screen } from "@testing-library/react";
import { renderWithRun } from "../helpers/render";
import { LineChartView, lineChartOptions, pointText } from "@/generic/LineChartView";
import type { LineChart } from "@/generic/types/contracts";

const chart: LineChart = {
  title: "Prices",
  x: ["2024-01-01", "2024-01-02", "2024-01-03"],
  series: { AAA: [1, 2, null], BBB: [3, 2, 1] },
  y_label: "usd",
};

test("renders the title and a legend entry per series", () => {
  const { container } = renderWithRun(<LineChartView chart={chart} />);
  expect(screen.getByText("Prices")).toBeInTheDocument();
  const svg = container.querySelector("svg");
  expect(svg).not.toBeNull();
  expect(svg!.textContent).toContain("AAA");
  expect(svg!.textContent).toContain("BBB");
});

test("options: one line per series on a time axis, null values kept as gaps", () => {
  const option = lineChartOptions(chart, ["#111", "#222"]);
  const series = option.series as { name: string; connectNulls: boolean; data: [number, number | null][] }[];
  expect(series.slice(0, 2).map((s) => s.name)).toEqual(["AAA", "BBB"]);
  expect(series[0].connectNulls).toBe(false);
  expect(series[0].data[2]).toEqual([new Date("2024-01-03").getTime(), null]);
});

const noted: LineChart = {
  ...chart,
  notes: { AAA: [null, "thin earnings", "no price on or before 2024-01-03"] },
};

test("a point's note joins its value in the tooltip text; a point without one shows the value alone", () => {
  expect(pointText(noted, "AAA", 0)).toBe("1");
  expect(pointText(noted, "AAA", 1)).toBe("2 (thin earnings)");
  expect(pointText(noted, "AAA", 2)).toBe("no value (no price on or before 2024-01-03)");
});

test("a series without notes is formatted as the value alone", () => {
  expect(pointText(noted, "BBB", 0)).toBe("3");
  expect(pointText(chart, "AAA", 2)).toBe("no value");
});

test("the tooltip shows every series with its note at a date where all values are null", () => {
  const allNull: LineChart = {
    ...chart,
    series: { AAA: [null, null, null] },
    notes: { AAA: [null, "thin earnings", null] },
  };
  const option = lineChartOptions(allNull, ["#111"]);
  const series = option.series as { name: string; data: unknown[] }[];
  const anchor = series[series.length - 1];
  expect(anchor.data).toHaveLength(3); // a point per date, so the axis tooltip always fires
  const formatter = (option.tooltip as { formatter: (p: unknown) => string }).formatter;
  const html = formatter([{ seriesName: anchor.name, dataIndex: 1, marker: "" }]);
  expect(html).toContain("2024-01-02");
  expect(html).toContain("AAA: no value (thin earnings)");
  expect(html).not.toContain("anchor");
});

test("a long series gets a zoom bar and no markers; a short one gets markers and no zoom bar", () => {
  const n = 200;
  const long: LineChart = {
    title: "Long",
    x: Array.from({ length: n }, (_, i) => new Date(Date.UTC(2020, 0, 1 + i)).toISOString().slice(0, 10)),
    series: { A: Array.from({ length: n }, (_, i) => i) },
  };
  const longOpt = lineChartOptions(long, ["#111"]);
  expect((longOpt.dataZoom as { type: string }[]).map((z) => z.type)).toEqual(["inside", "slider"]);
  expect((longOpt.series as { showSymbol: boolean }[])[0].showSymbol).toBe(false);
  const shortOpt = lineChartOptions(chart, ["#111", "#222"]);
  expect(shortOpt.dataZoom).toBeUndefined();
  expect((shortOpt.series as { showSymbol: boolean }[])[0].showSymbol).toBe(true);
});

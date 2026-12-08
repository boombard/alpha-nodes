import { screen } from "@testing-library/react";
import { renderWithRun } from "../helpers/render";
import { LineChartView, pointFormatter } from "@/generic/LineChartView";
import type { LineChart } from "@/generic/types/contracts";

const chart: LineChart = {
  title: "Prices",
  x: ["2024-01-01", "2024-01-02", "2024-01-03"],
  series: { AAA: [1, 2, null], BBB: [3, 2, 1] },
  y_label: "usd",
};

test("renders the title and a legend entry per series", () => {
  renderWithRun(<LineChartView chart={chart} />);
  expect(screen.getByText("Prices")).toBeInTheDocument();
  expect(screen.getByText("AAA")).toBeInTheDocument();
  expect(screen.getByText("BBB")).toBeInTheDocument();
});

const noted: LineChart = {
  ...chart,
  notes: { AAA: [null, "thin earnings", "no price on or before 2024-01-03"] },
};

test("a point's note joins its value in the tooltip text; a point without one shows the value alone", () => {
  const fmt = pointFormatter(noted, "AAA");
  expect(fmt(1, { dataIndex: 0 })).toBe("1");
  expect(fmt(2, { dataIndex: 1 })).toBe("2 (thin earnings)");
  expect(fmt(null, { dataIndex: 2 })).toBe("no value (no price on or before 2024-01-03)");
});

test("a series without notes is formatted as the value alone", () => {
  expect(pointFormatter(noted, "BBB")(3, { dataIndex: 0 })).toBe("3");
  expect(pointFormatter(chart, "AAA")(null, { dataIndex: 2 })).toBe("no value");
});

/**
 * The app's one ECharts entry point: a tree-shaken ECharts core with only the chart types and
 * components we register, and a thin React wrapper that owns the chart instance's lifecycle.
 * Chart builders (e.g. `lineChartOptions` in `LineChartView`) produce typed options; this
 * component just draws them. Generic: it knows nothing about what the data means.
 * See documentation/design/frontend.md, App (Charts).
 *
 * New chart types (heatmap, candlestick, ...) are registered in the `use([...])` call below.
 */
import Box from "@mui/material/Box";
import { useTheme } from "@mui/material/styles";
import { BarChart, LineChart } from "echarts/charts";
import { DataZoomComponent, GridComponent, LegendComponent, TooltipComponent } from "echarts/components";
import { init, use, type ComposeOption, type ECharts } from "echarts/core";
import type { BarSeriesOption, LineSeriesOption } from "echarts/charts";
import type {
  DataZoomComponentOption,
  GridComponentOption,
  LegendComponentOption,
  TooltipComponentOption,
} from "echarts/components";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef } from "react";

// SVG rather than canvas: crisp at any zoom, text stays selectable, and it renders under jsdom.
use([BarChart, LineChart, GridComponent, LegendComponent, TooltipComponent, DataZoomComponent, SVGRenderer]);

/** The options the registered chart types and components accept; grows with `use([...])`. */
export type EChartOption = ComposeOption<
  LineSeriesOption | BarSeriesOption | GridComponentOption | LegendComponentOption | TooltipComponentOption | DataZoomComponentOption
>;

/**
 * Draw `option` in a box of the given height. The chart follows the container width, is
 * re-created when the MUI colour mode changes (ECharts themes are fixed at init) and is
 * disposed on unmount.
 */
export function EChart({ option, height = 300 }: { option: EChartOption; height?: number }) {
  const theme = useTheme();
  const ref = useRef<HTMLDivElement>(null);
  const chart = useRef<ECharts | null>(null);
  const mode = theme.palette.mode;

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const instance = init(el, mode === "dark" ? "dark" : undefined, {
      renderer: "svg",
      // jsdom (and a not-yet-laid-out container) reports width 0; fall back so init never warns.
      width: el.clientWidth || 600,
      height,
    });
    chart.current = instance;
    const observer = new ResizeObserver(() => instance.resize({ width: el.clientWidth || 600 }));
    observer.observe(el);
    return () => {
      observer.disconnect();
      instance.dispose();
      chart.current = null;
    };
  }, [mode, height]);

  useEffect(() => {
    // Re-run after the instance effect above, which also runs when `mode` changes.
    chart.current?.setOption({ backgroundColor: "transparent", ...option }, true);
  }, [option, mode, height]);

  return <Box ref={ref} sx={{ width: "100%", height }} />;
}

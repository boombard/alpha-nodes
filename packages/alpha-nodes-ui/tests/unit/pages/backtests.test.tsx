import { act, screen, within } from "@testing-library/react";
import { App } from "@/App";
import { seriesOption } from "@/pages/backtests/BacktestPage";
import { loadBacktest, loadBacktests } from "../helpers/fixture";
import { renderThemed } from "../helpers/render";

const view = loadBacktest();

function stubApi() {
  const answers: Record<string, unknown> = {
    "/api/backtests": loadBacktests(),
    [`/api/backtests/${view.id}`]: view,
  };
  vi.stubGlobal("fetch", vi.fn(async (path: string) => (path in answers ? new Response(JSON.stringify(answers[path])) : new Response("{}", { status: 404 }))));
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.location.hash = "";
});

test("the list links each stored backtest", async () => {
  stubApi();
  window.location.hash = "#/backtests";
  renderThemed(<App />);
  const grid = await screen.findByRole("grid", { name: "Backtests" });
  expect(within(grid).getByRole("link", { name: view.id })).toHaveAttribute("href", `#/backtests/${view.id}`);
});

test("the page shows the biases, the performance table, both charts and the holdings", async () => {
  stubApi();
  window.location.hash = `#/backtests/${view.id}`;
  renderThemed(<App />);
  expect(await screen.findByLabelText("Biases and assumptions")).toHaveTextContent(/Survivorship/);
  const perf = screen.getByRole("grid", { name: "Performance" });
  expect(within(perf).getAllByRole("row")).toHaveLength(view.performance.length + 1);
  expect(screen.getByText("Net NAV (from 1.0)")).toBeInTheDocument();
  expect(screen.getByText("Drawdown")).toBeInTheDocument();
  const holdings = screen.getByRole("grid", { name: "Holdings" });
  const last = view.holdings[Object.keys(view.holdings)[0]].at(-1)!;
  expect(within(holdings).getAllByRole("row")).toHaveLength(last.positions.length + 1);
  expect(screen.getByRole("slider", { name: "Month" })).toBeInTheDocument();
  await act(async () => {});
});

test("the NAV option has a line per arm and benchmark, and a log axis on request", () => {
  const linear = seriesOption(view.nav, ["#000"]);
  const log = seriesOption(view.nav, ["#000"], { log: true });
  expect((linear.series as { name: string }[]).map((s) => s.name).sort()).toEqual(Object.keys(view.nav).sort());
  expect((linear.yAxis as { type: string }).type).toBe("value");
  expect((log.yAxis as { type: string }).type).toBe("log");
});

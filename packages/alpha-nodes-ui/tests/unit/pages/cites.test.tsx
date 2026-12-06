import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { hashList, renderWithRun } from "../helpers/render";
import { loadToyRun, runHash } from "../helpers/fixture";
import { RunCandidatePage } from "@/pages/RunCandidate";

test("a cite link opens the cited value", async () => {
  renderWithRun((r) => <RunCandidatePage id="S1" run={r} list={hashList()} />);
  const links = screen.getAllByRole("button", { name: "growth_rate" });
  await userEvent.click(links[0]);
  const dialog = screen.getByRole("dialog", { name: /growth_rate/ });
  expect(within(dialog).getByText(/0\.1244/)).toBeInTheDocument();
});

test("a table cite renders as a table", async () => {
  const run = loadToyRun();
  const id = Object.keys(run.cited)[0];
  run.cited[id] = {
    ...run.cited[id],
    kind: "frame",
    json_value: {},
    table: { columns: ["t", "v"], rows: [[1, 2.5]], total_rows: 9, truncated: true, units: {}, display_rows: null },
  };
  renderWithRun((r) => <RunCandidatePage id="S1" run={r} list={hashList()} />, run);
  await userEvent.click(screen.getAllByRole("button", { name: "growth_rate" })[0]);
  const dialog = screen.getByRole("dialog");
  expect(within(dialog).getByRole("columnheader", { name: "v" })).toBeInTheDocument();
  expect(within(dialog).getByText(/1 of 9 rows/)).toBeInTheDocument();
});

test("a null cite shows unresolved", () => {
  const run = loadToyRun();
  const s1 = run.candidates.find((c) => c.id === "S1")!;
  s1.claims[0].cites = { growth_rate: null };
  renderWithRun((r) => <RunCandidatePage id="S1" run={r} list={hashList()} />, run);
  expect(screen.getByText("growth_rate (unresolved)")).toBeInTheDocument();
});


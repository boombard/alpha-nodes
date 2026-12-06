import runView from "../../../fixtures/run-view.json";
import runs from "../../../fixtures/runs.json";
import type { RunListItem, RunView } from "@/generic/types/contracts";

/** A fresh deep copy of the generated toy run (`fixtures/run-view.json`), safe for tests to mutate. */
export function loadToyRun(): RunView {
  return structuredClone(runView) as unknown as RunView;
}

/** A fresh copy of the generated runs list (`fixtures/runs.json`: the toy run and a finance campaign's runs). */
export function loadRunList(): RunListItem[] {
  return structuredClone(runs) as unknown as RunListItem[];
}

/** The toy run's id (generated per fixture build, so tests read it instead of hard-coding it). */
export const RUN_ID = loadToyRun().summary.run_id;

/** `#/runs/<toy run id>` plus `path` (e.g. "/candidate/S1?sort=share:asc"). */
export const runHash = (path = "") => `#/runs/${RUN_ID}${path}`;

/**
 * The run candidate table: its columns as plain data and the one candidate order (presets, then
 * `generic/listOrder`) that the summary grid and the candidate page's Previous/Next both use.
 * See documentation/design/frontend.md, App.
 */
import { orderedIds, orderedRows, type ColumnSpec } from "../generic/listOrder";
import type { ListState } from "../generic/listState";
import type { CandidateView, RunView } from "../generic/types/contracts";
import { PRESETS, reviewFlagCount } from "./presets";

/** The columns for a run: id, the numeric dossier columns, one status column per lens, review flags. */
export function columnSpecs(view: RunView): ColumnSpec<CandidateView>[] {
  const num = (field: string, headerName: string, value: ColumnSpec<CandidateView>["value"], digits = 2): ColumnSpec<CandidateView> => ({
    field, headerName, type: "number", digits, value,
  });
  const lenses = [...new Set(view.candidates.flatMap((c) => Object.keys(c.record.dossier.coverage)))].sort();
  return [
    { field: "id", headerName: "Candidate", type: "string", digits: 0, value: (c) => c.id },
    num("overall", "Overall", (c) => c.record.dossier.overall_stance),
    num("direction", "Direction", (c) => c.record.dossier.direction ?? null),
    num("share", "Evidence share", (c) => c.record.dossier.evidence_share ?? null),
    num("agreement", "Agreement", (c) => c.record.dossier.agreement),
    ...lenses.map((lens): ColumnSpec<CandidateView> => ({
      field: `lens:${lens}`,
      headerName: lens,
      type: "string",
      digits: 0,
      value: (c) => c.record.dossier.coverage[lens] ?? null,
    })),
    num("flags", "Review flags", reviewFlagCount, 0),
  ];
}

/** The candidates passing the state's active presets (unknown preset ids are ignored). */
function presetFiltered(view: RunView, state: ListState): CandidateView[] {
  const active = PRESETS.filter((p) => state.presets.includes(p.id));
  return view.candidates.filter((c) => active.every((p) => p.matches(c)));
}

/** Candidates after the presets, quick search and column filters, then the sort. */
export function orderedCandidates(view: RunView, state: ListState): CandidateView[] {
  return orderedRows(presetFiltered(view, state), columnSpecs(view), state);
}

/** Ids of `orderedCandidates`: the order the grid shows and Previous/Next walks. */
export function orderedCandidateIds(view: RunView, state: ListState): string[] {
  return orderedIds(presetFiltered(view, state), columnSpecs(view), state, (c) => c.id);
}

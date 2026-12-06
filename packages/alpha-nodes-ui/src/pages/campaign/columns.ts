/**
 * The campaign table's columns as plain data and its one company order: the companies grid and the
 * company page's Previous/Next both call `orderedCompanyIds`, so they can never disagree. The
 * columns are the table's declared ones plus the row's outcome, deciding stage, rule and reason.
 * See documentation/design/frontend.md, App (list state in the URL and the shared order).
 */
import { orderedIds, orderedRows, type ColumnSpec } from "../../generic/listOrder";
import type { ListState } from "../../generic/listState";
import type { Cell, CampaignRow, CampaignTable, CampaignView } from "../../generic/types/contracts";

/** The preset chips of the companies tab; "all" is the absence of a preset. */
export const COMPANY_PRESETS = [
  { id: "accepted", label: "Accepted" },
  { id: "rejected", label: "Rejected" },
] as const;

/** Id of a companies preset chip. */
export type CompanyPresetId = (typeof COMPANY_PRESETS)[number]["id"];

/** The stage whose pass accepts a company: `review` when the campaign has one, else `acceptance`. */
export type FinalStage = "review" | "acceptance";

/** The final stage of a campaign: `review` when its stored config has a review step, else `acceptance`. */
export function finalStageOf(view: CampaignView): FinalStage {
  const campaign = view.config.campaign as { review?: unknown } | undefined;
  return campaign?.review ? "review" : "acceptance";
}

/** Whether the company's last decision is a pass at the final stage (mirrors the campaign view's `accepted`). */
export function isAccepted(row: CampaignRow, finalStage: FinalStage): boolean {
  return row.outcome === "pass" && row.stage === finalStage;
}

/** What a cell shows: its carried `display`, or why it is empty ("not fetched", "failed", ...). */
export function cellShown(cell: Cell | undefined): string {
  if (!cell) return "—";
  if (cell.status !== "ok") return cell.status.replace("_", " ");
  return cell.display ?? "—";
}

/**
 * The table's columns for the grid and the order function: the company id, the declared columns
 * (`value` is the cell's raw value, null when it is not there; `text` its shown display, which quick search matches), then outcome, deciding stage,
 * rule, reason and the dossier's overall stance.
 */
export function campaignColumnSpecs(table: CampaignTable): ColumnSpec<CampaignRow>[] {
  const text = (field: string, headerName: string, value: ColumnSpec<CampaignRow>["value"]): ColumnSpec<CampaignRow> => ({
    field, headerName, type: "string", digits: 0, value,
  });
  return [
    text("candidate", "Company", (r) => r.candidate),
    ...table.columns.map((c): ColumnSpec<CampaignRow> => ({
      field: c.key,
      headerName: c.label,
      type: c.numeric ? "number" : "string",
      digits: 2,
      text: (r) => cellShown(r.cells[c.key]),
      value: (r) => {
        const raw = r.cells[c.key]?.raw ?? null;
        if (c.numeric) return typeof raw === "number" ? raw : null;
        return raw == null ? null : String(raw);
      },
    })),
    text("outcome", "Outcome", (r) => r.outcome),
    text("stage", "Deciding stage", (r) => r.stage),
    text("rule", "Rule", (r) => r.rule),
    text("reason", "Reason", (r) => r.reason),
    { field: "overall_stance", headerName: "Overall stance", type: "number", digits: 2, value: (r) => r.overall_stance },
  ];
}

/** The rows passing the state's preset (accepted / rejected; none means all). */
function presetFiltered(table: CampaignTable, state: ListState, finalStage: FinalStage): CampaignRow[] {
  const accepted = state.presets.includes("accepted");
  const rejected = state.presets.includes("rejected");
  return table.rows.filter(
    (r) => (!accepted || isAccepted(r, finalStage)) && (!rejected || r.outcome === "reject"),
  );
}

/** The table's rows after the preset, quick search and column filters, then the sort. */
export function orderedCompanies(
  table: CampaignTable,
  state: ListState,
  finalStage: FinalStage,
): CampaignRow[] {
  return orderedRows(presetFiltered(table, state, finalStage), campaignColumnSpecs(table), state);
}

/** Candidate ids of `orderedCompanies`: the order the grid shows and the company page's Previous/Next walks. */
export function orderedCompanyIds(
  table: CampaignTable,
  state: ListState,
  finalStage: FinalStage,
): string[] {
  return orderedIds(presetFiltered(table, state, finalStage), campaignColumnSpecs(table), state, (r) => r.candidate);
}

/**
 * The order of a filterable, sortable list of rows: quick search, column filters, then sort.
 * One pure function used by a list page's grid and by a detail page's Previous/Next, so they can
 * never disagree. Generic over the row type: callers describe their columns as `ColumnSpec`s and
 * apply any domain presets to the rows before calling `orderedIds`.
 * See documentation/design/frontend.md, App (list state in the URL and the shared order).
 */
import { fmt } from "./format";
import type { ColumnFilter, ListState } from "./listState";

/**
 * One table column as plain data, shared by the grid and by `orderedIds` so both always agree.
 * `value` is null for a missing value (shown as an em dash, sorted last). `text`, when given, is
 * the text the grid shows for the row (a carried display string); quick search matches it, while
 * sort and filters keep using `value`.
 */
export interface ColumnSpec<R> {
  field: string;
  headerName: string;
  type: "string" | "number";
  /** Decimal places when a number is shown as text (quick search matches the shown text). */
  digits: number;
  value: (row: R) => string | number | null;
  text?: (row: R) => string;
}

/** The text a cell shows (and quick search matches against). */
export function cellText<R>(spec: ColumnSpec<R>, row: R): string {
  if (spec.text) return spec.text(row);
  const v = spec.value(row);
  if (v == null) return "—";
  return typeof v === "number" ? fmt(v, spec.digits) : v;
}

const NO_VALUE_OPERATORS = new Set(["isEmpty", "isNotEmpty"]);

/** Whether `v` passes a DataGrid-style column filter; incomplete filters (no value) pass everything. */
function passes<R>(spec: ColumnSpec<R>, v: string | number | null, f: ColumnFilter): boolean {
  const { operator: op, value } = f;
  if (op === "isEmpty") return v == null || v === "";
  if (op === "isNotEmpty") return !(v == null || v === "");
  if (!NO_VALUE_OPERATORS.has(op) && value === "") return true;
  if (op === "isAnyOf") {
    const items = (JSON.parse(value) as unknown[]).map(String);
    return v != null && items.includes(String(v));
  }
  if (v == null) return op === "!=" || op === "doesNotEqual" || op === "doesNotContain";
  if (spec.type === "number") {
    const n = Number(value);
    const x = v as number;
    switch (op) {
      case "=": return x === n;
      case "!=": return x !== n;
      case ">": return x > n;
      case ">=": return x >= n;
      case "<": return x < n;
      case "<=": return x <= n;
      default: return true;
    }
  }
  const s = String(v).toLowerCase();
  const t = value.toLowerCase();
  switch (op) {
    case "contains": return s.includes(t);
    case "doesNotContain": return !s.includes(t);
    case "equals": return s === t;
    case "doesNotEqual": return s !== t;
    case "startsWith": return s.startsWith(t);
    case "endsWith": return s.endsWith(t);
    default: return true;
  }
}

/** Ascending comparison with missing values last; direction is applied by the caller to present values only. */
function compare(a: string | number | null, b: string | number | null, sign: 1 | -1): number {
  if (a == null || b == null) return a == null ? (b == null ? 0 : 1) : -1;
  const c = typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b));
  return sign * c;
}

/** `rows` after the state's quick search and column filters, then its sort (stable; missing values last). */
export function orderedRows<R>(rows: R[], columns: ColumnSpec<R>[], state: ListState): R[] {
  const byField = new Map(columns.map((s) => [s.field, s]));
  const tokens = state.q.toLowerCase().split(/\s+/).filter(Boolean);
  const filters = state.filters.filter((f) => byField.has(f.field));
  const kept = rows.filter(
    (r) =>
      tokens.every((t) => columns.some((s) => cellText(s, r).toLowerCase().includes(t))) &&
      filters.every((f) => passes(byField.get(f.field)!, byField.get(f.field)!.value(r), f)),
  );
  const sortSpec = state.sort ? byField.get(state.sort.field) : undefined;
  if (!sortSpec || !state.sort) return kept;
  const sign = state.sort.dir === "desc" ? -1 : 1;
  return kept
    .map((r, i) => ({ r, i, v: sortSpec.value(r) }))
    .sort((x, y) => compare(x.v, y.v, sign) || x.i - y.i)
    .map((x) => x.r);
}

/** Ids of `orderedRows`: the order a grid shows and Previous/Next walks. */
export function orderedIds<R>(rows: R[], columns: ColumnSpec<R>[], state: ListState, id: (r: R) => string): string[] {
  return orderedRows(rows, columns, state).map(id);
}

/** Where `id` sits in an ordered id list: index (-1 if absent), list size and its neighbours. */
export function listNeighbours(ids: string[], id: string) {
  const index = ids.indexOf(id);
  return {
    index,
    total: ids.length,
    prev: index > 0 ? ids[index - 1] : null,
    next: index >= 0 && index < ids.length - 1 ? ids[index + 1] : null,
  };
}

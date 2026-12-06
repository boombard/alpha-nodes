import { cellText, listNeighbours, orderedIds, type ColumnSpec } from "@/generic/listOrder";
import { EMPTY_LIST, type ListState } from "@/generic/listState";

interface Row { name: string; size: number | null }

const rows: Row[] = [
  { name: "b", size: 2 }, { name: "a", size: null }, { name: "c", size: 1 }, { name: "d", size: 3 },
];
const columns: ColumnSpec<Row>[] = [
  { field: "name", headerName: "Name", type: "string", digits: 0, value: (r) => r.name },
  { field: "size", headerName: "Size", type: "number", digits: 1, value: (r) => r.size },
];
const ids = (state: Partial<ListState>) => orderedIds(rows, columns, { ...EMPTY_LIST, ...state }, (r) => r.name);

test("orderedIds works over any row type and keeps input order without a sort", () => {
  expect(ids({})).toEqual(["b", "a", "c", "d"]);
});

test("sorting puts missing values last in both directions", () => {
  expect(ids({ sort: { field: "size", dir: "asc" } })).toEqual(["c", "b", "d", "a"]);
  expect(ids({ sort: { field: "size", dir: "desc" } })).toEqual(["d", "b", "c", "a"]);
});

test("quick search matches the shown text and column filters apply", () => {
  expect(ids({ q: "2.0" })).toEqual(["b"]);
  expect(ids({ filters: [{ field: "size", operator: ">", value: "1" }] })).toEqual(["b", "d"]);
  expect(ids({ filters: [{ field: "size", operator: "isEmpty", value: "" }] })).toEqual(["a"]);
});

test("cellText shows an em dash for a missing value", () => {
  expect(cellText(columns[1], rows[1])).toBe("—");
  expect(cellText(columns[1], rows[0])).toBe("2.0");
});

test("listNeighbours gives neighbours and handles an absent id", () => {
  expect(listNeighbours(["x", "y", "z"], "y")).toEqual({ index: 1, total: 3, prev: "x", next: "z" });
  expect(listNeighbours(["x"], "q")).toEqual({ index: -1, total: 1, prev: null, next: null });
});

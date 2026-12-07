/**
 * Campaign companies tab: a DataGrid of the campaign table with accepted / rejected / all chips,
 * quick search, column filters and sort, all kept in the hash URL (`generic/listState`). The row
 * order is `orderedCompanies`, the same one the company page's Previous/Next walks. A row opens
 * the company page carrying the list state. See documentation/design/frontend.md, App.
 */
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import type { GridColDef, GridFilterModel, GridSortModel } from "@mui/x-data-grid";
import { useMemo } from "react";
import { DataTable } from "../../generic/DataTable";
import { TermLabel } from "../../generic/glossary/TermLabel";
import { cellText } from "../../generic/listOrder";
import type { ListState } from "../../generic/listState";
import type { CampaignRow, CampaignTable } from "../../generic/types/contracts";
import { campaignHref, companyHref, replaceHash } from "../../router";
import { cellShown, COMPANY_PRESETS, campaignColumnSpecs, orderedCompanies, type CompanyPresetId, type FinalStage } from "./columns";

/**
 * The companies tab.
 *
 * @param finalStage the stage whose pass accepts a company (from the campaign config).
 * @param list the companies list state parsed from the hash.
 */
export function Companies({
  campaignId, table, finalStage, list,
}: { campaignId: string; table: CampaignTable; finalStage: FinalStage; list: ListState }) {
  const specs = useMemo(() => campaignColumnSpecs(table), [table]);
  const termByField = useMemo(() => new Map(table.columns.map((c) => [c.key, c.term])), [table]);
  const rows = useMemo(() => orderedCompanies(table, list, finalStage), [table, list, finalStage]);

  const update = (next: Partial<ListState>) => replaceHash(campaignHref(campaignId, "companies", { ...list, ...next }));
  const choose = (id: CompanyPresetId | null) => update({ presets: id ? [id] : [] });
  const active = COMPANY_PRESETS.find((p) => list.presets.includes(p.id))?.id ?? null;

  const columns: GridColDef<CampaignRow>[] = specs.map((spec) => ({
    field: spec.field,
    headerName: spec.headerName,
    renderHeader: () => <TermLabel label={spec.headerName} term={termByField.get(spec.field)} />,
    type: spec.type,
    flex: 1,
    minWidth: spec.field === "candidate" ? 110 : 120,
    valueGetter: (_v, row) => spec.value(row),
    renderCell: ({ row }) => {
      if (spec.field === "candidate") {
        return <Link data-testid="candidate-link" href={companyHref(campaignId, row.candidate, list)}>{row.candidate}</Link>;
      }
      const cell = row.cells[spec.field];
      return (
        <span data-testid={`cell-${row.candidate}-${spec.field}`}>
          {cell ? cellShown(cell) : cellText(spec, row)}
        </span>
      );
    },
  }));

  const sortModel: GridSortModel = list.sort ? [{ field: list.sort.field, sort: list.sort.dir }] : [];
  const filterModel: GridFilterModel = {
    items: list.filters.map((f, i) => ({ id: i, field: f.field, operator: f.operator, value: f.value === "" ? undefined : f.value })),
    quickFilterValues: list.q.split(/\s+/).filter(Boolean),
  };

  return (
    <Stack spacing={2}>
      <Stack direction="row" spacing={1} role="group" aria-label="Company filters">
        {COMPANY_PRESETS.map((p) => (
          <Chip
            key={p.id}
            label={p.label}
            color={active === p.id ? "primary" : "default"}
            variant={active === p.id ? "filled" : "outlined"}
            onClick={() => choose(p.id)}
          />
        ))}
        <Chip label="All" color={active === null ? "primary" : "default"} variant={active === null ? "filled" : "outlined"} onClick={() => choose(null)} />
      </Stack>
      <DataTable
        label="Companies"
        columns={columns}
        rows={rows}
        getRowId={(r) => r.candidate}
        footer
        maxHeight={640}
        showToolbar
        sortingMode="server"
        filterMode="server"
        sortModel={sortModel}
        onSortModelChange={(m) => update({ sort: m[0]?.sort ? { field: m[0].field, dir: m[0].sort } : null })}
        filterModel={filterModel}
        onFilterModelChange={(m) =>
          update({
            q: (m.quickFilterValues ?? []).join(" "),
            filters: m.items.map((i) => ({
              field: i.field,
              operator: i.operator,
              value: i.value == null ? "" : Array.isArray(i.value) ? JSON.stringify(i.value) : String(i.value),
            })),
          })
        }
        onRowClick={({ row }) => { window.location.hash = companyHref(campaignId, row.candidate, list); }}
      />
    </Stack>
  );
}

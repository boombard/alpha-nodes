/** The sector x listing-country grid: accepted / evaluated counts per cell, from the campaign table's rows. */
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import { useMemo } from "react";
import type { CampaignRow } from "../../generic/types/contracts";
import { cellShown } from "./columns";

/** Row key, column key and counts of the grid, built from the rows' `sector` and `listing_country` cells. */
function tally(rows: CampaignRow[], accepted: ReadonlySet<string>) {
  const counts = new Map<string, { accepted: number; evaluated: number }>();
  const sectors = new Set<string>();
  const countries = new Set<string>();
  for (const r of rows) {
    const sector = cellShown(r.cells.sector);
    const country = cellShown(r.cells.listing_country);
    sectors.add(sector);
    countries.add(country);
    const c = counts.get(`${sector}-${country}`) ?? { accepted: 0, evaluated: 0 };
    c.evaluated += 1;
    if (accepted.has(r.candidate)) c.accepted += 1;
    counts.set(`${sector}-${country}`, c);
  }
  return { counts, sectors: [...sectors].sort(), countries: [...countries].sort() };
}

/**
 * Accepted / evaluated per sector (rows) and listing country (columns); empty cells are blank.
 *
 * @param accepted ids of the accepted companies (the campaign view's `accepted`).
 */
export function StrataGrid({ rows, accepted }: { rows: CampaignRow[]; accepted: ReadonlySet<string> }) {
  const { counts, sectors, countries } = useMemo(() => tally(rows, accepted), [rows, accepted]);
  return (
    <Table size="small" aria-label="Sector by listing country">
      <TableHead>
        <TableRow>
          <TableCell>Sector \ country</TableCell>
          {countries.map((c) => <TableCell key={c} align="right">{c}</TableCell>)}
        </TableRow>
      </TableHead>
      <TableBody>
        {sectors.map((s) => (
          <TableRow key={s}>
            <TableCell component="th" scope="row">{s}</TableCell>
            {countries.map((c) => {
              const n = counts.get(`${s}-${c}`);
              return (
                <TableCell key={c} align="right" data-testid={n ? `grid-cell-${s}-${c}` : undefined}>
                  {n ? `${n.accepted} / ${n.evaluated}` : ""}
                </TableCell>
              );
            })}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

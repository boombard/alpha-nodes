/**
 * Company Financials tab: the statement table (line items x fiscal years) with currency, scale,
 * provider and period ends in the caption, and a caveat marker with a tooltip on affected cells.
 * Each line is an anchor (`financials-<key>`). Not `ok` means the status text and no table. See
 * documentation/design/frontend.md, Views (`CompanyView`, financials).
 */
import Stack from "@mui/material/Stack";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { TermLabel } from "../../generic/glossary/TermLabel";
import type { CompanyView } from "../../generic/types/contracts";
import { anchorId, Gate } from "./shared";

/** The statement; `highlight` is the DOM id of the line a claim was sent to. */
export function Financials({ view, highlight }: { view: CompanyView; highlight: string | null }) {
  const f = view.financials;
  return (
    <Gate status={f.status} verdict={view.verdict}>
      <Stack spacing={1}>
        <TableContainer>
          <Table size="small" aria-label="Financial statements">
            <caption>
              {[f.currency && f.scale ? `${f.currency}, ${f.scale}` : (f.currency ?? f.scale), f.provider && `provider ${f.provider}`,
                `period ends ${f.periods.join(", ")}`].filter(Boolean).join(" · ")}
            </caption>
            <TableHead>
              <TableRow>
                <TableCell>Line item</TableCell>
                {f.periods.map((p) => <TableCell key={p} align="right">{p.slice(0, 4)}</TableCell>)}
              </TableRow>
            </TableHead>
            <TableBody>
              {f.lines.map((line) => {
                const id = anchorId("financials", line.key);
                return (
                  <TableRow key={line.key} id={id} data-testid={id} data-highlighted={highlight === id ? "true" : undefined}
                    sx={{ "&[data-highlighted='true']": { outline: 2, outlineStyle: "solid", outlineColor: "warning.main", bgcolor: "action.hover" } }}>
                    <TableCell component="th" scope="row"><TermLabel label={line.label} term={line.term} /></TableCell>
                    {f.periods.map((p, i) => {
                      const caveats = line.caveats[i] ?? [];
                      return (
                        <TableCell key={p} align="right" data-testid={`${id}-${p}`}>
                          {line.display[i] ?? "—"}
                          {caveats.length > 0 && (
                            <Tooltip title={caveats.join("; ")}>
                              <span aria-label={`caveats: ${caveats.join("; ")}`} data-testid={`caveat-${line.key}-${p}`}> †</span>
                            </Tooltip>
                          )}
                        </TableCell>
                      );
                    })}
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </TableContainer>
        {f.notes.map((n) => <Typography key={n} variant="caption" color="text.secondary">{n}</Typography>)}
      </Stack>
    </Gate>
  );
}

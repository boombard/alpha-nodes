/**
 * Company Data tab: for each dataset the provider, row count, latest known date and suspect rows,
 * plus the FX notes. A dataset that was not gathered says why instead. See
 * documentation/design/frontend.md, Views (`CompanyView`, data).
 */
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import CardHeader from "@mui/material/CardHeader";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import type { GridColDef } from "@mui/x-data-grid";
import { DataTable } from "../../generic/DataTable";
import { Facts } from "../../generic/Facts";
import type { CompanyView, DatasetProvenance } from "../../generic/types/contracts";
import { Gate } from "./shared";

function SuspectRows({ rows }: { rows: DatasetProvenance["suspect_rows"] }) {
  const keys = [...new Set(rows.flatMap((r) => Object.keys(r)))];
  const columns: GridColDef[] = keys.map((k) => ({
    field: k, headerName: k, flex: 1, minWidth: 100,
    valueFormatter: (v: unknown) => (v == null ? "—" : typeof v === "object" ? JSON.stringify(v) : String(v)),
  }));
  return <DataTable label="Suspect rows" columns={columns} rows={rows.map((r, i) => ({ id: i, ...r }))} />;
}

/** The data tab. */
export function Data({ view }: { view: CompanyView }) {
  return (
    <Gate status={view.data.status} verdict={view.verdict}>
      <Stack spacing={2}>
        {view.data.datasets.map((d) => (
          <Card key={d.node} variant="outlined" component="section" aria-label={`Dataset ${d.dataset}`}>
            <CardHeader title={d.dataset} sx={{ pb: 0 }} />
            <CardContent>
              <Gate status={d.status} verdict={view.verdict}>
                <Facts facts={[
                  { label: "Provider", value: d.provider ?? "—" },
                  { label: "Rows", value: String(d.rows) },
                  { label: "Latest known", value: d.known_at_max ?? "—" },
                  { label: "Suspect rows", value: String(d.suspect_rows.length) },
                ]} />
                {d.suspect_rows.length > 0 && <SuspectRows rows={d.suspect_rows} />}
              </Gate>
            </CardContent>
          </Card>
        ))}
        {view.data.fx_notes.map((n) => <Typography key={n} variant="body2">{n}</Typography>)}
      </Stack>
    </Gate>
  );
}

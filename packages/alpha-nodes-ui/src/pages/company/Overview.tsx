/**
 * Company Overview tab: for every section whether its data is
 * there (or why not), so nothing is a silent blank. See documentation/design/frontend.md, Views
 * (`CompanyView`).
 */
import Alert from "@mui/material/Alert";
import Stack from "@mui/material/Stack";
import type { CompanyView, SectionStatus } from "../../generic/types/contracts";
import { statusText } from "./status";

/** One status line per section: "<name>: ok" or the status text. */
export function Overview({ view }: { view: CompanyView }) {
  const rows: [string, SectionStatus][] = [
    ["Financials", view.financials.status],
    ["Price", view.price.status],
    ["Valuation", view.price.valuation_status],
    ["Verdicts & claims", view.verdicts.status],
    ["Review", view.review.status],
    ["Data", view.data.status],
  ];
  const v = view.verdict; // the decision itself is the verdict strip's headline
  return (
    <Stack spacing={1}>
      {rows.map(([name, status]) => {
        const text = statusText(status, v);
        return (
          <Alert key={name} severity={status.state === "failed" ? "error" : text ? "info" : "success"} icon={false} sx={{ py: 0 }}>
            <strong>{name}:</strong> {text ?? "ok"}
          </Alert>
        );
      })}
    </Stack>
  );
}

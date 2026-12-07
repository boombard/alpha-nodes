/**
 * Company Verdicts & claims tab: one card per lens with its claims and flags. A cite chip opens
 * the cited value (the carried `Cites` dialog); when the value is also shown on another tab
 * (`VerdictsSection.anchors`) a "show in <tab>" action switches there and highlights it. See
 * documentation/design/frontend.md, Views (`CompanyView`, verdicts and claims) and App.
 */
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import { Cites } from "../../generic/Cites";
import type { CompanyView } from "../../generic/types/contracts";
import { COMPANY_TABS, type CompanyTab } from "../../router";
import { FlagItem, VerdictCard, type RenderCites } from "../shared/cards";
import { Gate } from "./shared";

/** Tab labels, shared with the page's tab bar. */
export const COMPANY_TAB_LABELS: Record<CompanyTab, string> = {
  overview: "Overview", financials: "Financials", price: "Price", verdicts: "Verdicts & claims", review: "Review", data: "Data",
};

/** Where a cite is shown on another tab, if anywhere: `anchors[id]` is "<tab>#<anchor>". */
function elsewhere(id: string | null, anchors: Record<string, string>): { tab: CompanyTab; anchor: string } | null {
  const [tab, anchor] = (id ? anchors[id] : undefined)?.split("#", 2) ?? [];
  const known = COMPANY_TABS.find((t) => t === tab);
  return known && known !== "verdicts" && anchor ? { tab: known, anchor } : null;
}

/** Renders `cites` with each chip followed by its own "show in <tab>" action where there is one. */
function citesWithShow(view: CompanyView, onShow: (tab: CompanyTab, anchor: string) => void): RenderCites {
  return (cites) => (
    <Stack direction="row" spacing={0.5} useFlexGap component="span" sx={{ display: "inline-flex", flexWrap: "wrap", alignItems: "center" }}>
      {Object.entries(cites).map(([cite, id]) => {
        const place = elsewhere(id, view.verdicts.anchors);
        return (
          <Box key={cite} component="span" sx={{ display: "inline-flex", alignItems: "center" }}>
            <Cites cites={{ [cite]: id }} cited={view.verdicts.cited} />
            {place && (
              <Button size="small" aria-label={`show ${cite} in ${COMPANY_TAB_LABELS[place.tab]}`} onClick={() => onShow(place.tab, place.anchor)}>
                show in {COMPANY_TAB_LABELS[place.tab]}
              </Button>
            )}
          </Box>
        );
      })}
    </Stack>
  );
}

/** The verdicts tab; `onShow(tab, anchor)` switches tab and highlights the anchor. */
export function Verdicts({ view, onShow }: { view: CompanyView; onShow: (tab: CompanyTab, anchor: string) => void }) {
  const candidate = view.verdicts.candidate;
  const renderCites = citesWithShow(view, onShow);
  return (
    <Gate status={view.verdicts.status} verdict={view.verdict}>
      {candidate && (
        <Stack spacing={2}>
          {candidate.record.dossier.flags.map((f, i) => <FlagItem key={i} flag={f} />)}
          {candidate.record.dossier.verdicts.map((v) => (
            <VerdictCard key={v.lens} verdict={v} candidate={candidate} renderCites={renderCites} />
          ))}
        </Stack>
      )}
    </Gate>
  );
}

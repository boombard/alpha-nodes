/**
 * A company's page (`#/campaigns/<id>/companies/<candidate>/<tab>`). Top to bottom: the app bar
 * (breadcrumb home > campaign > company, with Previous / Next along the campaign table's current
 * order, "k of n"), the company header with verdict strip, the tabs, then the tab's content, so
 * list navigation, identity and page navigation each have their own place. The
 * company view is live (a change notice refetches it, so a company whose run finishes fills in);
 * the campaign table is fetched once and kept live for the order. A claim's "show in <tab>" action
 * switches tab and highlights the anchor. See documentation/design/frontend.md, App and Views
 * (`CompanyView`).
 */
import ChevronLeft from "@mui/icons-material/ChevronLeft";
import ChevronRight from "@mui/icons-material/ChevronRight";
import Alert from "@mui/material/Alert";
import AppBar from "@mui/material/AppBar";
import Box from "@mui/material/Box";
import Breadcrumbs from "@mui/material/Breadcrumbs";
import Container from "@mui/material/Container";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Toolbar from "@mui/material/Toolbar";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { routePath } from "../../generic/data/client";
import { CAMPAIGN, CAMPAIGN_EVENTS, CAMPAIGN_TABLE, COMPANY } from "../../generic/data/routes";
import { listNeighbours } from "../../generic/listOrder";
import type { ListState } from "../../generic/listState";
import { useJson, useLiveView } from "../../generic/live/useLiveView";
import { glossaryHref } from "../../generic/glossary/GlossaryProvider";
import { SourceChip } from "../../generic/SourceChip";
import type { CampaignTable, CampaignView, CompanyView } from "../../generic/types/contracts";
import { campaignHref, COMPANY_TABS, companyHref, homeHref, type CompanyTab } from "../../router";
import { finalStageOf, orderedCompanyIds } from "../campaign/columns";
import { Data } from "./Data";
import { Financials } from "./Financials";
import { Details, Header } from "./Header";
import { Overview } from "./Overview";
import { Price } from "./Price";
import { Review } from "./Review";
import { Verdicts, COMPANY_TAB_LABELS } from "./Verdicts";
import { anchorId } from "./shared";

/** How long a claim's target stays highlighted once its tab is showing. */
export const HIGHLIGHT_MS = 4000;

/** A claim's target: the DOM id to scroll to and mark, and the tab that shows it. */
interface Highlight { id: string; tab: CompanyTab }

/** Previous / Next icon buttons and "k of n" over the campaign table's order, for the app bar. */
function CompanyNav({ campaignId, candidate, tab, list, table, view }: {
  campaignId: string; candidate: string; tab: CompanyTab; list: ListState; table: CampaignTable | null; view: CampaignView | null;
}) {
  const pos = table && view ? listNeighbours(orderedCompanyIds(table, list, finalStageOf(view)), candidate) : null;
  const step = (label: string, icon: ReactNode, target: string | null | undefined) =>
    target
      ? <IconButton size="small" color="inherit" aria-label={label} title={label} href={companyHref(campaignId, target, list, tab)}>{icon}</IconButton>
      : <IconButton size="small" color="inherit" aria-label={label} disabled>{icon}</IconButton>;
  return (
    <Stack direction="row" spacing={0.5} sx={{ alignItems: "center" }}>
      {step("Previous", <ChevronLeft fontSize="small" />, pos?.prev)}
      <Typography variant="body2" data-testid="position">
        {pos ? (pos.index >= 0 ? `${pos.index + 1} of ${pos.total}` : "not in the current list") : "…"}
      </Typography>
      {step("Next", <ChevronRight fontSize="small" />, pos?.next)}
    </Stack>
  );
}

/** The company page. `list` is the campaign table's list state carried in the hash. */
export function CompanyPage({ campaignId, candidate, tab, list }: {
  campaignId: string; candidate: string; tab: CompanyTab; list: ListState;
}) {
  const params = { campaign_id: campaignId };
  const events = routePath(CAMPAIGN_EVENTS, params);
  const { view, error, busy } = useLiveView<CompanyView>(routePath(COMPANY, { ...params, candidate }), events);
  const { view: table } = useLiveView<CampaignTable>(routePath(CAMPAIGN_TABLE, params), events);
  const { data: campaign } = useJson<CampaignView>(routePath(CAMPAIGN, params));
  const [highlight, setHighlight] = useState<Highlight | null>(null);
  const arrived = useRef(false);

  const onShow = useCallback((to: CompanyTab, anchor: string) => {
    arrived.current = false;
    setHighlight({ id: anchorId(to, anchor), tab: to });
    window.location.hash = companyHref(campaignId, candidate, list, to);
  }, [campaignId, candidate, list]);

  // Scroll once the target's tab is showing (the tab renders after the hash changes), keep the mark
  // for a few seconds, and drop it when the user leaves that tab. A refetched `view` does neither.
  useEffect(() => {
    if (!highlight) return;
    if (highlight.tab !== tab) {
      if (arrived.current) setHighlight(null);
      return;
    }
    arrived.current = true;
    document.getElementById(highlight.id)?.scrollIntoView?.({ block: "center" });
    const timer = setTimeout(() => setHighlight(null), HIGHLIGHT_MS);
    return () => clearTimeout(timer);
  }, [highlight, tab]);

  if (!view && error) return <Alert severity="error">Could not load the company: {error}</Alert>;
  if (!view) return <Typography sx={{ p: 2 }}>{busy ? "Store busy, retrying…" : "Loading…"}</Typography>;
  return (
    <>
      <AppBar position="static" color="default" enableColorOnDark>
        <Toolbar variant="dense" sx={{ gap: 2 }}>
          <Breadcrumbs separator="›" sx={{ flexGrow: 1, color: "inherit" }} aria-label="Breadcrumb">
            <Link href={homeHref()} color="inherit" underline="hover">alpha-nodes</Link>
            <Link href={campaignHref(campaignId, "companies", list)} color="inherit" underline="hover">Campaign {campaignId}</Link>
            <Typography variant="h6" component="span" aria-current="page">{candidate}</Typography>
          </Breadcrumbs>
          <CompanyNav campaignId={campaignId} candidate={candidate} tab={tab} list={list} table={table} view={campaign} />
          <SourceChip source={view.source} />
          <Link href={glossaryHref(undefined, campaignId)} color="inherit" underline="hover">Glossary</Link>
        </Toolbar>
      </AppBar>
      <Container maxWidth="xl" component="main">
        <Stack spacing={2} sx={{ py: 2 }}>
          {error && <Alert severity="warning">Could not refresh the company: {error}</Alert>}
          <Header view={view} />
          <Tabs value={tab} variant="scrollable" scrollButtons="auto" aria-label="Company pages" sx={{ borderBottom: 1, borderColor: "divider" }}>
            {COMPANY_TABS.map((t) => (
              <Tab key={t} value={t} label={COMPANY_TAB_LABELS[t]} component="a" href={companyHref(campaignId, candidate, list, t)} />
            ))}
          </Tabs>
          <Box>
            {tab === "overview" && (
              <Stack spacing={2}>
                <Details view={view} highlight={highlight?.id ?? null} />
                <Overview view={view} />
              </Stack>
            )}
            {tab === "financials" && <Financials view={view} highlight={highlight?.id ?? null} />}
            {tab === "price" && <Price view={view} highlight={highlight?.id ?? null} />}
            {tab === "verdicts" && <Verdicts view={view} onShow={onShow} />}
            {tab === "review" && <Review view={view} />}
            {tab === "data" && <Data view={view} />}
          </Box>
        </Stack>
      </Container>
    </>
  );
}

/**
 * A campaign's page (`#/campaigns/<id>/<tab>`): loads the `CampaignView` and the `CampaignTable`,
 * both live while the campaign runs (a change notice refetches each), and shows the tab the route
 * names. See documentation/design/frontend.md, App and Live updates.
 */
import AppBar from "@mui/material/AppBar";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Container from "@mui/material/Container";
import Link from "@mui/material/Link";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Toolbar from "@mui/material/Toolbar";
import Typography from "@mui/material/Typography";
import { routePath } from "../../generic/data/client";
import { CAMPAIGN, CAMPAIGN_EVENTS, CAMPAIGN_TABLE } from "../../generic/data/routes";
import { useLiveView } from "../../generic/live/useLiveView";
import { glossaryHref } from "../../generic/glossary/GlossaryProvider";
import { SourceChip } from "../../generic/SourceChip";
import type { ListState } from "../../generic/listState";
import type { CampaignTable, CampaignView } from "../../generic/types/contracts";
import { campaignHref, CAMPAIGN_TABS, homeHref, type CampaignTab } from "../../router";
import { finalStageOf } from "./columns";
import { Companies } from "./Companies";
import { Cost } from "./Cost";
import { Overview } from "./Overview";
import { Portfolio } from "./Portfolio";
import { CampaignRuns } from "./Runs";

const TAB_LABELS: Record<CampaignTab, string> = {
  overview: "Overview", companies: "Companies", portfolio: "Portfolio", runs: "Batches & runs", cost: "Cost & LLM calls",
};

/** The campaign page: header with tabs, then the tab's content. */
export function CampaignPage({ campaignId, tab, list }: { campaignId: string; tab: CampaignTab; list: ListState }) {
  const params = { campaign_id: campaignId };
  const events = routePath(CAMPAIGN_EVENTS, params);
  const { view, error, busy } = useLiveView<CampaignView>(routePath(CAMPAIGN, params), events);
  const { view: table, error: tableError } = useLiveView<CampaignTable>(routePath(CAMPAIGN_TABLE, params), events);

  if (!view && error) return <Alert severity="error">Could not load the campaign: {error}</Alert>;
  if (!view) return <Typography sx={{ p: 2 }}>{busy ? "Store busy, retrying…" : "Loading…"}</Typography>;
  return (
    <>
      <AppBar position="static" color="default" enableColorOnDark>
        <Toolbar variant="dense" sx={{ gap: 1 }}>
          <Link href={homeHref()} color="inherit" underline="hover">alpha-nodes</Link>
          <Typography variant="h6" component="div" sx={{ flexGrow: 1 }}>Campaign {view.campaign_id}</Typography>
          <SourceChip source={view.source} />
          <Link href={glossaryHref(undefined, campaignId)} color="inherit" underline="hover">Glossary</Link>
        </Toolbar>
        <Tabs value={tab} variant="scrollable" scrollButtons="auto" aria-label="Campaign pages">
          {CAMPAIGN_TABS.map((t) => (
            <Tab key={t} value={t} label={TAB_LABELS[t]} component="a" href={campaignHref(campaignId, t, t === "companies" ? list : undefined)} />
          ))}
        </Tabs>
      </AppBar>
      <Container maxWidth="xl" component="main">
        <Box sx={{ py: 2 }}>
          {(error || tableError) && <Alert severity="warning" sx={{ mb: 2 }}>Could not refresh the campaign: {error ?? tableError}</Alert>}
          {tab === "overview" && <Overview view={view} table={table} />}
          {tab === "companies" && (table
            ? <Companies campaignId={campaignId} table={table} finalStage={finalStageOf(view)} list={list} />
            : <Typography>Loading…</Typography>)}
          {tab === "portfolio" && <Portfolio campaignId={campaignId} />}
          {tab === "runs" && <CampaignRuns runs={view.runs} />}
          {tab === "cost" && <Cost view={view} />}
        </Box>
      </Container>
    </>
  );
}

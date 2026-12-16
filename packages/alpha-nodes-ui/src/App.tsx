/**
 * The app shell: hash routing to home, the campaign and company pages, and the run route (one live fetch of
 * the `RunView`, shared by the summary, plan graph and candidate pages). See documentation/design/frontend.md, App.
 */
import ErrorOutlined from "@mui/icons-material/ErrorOutlined";
import FlagOutlined from "@mui/icons-material/FlagOutlined";
import Alert from "@mui/material/Alert";
import AppBar from "@mui/material/AppBar";
import Autocomplete, { createFilterOptions } from "@mui/material/Autocomplete";
import Box from "@mui/material/Box";
import Container from "@mui/material/Container";
import Link from "@mui/material/Link";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import TextField from "@mui/material/TextField";
import Toolbar from "@mui/material/Toolbar";
import Typography from "@mui/material/Typography";
import { useMemo } from "react";
import { RUN, RUN_EVENTS } from "./generic/data/routes";
import { routePath } from "./generic/data/client";
import { fmt } from "./generic/format";
import { useLiveView } from "./generic/live/useLiveView";
import { GlossaryProvider, glossaryHref } from "./generic/glossary/GlossaryProvider";
import { SourceChip } from "./generic/SourceChip";
import type { RunView } from "./generic/types/contracts";
import { RunCandidatePage } from "./pages/RunCandidate";
import { RunPlanGraphPage } from "./pages/RunPlanGraph";
import { RunSummaryPage } from "./pages/RunSummary";
import { CompanyPage } from "./pages/company/CompanyPage";
import { CampaignPage } from "./pages/campaign/CampaignPage";
import { GlossaryPage } from "./pages/Glossary";
import { BacktestListPage } from "./pages/backtests/BacktestList";
import { BacktestPage } from "./pages/backtests/BacktestPage";
import { HomePage } from "./pages/Home";
import { hasFailures, reviewFlagCount } from "./pages/presets";
import { candidateHref, graphHref, homeHref, routeList, summaryHref, useRoute, type Route } from "./router";

const jumpFilter = createFilterOptions<string>({ limit: 100 });

/** Secondary "jump to id" picker; the summary table is the main navigation. */
function CandidateJump({ route, run }: { route: Route; run: RunView }) {
  const byId = useMemo(() => new Map(run.candidates.map((c) => [c.id, c])), [run]);
  const list = routeList(route);
  return (
    <Autocomplete
      size="small"
      sx={{ width: 260 }}
      options={[...byId.keys()]}
      filterOptions={jumpFilter}
      value={route.page === "candidate" ? route.id : null}
      onChange={(_e, id) => { if (id) window.location.hash = candidateHref(run.summary.run_id, id, list); }}
      renderInput={(params) => <TextField {...params} label="Jump to candidate" />}
      renderOption={(props, id) => {
        const c = byId.get(id)!;
        const { key, ...rest } = props as typeof props & { key: string };
        return (
          <Box component="li" key={key} {...rest} sx={{ display: "flex", gap: 1 }}>
            <span>{id}</span>
            <Typography variant="caption" color="text.secondary" sx={{ flexGrow: 1 }}>{fmt(c.record.dossier.overall_stance)}</Typography>
            {hasFailures(c) && <ErrorOutlined fontSize="small" color="error" titleAccess="has failures" aria-label="has failures" />}
            {reviewFlagCount(c) > 0 && <FlagOutlined fontSize="small" color="warning" titleAccess="has review flags" aria-label="has review flags" />}
          </Box>
        );
      }}
    />
  );
}

/** A run's pages: loads the run (live while it runs) and picks the page for the route. */
function RunRoute({ runId, route }: { runId: string; route: Extract<Route, { runId: string }> }) {
  const { view: run, error } = useLiveView<RunView>(
    routePath(RUN, { run_id: runId }),
    routePath(RUN_EVENTS, { run_id: runId }),
  );
  if (!run && error) return <Alert severity="error">Could not load the run: {error}</Alert>;
  if (!run) return <Typography sx={{ p: 2 }}>Loading…</Typography>;
  return (
    <GlossaryProvider scope={{ runId }}>
      <AppBar position="static" color="default" enableColorOnDark>
        <Toolbar variant="dense" sx={{ gap: 1 }}>
          <Typography variant="h6" component="div" sx={{ flexGrow: 1 }}>Run {run.summary.run_id}</Typography>
          <SourceChip source={run.source} />
          <Link href={glossaryHref(undefined, undefined, runId)} color="inherit" underline="hover">Glossary</Link>
          <CandidateJump route={route} run={run} />
        </Toolbar>
        <Tabs value={route.page === "graph" ? "graph" : route.page === "summary" ? "summary" : false} variant="scrollable" scrollButtons="auto" aria-label="Pages">
          <Tab label="Summary" value="summary" component="a" href={summaryHref(runId)} />
          <Tab label="Plan graph" value="graph" component="a" href={graphHref(runId)} />
        </Tabs>
      </AppBar>
      <Container maxWidth="xl" component="main">
        <Box sx={{ py: 2 }}>
          {error && <Alert severity="warning" sx={{ mb: 2 }}>Could not refresh the run: {error}</Alert>}
          {route.page === "summary" && <RunSummaryPage run={run} list={route.list} />}
          {route.page === "graph" && <RunPlanGraphPage run={run} />}
          {route.page === "candidate" && <RunCandidatePage id={route.id} run={run} list={route.list} />}
        </Box>
      </Container>
    </GlossaryProvider>
  );
}

/** Root component; the theme must already be provided. */
export function App() {
  const route = useRoute();
  if (route.page === "glossary") {
    return (
      <GlossaryProvider key={`${route.campaignId ?? ""}/${route.runId ?? ""}`} scope={{ campaignId: route.campaignId, runId: route.runId }}>
        <GlossaryPage campaignId={route.campaignId} runId={route.runId} term={route.term} />
      </GlossaryProvider>
    );
  }
  if (route.page === "backtests") return <BacktestListPage />;
  if (route.page === "backtest") return <BacktestPage key={route.backtestId} id={route.backtestId} />;
  if (route.page === "campaign") {
    return (
      <GlossaryProvider key={route.campaignId} scope={{ campaignId: route.campaignId }}>
        <CampaignPage campaignId={route.campaignId} tab={route.tab} list={route.list} />
      </GlossaryProvider>
    );
  }
  if (route.page === "company") {
    return (
      <GlossaryProvider key={route.campaignId} scope={{ campaignId: route.campaignId }}>
        <CompanyPage key={route.candidate} campaignId={route.campaignId} candidate={route.candidate} tab={route.tab} list={route.list} />
      </GlossaryProvider>
    );
  }
  if (route.page !== "home") return <RunRoute key={route.runId} runId={route.runId} route={route} />;
  return (
    <>
      <AppBar position="static" color="default" enableColorOnDark>
        <Toolbar variant="dense">
          <Typography variant="h6" component="div" sx={{ flexGrow: 1 }}>
            <Link href={homeHref()} color="inherit" underline="none">alpha-nodes</Link>
          </Typography>
          <Link href={glossaryHref()} color="inherit" underline="hover">Glossary</Link>
        </Toolbar>
      </AppBar>
      <Container maxWidth="xl" component="main">
        <Box sx={{ py: 2 }}><HomePage /></Box>
      </Container>
    </>
  );
}

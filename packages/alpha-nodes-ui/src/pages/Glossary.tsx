/**
 * The Glossary page (`#/glossary`, `#/campaigns/<id>/glossary` for that campaign's snapshot, or `#/runs/<id>/glossary` for that run's):
 * entries grouped by category, searchable by name, abbreviation and alias, each shown by
 * `EntryView`. `#/…/glossary/<term>` scrolls to and highlights an entry. See
 * documentation/design/frontend.md, Views (Glossary).
 */
import Alert from "@mui/material/Alert";
import AppBar from "@mui/material/AppBar";
import Box from "@mui/material/Box";
import Container from "@mui/material/Container";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Toolbar from "@mui/material/Toolbar";
import Typography from "@mui/material/Typography";
import { useEffect, useMemo, useState } from "react";
import { EntryView } from "../generic/glossary/EntryView";
import { useGlossary } from "../generic/glossary/GlossaryProvider";
import type { GlossaryEntry } from "../generic/types/contracts";
import { campaignHref, homeHref, summaryHref } from "../router";

/** Whether `entry` matches the lower-cased search `q` on its name, abbreviations or aliases. */
function matches(entry: GlossaryEntry, q: string): boolean {
  return [entry.name, ...(entry.abbreviations ?? []), ...(entry.aliases ?? [])].some((s) => s.toLowerCase().includes(q));
}

/** Entries grouped by category (categories and entries sorted by name). */
function grouped(entries: GlossaryEntry[]): [string, GlossaryEntry[]][] {
  const byCategory = new Map<string, GlossaryEntry[]>();
  for (const e of entries) byCategory.set(e.category, [...(byCategory.get(e.category) ?? []), e]);
  return [...byCategory.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([c, list]) => [c, [...list].sort((a, b) => a.name.localeCompare(b.name))]);
}

/** The glossary in scope (the provider above supplies it), with `term` highlighted. */
export function GlossaryPage({ campaignId, runId, term }: { campaignId?: string; runId?: string; term?: string }) {
  const { entries, origin, error } = useGlossary();
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  const groups = useMemo(
    () => grouped([...entries.values()].filter((e) => !q || matches(e, q))),
    [entries, q],
  );
  const loaded = entries.size > 0;

  useEffect(() => {
    if (term && loaded) document.getElementById(`entry-${term}`)?.scrollIntoView?.({ block: "center" });
  }, [term, loaded]);

  return (
    <>
      <AppBar position="static" color="default" enableColorOnDark>
        <Toolbar variant="dense" sx={{ gap: 1 }}>
          <Link href={homeHref()} color="inherit" underline="hover">alpha-nodes</Link>
          {runId && <Link href={summaryHref(runId)} color="inherit" underline="hover">Run {runId}</Link>}
          {campaignId && <Link href={campaignHref(campaignId)} color="inherit" underline="hover">Campaign {campaignId}</Link>}
          <Typography variant="h6" component="div" sx={{ flexGrow: 1 }}>Glossary</Typography>
        </Toolbar>
      </AppBar>
      <Container maxWidth="xl" component="main">
        <Stack spacing={2} sx={{ py: 2 }}>
          {(campaignId || runId) && origin === "current" && loaded && (
            <Alert severity="info" icon={false}>current glossary (this {runId ? "run" : "campaign"} has no snapshot)</Alert>
          )}
          <TextField
            type="search" size="small" label="Search glossary" placeholder="name, abbreviation or alias"
            value={query} onChange={(e) => setQuery(e.target.value)} sx={{ maxWidth: 420 }}
          />
          {error && <Alert severity="error">Could not load the glossary: {error}</Alert>}
          {!loaded && !error && <Typography>Loading…</Typography>}
          {loaded && groups.length === 0 && <Typography>No entries match “{query}”.</Typography>}
          {groups.map(([category, list]) => (
            <Box key={category} component="section" aria-label={category}>
              <Typography variant="h5" component="h2" sx={{ textTransform: "capitalize", mb: 1 }}>{category}</Typography>
              <Stack spacing={1.5}>
                {list.map((e) => <EntryView key={e.id} entry={e} highlighted={e.id === term} campaignId={campaignId} runId={runId} />)}
              </Stack>
            </Box>
          ))}
        </Stack>
      </Container>
    </>
  );
}

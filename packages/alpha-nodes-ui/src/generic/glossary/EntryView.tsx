/**
 * One glossary entry as a card: name, status badge, abbreviations and aliases, summary, then its
 * Markdown sections. Generic: reads only `GlossaryEntry`. See documentation/design/frontend.md, Views (Glossary).
 */
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import Chip from "@mui/material/Chip";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import type { GlossaryEntry } from "../types/contracts";
import { GlossaryMarkdown } from "./markdown";

/** The sections shown, in order, with their headings (any other key follows, titled from its key); `prompt_note` is for the AI prompt, not readers. */
const SECTION_TITLES: Record<string, string> = {
  definition: "Definition", calculation: "Calculation", relevance: "Relevance",
  shortcomings: "Shortcomings", similar: "Similar", sources: "Sources",
};

/**
 * The entry card, with DOM id and test id `entry-<id>`; `highlighted` marks the entry a
 * `#/…/glossary/<term>` link points to.
 */
export function EntryView({ entry, highlighted, campaignId, runId }: { entry: GlossaryEntry; highlighted: boolean; campaignId?: string; runId?: string }) {
  const other = Object.keys(entry.sections).filter((k) => !(k in SECTION_TITLES) && k !== "prompt_note");
  const keys = [...Object.keys(SECTION_TITLES).filter((k) => entry.sections[k]), ...other];
  const alt = [...(entry.abbreviations ?? []), ...(entry.aliases ?? [])];
  return (
    <Card
      variant="outlined"
      id={`entry-${entry.id}`}
      data-testid={`entry-${entry.id}`}
      data-highlighted={highlighted ? "true" : undefined}
      sx={{ "&[data-highlighted='true']": { outline: 2, outlineStyle: "solid", outlineColor: "warning.main" } }}
    >
      <CardContent>
        <Stack direction="row" spacing={1} useFlexGap sx={{ alignItems: "center", flexWrap: "wrap" }}>
          <Typography variant="h6" component="h3">{entry.name}</Typography>
          <Chip size="small" label={entry.status} color={entry.status === "verified" ? "success" : "default"} variant="outlined" />
          {alt.length > 0 && <Typography variant="body2" color="text.secondary">{alt.join(" · ")}</Typography>}
        </Stack>
        <Typography variant="body2" sx={{ my: 1 }}>{entry.summary}</Typography>
        {keys.map((k) => (
          <section key={k}>
            <Typography variant="subtitle2" component="h4">{SECTION_TITLES[k] ?? k.replace(/_/g, " ")}</Typography>
            <GlossaryMarkdown text={entry.sections[k]} campaignId={campaignId} runId={runId} />
          </section>
        ))}
      </CardContent>
    </Card>
  );
}

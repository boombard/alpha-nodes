/** The `SourceNote` of a view as a small chip: "live", "stalled (last activity …)" or the note text. */
import Chip from "@mui/material/Chip";
import type { SourceNote } from "./types/contracts";

/** The text for a source note, or null when there is nothing to say (a finished view built from the index). */
export function sourceText(source: SourceNote): string | null {
  if (source.stalled) return `stalled (last activity ${source.last_activity ?? "unknown"})`;
  if (source.live) return "live";
  return source.note;
}

/** Chip showing `sourceText`; renders nothing when there is nothing to say. */
export function SourceChip({ source }: { source: SourceNote }) {
  const text = sourceText(source);
  if (!text) return null;
  const color = source.stalled ? "warning" : source.live ? "success" : "default";
  return <Chip size="small" color={color} variant="outlined" label={text} data-testid="source-chip" />;
}

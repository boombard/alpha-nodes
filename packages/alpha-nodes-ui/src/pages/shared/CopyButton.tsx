/**
 * Copy-to-clipboard controls shared by the Portfolio tab: the labelled button (trade list, commands),
 * an icon button for table cells, and a command line (code span plus copy button).
 * See documentation/design/frontend.md, App (Portfolio tab).
 */
import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import Stack from "@mui/material/Stack";
import { useEffect, useState } from "react";

/** How long a copy control shows "Copied" before it resets. */
export const COPIED_MS = 2000;

/** State for a copy action: `copy()` writes `text` to the clipboard and sets `copied`, which resets after `COPIED_MS` (the timer is cleared on unmount). */
function useCopy(text: string) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), COPIED_MS);
    return () => clearTimeout(timer);
  }, [copied]);
  const copy = async () => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
  };
  return { copied, copy };
}

/** A button that copies `text` to the clipboard and says so. */
export function CopyButton({ text, label }: { text: string; label: string }) {
  const { copied, copy } = useCopy(text);
  return (
    <Button size="small" variant="outlined" startIcon={<ContentCopyIcon />} onClick={() => void copy()} aria-label={label}>
      {copied ? "Copied" : label}
    </Button>
  );
}

/** A small icon button that copies `text`; `label` is its accessible name (e.g. "Copy level for BP.L"). */
export function CopyIconButton({ text, label }: { text: string; label: string }) {
  const { copied, copy } = useCopy(text);
  return (
    <IconButton size="small" aria-label={label} title={copied ? "Copied" : label} color={copied ? "success" : "default"} onClick={() => void copy()}>
      <ContentCopyIcon fontSize="inherit" />
    </IconButton>
  );
}

/** A shell command as a code span with a "Copy command: <command>" button (the command in the name tells several apart); `testId` marks the code span. */
export function CommandLine({ command, testId }: { command: string; testId?: string }) {
  return (
    <Stack direction="row" spacing={2} sx={{ alignItems: "center" }}>
      <Box component="code" data-testid={testId} sx={{ fontFamily: "monospace", bgcolor: "action.hover", px: 1, py: 0.5, borderRadius: 1 }}>{command}</Box>
      <CopyButton text={command} label={`Copy command: ${command}`} />
    </Stack>
  );
}

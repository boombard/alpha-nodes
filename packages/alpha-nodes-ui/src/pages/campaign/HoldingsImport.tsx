/**
 * The monthly holdings import in the Portfolio tab's Orders section: stage IG position screenshots,
 * read them (a paid model call, only on click), review the parsed rows and confirm, which replaces
 * the shown ticket. Flow: idle -> staged -> reading -> review -> confirming -> idle. Nothing is
 * written before Accept. See documentation/design/frontend.md, App (Portfolio tab).
 */
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import LinearProgress from "@mui/material/LinearProgress";
import Snackbar from "@mui/material/Snackbar";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import CloseIcon from "@mui/icons-material/Close";
import { useRef, useState } from "react";
import { ApiError, postForm, postJson, routePath } from "../../generic/data/client";
import { HOLDINGS_CONFIRM, HOLDINGS_IMPORT } from "../../generic/data/routes";
import type { HoldingsConfirmRequest, HoldingsDraftView, OrderTicketPage, OrderTicketView } from "../../generic/types/contracts";
import { CommandLine } from "../shared/CopyButton";
import { DraftReview } from "./DraftReview";

type Flow =
  | { state: "idle" | "staged" | "reading" }
  | { state: "review" | "confirming"; draft: HoldingsDraftView };

const IMAGE_TYPES = ["image/png", "image/jpeg"];

/** The message of a failed write action, prefixed by what the status means (the server's detail otherwise verbatim). */
function describe(error: unknown, store409: string): string {
  if (error instanceof ApiError) return error.status === 409 ? `${store409} ${error.detail}` : error.detail;
  return error instanceof Error ? error.message : String(error);
}

const BUSY = "Store busy: a campaign or CLI run holds the store. Try again when it finishes.";
const EXPIRED = "This draft has expired (drafts last one hour). Drop the screenshots again.";

/** The CLI commands, shown whenever the import is unavailable or there is no ticket. */
function Commands({ commands }: { commands: string[] }) {
  return <Stack spacing={1}>{commands.map((c) => <CommandLine key={c} command={c} />)}</Stack>;
}

/**
 * The import area for campaign `campaignId`: limits and availability come from `page`; a confirmed
 * ticket is handed to `onTicket`. With `page.ticket` set the drop zone is compact.
 */
export function HoldingsImport({ campaignId, page, onTicket }: { campaignId: string; page: OrderTicketPage; onTicket: (t: OrderTicketView) => void }) {
  const [flow, setFlow] = useState<Flow>({ state: "idle" });
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const enabled = page.import_enabled;

  function stage(picked: File[]) {
    const all = [...files, ...picked];
    const bad = picked.find((f) => !IMAGE_TYPES.includes(f.type));
    const big = picked.find((f) => f.size > page.max_image_mb * 1024 * 1024);
    if (bad) setError(`${bad.name} is not a PNG or JPEG image.`);
    else if (big) setError(`${big.name} is larger than ${page.max_image_mb} MB.`);
    else if (all.length > page.max_images) setError(`At most ${page.max_images} screenshots can be read at once.`);
    else {
      setError(null);
      setFiles(all);
      setFlow({ state: "staged" });
    }
  }

  function remove(index: number) {
    const rest = files.filter((_f, i) => i !== index);
    setFiles(rest);
    setFlow({ state: rest.length ? "staged" : "idle" });
  }

  async function read() {
    setError(null);
    setFlow({ state: "reading" });
    try {
      const draft = await postForm<HoldingsDraftView>(routePath(HOLDINGS_IMPORT, { campaign_id: campaignId }), "images", files);
      setFlow({ state: "review", draft });
    } catch (e) {
      setError(describe(e, BUSY));
      setFlow({ state: "staged" });
    }
  }

  async function accept(draft: HoldingsDraftView, body: HoldingsConfirmRequest) {
    setError(null);
    setFlow({ state: "confirming", draft });
    try {
      const ticket = await postJson<OrderTicketView>(routePath(HOLDINGS_CONFIRM, { campaign_id: campaignId }), body);
      setFiles([]);
      setFlow({ state: "idle" });
      setSaved(true);
      onTicket(ticket);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) {
        setError(EXPIRED);
        setFiles([]);
        setFlow({ state: "idle" });
      } else {
        setError(describe(e, BUSY));
        setFlow({ state: "review", draft });
      }
    }
  }

  const reviewing = flow.state === "review" || flow.state === "confirming";
  return (
    <Stack spacing={1.5} data-testid="holdings-import">
      {!page.ticket && !reviewing && (
        <Typography>
          {enabled ? "No order ticket yet. Drop your IG positions screenshots here, or use the command line:" : "No order ticket yet. Use the command line:"}
        </Typography>
      )}
      {!enabled && <Alert severity="info">{page.import_note}</Alert>}
      {error && !reviewing && <Alert severity="error">{error}</Alert>}
      {reviewing ? (
        <DraftReview
          key={flow.draft.draft_id}
          draft={flow.draft}
          busy={flow.state === "confirming"}
          error={error}
          onAccept={(body) => void accept(flow.draft, body)}
          onCancel={() => { setError(null); setFlow({ state: files.length ? "staged" : "idle" }); }}
        />
      ) : (
        <>
          <Box
            data-testid="drop-zone"
            aria-disabled={!enabled}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => { e.preventDefault(); if (enabled && flow.state !== "reading") stage([...e.dataTransfer.files]); }}
            sx={{ border: "2px dashed", borderColor: "divider", borderRadius: 1, p: page.ticket ? 1 : 3, textAlign: "center", opacity: enabled ? 1 : 0.5 }}
          >
            <Typography variant="body2" sx={{ mb: 1 }}>Import holdings from screenshots</Typography>
            <Button component="label" variant="outlined" size="small" disabled={!enabled || flow.state === "reading"}>
              Choose screenshots
              <input ref={input} hidden type="file" multiple accept={IMAGE_TYPES.join(",")} aria-label="Screenshots" disabled={!enabled}
                onChange={(e) => { stage([...(e.target.files ?? [])]); e.target.value = ""; }} />
            </Button>
          </Box>
          {files.length > 0 && (
            <Stack component="ul" spacing={0.5} sx={{ m: 0, pl: 2 }} aria-label="Staged screenshots">
              {files.map((f, i) => (
                <Stack component="li" key={`${f.name}-${i}`} direction="row" spacing={1} sx={{ alignItems: "center" }}>
                  <span>{f.name} ({Math.max(1, Math.round(f.size / 1024))} KB)</span>
                  <IconButton size="small" aria-label={`Remove ${f.name}`} disabled={flow.state === "reading"} onClick={() => remove(i)}><CloseIcon fontSize="inherit" /></IconButton>
                </Stack>
              ))}
            </Stack>
          )}
          {flow.state === "reading" && (
            <Stack spacing={0.5}>
              <LinearProgress role="progressbar" aria-label="Reading screenshots" />
              <Typography variant="body2">Reading {files.length} {files.length === 1 ? "screenshot" : "screenshots"}, this can take a minute</Typography>
            </Stack>
          )}
          {flow.state === "staged" && (
            <Box><Button variant="contained" onClick={() => void read()}>Read {files.length} {files.length === 1 ? "screenshot" : "screenshots"}</Button></Box>
          )}
          {(!enabled || !page.ticket) && <Commands commands={page.commands} />}
        </>
      )}
      <Snackbar open={saved} autoHideDuration={6000} onClose={() => setSaved(false)} message="Holdings saved; order ticket built" />
    </Stack>
  );
}

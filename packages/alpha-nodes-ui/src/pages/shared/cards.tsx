/**
 * Cards shared by the run candidate page and the company page: a lens verdict with its claims and
 * flags, a flag, and the dossier review. The page supplies how cites are drawn (`renderCites`), so
 * the company page can add its "show in <tab>" actions. See documentation/design/frontend.md, App.
 */
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import CardHeader from "@mui/material/CardHeader";
import Chip from "@mui/material/Chip";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";
import { Facts } from "../../generic/Facts";
import { fmt } from "../../generic/format";
import { statusColor } from "../../generic/theme";
import type { CandidateView, DossierReview, Flag, LensVerdict, ReviewPoint } from "../../generic/types/contracts";

/** A lens/node status as a chip coloured from the theme's status palette. */
export function StatusChip({ status }: { status: string }) {
  return (
    <Chip
      size="small"
      label={status}
      sx={{ bgcolor: (t) => statusColor(t, status), color: (t) => t.palette.getContrastText(statusColor(t, status)) }}
    />
  );
}

/** Renders a claim's or flag's cites: the cite source (and any extra actions) differ per page. */
export type RenderCites = (cites: Record<string, string | null>) => ReactNode;

/** A flag as a severity-coloured alert; `cites` (with `renderCites`) are shown after its text. */
export function FlagItem({ flag, cites, renderCites }: { flag: Flag; cites?: Record<string, string | null>; renderCites?: RenderCites }) {
  const color = flag.severity === "veto" ? "error" : flag.severity === "warn" ? "warning" : "info";
  return (
    <Alert severity={color} icon={false} sx={{ py: 0 }}>
      <strong>{flag.severity}</strong> {flag.code}: {flag.text} {cites && renderCites?.(cites)}
    </Alert>
  );
}

/** Lens version always; model, attempts and tokens only for model-backed verdicts. */
function provenanceText(p: LensVerdict["provenance"]): string {
  const base = `v${p.lens_version}`;
  if (!p.model) return base;
  return `${base}, ${p.model}${p.variant ? `, ${p.variant}` : ""}, ${p.attempts ?? 0} attempt(s), ` +
    `${p.input_tokens ?? 0}/${p.output_tokens ?? 0} tokens`;
}

/** One lens's verdict with its claims and flags; `renderCites` draws each claim's / flag's cites. */
export function VerdictCard({ verdict, candidate, renderCites }: { verdict: LensVerdict; candidate: CandidateView; renderCites: RenderCites }) {
  const p = verdict.provenance;
  const claimRefs = candidate.claims.filter((r) => r.lens === verdict.lens);
  const flagRefs = candidate.flags.filter((r) => r.lens === verdict.lens);
  const list = (o?: Record<string, number>) =>
    Object.entries(o ?? {}).map(([k, v]) => `${k} ${fmt(v)}`).join(", ") || "—";
  return (
    <Card variant="outlined" aria-label={`Verdict ${verdict.lens}`} component="article">
      <CardHeader title={verdict.lens} action={<StatusChip status={verdict.status} />} sx={{ pb: 0 }} />
      <CardContent>
        <Facts
          facts={[
            { label: "Stance", value: `${verdict.stance ?? "—"} (mean ${fmt(verdict.stance_mean)})` },
            { label: "Conviction", value: verdict.conviction ?? "—" },
            { label: "Coverage", value: fmt(verdict.coverage) },
            { label: "Input sufficiency", value: list(verdict.input_sufficiency), clamp: true },
            { label: "Components", value: list(verdict.components), clamp: true },
            { label: "Provenance", value: provenanceText(p), clamp: true },
          ]}
        />
        {verdict.error && (
          <Alert severity={verdict.status === "abstained" ? "info" : "error"} sx={{ mt: 1 }}>
            {verdict.status === "abstained" ? "Abstained" : "Error"}: {verdict.error}
          </Alert>
        )}
        <Stack spacing={0.75} sx={{ mt: 1 }}>
          {(verdict.claims ?? []).map((claim, i) => (
            <Box key={i}>
              <Typography variant="body2" component="span">{claim.text}</Typography>{" "}
              {renderCites(claimRefs.find((r) => r.claim_index === i)?.cites ??
                Object.fromEntries(claim.cites.map((c) => [c, null])))}
            </Box>
          ))}
          {(verdict.flags ?? []).map((flag, i) => (
            <FlagItem key={`f${i}`} flag={flag} renderCites={renderCites} cites={flagRefs.find((r) => r.flag_index === i)?.cites} />
          ))}
        </Stack>
      </CardContent>
    </Card>
  );
}

/** A review point: its text, then the priority badge (if set), then each cite as a chip. */
function ReviewPointRow({ point }: { point: ReviewPoint }) {
  return (
    <Stack direction="row" spacing={0.75} useFlexGap sx={{ flexWrap: "wrap", alignItems: "center" }}>
      <Typography variant="body2" component="span">{point.text}</Typography>
      {point.priority && <Chip size="small" color="secondary" className="badge" label={`priority: ${point.priority}`} />}
      {point.cites.map((c) => <Chip key={c} size="small" variant="outlined" className="chip" label={c} />)}
    </Stack>
  );
}

/** The dossier review: summary, fit, gaps and flags. */
export function ReviewCard({ review }: { review: DossierReview }) {
  const section = (title: string, items: DossierReview["fit"]) =>
    (items ?? []).length > 0 && (
      <Box sx={{ mt: 1 }}>
        <Typography variant="subtitle2">{title}</Typography>
        <Stack spacing={0.75}>{(items ?? []).map((pt, i) => <ReviewPointRow key={i} point={pt} />)}</Stack>
      </Box>
    );
  return (
    <Card variant="outlined" aria-label="Review" component="section">
      <CardHeader title="Review" sx={{ pb: 0 }} />
      <CardContent>
        <Typography variant="body1">{review.summary}</Typography>
        {section("Fit", review.fit)}
        {section("Gaps", review.gaps)}
        <Stack spacing={0.5} sx={{ mt: 1 }}>
          {(review.flags ?? []).map((f, i) => <FlagItem key={i} flag={f} />)}
        </Stack>
      </CardContent>
    </Card>
  );
}

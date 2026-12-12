/**
 * The company header (identity and verdict strip, above the tabs) and the company details (snapshot
 * attributes, profile facts or why they are unavailable, key metrics not those no stage of the
 * campaign uses, data date, business summary clamped and expandable; the top of the Overview tab). Key
 * metrics are anchor targets for claims whose cites are shown here (`overview#<key>`). See
 * documentation/design/frontend.md, Views (`CompanyView`).
 */
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { TermLabel } from "../../generic/glossary/TermLabel";
import { Facts, type Fact } from "../../generic/Facts";
import type { CompanyView, Fact as CompanyFact } from "../../generic/types/contracts";
import { statusText } from "./status";
import { Anchored, anchorId } from "./shared";
import { VerdictStrip } from "./VerdictStrip";

const shown = (f: CompanyFact, view: CompanyView) => f.display ?? statusText(f.status, view.verdict) ?? "—";

/** Labels of snapshot attributes the profile does not cover. */
const ATTR_LABELS: Record<string, string> = {
  listing_country: "Listing country", company_country: "Company country", un_region: "UN region",
  un_subregion: "UN subregion", sector: "Sector", exchange: "Exchange",
};

/** The profile fact that already shows each snapshot attribute (shown once, from the profile). The listing country is not the profile's: it comes from the exchange, so it stays. */
const COVERED_BY: Record<string, string> = {
  sector: "profile.sector", exchange: "profile.exchange",
  company_country: "profile.country",
};

/** Text snapshot attributes not already shown by a profile fact (all of them while the profile is unavailable). */
function attrFacts(attrs: Record<string, unknown>, profileKeys: Set<string>): Fact[] {
  return Object.entries(attrs)
    .filter(([k, v]) => k !== "name" && typeof v === "string" && !profileKeys.has(COVERED_BY[k]))
    .map(([k, v]) => ({ label: ATTR_LABELS[k] ?? k.replace(/_/g, " "), value: String(v), testId: `attr-${k}` }));
}

/** Longer than this, the summary is clamped to three lines with a toggle. */
const SUMMARY_CLAMP_CHARS = 240;

/** The business summary as plain text, clamped to three lines with "Show more" / "Show less" when long. */
function BusinessSummary({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  const long = text.length > SUMMARY_CLAMP_CHARS;
  const clamped = long && !open;
  return (
    <Box>
      <Typography
        variant="body2"
        data-testid="business-summary"
        data-clamped={clamped ? "true" : "false"}
        sx={clamped ? { display: "-webkit-box", WebkitLineClamp: 3, WebkitBoxOrient: "vertical", overflow: "hidden" } : undefined}
      >
        {text}
      </Typography>
      {long && <Button size="small" onClick={() => setOpen(!open)}>{open ? "Show less" : "Show more"}</Button>}
    </Box>
  );
}

/** Profile facts the compact header keeps, in order. */
const COMPACT_KEYS = ["profile.exchange", "profile.trading_currency", "profile.reporting_currency"];

/** One line: the exchange and the trading / reporting currencies (the exchange attribute while the profile is unavailable). */
function compactLine(view: CompanyView): string {
  const h = view.header;
  const parts = COMPACT_KEYS.map((k) => h.profile.find((f) => f.key === k)).filter((f): f is CompanyFact => !!f)
    .map((f) => `${f.label} ${shown(f, view)}`);
  const exchange = typeof h.attrs.exchange === "string" ? [`Exchange ${h.attrs.exchange}`] : [];
  return (parts.length > 0 ? parts : exchange).join(" · ");
}

/**
 * The company's identity, on every tab above the tab bar: name and ticker, one line of exchange and
 * currencies, and the verdict strip.
 */
export function Header({ view }: { view: CompanyView }) {
  const h = view.header;
  return (
    <Stack spacing={1.5} component="header">
      <Stack direction="row" spacing={1.5} useFlexGap sx={{ flexWrap: "wrap", alignItems: "baseline" }}>
        <Typography variant="h5" component="h1">
          {h.name ?? h.candidate} <Typography component="span" color="text.secondary" data-testid="ticker">{h.candidate}</Typography>
        </Typography>
        <Typography variant="body2" color="text.secondary" data-testid="compact-line">{compactLine(view)}</Typography>
      </Stack>
      <VerdictStrip verdict={view.verdict} />
    </Stack>
  );
}

/**
 * The company's details, at the top of the Overview tab (below the tab bar): profile facts and
 * snapshot attributes, key metrics, data date and business summary. `highlight` marks the key
 * metric a claim was sent to (key metrics only live here, so a cite to one switches to Overview).
 */
export function Details({ view, highlight }: { view: CompanyView; highlight: string | null }) {
  const h = view.header;
  const profileText = statusText(h.profile_status, view.verdict);
  return (
    <Stack spacing={1.5}>
      {profileText && <Alert severity="info" icon={false} data-testid="profile-status">Profile: {profileText}</Alert>}
      <Facts facts={[
        ...(profileText ? [] : h.profile.map((f) => ({ label: f.label, term: f.term, value: shown(f, view), testId: `profile-${f.key}` }))),
        ...attrFacts(h.attrs, new Set(profileText ? [] : h.profile.map((f) => f.key))),
      ]} />
      <Stack direction="row" spacing={2} useFlexGap sx={{ flexWrap: "wrap" }} aria-label="Key metrics">
        {h.key_metrics.filter((m) => !(m.status.state === "not_fetched" && m.status.stage == null)).map((m) => (
          <Anchored key={m.key} id={anchorId("overview", m.key)} highlight={highlight}>
            <Typography variant="caption" color="text.secondary" component="div"><TermLabel label={m.label} term={m.term} /></Typography>
            <Typography variant="body2" data-testid={`metric-${m.key}`}>{shown(m, view)}</Typography>
          </Anchored>
        ))}
      </Stack>
      <Typography variant="caption" color="text.secondary" data-testid="data-date">Data as of {h.data_date ?? "—"}</Typography>
      {h.business_summary && <BusinessSummary text={h.business_summary} />}
    </Stack>
  );
}

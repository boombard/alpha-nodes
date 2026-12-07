/**
 * The one place a non-`ok` company section turns into words, so every section says why it is empty
 * the same way. See documentation/design/frontend.md, Views (`CompanyView`, section statuses).
 */
import type { SectionStatus, VerdictStrip } from "../../generic/types/contracts";

/**
 * Text for a section that is not `ok`; null when it is `ok` (the section renders its data).
 *
 * `not_fetched` names the stage that would have fetched it: for a rejected company "Not fetched at
 * this stage (rejected at <stopped_at>, <the stage's lenses, else the stage>)"; a company not yet
 * decided that far says it has not got there; with no stage at all, no stage of the campaign uses it.
 */
export function statusText(status: SectionStatus, verdict: VerdictStrip): string | null {
  switch (status.state) {
    case "ok":
      return null;
    case "failed":
      return `Failed: ${status.error ?? "unknown error"}`;
    case "unavailable":
      return `Unavailable: ${status.error ?? "no reason given"}`;
    case "not_fetched": {
      if (status.stage == null) return "Not fetched (no stage of this campaign uses it)";
      const what = status.lenses.length > 0 ? status.lenses.join(", ") : status.stage;
      if (verdict.outcome === "reject") return `Not fetched at this stage (rejected at ${verdict.stopped_at}, ${what})`;
      return `Not fetched yet (${status.lenses.length > 0 ? `${what} at ${status.stage}` : status.stage})`;
    }
  }
}

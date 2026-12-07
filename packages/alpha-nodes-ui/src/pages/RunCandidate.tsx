/**
 * Run candidate page (`#/runs/<run_id>/candidate/<id>`): dossier headline, per-lens verdicts with
 * claim drill-down into the cited values, and the review; Back/Previous/Next follow the list order.
 * See documentation/design/frontend.md, App (carried over from the removed lensgraph-ui, F9).
 */
import Alert from "@mui/material/Alert";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import Button from "@mui/material/Button";
import { CandidateGraph } from "../generic/CandidateGraph";
import { Cites } from "../generic/Cites";
import { Facts } from "../generic/Facts";
import { fmt } from "../generic/format";
import { listNeighbours } from "../generic/listOrder";
import type { RunView } from "../generic/types/contracts";
import type { ListState } from "../generic/listState";
import { candidateHref, summaryHref } from "../router";
import { orderedCandidateIds } from "./runColumns";
import { FlagItem, ReviewCard, VerdictCard } from "./shared/cards";

/** Back to the list, and Previous/Next along the list's current sort and filter order. */
function ListNav({ id, run, list }: { id: string; run: RunView; list: ListState }) {
  const runId = run.summary.run_id;
  const pos = listNeighbours(orderedCandidateIds(run, list), id);
  const step = (label: string, target: string | null) =>
    target ? (
      <Button size="small" href={candidateHref(runId, target, list)}>{label}</Button>
    ) : (
      <Button size="small" disabled>{label}</Button>
    );
  return (
    <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
      <Button size="small" href={summaryHref(runId, list)}>Back to list</Button>
      {step("Previous", pos.prev)}
      {step("Next", pos.next)}
      <Typography variant="body2" color="text.secondary">
        {pos.index >= 0 ? `${pos.index + 1} of ${pos.total}` : "not in the current list"}
      </Typography>
    </Stack>
  );
}

/** One candidate's dossier and review, from `RunView.candidates`. */
export function RunCandidatePage({ id, run, list }: { id: string; run: RunView; list: ListState }) {
  const candidate = run.candidates.find((c) => c.id === id);
  if (!candidate) return <Alert severity="error">Unknown candidate {id}</Alert>;
  const { dossier, review } = candidate.record;
  return (
    <Stack spacing={2}>
      <ListNav id={id} run={run} list={list} />
      <Typography variant="h5" component="h1">Candidate {candidate.id}</Typography>
      <Facts
        facts={[
          { label: "Overall stance", value: fmt(dossier.overall_stance) },
          { label: "Direction", value: fmt(dossier.direction) },
          { label: "Confidence", value: fmt(dossier.confidence) },
          { label: "Evidence share", value: fmt(dossier.evidence_share) },
          { label: "Agreement", value: fmt(dossier.agreement) },
        ]}
      />
      {dossier.flags.map((f, i) => <FlagItem key={i} flag={f} />)}
      <Typography variant="h6" component="h2">Verdicts</Typography>
      {dossier.verdicts.map((v) => <VerdictCard key={v.lens} verdict={v} candidate={candidate} renderCites={(cites) => <Cites cites={cites} cited={run.cited} />} />)}
      <CandidateGraph id={id} run={run} />
      {review && <ReviewCard review={review} />}
    </Stack>
  );
}

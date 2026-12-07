/**
 * Company Review tab: the carried review card (summary, fit, gaps, flags) when a review ran, else
 * why not. LLM text is rendered as text only. See documentation/design/frontend.md, Views
 * (`CompanyView`, review).
 */
import Typography from "@mui/material/Typography";
import type { CompanyView } from "../../generic/types/contracts";
import { ReviewCard } from "../shared/cards";
import { Gate } from "./shared";

/** The review card. */
export function Review({ view }: { view: CompanyView }) {
  const review = view.review.review;
  return (
    <Gate status={view.review.status} verdict={view.verdict}>
      {review ? <ReviewCard review={review} /> : <Typography>No review ran.</Typography>}
    </Gate>
  );
}

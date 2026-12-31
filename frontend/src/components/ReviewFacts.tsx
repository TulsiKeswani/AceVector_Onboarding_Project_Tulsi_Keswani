import type { ReviewRating, ReviewRow } from "../api/types";

export const ratingName: Record<ReviewRating, string> = {
  very_good: "Very good",
  good: "Good",
  needs_improvement: "Needs improvement",
};

const of = (part: number, whole: number) => (whole ? `${part} of ${whole}` : "None");

/** One column each. The small text under a figure explains it. */
export const facts: { name: string; value: (r: ReviewRow) => string; note?: (r: ReviewRow) => string | false }[] = [
  { name: "Steps done", value: (r) => of(r.done, r.steps) },
  { name: "On time", value: (r) => of(r.on_time, r.steps) },
  {
    name: "Late by them",
    value: (r) => String(r.late_own),
    note: (r) => r.late_others > 0 && `${r.late_others} more late, waiting on others`,
  },
  {
    name: "Approved first time",
    value: (r) => of(r.approved_first_time, r.checked),
    note: (r) => r.changes_asked > 0 && `Changes asked ${r.changes_asked}×`,
  },
  { name: "Mandatory training", value: (r) => of(r.training_done, r.training) },
  {
    name: "Sessions attended",
    value: (r) => of(r.sessions_attended, r.sessions),
    note: (r) => r.sessions_missed > 0 && `Missed ${r.sessions_missed}×`,
  },
  { name: "1-to-1 calls", value: (r) => String(r.one_on_ones) },
  { name: "Buddy calls", value: (r) => String(r.buddy_calls) },
];

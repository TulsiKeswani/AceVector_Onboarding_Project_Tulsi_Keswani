import type { Task } from "../../api/types";
import { byMilestone } from "../../components/format";

/** How much of one part of the plan is done. It counts the whole part, whichever tab is open. */
export function PartProgress({ plan, part }: { plan: Task[]; part: string }) {
  const steps = byMilestone(plan).find(({ title }) => title === part)?.steps ?? [];
  const done = steps.filter((task) => task.status === "completed").length;
  return (
    <span className="shrink-0 text-sm font-normal text-muted">
      {done} of {steps.length} done
    </span>
  );
}

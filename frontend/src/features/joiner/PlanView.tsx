import { ArrowLeft, Check, Circle, CircleDashed, Clock, List, Table2 } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";

import { useJourney } from "../../api/hooks";
import type { Journey, Task, TaskStatus } from "../../api/types";
import { byMilestone, dateAndTime, partyName, shortDate, statusName } from "../../components/format";
import { Badge, Button, Empty, Loaded, Tabs } from "../../components/ui";
import { PartProgress } from "./PartProgress";
import { PlanTable } from "./PlanTable";

const statusIcon = {
  not_started: <Circle size={20} className="text-muted" aria-hidden />,
  in_progress: <CircleDashed size={20} className="text-brand" aria-hidden />,
  submitted: <Clock size={20} className="text-brand" aria-hidden />,
  completed: (
    <span className="grid size-5 place-items-center rounded-full bg-good text-white">
      <Check size={13} strokeWidth={3} aria-hidden />
    </span>
  ),
};

/** Who does it, and who is holding it up if that is someone else. */
function whoText({ responsible, waiting_on: waiting }: Task): string {
  if (waiting && waiting !== "joiner") return `Waiting on ${partyName[waiting]}`;
  if (responsible === "joiner") return "Your step";
  const name = partyName[responsible];
  return `${name.charAt(0).toUpperCase()}${name.slice(1)} does this`;
}

function TaskRow({ task, onOpen }: { task: Task; onOpen: (id: string) => void }) {
  const done = task.status === "completed";
  return (
    <li>
      <button
        type="button"
        onClick={() => onOpen(task.id)}
        className="flex w-full items-center gap-3 rounded-lg px-2 py-3 text-left hover:bg-canvas"
      >
        <span className="shrink-0">{statusIcon[task.status]}</span>
        <span className="min-w-0 flex-1">
          <span className={`block font-medium ${done ? "text-muted" : ""}`}>{task.title}</span>
          <span className="block text-sm text-muted">
            {statusName[task.status]} · Due {shortDate(task.due_date)} · {whoText(task)}
          </span>
          {task.session && (task.status === "not_started" || task.status === "in_progress") && (
            <span className="block text-sm font-medium">{dateAndTime(task.session.starts_at)}</span>
          )}
        </span>
        <span className="flex shrink-0 flex-col items-end gap-1 sm:flex-row">
          {task.is_compliance && !done && <Badge tone="brand">Mandatory</Badge>}
          {task.is_overdue && <Badge tone="bad">Overdue</Badge>}
        </span>
      </button>
    </li>
  );
}

const names = {
  all: "All",
  not_started: "Not started",
  in_progress: "In progress",
  completed: "Completed",
};
type Show = keyof typeof names;
const shows = Object.keys(names) as Show[];

/** Work sent for review is not finished, so it stays with what is in progress. */
const groupOf = (status: TaskStatus): Show => (status === "submitted" ? "in_progress" : status);

const nothing: Record<Show, string> = {
  all: "Your plan has no steps yet.",
  not_started: "Every step has been started.",
  in_progress: "Nothing is in progress right now. Pick a step from Not started.",
  completed: "No step is completed yet. The ones you finish will be listed here.",
};

function StepList({ journey, tasks, onOpen }: {
  journey: Journey;
  tasks: Task[];
  onOpen: (id: string) => void;
}) {
  return (
    <div className="space-y-6">
      {byMilestone(tasks).map(({ title, steps }) => (
        <section key={title}>
          <div className="flex items-baseline justify-between gap-3 rounded-lg bg-canvas px-3 py-2">
            <h2 className="font-semibold">{title}</h2>
            <PartProgress plan={journey.tasks} part={title} />
          </div>
          <ul className="mt-1 divide-y divide-line">
            {steps.map((task) => (
              <TaskRow key={task.id} task={task} onOpen={onOpen} />
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function Plan({ journey, onOpen }: { journey: Journey; onOpen: (id: string) => void }) {
  // Kept in the address, so a reload or the Back button returns to the same place.
  const [params, setParams] = useSearchParams();
  const show = shows.find((name) => name === params.get("show")) ?? "all";
  const asTable = params.get("view") === "table";
  const set = (name: string, value: string | null) =>
    setParams(
      (now) => {
        if (value) now.set(name, value);
        else now.delete(name);
        return now;
      },
      { replace: true },
    );

  const pick = (name: Show) =>
    name === "all" ? journey.tasks : journey.tasks.filter((t) => groupOf(t.status) === name);
  const labels = Object.fromEntries(
    shows.map((name) => [name, `${names[name]} (${pick(name).length})`]),
  ) as Record<Show, string>;
  const tasks = pick(show);

  return (
    <div className="space-y-5">
      <Link to="/journey" className="inline-flex items-center gap-2 font-medium text-brand underline">
        <ArrowLeft size={16} aria-hidden /> Back to Home
      </Link>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">Your 90-day plan</h1>
        <Button look="secondary" onClick={() => set("view", asTable ? null : "table")}>
          {asTable ? <List size={16} aria-hidden /> : <Table2 size={16} aria-hidden />}
          {asTable ? "View as list" : "View in table"}
        </Button>
      </div>
      <Tabs
        label="Steps by status"
        names={labels}
        current={show}
        onChange={(name) => set("show", name === "all" ? null : name)}
      />
      <div role="tabpanel" aria-label={labels[show]}>
        {tasks.length === 0 ? (
          <Empty>{nothing[show]}</Empty>
        ) : (
          <div className="rounded-xl border border-line bg-white p-5">
            {asTable ? (
              <PlanTable journey={journey} tasks={tasks} onOpen={onOpen} />
            ) : (
              <StepList journey={journey} tasks={tasks} onOpen={onOpen} />
            )}
          </div>
        )}
      </div>
    </div>
  );
}

/** Every step from before joining to Day 90, on a page of its own. */
export const PlanView = ({ onOpenTask }: { onOpenTask: (id: string) => void }) => (
  <Loaded query={useJourney()}>
    {(journey) => <Plan journey={journey} onOpen={onOpenTask} />}
  </Loaded>
);

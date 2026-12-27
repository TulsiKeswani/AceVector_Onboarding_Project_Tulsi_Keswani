import {
  Check,
  ChevronDown,
  Circle,
  CircleDashed,
  CircleHelp,
  Clock,
} from "lucide-react";
import { Link } from "react-router-dom";

import { useJourney, useSupport } from "../../api/hooks";
import type { Journey, Me, PersonCard, Task } from "../../api/types";
import {
  byMilestone,
  dateAndTime,
  firstName,
  partyName,
  shortDate,
  statusName,
} from "../../components/format";
import { Avatar, Badge, Card, Loaded } from "../../components/ui";
import { Overdue, Today } from "./TaskLists";
import { Tour, useTour } from "./Tour";
import { NewForYou } from "./news";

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

function Hello({ journey, onHelp }: { journey: Journey; onHelp: () => void }) {
  const { current_day: day, completion_percent: percent, tasks } = journey;
  const done = tasks.filter((t) => t.status === "completed").length;
  const when =
    day < 1 ? `You join on ${shortDate(journey.joining_date)}` : `Day ${Math.min(day, 90)} of 90`;
  return (
    <section className="rounded-xl bg-ace-petrol p-6 text-white">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Hi {firstName(journey.full_name)}</h1>
          <p className="mt-1 text-white/85">
            {when} · {journey.designation}
          </p>
        </div>
          <button
            type="button"
            onClick={onHelp}
            className="inline-flex min-h-10 items-center gap-2 text-sm font-semibold underline focus-visible:outline-white"
          >
            <CircleHelp size={16} aria-hidden /> Show me around
          </button>
      </div>
      <p className="mt-5 mb-2 font-semibold">
        {done} of {tasks.length} steps done ({percent}%)
      </p>
      <div
        role="progressbar"
        aria-label="Onboarding progress"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-2.5 overflow-hidden rounded-full bg-white/20"
      >
        <div className="h-full rounded-full bg-white" style={{ width: `${percent}%` }} />
      </div>
    </section>
  );
}

/** Every step in day order. Closed at first, so nobody has to read 90 days to begin. */
function Plan({ tasks, onOpen }: { tasks: Task[]; onOpen: (id: string) => void }) {
  const parts = byMilestone(tasks);
  const current = parts.find(({ steps }) => steps.some((s) => s.status !== "completed"));
  const finished = tasks.filter((t) => t.status === "completed").length;
  return (
    <details data-tour="plan" className="group/plan rounded-xl border border-line bg-white p-5">
      <summary className="flex cursor-pointer list-none items-center gap-3">
        <span className="mr-auto">
          <h2 className="text-lg font-semibold">Your 90-day plan</h2>
          <span className="text-sm text-muted">
            {finished} of {tasks.length} steps done. Open it to see what comes later.
          </span>
        </span>
        <ChevronDown size={20} aria-hidden className="text-muted group-open/plan:rotate-180" />
      </summary>
      <div className="mt-3 divide-y divide-line">
        {parts.map(({ title, steps }) => {
          const done = steps.filter((s) => s.status === "completed").length;
          const late = steps.filter((s) => s.is_overdue).length;
          return (
            <details
              key={title}
              open={title === current?.title}
              className="group py-1"
            >
              <summary className="flex cursor-pointer list-none items-center gap-3 py-3">
                <h3 className="mr-auto font-semibold">{title}</h3>
                {late > 0 && <span className="text-sm font-semibold text-bad">{late} overdue</span>}
                <span className="text-sm text-muted">
                  {done} of {steps.length} done
                </span>
                <ChevronDown size={18} aria-hidden className="text-muted group-open:rotate-180" />
              </summary>
              <ul className="-mx-2 divide-y divide-line">
                {steps.map((task) => (
                  <TaskRow key={task.id} task={task} onOpen={onOpen} />
                ))}
              </ul>
            </details>
          );
        })}
      </div>
    </details>
  );
}

function Person({ label, person }: { label: string; person: PersonCard }) {
  return (
    <li className="flex items-center gap-3">
      <Avatar name={person.full_name} />
      <div className="min-w-0">
        <p className="text-sm text-muted">{label}</p>
        <p className="font-semibold">{person.full_name}</p>
        <a href={`mailto:${person.email}`} className="text-sm font-medium text-brand underline">
          Send an email
        </a>
      </div>
    </li>
  );
}

function People({ journey }: { journey: Journey }) {
  const support = useSupport();
  const now = new Date().toISOString();
  const meeting = support.data?.interventions
    .filter((i) => i.type === "one_on_one" && i.status !== "completed" && i.scheduled_at)
    .filter((i) => new Date(i.scheduled_at!).toISOString() > now)
    .toSorted((a, b) => a.scheduled_at!.localeCompare(b.scheduled_at!))[0];
  return (
    <Card title="Your people">
      <ul className="grid gap-4 sm:grid-cols-2">
        <Person label="Your manager" person={journey.manager} />
        {journey.buddy ? (
          <Person label="Your buddy" person={journey.buddy} />
        ) : (
          <li className="text-muted">Your manager will choose a buddy for you soon.</li>
        )}
      </ul>
      {meeting && (
        <p className="mt-4 rounded-lg bg-canvas px-4 py-3">
          One-to-one with {firstName(journey.manager.full_name)}:{" "}
          <span className="font-semibold">{dateAndTime(meeting.scheduled_at!)}</span>
        </p>
      )}
      <Link to="/my-buddy" className="mt-4 inline-block font-medium text-brand underline">
        Ask your buddy or book a call
      </Link>
    </Card>
  );
}

export function JourneyView({ me, onOpenTask, busy }: {
  me: Me;
  onOpenTask: (id: string) => void;
  /** Something else is open over the page, so the tour waits. */
  busy: boolean;
}) {
  const [tour, setTour] = useTour(me.id);
  return (
    <Loaded query={useJourney()}>
      {(journey) => (
        <div className="space-y-5">
          <Hello journey={journey} onHelp={() => setTour(true)} />
          <Today journey={journey} onOpen={onOpenTask} />
          <Overdue journey={journey} onOpen={onOpenTask} />
          <NewForYou />
          <Plan tasks={journey.tasks} onOpen={onOpenTask} />
          <People journey={journey} />
          {tour && !busy && <Tour onClose={() => setTour(false)} />}
        </div>
      )}
    </Loaded>
  );
}

import { ArrowRight, CalendarClock, Check, ChevronDown, Circle, CircleDashed, Clock } from "lucide-react";

import { useJourney } from "../../api/hooks";
import type { Journey, Task } from "../../api/types";
import {
  dateAndTime,
  firstName,
  partyName,
  phaseName,
  shortDate,
  statusName,
  timeOf,
} from "../../components/format";
import { Place } from "../../components/Session";
import { Badge, Button, Card, Loaded, type Tone } from "../../components/ui";

const paceText: Record<Journey["pace"], { label: string; tone: Tone }> = {
  on_pace: { label: "On pace", tone: "good" },
  catch_up: { label: "A little to catch up on", tone: "warn" },
  waiting: { label: "Waiting on others", tone: "brand" },
};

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

function TaskRow({ task, onOpen }: { task: Task; onOpen: (id: string) => void }) {
  const others = task.waiting_on && task.waiting_on !== "joiner" ? task.waiting_on : null;
  return (
    <li>
      <button
        type="button"
        onClick={() => onOpen(task.id)}
        className="flex w-full items-center gap-3 rounded-lg px-2 py-3 text-left hover:bg-canvas"
      >
        <span className="shrink-0">{statusIcon[task.status]}</span>
        <span className="min-w-0 flex-1">
          <span className={`block font-medium ${task.status === "completed" ? "text-muted" : ""}`}>
            {task.title}
          </span>
          <span className="block text-sm text-muted">
            {statusName[task.status]} · Due {shortDate(task.due_date)}
            {others && ` · Waiting on ${partyName[others]}`}
          </span>
          {task.session && (task.status === "not_started" || task.status === "in_progress") && (
            <span className="block text-sm font-medium">{dateAndTime(task.session.starts_at)}</span>
          )}
        </span>
        <span className="flex shrink-0 flex-col items-end gap-1 sm:flex-row">
          {task.is_compliance && task.status !== "completed" && (
            <Badge tone="warn">Mandatory</Badge>
          )}
          {task.is_overdue && <Badge tone={others ? "neutral" : "bad"}>Overdue</Badge>}
        </span>
      </button>
    </li>
  );
}

function TaskList({ tasks, onOpen }: { tasks: Task[]; onOpen: (id: string) => void }) {
  return (
    <ul className="-mx-2 divide-y divide-line">
      {tasks.map((task) => (
        <TaskRow key={task.id} task={task} onOpen={onOpen} />
      ))}
    </ul>
  );
}

/** Today's and tomorrow's sessions, so none is missed. */
function Sessions({ sessions, onOpen }: {
  sessions: Journey["sessions"];
  onOpen: (id: string) => void;
}) {
  return (
    <section
      aria-label="Your sessions"
      className="divide-y divide-line rounded-xl border-2 border-brand bg-white px-5"
    >
      {sessions.map((item) => (
        <div key={item.task_id} className="flex flex-wrap items-center gap-4 py-4">
          <CalendarClock size={24} aria-hidden className="shrink-0 text-brand" />
          <div className="min-w-0 flex-1">
            <p className="text-lg font-semibold">
              {item.is_today ? "Today" : "Tomorrow"}, {timeOf(item.starts_at)}: {item.title}
            </p>
            <Place place={item.place} />
          </div>
          <Button look="secondary" onClick={() => onOpen(item.task_id)}>
            Open task
          </Button>
        </div>
      ))}
    </section>
  );
}

function Progress({ journey }: { journey: Journey }) {
  const { current_day: day, completion_percent: percent } = journey;
  const pace = paceText[journey.pace];
  const when =
    day < 1 ? `You join on ${shortDate(journey.joining_date)}` : `Day ${Math.min(day, 90)} of 90`;
  return (
    <section className="rounded-xl bg-ink p-6 text-white">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Hi {firstName(journey.full_name)}</h1>
          <p className="mt-1 text-white/80">
            {when} · {journey.designation}
          </p>
        </div>
        <Badge tone={pace.tone}>{pace.label}</Badge>
      </div>
      <p className="mt-6 mb-2 font-semibold">{percent}% complete</p>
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
      <ul className="mt-4 grid gap-2 text-sm sm:grid-cols-3">
        {journey.phases.map(({ phase, completed, total }) => (
          <li key={phase} className={phase === journey.phase ? "font-semibold" : "text-white/75"}>
            {phaseName[phase]}: {completed} of {total}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function JourneyView({ onOpenTask }: { onOpenTask: (id: string) => void }) {
  return (
    <Loaded query={useJourney()}>
      {(journey) => {
        const { focus, tasks } = journey;
        const overdue = tasks.filter((t) => t.is_overdue);
        const mine = overdue.filter((t) => t.waiting_on === "joiner");
        const others = overdue.filter((t) => t.waiting_on !== "joiner");
        return (
          <div className="space-y-5">
            <Progress journey={journey} />
            {journey.sessions.length > 0 && (
              <Sessions sessions={journey.sessions} onOpen={onOpenTask} />
            )}

            <section className="flex flex-wrap items-center justify-between gap-4 rounded-xl border-2 border-brand bg-white p-5">
              <div className="min-w-0">
                {focus.task_id && (
                  <p className="text-sm font-semibold text-brand">Do this next</p>
                )}
                <h2 className="text-xl font-semibold">{focus.title}</h2>
                <p className="mt-1 text-muted">{focus.message}</p>
              </div>
              {focus.task_id && (
                <Button onClick={() => onOpenTask(focus.task_id!)}>
                  Open task <ArrowRight size={16} aria-hidden />
                </Button>
              )}
            </section>

            {mine.length > 0 && (
              <Card title={`Overdue for you (${mine.length})`}>
                <TaskList tasks={mine} onOpen={onOpenTask} />
              </Card>
            )}
            {others.length > 0 && (
              <Card title={`Overdue, waiting on others (${others.length})`}>
                <p className="mb-1 text-sm text-muted">These delays do not count against you.</p>
                <TaskList tasks={others} onOpen={onOpenTask} />
              </Card>
            )}

            <Card title="Your 90-day plan">
              <div className="divide-y divide-line">
                {journey.phases.map(({ phase, completed, total }) => (
                  <details key={phase} open={phase === journey.phase} className="group py-1">
                    <summary className="flex cursor-pointer list-none items-center justify-between py-3">
                      <h3 className="font-semibold">{phaseName[phase]}</h3>
                      <span className="flex items-center gap-2 text-sm text-muted">
                        {completed} of {total} done
                        <ChevronDown size={18} aria-hidden className="group-open:rotate-180" />
                      </span>
                    </summary>
                    <TaskList tasks={tasks.filter((t) => t.phase === phase)} onOpen={onOpenTask} />
                  </details>
                ))}
              </div>
            </Card>
          </div>
        );
      }}
    </Loaded>
  );
}

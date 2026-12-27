import { CalendarClock } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link } from "react-router-dom";

import type { Journey, Task } from "../../api/types";
import { nowHere, shortDate, timeOf } from "../../components/format";
import { Place } from "../../components/Session";
import { Badge, Button, ButtonLink, Card } from "../../components/ui";
import { type Help, daysLate, helpFor, isReady } from "./help";

/** Shown at first. The rest opens with one click. */
const SHOWN = 3;

const secondary =
  "inline-flex min-h-10 items-center justify-center rounded-button border border-line bg-white px-4 py-2 text-sm font-semibold hover:bg-canvas";

/** The one thing to press: open the step, or write to whoever is holding it up. */
function HelpButton({ task, help, main, onOpen }: {
  task: Task;
  help: Help;
  main: boolean;
  onOpen: (id: string) => void;
}) {
  const label = `${help.button}: ${task.title}`;
  const { write } = help;
  if (write && "email" in write) {
    const words = `subject=${encodeURIComponent(write.subject)}&body=${encodeURIComponent(write.draft)}`;
    return (
      <a href={`mailto:${write.email}?${words}`} aria-label={label} className={secondary}>
        {help.button}
      </a>
    );
  }
  if (write) {
    return (
      <Link to={write.to} state={{ draft: write.draft }} aria-label={label} className={secondary}>
        {help.button}
      </Link>
    );
  }
  if (task.survey_checkpoint !== null) {
    return (
      <ButtonLink to="/check-ins" look={main ? "accent" : "secondary"} label={label}>
        {help.button}
      </ButtonLink>
    );
  }
  return (
    <Button look={main ? "accent" : "secondary"} aria-label={label} onClick={() => onOpen(task.id)}>
      {help.button}
    </Button>
  );
}

function Row({ task, journey, when, main = false, onOpen }: {
  task: Task;
  journey: Journey;
  when: string;
  /** The first thing to do on this page. */
  main?: boolean;
  onOpen: (id: string) => void;
}) {
  const help = helpFor(task, journey);
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3 py-4 first:pt-0 last:pb-0">
      <div className="min-w-0 flex-1 basis-72">
        <p className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onOpen(task.id)}
            className="text-left font-semibold hover:underline"
          >
            {task.title}
          </button>
          {task.is_compliance && <Badge tone="brand">Mandatory</Badge>}
        </p>
        <p>{help.text}</p>
        <p className={`text-sm ${task.is_overdue ? "text-bad" : "text-muted"}`}>{when}</p>
      </div>
      <HelpButton task={task} help={help} main={main} onOpen={onOpen} />
    </li>
  );
}

function List<T>({ items, children }: { items: T[]; children: (item: T, index: number) => ReactNode }) {
  const [all, setAll] = useState(false);
  return (
    <>
      <ul className="divide-y divide-line">{(all ? items : items.slice(0, SHOWN)).map(children)}</ul>
      {items.length > SHOWN && (
        <Button look="quiet" className="mt-2 -ml-3" onClick={() => setAll(!all)}>
          {all ? "Show fewer" : `Show all ${items.length}`}
        </Button>
      )}
    </>
  );
}

const inDays = (task: Task) => {
  const days = -daysLate(task);
  return days === 0 ? "Due today" : days === 1 ? "Due tomorrow" : `Due ${shortDate(task.due_date)}`;
};

/** What to do today: sessions, what is due, and what was started. */
export function Today({ journey, onOpen }: { journey: Journey; onOpen: (id: string) => void }) {
  const { tasks, sessions, current_day: day } = journey;
  const today = nowHere().slice(0, 10);
  const held = new Set(sessions.map((s) => s.task_id));
  const ready = tasks
    .filter((t) => isReady(t, day) && !t.is_overdue && !held.has(t.id))
    .toSorted((a, b) => a.due_date.localeCompare(b.due_date) || a.due_day - b.due_day);
  const now = ready.filter((t) => t.due_date <= today || t.status === "in_progress");
  const next = ready.find((t) => !now.includes(t));
  const lateIsFirst = tasks.some((t) => t.is_overdue && isReady(t, day));
  const free = now.length === 0 && !sessions.some((s) => s.is_today);
  return (
    <div data-tour="today" className="scroll-mt-44 lg:scroll-mt-28">
      <Card title="Today's tasks">
        {sessions.length > 0 && (
          <ul aria-label="Your sessions" className="mb-4 space-y-3">
            {sessions.map((item) => (
              <li key={item.task_id} className="flex items-start gap-3 rounded-lg bg-brand-soft p-3">
                <CalendarClock size={20} aria-hidden className="mt-0.5 shrink-0 text-brand" />
                <span className="min-w-0 flex-1">
                  <button
                    type="button"
                    onClick={() => onOpen(item.task_id)}
                    className="block text-left font-semibold hover:underline"
                  >
                    {item.is_today ? "Today" : "Tomorrow"}, {timeOf(item.starts_at)}: {item.title}
                  </button>
                  <Place place={item.place} />
                </span>
              </li>
            ))}
          </ul>
        )}
        {now.length > 0 && (
          <List items={now}>
            {(task, index) => (
              <Row
                key={task.id}
                task={task}
                journey={journey}
                when={inDays(task)}
                main={index === 0 && !lateIsFirst}
                onOpen={onOpen}
              />
            )}
          </List>
        )}
        {free && (
          <p className={next ? "mb-4 text-muted" : "text-muted"}>
            {lateIsFirst
              ? "Nothing new is due today. It is a good day to finish what is late."
              : next
                ? "Nothing is due today. If you have time, you can start this early."
                : journey.focus.message}
          </p>
        )}
        {free && next && !lateIsFirst && (
          <ul>
            <Row task={next} journey={journey} when={inDays(next)} main onOpen={onOpen} />
          </ul>
        )}
      </Card>
    </div>
  );
}

const lateBy = (task: Task) => {
  const days = daysLate(task);
  return `${days} ${days === 1 ? "day" : "days"} late`;
};

/** Everything past its date, with the way to finish each one. */
export function Overdue({ journey, onOpen }: { journey: Journey; onOpen: (id: string) => void }) {
  const late = journey.tasks
    .filter((t) => t.is_overdue)
    .toSorted(
      (a, b) =>
        Number(b.is_compliance) - Number(a.is_compliance) || a.due_date.localeCompare(b.due_date),
    );
  if (late.length === 0) return null;
  const own = late.filter((t) => t.waiting_on === "joiner");
  const others = late.filter((t) => t.waiting_on !== "joiner");
  const row = (group: Task[]) => (task: Task, index: number) => (
    <Row
      key={task.id}
      task={task}
      journey={journey}
      when={lateBy(task)}
      main={group === own && index === 0}
      onOpen={onOpen}
    />
  );
  return (
    <div data-tour="overdue" className="scroll-mt-44 lg:scroll-mt-28">
      <Card title={`Overdue tasks (${late.length})`}>
        <p className="-mt-2 mb-4 text-muted">
          {own.length === 0
            ? "You have done your part. These are late because of other people, and you can remind them."
            : others.length === 0
              ? "These are past their date. Do them one by one, starting from the top."
              : `You have to finish ${own.length}. The other ${others.length} ${others.length === 1 ? "is" : "are"} late because of someone else.`}
        </p>
        {own.length > 0 && (
          <>
            {others.length > 0 && <h3 className="mb-3 font-semibold text-brand">For you to finish</h3>}
            <List items={own}>{row(own)}</List>
          </>
        )}
        {others.length > 0 && (
          <>
            {own.length > 0 && (
              <h3 className="mt-5 mb-3 border-t border-line pt-5 font-semibold text-brand">
                Waiting on someone else
              </h3>
            )}
            <List items={others}>{row(others)}</List>
          </>
        )}
      </Card>
    </div>
  );
}

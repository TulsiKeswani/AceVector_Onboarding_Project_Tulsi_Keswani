import { ArrowRight, CalendarCheck, CalendarClock, CalendarPlus, ChevronRight, ClipboardCheck, FileCheck2, Link2, ListTodo, UserPlus } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link } from "react-router-dom";

import { useActions, useChange, useTeam, useTeamFigures } from "../../api/hooks";
import type { ActionItem, JoinerCard, NextStep, TeamFigures } from "../../api/types";
import { FullList } from "../../components/FullList";
import { bandName, bandTone, dateAndTime, dayText, firstName, processName, shortDate } from "../../components/format";
import { Avatar, Badge, Button, ButtonLink, Empty, Loaded, inputStyle } from "../../components/ui";

/** Rows on the page itself, however long the list is. */
const SHOWN = 4;

const pageOf = (assignmentId: string) => `/manager/joiners/${assignmentId}`;

function Figure({ label, value, note, bad }: {
  label: string;
  value: ReactNode;
  note: string;
  bad?: boolean;
}) {
  return (
    <div className="rounded-xl border border-line bg-white px-5 py-4 leading-snug">
      <p className="text-sm font-semibold">{label}</p>
      <p className={`text-3xl leading-tight font-bold ${bad ? "text-bad" : ""}`}>{value}</p>
      <p className="text-sm text-muted">{note}</p>
    </div>
  );
}

function Figures({ figures }: { figures: TeamFigures }) {
  const { joiners, average_progress: average, overdue, next_one_on_one: next } = figures;
  return (
    <div className="grid gap-4 sm:grid-cols-3">
      <Figure
        label="Average progress"
        value={average === null ? "–" : `${average}%`}
        note={joiners === 1 ? "1 new joiner" : `${joiners} new joiners`}
      />
      <Figure
        label="Overdue tasks"
        value={overdue}
        note={overdue ? "across your team" : "Everything is on time"}
        bad={overdue > 0}
      />
      <Figure
        label="Upcoming one-to-ones"
        value={figures.upcoming_one_on_ones}
        note={
          next ? `${firstName(next.joiner_name)}, ${dateAndTime(next.scheduled_at)}` : "None planned"
        }
      />
    </div>
  );
}

const kinds: Record<ActionItem["kind"], { icon: typeof Link2; does: string }> = {
  link: { icon: Link2, does: "Add link" },
  session: { icon: CalendarClock, does: "Set a time" },
  held: { icon: CalendarCheck, does: "Mark as done" },
  review: { icon: FileCheck2, does: "Review" },
  assign_buddy: { icon: UserPlus, does: "Choose" },
  plan_one_on_one: { icon: CalendarPlus, does: "Plan" },
  finish_one_on_one: { icon: CalendarCheck, does: "Mark as done" },
  write_review: { icon: ClipboardCheck, does: "Write" },
  task: { icon: ListTodo, does: "Open" },
};

const opens = ({ kind, assignment_id: id, task_id: task }: ActionItem) =>
  kind === "write_review"
    ? "/manager/reviews"
    : pageOf(id) +
      (task
        ? `?task=${task}`
        : kind === "assign_buddy"
          ? "?do=buddy"
          : kind === "plan_one_on_one"
            ? "?do=one_on_one"
            : "");

/** One thing only the manager can do. Links and finished 1:1s are handled without leaving. */
function ActionRow({ item }: { item: ActionItem }) {
  const change = useChange();
  const [adding, setAdding] = useState(false);
  const [link, setLink] = useState("");
  const { icon: Icon, does } = kinds[item.kind];
  const name = firstName(item.joiner_name);
  const wanted = item.missing[0];
  const label = `${does}: ${item.title}, ${item.joiner_name}`;
  return (
    <li className="px-2 py-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Icon size={20} aria-hidden className="shrink-0 text-brand" />
        <Link to={opens(item)} className="group min-w-40 flex-1">
          <span className="block font-semibold group-hover:underline">{item.title}</span>
          <span className="block text-sm text-muted">
            {item.joiner_name}
            {item.missing.length > 0 && ` · Needs ${item.missing.join(", ")}`}
            {item.due_date && " · "}
            {item.due_date && (
              <span className={item.is_overdue ? "font-semibold text-bad" : ""}>
                {item.is_overdue ? "Was due" : "Due"} {shortDate(item.due_date)}
              </span>
            )}
          </span>
        </Link>
        {item.kind === "link" && item.missing.length < 2 ? (
          !adding && (
            <Button aria-label={label} onClick={() => setAdding(true)}>
              {does}
            </Button>
          )
        ) : item.kind === "finish_one_on_one" ? (
          <Button
            look="secondary"
            aria-label={label}
            busy={change.isPending}
            onClick={() =>
              change.save({
                path: `/manager/support/${item.support_id}/complete`,
                success: "One-to-one marked as done",
              })
            }
          >
            {does}
          </Button>
        ) : (
          <ButtonLink look="secondary" to={opens(item)} label={label}>
            {does}
          </ButtonLink>
        )}
      </div>
      {adding && (
        <form
          className="mt-3 flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            change.save(
              {
                path: wanted
                  ? `/tasks/${item.task_id}/materials/link`
                  : `/tasks/${item.task_id}/attach_link`,
                body: wanted ? { title: wanted, url: link.trim() } : { link: link.trim() },
                success: `Link added to ${name}'s step`,
              },
              () => setAdding(false),
            );
          }}
        >
          <label className="min-w-52 flex-1">
            <span className="mb-1 block text-sm font-medium">
              {wanted ? `${wanted} for ${name}` : `Link ${name} needs`}
            </span>
            <input
              type="url"
              required
              autoFocus
              placeholder="https://"
              maxLength={2048}
              className={inputStyle}
              value={link}
              onChange={(event) => setLink(event.target.value)}
            />
          </label>
          <Button type="submit" busy={change.isPending}>
            Save link
          </Button>
          <Button look="quiet" onClick={() => setAdding(false)}>
            Cancel
          </Button>
        </form>
      )}
    </li>
  );
}

function Panel({ title, count, children }: { title: string; count?: number; children: ReactNode }) {
  return (
    <section aria-label={title} className="flex min-w-0 flex-col rounded-xl border border-line bg-white px-5 pt-5 pb-3">
      <h2 className="mb-2 text-lg font-bold">
        {title}
        {!!count && <span className="ml-2 text-base text-muted">{count}</span>}
      </h2>
      {children}
    </section>
  );
}

const actionKey = (a: ActionItem) => `${a.kind}${a.support_id ?? a.task_id ?? a.assignment_id}`;

const moreStyle =
  "mt-auto flex min-h-10 w-full items-center justify-center border-t border-line pt-2 text-sm font-semibold text-brand hover:underline";

/** The first few of a list. The rest open in a pop-up, so the page keeps its shape. */
function ShortList<T>({ title, items, shown = SHOWN, empty, row, words }: {
  title: string;
  shown?: number;
  items: T[];
  empty?: string;
  row: (item: T) => ReactNode;
  words: (item: T) => string;
}) {
  const [all, setAll] = useState(false);
  const [filters, setFilters] = useState({ only: "", search: "", rows: "" });
  const [offset, setOffset] = useState(0);
  return (
    <Panel title={title} count={items.length}>
      {items.length === 0 ? (
        <Empty>{empty}</Empty>
      ) : (
        <ul className="-mx-2 divide-y divide-line">{items.slice(0, shown).map(row)}</ul>
      )}
      {items.length > shown && (
        <button type="button" onClick={() => setAll(true)} className={moreStyle}>
          View complete list ({items.length})
        </button>
      )}
      {all && (
        <FullList
          title={title}
          items={items}
          row={row}
          words={words}
          values={filters}
          offset={offset}
          set={(name, value) => {
            setFilters({ ...filters, [name]: value });
            setOffset(0);
          }}
          setOffset={setOffset}
          onClose={() => setAll(false)}
        />
      )}
    </Panel>
  );
}

const needsHelp = (j: JoinerCard) => j.band !== "on_track" || j.alert_status === "open";

/** How many steps are late, and who they wait on. */
function lateText(joiner: JoinerCard): string {
  const { overdue_joiner: theirs, overdue_others: rest, overdue_you: yours } = joiner;
  const waits = [
    [theirs, firstName(joiner.full_name)],
    [yours, "you"],
    [rest - yours, "others"],
  ].filter(([n]) => n !== 0);
  const late = `${theirs + rest} late ${theirs + rest === 1 ? "step" : "steps"}`;
  return waits.length === 1
    ? `${late}, waiting on ${waits[0]![1]}`
    : `${late}: ${waits.map(([n, who]) => `${n} on ${who}`).join(", ")}`;
}

const stepLink = (joiner: JoinerCard, { task_id: task, opens }: NextStep) =>
  pageOf(joiner.assignment_id) + (opens === "task" ? (task ? `?task=${task}` : "") : `?do=${opens}`);

function WhoNeedsHelp({ joiners }: { joiners: JoinerCard[] }) {
  const people = joiners.filter(needsHelp);
  return (
    <Panel title="Who needs help" count={people.length}>
      {people.length === 0 ? (
        <Empty>Everyone is on track.</Empty>
      ) : (
        <ul className="divide-y divide-line">
          {people.slice(0, SHOWN).map((joiner) => {
            const late = joiner.overdue_joiner + joiner.overdue_others;
            const training = joiner.signals.find((s) => s.code === "compliance_overdue");
            const next = joiner.next_steps[0];
            return (
              <li key={joiner.assignment_id} className="py-3">
                <Link to={pageOf(joiner.assignment_id)} className="group block">
                  <span className="flex items-center justify-between gap-3">
                    <span className="truncate font-semibold group-hover:underline">
                      {joiner.full_name}
                    </span>
                    <Badge tone={bandTone[joiner.band]}>
                      {joiner.band === "on_track" ? "Alert open" : bandName[joiner.band]}
                    </Badge>
                  </span>
                  {training && (
                    <span className="mt-1 block text-sm font-semibold text-bad">
                      {training.detail}: {training.tasks.join(", ")}
                    </span>
                  )}
                  <span className="mt-1 block text-sm text-muted">
                    {late > 0 ? lateText(joiner) : !training && joiner.signals[0]?.detail}
                  </span>
                </Link>
                {next && (
                  <Link
                    to={stepLink(joiner, next)}
                    className="mt-1.5 flex items-start gap-1.5 text-sm font-semibold text-brand hover:underline"
                  >
                    <ArrowRight size={16} aria-hidden className="mt-0.5 shrink-0" />
                    <span>{next.text}</span>
                  </Link>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {people.length > 0 && (
        <Link
          to="/manager/escalations"
          className={moreStyle}
        >
          Respond in Alerts
        </Link>
      )}
    </Panel>
  );
}

function JoinerRow({ joiner }: { joiner: JoinerCard }) {
  const late = joiner.overdue_joiner + joiner.overdue_others;
  return (
    <li>
      <Link
        to={pageOf(joiner.assignment_id)}
        className="group flex items-center gap-4 rounded-lg px-2 py-3 hover:bg-canvas"
      >
        <Avatar name={joiner.full_name} />
        <span className="grid min-w-0 flex-1 items-center gap-x-6 gap-y-1 md:grid-cols-[minmax(0,3fr)_minmax(0,3fr)_minmax(0,2fr)_5.5rem]">
          <span className="min-w-0">
            <span className="block truncate font-semibold">{joiner.full_name}</span>
            <span className="block truncate text-sm text-muted">{joiner.designation}</span>
          </span>
          <span className="text-sm">
            {processName[joiner.phase]}
            <span className="block text-muted">
              {dayText(joiner)} · Buddy: {joiner.buddy_name ?? "not chosen yet"}
            </span>
          </span>
          <span className="text-sm">
            <span className="flex items-center gap-3">
              <span
                role="progressbar"
                aria-label={`${joiner.full_name}'s progress`}
                aria-valuenow={joiner.completion_percent}
                aria-valuemin={0}
                aria-valuemax={100}
                className="h-2 min-w-16 flex-1 overflow-hidden rounded-full bg-canvas"
              >
                <span
                  className="block h-full rounded-full bg-brand"
                  style={{ width: `${joiner.completion_percent}%` }}
                />
              </span>
              <span className="font-semibold">{joiner.completion_percent}%</span>
            </span>
            <span className={`block ${late ? "font-semibold text-bad" : "text-muted"}`}>
              {late ? `${late} overdue` : "Nothing overdue"}
            </span>
          </span>
          <span className="text-sm md:text-right">
            {joiner.band === "on_track" ? (
              bandName.on_track
            ) : (
              <Badge tone={bandTone[joiner.band]}>{bandName[joiner.band]}</Badge>
            )}
          </span>
        </span>
        <ChevronRight size={18} aria-hidden className="shrink-0 text-muted group-hover:text-brand" />
      </Link>
    </li>
  );
}

export function Overview() {
  const team = useTeam();
  const figures = useTeamFigures();
  const actions = useActions();
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">My team</h1>
      <Loaded query={team}>
        {(joiners) =>
          joiners.length === 0 ? (
            <Empty>You have no new joiners right now. HR adds them, and they appear here.</Empty>
          ) : (
            <>
              <Loaded query={figures}>{(found) => <Figures figures={found} />}</Loaded>
              <div className="grid gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
                <Loaded query={actions}>
                  {(items) => (
                    <ShortList
                      title="Needs you"
                      shown={5}
                      items={items}
                      empty="Nothing needs you right now. Links, reviews and one-to-ones appear here."
                      row={(item) => <ActionRow key={actionKey(item)} item={item} />}
                      words={(item) => `${item.title} ${item.joiner_name}`}
                    />
                  )}
                </Loaded>
                <WhoNeedsHelp joiners={joiners} />
              </div>
              <ShortList
                title="Your joinees"
                items={joiners}
                row={(joiner) => <JoinerRow key={joiner.assignment_id} joiner={joiner} />}
                words={(joiner) => `${joiner.full_name} ${joiner.designation}`}
              />
            </>
          )
        }
      </Loaded>
    </div>
  );
}

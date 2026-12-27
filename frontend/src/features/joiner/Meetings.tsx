import { Link } from "react-router-dom";

import type { Journey, Meeting } from "../../api/types";
import { nowHere, timeOf } from "../../components/format";
import { Place } from "../../components/Session";
import { Card } from "../../components/ui";
import { List } from "./TaskLists";

const dateOf = (moment: string | Date) => nowHere(new Date(moment)).slice(0, 10);
const part = (moment: string, options: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat("en-IN", options).format(new Date(moment));

export const isToday = (meeting: Meeting) => dateOf(meeting.starts_at) === dateOf(new Date());

function dayName(meeting: Meeting): string {
  if (isToday(meeting)) return "Today";
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  return dateOf(meeting.starts_at) === dateOf(tomorrow)
    ? "Tomorrow"
    : part(meeting.starts_at, { weekday: "long" });
}

const relation = { manager: "your manager", buddy: "your buddy", hr: "HR", it: "IT", joiner: "you" };

function plannedBy({ planned_by: name, planned_by_role: role }: Meeting): string {
  if (role === "joiner") return "Booked by you";
  const who = relation[role];
  // Nobody is on record, so only the team is known.
  return name === who ? `Planned by ${name}` : `Planned by ${name}, ${who}`;
}

const pageFor: Record<Meeting["kind"], string> = {
  session: "/journey",
  one_on_one: "/my-manager",
  buddy_call: "/my-buddy",
  hr_call: "/my-hr",
};

export function MeetingRow({ meeting, onOpen }: {
  meeting: Meeting;
  onOpen: (id: string) => void;
}) {
  const { task_id: task, starts_at: start, ends_at: end } = meeting;
  const title = "text-left font-semibold hover:underline";
  return (
    <li className="flex items-start gap-4 py-4 first:pt-0 last:pb-0">
      <span className="w-14 shrink-0 rounded-lg bg-brand-soft py-2 text-center text-brand">
        <span className="block text-xl leading-tight font-bold">{part(start, { day: "numeric" })}</span>
        <span className="block text-sm">{part(start, { month: "short" })}</span>
      </span>
      <div className="min-w-0 flex-1">
        {task ? (
          <button type="button" onClick={() => onOpen(task)} className={title}>
            {meeting.title}
          </button>
        ) : (
          <Link to={pageFor[meeting.kind]} className={title}>
            {meeting.title}
          </Link>
        )}
        <p className="font-medium">
          {dayName(meeting)}, {timeOf(start)}
          {end && ` to ${timeOf(end)}`}
        </p>
        {meeting.place && (
          <p>
            <Place place={meeting.place} />
          </p>
        )}
        {meeting.about && <p className="break-words">{meeting.about}</p>}
        <p className="text-sm text-muted">
          {plannedBy(meeting)}
          {meeting.kind === "hr_call" && ". Your manager cannot see this"}
          {meeting.waiting_for && `. ${meeting.waiting_for} still has to confirm`}
        </p>
      </div>
    </li>
  );
}

/** Everything they have to be at, soonest first, whoever planned it. */
export function Meetings({ journey, onOpen }: { journey: Journey; onOpen: (id: string) => void }) {
  const { meetings } = journey;
  return (
    <div data-tour="meetings" className="scroll-mt-44 lg:scroll-mt-28">
      <Card title={meetings.length > 0 ? `Upcoming meetings (${meetings.length})` : "Upcoming meetings"}>
        {meetings.length === 0 ? (
          <p className="text-muted">
            Nothing is planned yet. When HR or your manager sets a meeting, it shows here.
          </p>
        ) : (
          <List items={meetings}>
            {(meeting) => <MeetingRow key={meeting.id} meeting={meeting} onOpen={onOpen} />}
          </List>
        )}
      </Card>
    </div>
  );
}

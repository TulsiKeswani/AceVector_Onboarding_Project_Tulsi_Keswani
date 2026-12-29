import { CircleHelp } from "lucide-react";
import { Link } from "react-router-dom";

import { useJourney } from "../../api/hooks";
import type { Journey, Me, PersonCard } from "../../api/types";
import { firstName, shortDate } from "../../components/format";
import { Tour, useTour } from "../../components/Tour";
import { Avatar, ButtonLink, Card, Loaded } from "../../components/ui";
import { Meetings, isToday } from "./Meetings";
import { Overdue, Today } from "./TaskLists";
import { NewForYou } from "./news";
import { joinerStops } from "./tourStops";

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
      <div data-tour="plan" className="mt-5 w-fit">
        <ButtonLink to="/journey/plan" look="secondary">
          View your 90-day plan
        </ButtonLink>
      </div>
    </section>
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
      {(journey) => {
        const meetings = <Meetings journey={journey} onOpen={onOpenTask} />;
        // A meeting has a fixed time, so on the day itself it comes before the tasks.
        const meetingToday = journey.meetings.some(isToday);
        return (
          <div className="space-y-5">
            <Hello journey={journey} onHelp={() => setTour(true)} />
            {meetingToday && meetings}
            <Today journey={journey} onOpen={onOpenTask} />
            {!meetingToday && meetings}
            <Overdue journey={journey} onOpen={onOpenTask} />
            <NewForYou />
            <People journey={journey} />
            {tour && !busy && <Tour stops={joinerStops} onClose={() => setTour(false)} />}
          </div>
        );
      }}
    </Loaded>
  );
}

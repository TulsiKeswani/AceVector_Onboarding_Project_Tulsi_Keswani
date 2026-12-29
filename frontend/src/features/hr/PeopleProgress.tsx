import { Link } from "react-router-dom";

import type { PersonProgress } from "../../api/types";
import { shortDate } from "../../components/format";
import { Avatar } from "../../components/ui";

/** People shown for one role, and roles shown, before the complete list is needed. */
const PEOPLE = 3;
const ROLES = 6;

const day = (p: PersonProgress) =>
  p.current_day < 1 ? `Joins ${shortDate(p.joining_date)}` : `Day ${p.current_day}`;

/** Each role with its people, lowest score first. The role that needs most help leads. */
export function byRole(people: PersonProgress[]) {
  const roles = new Map<string, PersonProgress[]>();
  for (const person of people) roles.set(person.role, [...(roles.get(person.role) ?? []), person]);
  return [...roles];
}

/** The two who need most help, and the one doing best. */
const few = (people: PersonProgress[]) => {
  if (people.length <= PEOPLE) return people;
  const best = people.findLast((p) => p.score !== null);
  const first = people.slice(0, PEOPLE - 1);
  return best && !first.includes(best) ? [...first, best] : people.slice(0, PEOPLE);
};

export function PersonRow({ person, showRole }: { person: PersonProgress; showRole?: boolean }) {
  const { full_name: name, done, due, late, steps, score } = person;
  const part = (n: number) => `${steps ? (100 * n) / steps : 0}%`;
  return (
    <li>
      <Link
        to={`/hr/candidates/${person.assignment_id}`}
        className="flex items-center gap-3 rounded-lg px-2 py-2.5 hover:bg-canvas"
      >
        <Avatar name={name} photoId={person.photo_id} />
        <span className="min-w-0 flex-1">
          <span className="flex items-baseline justify-between gap-3">
            <span className="truncate font-semibold">{name}</span>
            {score === null ? (
              <span className="shrink-0 text-sm text-muted">
                {person.current_day < 1 ? "Not started" : "Just started"}
              </span>
            ) : (
              <span className="shrink-0 font-bold">
                <span className="sr-only">Score </span>
                {score}
                <span className="text-sm font-normal text-muted">/100</span>
              </span>
            )}
          </span>
          <span aria-hidden className="my-1.5 flex h-1.5 gap-0.5 overflow-hidden rounded-full bg-canvas">
            <span className="rounded-full bg-brand" style={{ width: part(done) }} />
            <span className="rounded-full bg-bad" style={{ width: part(late) }} />
          </span>
          <span className="block text-sm text-muted">
            {showRole && `${person.role} · `}
            {day(person)} · {done} of {steps} done ·{" "}
            <span className={late > 0 ? "font-semibold text-bad" : ""}>{due} due</span>
          </span>
        </span>
      </Link>
    </li>
  );
}

export function PeopleProgress({ people }: { people: PersonProgress[] }) {
  const roles = byRole(people);
  const shown = roles.slice(0, ROLES).reduce((sum, [, group]) => sum + few(group).length, 0);
  return (
    <section aria-label="How candidates are doing" className="rounded-xl border border-line bg-white p-5">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-1">
        <div>
          <h1 className="text-lg font-bold">How candidates are doing</h1>
          <p className="text-sm text-muted">
            By role, starting with whoever needs the most help. Only HR sees this.
          </p>
        </div>
        <details className="relative text-sm">
          <summary className="min-h-8 cursor-pointer font-semibold text-brand">
            How is the score worked out?
          </summary>
          <ul className="z-10 mt-1 list-disc space-y-1.5 rounded-lg border border-line bg-white py-4 pr-4 pl-8 shadow-lg sm:absolute sm:right-0 sm:w-96">
            <li>Each person is compared with their own plan, up to today.</li>
            <li>Harder steps count for more. First-day steps and forms count least.</li>
            <li>A step finished late counts for half.</li>
            <li>Waiting for a manager, buddy, HR or IT never lowers it.</li>
            <li>A longer record counts for more, so a few easy days cannot come out on top.</li>
            <li>Scores start on day 7. Before that there is too little to compare.</li>
          </ul>
        </details>
      </div>
      <div className="mt-4 grid gap-x-8 gap-y-5 md:grid-cols-2 xl:grid-cols-3">
        {roles.slice(0, ROLES).map(([role, group]) => (
          <div key={role} className="min-w-0">
            <h2 className="flex items-baseline justify-between gap-3 border-b border-line pb-1.5 font-semibold">
              <span className="truncate">{role}</span>
              {group.length > PEOPLE && (
                <Link
                  to={`/hr/candidates/progress?list=team&only=${encodeURIComponent(role)}`}
                  className="shrink-0 text-sm text-brand hover:underline"
                >
                  View all {group.length}
                </Link>
              )}
            </h2>
            <ul className="-mx-2">
              {few(group).map((person) => (
                <PersonRow key={person.assignment_id} person={person} />
              ))}
            </ul>
          </div>
        ))}
      </div>
      {shown < people.length && (
        <Link
          to="/hr/candidates/progress?list=team"
          className="mt-3 -mb-2 flex min-h-9 items-center justify-center border-t border-line pt-2 text-sm font-semibold text-brand hover:underline"
        >
          View complete list ({people.length})
        </Link>
      )}
    </section>
  );
}

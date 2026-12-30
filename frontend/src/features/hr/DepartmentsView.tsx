import { Link } from "react-router-dom";

import { useOverview } from "../../api/hooks";
import type { DelayCause, Overview, Party } from "../../api/types";
import { causeName } from "../../components/format";
import { Badge, Empty, Loaded } from "../../components/ui";
import { Rating } from "./People";
import { Trends } from "./Trends";

export type Department = Overview["departments"][number];

/** Reasons and people shown for one department. The rest are one click away. */
const SHOWN = 3;
/** A smaller change than this in a week is not a trend. */
const STEADY = 3;

const count = (n: number, one: string) => `${n} ${n === 1 ? one : `${one}s`}`;

const role: Record<Party, string> = {
  joiner: "joiner",
  manager: "manager",
  buddy: "buddy",
  hr: "",
  it: "",
};

export const lateSteps = (department: string, cause?: DelayCause) =>
  `/hr/steps?${new URLSearchParams({ due: "overdue", department, ...(cause && { cause }) })}`;

/** Points ahead of the plan today and a week ago. Behind is below zero. */
function gaps({ daily_progress: days }: Department) {
  const gap = (day?: { percent: number; planned: number }) => day && day.percent - day.planned;
  return { now: gap(days.at(-1)) ?? 0, before: gap(days.at(-8)) };
}

function Trend({ department }: { department: Department }) {
  const { now, before } = gaps(department);
  const change = before === undefined ? 0 : now - before;
  const place = (gap: number) =>
    gap === 0 ? "on plan" : `${count(Math.abs(gap), "point")} ${gap < 0 ? "behind" : "ahead"}`;
  return (
    <p className="mt-3 text-sm">
      {before !== undefined && Math.abs(change) >= STEADY && (
        <span className="mr-2">
          <Badge tone={change < 0 ? "bad" : "good"}>{change < 0 ? "Slipping" : "Catching up"}</Badge>
        </span>
      )}
      {place(now)}
      {before === undefined ? ", new this week" : `, was ${place(before)} a week ago`}
    </p>
  );
}

function Row({ department: d }: { department: Department }) {
  const more = d.held_by.length - SHOWN;
  return (
    <section
      aria-label={d.name}
      className="grid gap-x-10 gap-y-6 rounded-xl border border-line bg-white p-6 lg:grid-cols-3"
    >
      <div>
        <h2 className="text-lg font-bold">{d.name}</h2>
        <p className="text-sm text-muted">
          {count(d.joiners, "joiner")}, {count(d.overdue, "late step")}
        </p>
        <div aria-hidden className="relative mt-4 h-2.5 rounded-full bg-line">
          <span
            className="block h-full rounded-full bg-brand"
            style={{ width: `${d.completion_percent}%` }}
          />
          <span
            className="absolute -inset-y-1 w-0.5 bg-ink"
            style={{ left: `${Math.min(d.expected_percent, 99)}%` }}
          />
        </div>
        <p className="mt-2">
          <span className="font-bold">{d.completion_percent}% done</span>, {d.expected_percent}%
          planned by today
        </p>
        <Trend department={d} />
      </div>
      <div>
        <h3 className="mb-2 font-semibold">Why steps are late</h3>
        <ul className="space-y-1">
          {d.reasons.slice(0, SHOWN).map(({ cause, steps }) => (
            <li key={cause}>
              <Link
                to={lateSteps(d.name, cause)}
                className="-mx-2 flex min-h-9 items-center justify-between gap-4 rounded-lg px-2 hover:bg-canvas"
              >
                {causeName[cause]}{" "}
                <span className="font-bold tabular-nums">{steps}</span>
              </Link>
            </li>
          ))}
        </ul>
        <Link
          to={lateSteps(d.name)}
          className="mt-2 inline-block text-sm font-semibold text-brand hover:underline"
        >
          {d.overdue === 1 ? "See the late step" : `See all ${d.overdue} late steps`}
        </Link>
      </div>
      <div>
        <h3 className="mb-2 font-semibold">Who they wait on</h3>
        <ul className="space-y-1">
          {d.held_by.slice(0, SHOWN).map((h) => (
            <li key={`${h.owner}${h.name}`} className="flex min-h-9 items-center justify-between gap-4">
              <span className="min-w-0">
                {h.name}
                {role[h.owner] && <span className="text-muted">, {role[h.owner]}</span>}
              </span>
              <span className="shrink-0 text-right">
                <span className="font-bold tabular-nums">{h.steps}</span>
                <span className="text-sm text-muted">, up to {count(h.oldest_days, "day")} late</span>
              </span>
            </li>
          ))}
        </ul>
        {more > 0 && <p className="mt-2 text-sm text-muted">and {more} more</p>}
      </div>
    </section>
  );
}

/** The one thing that would help most, across every department. */
function Summary({ late, all }: { late: Department[]; all: number }) {
  const totals = new Map<DelayCause, { steps: number; places: number }>();
  for (const { reasons } of late)
    for (const { cause, steps } of reasons) {
      const sum = totals.get(cause) ?? { steps: 0, places: 0 };
      totals.set(cause, { steps: sum.steps + steps, places: sum.places + 1 });
    }
  const [[cause, top]] = [...totals].sort((a, b) => b[1].steps - a[1].steps) as [
    [DelayCause, { steps: number; places: number }],
  ];
  return (
    <p className="text-lg">
      <span className="font-bold">{late[0]!.name}</span> is furthest behind. Across the company,{" "}
      {count(all, "step")} {all === 1 ? "is" : "are"} late. The most common reason is{" "}
      <span className="font-bold">
        {causeName[cause].charAt(0).toLowerCase() + causeName[cause].slice(1)}
      </span>{" "}
      ({count(top.steps, "step")} in {count(top.places, "department")}).
    </p>
  );
}

/** Where onboarding is behind, why, and who can move it. */
export function DepartmentsView() {
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Departments</h1>
      <Loaded query={useOverview()}>
        {(data) => {
          const late = data.departments.filter((d) => d.overdue > 0);
          const onTime = data.departments.filter((d) => d.overdue === 0);
          if (data.departments.length === 0)
            return <Empty>Nobody is being onboarded right now.</Empty>;
          return (
            <div className="space-y-4">
              {late.length > 0 ? (
                <Summary late={late} all={data.overdue} />
              ) : (
                <p className="text-lg">Every department is on time.</p>
              )}
              <Trends data={data} />
              {late.map((d) => (
                <Row key={d.id} department={d} />
              ))}
              {late.length > 0 && onTime.length > 0 && (
                <p className="text-muted">No late steps in {onTime.map((d) => d.name).join(", ")}.</p>
              )}
              <Rating data={data} />
            </div>
          );
        }}
      </Loaded>
    </div>
  );
}

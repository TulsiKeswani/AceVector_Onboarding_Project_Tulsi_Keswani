import { Link } from "react-router-dom";

import type { Overview, Phase, RatingReason } from "../../api/types";
import { ChartCard, Columns, countScale } from "../../components/charts";
import { processName } from "../../components/format";
import { Card, Empty } from "../../components/ui";

const count = (n: number, one: string) => `${n} ${n === 1 ? one : `${one}s`}`;

/** How many people are in each stage, and how much of its steps everyone together has done. */
export function Stages({ data }: { data: Overview }) {
  const { stages } = data;
  const people: [Phase, number, string][] = [
    ["pre_joining", stages.pre_joining, "before the first day"],
    ["onboarding", stages.day_1_15 + stages.day_16_30, "day 1 to 30"],
    ["post_onboarding", stages.day_31_60 + stages.day_61_90 + stages.after_90, "from day 31"],
  ];
  const done = (phase: Phase) => {
    const { completed = 0, total = 0 } = data.phases.find((p) => p.phase === phase) ?? {};
    return { completed, total, percent: total ? Math.round((100 * completed) / total) : null };
  };
  return (
    <ChartCard
      title="Where people are"
      table={{
        columns: ["Stage", "People", "Steps done"],
        rows: people.map(([phase, number, when]) => {
          const { completed, total } = done(phase);
          return [`${processName[phase]}, ${when}`, number, `${completed} of ${total}`];
        }),
      }}
    >
      <Columns
        max={countScale(people.map(([, number]) => number))}
        items={people.map(([phase, number, when]) => ({
          label: processName[phase],
          values: [number],
          to: `/hr/candidates?phase=${phase}`,
          tip: `${processName[phase]}, ${when}: ${count(number, "person").replace("persons", "people")}`,
        }))}
      />
      <h3 className="mt-5 mb-2 font-semibold">Steps done by everyone</h3>
      <ul className="space-y-2">
        {people.map(([phase]) => {
          const { completed, total, percent } = done(phase);
          return (
            <li key={phase}>
              <span className="flex items-baseline justify-between gap-3">
                {processName[phase]}
                <span className="text-sm text-muted">
                  {total > 0 && `${completed} of ${total} `}
                  <span className="ml-1 text-base font-bold text-ink">
                    {percent === null ? "No steps" : `${percent}%`}
                  </span>
                </span>
              </span>
              <span aria-hidden className="mt-1 block h-1.5 overflow-hidden rounded-full bg-canvas">
                <span className="block h-full rounded-full bg-brand" style={{ width: `${percent ?? 0}%` }} />
              </span>
            </li>
          );
        })}
      </ul>
    </ChartCard>
  );
}

/** What the plans show, what to do about it, and where to see exactly who. */
const themes: Record<
  RatingReason["theme"],
  { title: string; sign: [one: string, many: string]; help: string; to?: string }
> = {
  missing_support: {
    title: "Not enough time with their manager or buddy",
    sign: ["has a late session", "have a late session"],
    help: "Ask managers and buddies to set a time this week.",
    to: "/hr?list=help&only=sessions",
  },
  unclear_expectations: {
    title: "Not sure what is expected",
    sign: ["has had no feedback from their manager", "have had no feedback from their manager"],
    help: "Ask managers for a short first review.",
  },
  access_delay: {
    title: "Waiting for access or equipment",
    sign: ["is waiting on IT support", "are waiting on IT support"],
    help: "Clear these steps with IT first.",
    to: "/hr/work?due=overdue&owner=it",
  },
  workload: {
    title: "Too much to do at once",
    sign: ["has 3 or more late steps of their own", "have 3 or more late steps of their own"],
    help: "Ask the manager which step matters most.",
    to: "/hr/work?due=overdue&owner=joiner",
  },
};

function Reason({ reason, all }: { reason: RatingReason; all: number }) {
  const { title, sign, help, to } = themes[reason.theme];
  const seen =
    reason.joiners > 0 &&
    `${reason.joiners} of ${count(all, "joiner")} ${sign[reason.joiners === 1 ? 0 : 1]}`;
  return (
    <li className="py-3">
      <p className="font-semibold">{title}</p>
      <p>
        {seen && (to ? <Link to={to} className="text-brand underline">{seen}</Link> : seen)}
        {seen && ". "}
        {reason.named && "Several joiners chose this in their check-in. "}
        <span className="text-muted">{help}</span>
      </p>
    </li>
  );
}

/** The score, and what may be behind it. No answer or message is ever shown here. */
export function Rating({ data }: { data: Overview }) {
  const { surveys, active_joiners: all } = data;
  const { average, min_responses: least, reasons } = surveys;
  const departments = data.departments.filter((d) => d.survey_average !== null);
  return (
    <Card title="How joiners feel" className="lg:col-span-2">
      <div className="grid gap-x-10 gap-y-5 md:grid-cols-[2fr_3fr]">
        <div>
          {average === null ? (
            <Empty>
              The average score shows once at least {least} people have answered, so nobody can be
              singled out.
            </Empty>
          ) : (
            <>
              <p>
                <span className="text-5xl font-bold">{average}</span>
                <span className="text-lg text-muted"> out of 5</span>
              </p>
              <p className="mt-1 text-muted">From the latest check-ins of {surveys.responses} people</p>
              {departments.length > 0 && (
                <ul className="mt-3 space-y-1">
                  {departments.map((d) => (
                    <li key={d.id}>
                      {d.name}: <span className="font-bold">{d.survey_average}</span>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
          <p className="mt-4 text-sm text-muted">
            Answers and messages stay hidden. Reasons come from work records, and from check-ins only
            when at least {least} people chose the same one.
          </p>
        </div>
        <div>
          <h3 className="font-semibold text-muted">
            {average === null
              ? "What may make onboarding hard"
              : average < 4
                ? "What may be pulling it down"
                : "What could make it even better"}
          </h3>
          {reasons.length === 0 ? (
            <p className="mt-2">No common problem stands out right now.</p>
          ) : (
            <ul className="divide-y divide-line">
              {reasons.slice(0, 3).map((reason) => (
                <Reason key={reason.theme} reason={reason} all={all} />
              ))}
            </ul>
          )}
        </div>
      </div>
    </Card>
  );
}

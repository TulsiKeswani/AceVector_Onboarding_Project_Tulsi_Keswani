import { ChevronRight } from "lucide-react";
import { Link } from "react-router-dom";

import type { Overview, Phase, RatingReason } from "../../api/types";
import { ChartCard, Columns, countScale } from "../../components/charts";
import { FullList } from "../../components/FullList";
import { processName } from "../../components/format";
import { Empty, Popup } from "../../components/ui";
import { useFilters } from "./useFilters";

const count = (n: number, one: string) => `${n} ${n === 1 ? one : `${one}s`}`;

const line = "grid grid-cols-[1fr_4rem_5.5rem] items-center gap-3 px-2";

/** Who is in one stage now, and how many of its steps they have done. A name opens that person's tracker. */
function StagePeople({ data }: { data: Overview }) {
  const { values, offset, set, setOffset, clear } = useFilters(["list", "only", "search", "rows"]);
  const stage = data.phases.find((p) => p.phase === values.list);
  if (!stage) return null;
  return (
    <FullList
      {...{ values, offset, set, setOffset }}
      onClose={clear}
      title={`${processName[stage.phase]} steps`}
      items={stage.people}
      words={(p) => p.full_name}
      head={
        <div aria-hidden className={`${line} border-b border-line pb-2 text-sm text-muted`}>
          <span>Candidate</span>
          <span className="text-right">Done</span>
          <span className="text-right">Remaining</span>
        </div>
      }
      row={(p) => (
        <li key={p.assignment_id} className={`${line} py-3`}>
          <span className="min-w-0">
            <Link
              to={`/hr/candidates/${p.assignment_id}`}
              className="font-semibold break-words text-brand underline-offset-4 hover:underline"
            >
              {p.full_name}
            </Link>
            {p.expected_phase && (
              <span className="block text-sm text-warn">
                Day {p.current_day}, should be in {processName[p.expected_phase]}
              </span>
            )}
          </span>
          <span className="text-right tabular-nums">
            {p.completed}
            <span className="sr-only"> done</span>
          </span>
          <span className="text-right font-bold tabular-nums">
            {p.total - p.completed}
            <span className="sr-only"> remaining</span>
          </span>
        </li>
      )}
    />
  );
}

const phases: Phase[] = ["pre_joining", "onboarding", "post_onboarding"];

/** How many people are in each stage, and how much of that stage they have done. */
export function Stages({ data }: { data: Overview }) {
  const { set } = useFilters(["list"]);
  const rows = phases.map((phase) => {
    const { completed = 0, total = 0, people = [] } = data.phases.find((p) => p.phase === phase) ?? {};
    const percent = total ? Math.round((100 * completed) / total) : null;
    return { phase, completed, total, percent, people: people.length, behind: people.filter((p) => p.expected_phase).length };
  });
  return (
    <ChartCard
      title="Where people are"
      table={{
        columns: ["Stage", "People", "Should have moved on", "Steps done"],
        rows: rows.map((r) => [processName[r.phase], r.people, r.behind, `${r.completed} of ${r.total}`]),
      }}
    >
      <div className="@container">
        <div className="grid gap-x-10 gap-y-5 @3xl:grid-cols-2">
          <Columns
            max={countScale(rows.map((r) => r.people))}
            items={rows.map((r) => ({
              label: processName[r.phase],
              values: [r.people],
              to: `/hr/candidates?phase=${r.phase}`,
              tip: `${processName[r.phase]}: ${count(r.people, "person").replace("persons", "people")}`,
            }))}
          />
          <div>
            <h3 className="mb-2 font-semibold">Steps done in their stage</h3>
            <ul className="-mx-2">
              {rows.map(({ phase, completed, total, percent, people, behind }) => {
                const empty = people === 0;
                return (
                  <li key={phase}>
                    <button
                      type="button"
                      aria-haspopup="dialog"
                      disabled={empty}
                      onClick={() => set("list", phase)}
                      className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left enabled:hover:bg-canvas"
                    >
                      <span className="min-w-0 flex-1">
                        <span className="flex items-baseline justify-between gap-3">
                          {processName[phase]}
                          {percent !== null && <span className="font-bold">{percent}%</span>}
                        </span>
                        <span aria-hidden className="mt-1 block h-1.5 overflow-hidden rounded-full bg-line">
                          <span className="block h-full rounded-full bg-brand" style={{ width: `${percent ?? 0}%` }} />
                        </span>
                        <span className="mt-0.5 block text-sm text-muted">
                          {empty ? "Nobody is here now" : `${completed} done, ${total - completed} remaining`}
                        </span>
                        {behind > 0 && (
                          <span className="block text-sm font-semibold text-warn">
                            {count(behind, "person").replace("persons", "people")} should have moved on by now
                          </span>
                        )}
                      </span>
                      {!empty && <ChevronRight size={16} aria-hidden className="shrink-0 text-muted" />}
                    </button>
                  </li>
                );
              })}
            </ul>
            <h3 className="mt-5 mb-2 font-semibold">All candidates, full plan</h3>
            <dl className="space-y-1">
              {data.plan_phases.map(({ phase, completed, total }) => (
                <div key={phase} className="flex items-baseline justify-between gap-3">
                  <dt>{processName[phase]}</dt>
                  <dd className="text-right tabular-nums">
                    {total > 0 && (
                      <span className="text-sm text-muted">
                        {completed} of {total} steps{" "}
                      </span>
                    )}
                    <span className="ml-2 font-bold">
                      {total ? `${Math.round((100 * completed) / total)}%` : "No steps"}
                    </span>
                  </dd>
                </div>
              ))}
            </dl>
            <StagePeople data={data} />
          </div>
        </div>
      </div>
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
    to: "/hr/steps?due=overdue&owner=it",
  },
  workload: {
    title: "Too much to do at once",
    sign: ["has 3 or more late steps of their own", "have 3 or more late steps of their own"],
    help: "Ask the manager which step matters most.",
    to: "/hr/steps?due=overdue&owner=joiner",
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

/** What may be behind the score. It stays closed until HR asks, so Home keeps to the score. */
function Reasons({ data }: { data: Overview }) {
  const { values, clear } = useFilters(["list"]);
  if (values.list !== "reasons") return null;
  const { average, min_responses: least, reasons } = data.surveys;
  const title =
    average === null
      ? "What may make onboarding hard"
      : average < 4
        ? "What may be pulling the score down"
        : "What could make the score even better";
  return (
    <Popup short title={title} onClose={clear}>
      {reasons.length === 0 ? (
        <p>No common problem stands out right now.</p>
      ) : (
        <ul className="divide-y divide-line">
          {reasons.slice(0, 3).map((reason) => (
            <Reason key={reason.theme} reason={reason} all={data.active_joiners} />
          ))}
        </ul>
      )}
      <p className="text-sm text-muted">
        Answers and messages stay hidden. Reasons come from work records, and from check-ins only
        when at least {least} people chose the same one.
      </p>
    </Popup>
  );
}

/** The score at a glance. No answer or message is ever shown here. */
export function Rating({ data }: { data: Overview }) {
  const { average, min_responses: least, responses } = data.surveys;
  const departments = data.departments.filter((d) => d.survey_average !== null);
  return (
    <section className="flex min-w-0 flex-col rounded-xl border border-line bg-white px-5 pt-3.5 pb-1.5">
      <h2 className="mb-1 text-lg font-bold">How joiners feel</h2>
      {average === null ? (
        <Empty>
          The average score shows once at least {least} people have answered, so nobody can be
          singled out.
        </Empty>
      ) : (
        <div className="flex flex-1 flex-wrap items-center gap-x-10 gap-y-3 py-3">
          <div>
            <p>
              <span className="text-5xl font-bold">{average}</span>
              <span className="text-lg text-muted"> out of 5</span>
            </p>
            <p className="mt-1 text-sm text-muted">Latest check-ins of {responses} people</p>
          </div>
          {departments.length > 0 && (
            <ul className="space-y-1">
              {departments.map((d) => (
                <li key={d.id}>
                  {d.name}: <span className="font-bold">{d.survey_average}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      <Link
        to="/hr?list=reasons"
        aria-haspopup="dialog"
        className="mt-auto flex min-h-9 items-center justify-center border-t border-line pt-1 text-sm font-semibold text-brand hover:underline"
      >
        See reasons
      </Link>
      <Reasons data={data} />
    </section>
  );
}

import { useMutation } from "@tanstack/react-query";
import { ArrowRight, HeartPulse, type LucideIcon, Sparkles, TimerOff, Users } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { api } from "../../api/client";
import { useEscalations, useOverview, useQuickSummary } from "../../api/hooks";
import type { Band, HrSummary, Overview, Stage } from "../../api/types";
import {
  AreaLine,
  ChartCard,
  Columns,
  Donut,
  Ring,
  chartColor,
  countScale,
  groupColor,
} from "../../components/charts";
import {
  bandName,
  blockerName,
  dateAndTime,
  dayStageName,
  shortDate,
} from "../../components/format";
import { Avatar, Badge, Button, Card, Empty, Loaded } from "../../components/ui";

const RECENT = 5;

/** Green, amber and red always mean on track, at risk and delayed. Brighter here, on navy. */
const bandColor: Record<Band, string> = {
  on_track: "#35b37e",
  at_risk: "#f2b134",
  delayed: "#ff5c72",
};

const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

function Figure({ label, value, note, to, icon: Icon, alert, visual }: {
  label: string;
  value: ReactNode;
  note: string;
  to: string;
  icon?: LucideIcon;
  /** Marks a number that needs attention. */
  alert?: boolean;
  visual?: ReactNode;
}) {
  return (
    <Link
      to={to}
      className="flex items-start justify-between gap-2 rounded-xl border border-line bg-white p-4 shadow-sm transition duration-200 hover:-translate-y-0.5 hover:border-brand hover:shadow-md sm:p-5"
    >
      <span>
        <span className="block text-sm text-muted">{label}</span>
        <span className="my-1 block text-4xl font-bold">{value}</span>
        <span className="block text-sm text-muted">{note}</span>
      </span>
      {visual}
      {Icon && (
        <span
          className={`grid size-11 shrink-0 place-items-center rounded-full max-sm:hidden ${alert ? "bg-bad-soft text-bad" : "bg-brand-soft text-brand"}`}
        >
          <Icon size={21} aria-hidden />
        </span>
      )}
    </Link>
  );
}

function Brief() {
  const quick = useQuickSummary();
  const refresh = useMutation({ mutationFn: () => api.post<HrSummary>("/hr/summary") });
  const written = refresh.data ?? quick.data;
  return (
    <section className="rounded-xl bg-linear-to-br from-ace-navy to-ace-petrol p-5 text-white">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-bold">Executive brief</h2>
        <Button look="secondary" busy={refresh.isPending} onClick={() => refresh.mutate()}>
          <Sparkles size={16} aria-hidden /> Refresh AI brief
        </Button>
      </div>
      <div aria-live="polite">
        {refresh.isError && (
          <p role="alert" className="mb-3 font-semibold">
            {refresh.error.message}
          </p>
        )}
        {written ? (
          <>
            <p>{written.answer}</p>
            {written.actions.length > 0 && (
              <>
                <h3 className="mt-4 font-semibold">What you could do next</h3>
                <ul className="mt-1 list-disc space-y-1 pl-5 text-white/90">
                  {written.actions.map((action) => (
                    <li key={action}>{action}</li>
                  ))}
                </ul>
              </>
            )}
            {written.citations.length > 0 && (
              <details className="mt-4 text-sm">
                <summary className="cursor-pointer font-semibold focus-visible:outline-white">
                  Evidence ({written.citations.map((_, i) => `E${i + 1}`).join(", ")})
                </summary>
                <ul className="mt-2 space-y-1">
                  {written.citations.map((fact, i) => (
                    <li key={fact.text}>
                      <span className="font-semibold">E{i + 1}</span>{" "}
                      {fact.assignment_id ? (
                        <Link
                          to={`/hr/candidates/${fact.assignment_id}`}
                          className="font-semibold underline focus-visible:outline-white"
                        >
                          {fact.text}
                        </Link>
                      ) : (
                        fact.text
                      )}
                    </li>
                  ))}
                </ul>
              </details>
            )}
            <p className="mt-3 flex flex-wrap items-center gap-2 text-sm text-white/80">
              <Badge tone={written.degraded && refresh.data ? "warn" : "neutral"}>
                {!written.degraded
                  ? "Written by AI"
                  : refresh.data
                    ? "Basic version: AI is not available"
                    : "Written by rules from live data"}
              </Badge>
              Last updated {dateAndTime(written.generated_at)}
              {!written.degraded && ". Check anything important before you act on it."}
            </p>
          </>
        ) : quick.isError ? (
          <p role="alert">
            {quick.error.message}
          </p>
        ) : (
          <p className="text-white/80">Preparing the brief…</p>
        )}
      </div>
    </section>
  );
}

function RecentEscalations() {
  return (
    <Card title="Needs your decision">
      <Loaded query={useEscalations({ status: "pending" })}>
        {({ items, total }) =>
          total === 0 ? (
            <Empty>Nothing needs your decision right now.</Empty>
          ) : (
            <>
              <ul className="divide-y divide-line">
                {items.slice(0, RECENT).map((item) => (
                  <li key={item.id} className="flex items-start gap-3 py-3">
                    <Avatar name={item.joiner_name} />
                    <span className="min-w-0 flex-1">
                      <span className="flex flex-wrap items-center gap-2 font-medium">
                        {item.joiner_name}
                        <Badge tone={item.severity === "high" ? "bad" : "warn"}>
                          {item.severity === "high" ? "High" : "Medium"}
                        </Badge>
                        {item.confidential && <Badge tone="bad">Confidential</Badge>}
                      </span>
                      <span className="block text-sm text-muted">{item.reason}</span>
                    </span>
                    <Link
                      to={`/hr/escalations?kind=${item.kind}`}
                      aria-label={`Review ${item.joiner_name}: ${item.reason}`}
                      className="font-semibold text-brand underline"
                    >
                      Review
                    </Link>
                  </li>
                ))}
              </ul>
              <Link
                to="/hr/escalations"
                className="mt-2 inline-flex items-center gap-1 font-medium text-brand underline"
              >
                See all {total} <ArrowRight size={16} aria-hidden />
              </Link>
            </>
          )
        }
      </Loaded>
    </Card>
  );
}

type Department = Overview["departments"][number];

const toDepartment = (name: string) => `/hr/candidates?department=${encodeURIComponent(name)}`;

function DailyProgress({ data }: { data: Overview }) {
  const days = data.daily_progress;
  const first = days[0]!;
  const latest = days.at(-1)!;
  return (
    <ChartCard
      title="Average progress each day"
      note="Share of the plan done across all joiners. It can dip when someone new starts."
      className="lg:col-span-2"
      table={{
        columns: ["Day", "Average progress", "Joiners"],
        rows: days.map((d) => [shortDate(d.day), `${d.percent}%`, d.joiners]),
      }}
    >
      <AreaLine
        describe={`Average progress each day, from ${first.percent}% on ${shortDate(first.day)} to ${latest.percent}% on ${shortDate(latest.day)}.`}
        max={100}
        unit="%"
        points={days.map((d) => ({
          label: shortDate(d.day),
          value: d.percent,
          tip: `${shortDate(d.day)}\n${d.percent}% done on average\n${count(d.joiners, "joiner")}`,
        }))}
      />
    </ChartCard>
  );
}

/** Only departments that have joiners are in the data. */
function DepartmentShare({ departments }: { departments: Department[] }) {
  const done = departments.reduce((sum, d) => sum + d.completed, 0);
  return (
    <ChartCard
      title="Progress score by department"
      note="Each department's share of all finished steps"
      table={{
        columns: ["Department", "Joiners", "Finished steps", "Progress"],
        rows: departments.map((d) => [d.name, d.joiners, d.completed, `${d.completion_percent}%`]),
      }}
    >
      {done === 0 ? (
        <Empty>No steps are finished yet.</Empty>
      ) : (
        <Donut
          unit="steps done"
          slices={departments.map((d, i) => ({
            label: d.name,
            value: d.completed,
            note: `${d.completion_percent}% of plan`,
            color: groupColor(i),
            to: toDepartment(d.name),
          }))}
        />
      )}
    </ChartCard>
  );
}

function DepartmentSteps({ departments }: { departments: Department[] }) {
  return (
    <ChartCard
      title="Completed and overdue steps"
      note="By department"
      legend={[
        { label: "Completed", color: chartColor.main },
        { label: "Overdue", color: chartColor.late },
      ]}
      table={{
        columns: ["Department", "Completed", "Overdue"],
        rows: departments.map((d) => [d.name, d.completed, d.overdue]),
      }}
    >
      <Columns
        tall
        max={countScale(departments.flatMap((d) => [d.completed, d.overdue]))}
        colors={[chartColor.main, chartColor.late]}
        items={departments.map((d) => ({
          label: d.name,
          values: [d.completed, d.overdue],
          to: toDepartment(d.name),
          tip: `${d.name}, ${count(d.joiners, "joiner")}\n${d.completed} completed, ${d.overdue} overdue`,
        }))}
      />
    </ChartCard>
  );
}

function WeeklyFeedback({ data }: { data: Overview }) {
  const { departments, surveys, weekly_check_ins: weeks } = data;
  const names = departments.map((d) => d.name);
  const totals = weeks.map((w) => names.reduce((sum, name) => sum + w.answers[name]!, 0));
  return (
    <ChartCard
      title="Feedback each week"
      note="Check-ins answered, by department"
      legend={departments.map((d, i) => ({
        label: d.survey_average === null ? d.name : `${d.name}: ${d.survey_average} out of 5`,
        color: groupColor(i),
      }))}
      table={{
        columns: ["Week from", ...names],
        rows: [
          ...weeks.map((w) => [shortDate(w.start), ...names.map((name) => w.answers[name]!)]),
          ["Average score", ...departments.map((d) => d.survey_average ?? "Hidden")],
        ],
      }}
    >
      <Columns
        tall
        stacked
        max={countScale(totals)}
        colors={names.map((_, i) => groupColor(i))}
        items={weeks.map((w, i) => ({
          label: shortDate(w.start),
          values: names.map((name) => w.answers[name]!),
          tip: [
            `Week from ${shortDate(w.start)}`,
            ...(totals[i] === 0
              ? ["No answers"]
              : names.filter((n) => w.answers[n]).map((n) => `${n}: ${w.answers[n]}`)),
          ].join("\n"),
        }))}
      />
      <p className="mt-3 text-sm text-muted">
        {surveys.average !== null &&
          `Average score ${surveys.average} out of 5, from ${count(surveys.responses, "person", "people")}. `}
        A department's score shows once {surveys.min_responses} of its people answer.
        {surveys.blockers.length > 0 &&
          ` Common blockers: ${surveys.blockers.map((b) => blockerName[b]).join(", ")}.`}
      </p>
    </ChartCard>
  );
}

function Status({ data }: { data: Overview }) {
  return (
    <section className="flex flex-col rounded-xl bg-linear-to-br from-ace-navy to-ace-petrol p-5 text-white">
      <h2 className="mb-4 text-lg font-bold">How joiners are doing</h2>
      <Donut
        dark
        unit={data.active_joiners === 1 ? "joiner" : "joiners"}
        slices={(Object.keys(bandColor) as Band[]).map((band) => ({
          label: bandName[band],
          value: data.bands[band],
          color: bandColor[band],
          to: `/hr/candidates?risk=${band}`,
        }))}
      />
    </section>
  );
}

function Stages({ data }: { data: Overview }) {
  const shown = (Object.keys(dayStageName) as Stage[]).filter(
    (stage) => stage !== "after_90" || data.stages.after_90 > 0,
  );
  return (
    <ChartCard
      title="Where people are in 90 days"
      note="Joiners by day of their plan"
      className="lg:col-span-2"
      table={{
        columns: ["Stage", "Joiners"],
        rows: shown.map((stage) => [dayStageName[stage], data.stages[stage]]),
      }}
    >
      <Columns
        tall
        max={countScale(Object.values(data.stages))}
        items={shown.map((stage) => ({
          label: dayStageName[stage].replace(/^Day /, ""),
          values: [data.stages[stage]],
          to: `/hr/candidates?stage=${stage}`,
          tip: `${dayStageName[stage]}: ${count(data.stages[stage], "joiner")}`,
        }))}
      />
    </ChartCard>
  );
}

export function HomeView({ actions }: { actions: ReactNode }) {
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">Onboarding overview</h1>
        <div className="flex flex-wrap gap-2">{actions}</div>
      </div>
      <Loaded query={useOverview()}>
        {(data) =>
          data.active_joiners === 0 ? (
            <Empty>Nobody is being onboarded right now. Add a candidate to begin.</Empty>
          ) : (
            <>
              <div className="grid grid-cols-2 gap-3 sm:gap-5 xl:grid-cols-4">
                <Figure
                  label="Active joiners"
                  value={data.active_joiners}
                  note={`${data.bands.on_track} on track`}
                  to="/hr/candidates"
                  icon={Users}
                />
                <Figure
                  label="Overall progress"
                  value={`${data.completion_percent}%`}
                  note={`${data.expected_percent}% planned by today`}
                  to="/hr/candidates"
                  visual={
                    <span className="max-sm:hidden">
                      <Ring percent={data.completion_percent} />
                    </span>
                  }
                />
                <Figure
                  label="Overdue steps"
                  value={data.overdue}
                  note={`${data.bands.delayed} delayed, ${data.bands.at_risk} at risk`}
                  to="/hr/escalations"
                  icon={TimerOff}
                  alert={data.overdue > 0}
                />
                <Figure
                  label="Pulse alerts"
                  value={data.pulse_alerts}
                  note="Low check-ins shared with HR"
                  to="/hr/escalations?kind=low_check_in"
                  icon={HeartPulse}
                  alert={data.pulse_alerts > 0}
                />
              </div>
              {data.without_buddy > 0 && (
                <p className="rounded-lg bg-warn-soft px-4 py-3 text-warn">
                  {data.without_buddy === 1
                    ? "1 joiner has no buddy yet. "
                    : `${data.without_buddy} joiners have no buddy yet. `}
                  <Link to="/hr/notes" className="font-semibold underline">
                    Remind their manager
                  </Link>
                </p>
              )}
              <div className="grid gap-5 lg:grid-cols-3">
                <DailyProgress data={data} />
                <DepartmentShare departments={data.departments} />
              </div>
              <div className="grid gap-5 lg:grid-cols-2">
                <DepartmentSteps departments={data.departments} />
                <WeeklyFeedback data={data} />
              </div>
              <div className="grid gap-5 lg:grid-cols-3">
                <Stages data={data} />
                <Status data={data} />
              </div>
              <div className="grid gap-5 lg:grid-cols-2">
                <RecentEscalations />
                <Brief />
              </div>
            </>
          )
        }
      </Loaded>
    </div>
  );
}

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
  ownerColor,
} from "../../components/charts";
import {
  bandName,
  blockerName,
  dateAndTime,
  dayStageName,
  ownerName,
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

/** Compares this week with the one before, in words. */
function change(weeks: Overview["weekly_steps"]): string {
  const [before, now] = weeks.slice(-2).map((w) => w.steps);
  if (now === before) return "Same as the week before";
  return `${Math.abs(now! - before!)} ${now! > before! ? "more" : "fewer"} than the week before`;
}

function Weekly({ data }: { data: Overview }) {
  const weeks = data.weekly_steps;
  const latest = weeks.at(-1)!.steps;
  return (
    <ChartCard
      title="Steps finished each week"
      note={change(weeks)}
      className="lg:col-span-2"
      table={{
        columns: ["Week from", "Steps finished"],
        rows: weeks.map((w) => [shortDate(w.start), w.steps]),
      }}
    >
      <AreaLine
        describe={`Steps finished each week for ${weeks.length} weeks. ${latest} in the last 7 days. ${change(weeks)}.`}
        max={countScale(weeks.map((w) => w.steps))}
        points={weeks.map((w) => ({
          label: shortDate(w.start),
          value: w.steps,
          tip: `Week from ${shortDate(w.start)}\n${count(w.steps, "step")} finished`,
        }))}
      />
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

function Departments({ data }: { data: Overview }) {
  return (
    <ChartCard
      title="Progress by department"
      className="lg:col-span-2"
      legend={[
        { label: "Done", color: chartColor.main },
        { label: "Planned by today", color: chartColor.soft },
      ]}
      table={{
        columns: ["Department", "Joiners", "Done", "Planned", "Late steps", "Finished in 7 days", "Check-in average"],
        rows: data.departments.map((d) => [
          d.name,
          d.joiners,
          `${d.completion_percent}%`,
          `${d.expected_percent}%`,
          d.overdue,
          d.completed_last_7_days,
          d.survey_average ?? "Hidden",
        ]),
      }}
    >
      <Columns
        tall
        max={100}
        unit="%"
        colors={[chartColor.main, chartColor.soft]}
        items={data.departments.map((d) => ({
          label: d.name,
          values: [d.completion_percent, d.expected_percent],
          to: `/hr/candidates?department=${encodeURIComponent(d.name)}`,
          tip: [
            count(d.joiners, "joiner"),
            `${d.completion_percent}% done, ${d.expected_percent}% planned`,
            d.overdue ? `${count(d.overdue, "late step")}` : "Nothing late",
          ].join("\n"),
        }))}
      />
    </ChartCard>
  );
}

function Waiting({ data }: { data: Overview }) {
  const owners = data.overdue_by_owner;
  return (
    <ChartCard
      title="Who late steps wait on"
      table={{
        columns: ["Waiting on", "Late steps", "Joiners affected"],
        rows: owners.map((o) => [ownerName[o.owner], o.tasks, o.joiners]),
      }}
    >
      {owners.length === 0 ? (
        <Empty>Nothing is late.</Empty>
      ) : (
        <Donut
          unit={data.overdue === 1 ? "late step" : "late steps"}
          slices={owners.map(({ owner, tasks, joiners }) => ({
            label: ownerName[owner],
            value: tasks,
            note: count(joiners, "joiner"),
            color: ownerColor[owner],
            to: `/hr/work?due=overdue&owner=${owner}`,
          }))}
        />
      )}
    </ChartCard>
  );
}

function ProgressSpread({ data }: { data: Overview }) {
  const size = 100 / data.progress_spread.length;
  const groups = data.progress_spread.map((joiners, i) => ({
    // Each group stops just before the next one, and the last includes 100%.
    label: `${i * size}–${(i + 1) * size - (i + 1 < data.progress_spread.length ? 1 : 0)}%`,
    joiners,
  }));
  return (
    <ChartCard
      title="How far along plans are"
      note="Joiners by share of plan done"
      table={{ columns: ["Plan done", "Joiners"], rows: groups.map((g) => [g.label, g.joiners]) }}
    >
      <Columns
        joined
        max={countScale(data.progress_spread)}
        items={groups.map(({ label, joiners }) => ({
          label,
          values: [joiners],
          tip: `${count(joiners, "joiner")} with ${label} of the plan done`,
        }))}
      />
    </ChartCard>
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
      table={{
        columns: ["Stage", "Joiners"],
        rows: shown.map((stage) => [dayStageName[stage], data.stages[stage]]),
      }}
    >
      <Columns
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

function Pulse({ data }: { data: Overview }) {
  const { surveys, pulse_trend: trend } = data;
  const anyShown = trend.some((p) => p.average !== null);
  return (
    <ChartCard
      title={anyShown ? "Average check-in score" : "Check-ins answered"}
      note={
        surveys.average === null
          ? "Averages stay hidden when they could reveal one person's answer"
          : `Average score ${surveys.average} out of 5, from ${count(surveys.responses, "person", "people")}`
      }
      table={{
        columns: ["Check-in", "Answers", "Average"],
        rows: trend.map((p) => [`Day ${p.checkpoint_day}`, p.responses, p.average ?? "Hidden"]),
      }}
    >
      <Columns
        max={anyShown ? 5 : countScale(trend.map((p) => p.responses))}
        items={trend.map((p) => ({
          label: `Day ${p.checkpoint_day}`,
          values: [anyShown ? p.average : p.responses],
          tip: `${count(p.responses, "answer")}\n${p.average === null ? "Average hidden for privacy" : `Average ${p.average} out of 5`}`,
        }))}
      />
      {surveys.blockers.length > 0 && (
        <p className="mt-3 text-sm text-muted">
          Common blockers: {surveys.blockers.map((b) => blockerName[b]).join(", ")}
        </p>
      )}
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
                <Weekly data={data} />
                <Status data={data} />
                <Departments data={data} />
                <Waiting data={data} />
              </div>
              <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
                <ProgressSpread data={data} />
                <Stages data={data} />
                <Pulse data={data} />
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

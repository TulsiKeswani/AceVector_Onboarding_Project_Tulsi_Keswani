import { useMutation } from "@tanstack/react-query";
import { ArrowRight, Sparkles } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { api } from "../../api/client";
import { useEscalations, useOverview, useQuickSummary } from "../../api/hooks";
import type { HrSummary, Overview, Stage } from "../../api/types";
import {
  blockerName,
  dateAndTime,
  dayStageName,
  ownerName,
  stageName,
} from "../../components/format";
import { Badge, Button, Card, Empty, Loaded } from "../../components/ui";

const RECENT = 5;

function Figure({ label, value, note, to }: {
  label: string;
  value: ReactNode;
  note: string;
  to: string;
}) {
  return (
    <Link to={to} className="rounded-xl border border-line bg-white p-4 hover:border-brand">
      <span className="block text-sm text-muted">{label}</span>
      <span className="block text-3xl font-bold">{value}</span>
      <span className="block text-sm text-muted">{note}</span>
    </Link>
  );
}

/** A bar whose length and number say the same thing. */
function Bar({ label, value, share, planned, note }: {
  label: string;
  value: string;
  share: number;
  /** A line at the point planned for today. */
  planned?: number;
  note?: string;
}) {
  return (
    <>
      <span className="flex justify-between gap-3">
        <span className="font-medium">{label}</span>
        <span>
          <span className="font-semibold">{value}</span>
          {note && <span className="text-muted"> · {note}</span>}
        </span>
      </span>
      <span aria-hidden className="relative mt-1.5 block h-2.5 rounded-full bg-line">
        <span className="block h-full rounded-full bg-brand" style={{ width: `${share}%` }} />
        {planned !== undefined && (
          <span className="absolute -top-1 h-4.5 w-0.5 bg-ink" style={{ left: `${planned}%` }} />
        )}
      </span>
    </>
  );
}

/** Upright bars that share one scale. The number above each bar is its exact value. */
function Columns({ items, max }: {
  items: { label: string; value: number | null; note?: string }[];
  max: number;
}) {
  return (
    <ul className="flex gap-2">
      {items.map(({ label, value, note }) => (
        <li key={label} className="flex min-w-0 flex-1 flex-col items-center text-center">
          <span className="flex h-36 w-full flex-col items-center justify-end border-b border-line">
            <span className={value === null ? "text-xs text-muted" : "font-semibold"}>
              {value ?? "Hidden"}
            </span>
            {!!value && (
              <span
                aria-hidden
                className="mt-1 block w-6 rounded-t-sm bg-brand"
                style={{ height: `${(value / max) * 75}%` }}
              />
            )}
          </span>
          <span className="mt-2 text-xs font-medium">{label}</span>
          {note && <span className="text-xs text-muted">{note}</span>}
        </li>
      ))}
    </ul>
  );
}

function Brief() {
  const quick = useQuickSummary();
  const refresh = useMutation({ mutationFn: () => api.post<HrSummary>("/hr/summary") });
  const written = refresh.data ?? quick.data;
  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Executive brief</h2>
        <Button look="secondary" busy={refresh.isPending} onClick={() => refresh.mutate()}>
          <Sparkles size={16} aria-hidden /> Refresh AI brief
        </Button>
      </div>
      <div aria-live="polite">
        {refresh.isError && (
          <p role="alert" className="mb-3 text-bad">
            {refresh.error.message}
          </p>
        )}
        {written ? (
          <>
            <p>{written.answer}</p>
            {written.actions.length > 0 && (
              <>
                <h3 className="mt-4 font-semibold">What you could do next</h3>
                <ul className="mt-1 list-disc space-y-1 pl-5">
                  {written.actions.map((action) => (
                    <li key={action}>{action}</li>
                  ))}
                </ul>
              </>
            )}
            {written.citations.length > 0 && (
              <details className="mt-4 text-sm">
                <summary className="cursor-pointer font-medium text-brand">
                  Evidence ({written.citations.map((_, i) => `E${i + 1}`).join(", ")})
                </summary>
                <ul className="mt-2 space-y-1">
                  {written.citations.map((fact, i) => (
                    <li key={fact.text}>
                      <span className="font-semibold">E{i + 1}</span>{" "}
                      {fact.assignment_id ? (
                        <Link
                          to={`/hr/candidates/${fact.assignment_id}`}
                          className="font-medium text-brand underline"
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
            <p className="mt-3 flex flex-wrap items-center gap-2 text-sm text-muted">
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
          <p role="alert" className="text-bad">
            {quick.error.message}
          </p>
        ) : (
          <p className="text-muted">Preparing the brief…</p>
        )}
      </div>
    </Card>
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
                  <li key={item.id} className="flex items-start justify-between gap-3 py-3">
                    <span className="min-w-0">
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

/** A joiner count cannot change much in a week, so finished steps show the direction. */
function trend(now: number, before: number): string {
  if (now === before) return "same as the week before";
  return `${now > before ? "up" : "down"} from ${before} the week before`;
}

function Departments({ data }: { data: Overview }) {
  return (
    <Card title="Progress by department">
      <ul className="space-y-2">
        {data.departments.map((d) => (
          <li key={d.id}>
            <Link
              to={`/hr/candidates?department=${encodeURIComponent(d.name)}`}
              className="-mx-2 block rounded-lg px-2 py-2 hover:bg-canvas"
            >
              <Bar
                label={d.name}
                value={`${d.completion_percent}%`}
                note={`${d.joiners} ${d.joiners === 1 ? "joiner" : "joiners"}`}
                share={d.completion_percent}
                planned={d.expected_percent}
              />
              <span className="mt-1.5 block text-sm text-muted">
                {d.overdue === 0
                  ? "Nothing late"
                  : `${d.overdue} late, mostly in: ${stageName[d.slowest_phase!].toLowerCase()}`}
                {` · ${d.completed_last_7_days} steps finished in 7 days, `}
                {trend(d.completed_last_7_days, d.completed_previous_7_days)}
                {d.survey_average !== null && ` · Check-ins average ${d.survey_average} out of 5`}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-sm text-muted">The dark line shows what was planned by today.</p>
    </Card>
  );
}

function Stages({ data }: { data: Overview }) {
  const shown = (Object.keys(dayStageName) as Stage[]).filter(
    (stage) => stage !== "after_90" || data.stages.after_90 > 0,
  );
  return (
    <Card title="Where people are in their 90 days">
      <Columns
        max={Math.max(1, ...Object.values(data.stages))}
        items={shown.map((stage) => ({ label: dayStageName[stage], value: data.stages[stage] }))}
      />
    </Card>
  );
}

function Pulse({ data }: { data: Overview }) {
  const { surveys, feedback } = data;
  return (
    <Card title="Average check-in score">
      {surveys.average !== null && (
        <p className="mb-3">
          <span className="text-3xl font-bold">{surveys.average}</span> out of 5, from the latest
          check-in of {surveys.responses} people
        </p>
      )}
      {data.pulse_trend.every((p) => p.average === null) ? (
        <Empty>
          The trend from Day 7 to Day 90 appears once enough people have answered the same check-in.
        </Empty>
      ) : (
        <Columns
          max={5}
          items={data.pulse_trend.map((p) => ({
            label: `Day ${p.checkpoint_day}`,
            value: p.average,
            note: `${p.responses} ${p.responses === 1 ? "answer" : "answers"}`,
          }))}
        />
      )}
      <div className="mt-3 space-y-1 text-sm text-muted">
        <p>
          An average is hidden when it could show what one person said, such as when fewer than{" "}
          {surveys.min_responses} people have answered.
        </p>
        {surveys.blockers.length > 0 && (
          <p>Common blockers: {surveys.blockers.map((b) => blockerName[b]).join(", ")}</p>
        )}
        <p>
          Managers have given feedback to {feedback.joiners} of {data.active_joiners} joiners.
        </p>
      </div>
    </Card>
  );
}

function Waiting({ data }: { data: Overview }) {
  const most = Math.max(...data.overdue_by_owner.map((o) => o.tasks));
  return (
    <Card title="Who late work is waiting on">
      {data.overdue_by_owner.length === 0 ? (
        <Empty>Nothing is late.</Empty>
      ) : (
        <ul className="space-y-1">
          {data.overdue_by_owner.map(({ owner, tasks, joiners }) => (
            <li key={owner}>
              <Link
                to={`/hr/work?due=overdue&owner=${owner}`}
                className="-mx-2 block rounded-lg px-2 py-2 hover:bg-canvas"
              >
                <Bar
                  label={ownerName[owner]}
                  value={`${tasks} late`}
                  note={`${joiners} ${joiners === 1 ? "joiner" : "joiners"} affected`}
                  share={(tasks / most) * 100}
                />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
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
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                <Figure
                  label="Active joiners"
                  value={data.active_joiners}
                  note={`${data.bands.on_track} on track`}
                  to="/hr/candidates"
                />
                <Figure
                  label="Overall progress"
                  value={`${data.completion_percent}%`}
                  note={`${data.expected_percent}% planned by today`}
                  to="/hr/candidates"
                />
                <Figure
                  label="Overdue steps"
                  value={data.overdue}
                  note={`${data.bands.delayed} delayed, ${data.bands.at_risk} at risk`}
                  to="/hr/escalations"
                />
                <Figure
                  label="Pulse alerts"
                  value={data.pulse_alerts}
                  note="low check-ins shared with HR"
                  to="/hr/escalations?kind=low_check_in"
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
              <Brief />
              <div className="grid gap-5 md:grid-cols-2">
                <Departments data={data} />
                <RecentEscalations />
                <Stages data={data} />
                <Pulse data={data} />
              </div>
              <Waiting data={data} />
            </>
          )
        }
      </Loaded>
    </div>
  );
}

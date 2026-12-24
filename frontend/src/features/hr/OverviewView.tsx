import { useMutation } from "@tanstack/react-query";
import { ArrowRight, Sparkles } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { api } from "../../api/client";
import { useOverview } from "../../api/hooks";
import type { Band, HrSummary, Overview } from "../../api/types";
import {
  bandName,
  bandTone,
  blockerName,
  dateAndTime,
  ownerName,
  stageName,
} from "../../components/format";
import { SourceNote } from "../../components/SourceNote";
import { Badge, Button, Card, Empty, Loaded } from "../../components/ui";
import { Progress } from "../staff/Progress";

const bands = Object.keys(bandName) as Band[];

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
function Bar({ label, value, share, note }: {
  label: string;
  value: string;
  share: number;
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
      <span aria-hidden className="mt-1.5 block h-2.5 rounded-full bg-line">
        <span className="block h-full rounded-full bg-brand" style={{ width: `${share}%` }} />
      </span>
    </>
  );
}

function Summary() {
  const summary = useMutation({ mutationFn: () => api.post<HrSummary>("/hr/summary") });
  const { data } = summary;
  return (
    <Card title="Summary for today">
      <div aria-live="polite">
        {summary.isError && (
          <p role="alert" className="mb-3 text-bad">
            {summary.error.message}
          </p>
        )}
        {data ? (
          <>
            <p>{data.answer}</p>
            {data.actions.length > 0 && (
              <>
                <h3 className="mt-4 font-semibold">What you could do next</h3>
                <ul className="mt-1 list-disc space-y-1 pl-5">
                  {data.actions.map((action) => (
                    <li key={action}>{action}</li>
                  ))}
                </ul>
              </>
            )}
            <SourceNote degraded={data.degraded} from="everyone's onboarding records" />
            <p className="text-sm text-muted">Written {dateAndTime(data.generated_at)}</p>
          </>
        ) : (
          <p className="text-muted">
            Get a short update on how onboarding is going, what is stuck and what to do next.
          </p>
        )}
      </div>
      <Button
        look={data ? "secondary" : "primary"}
        busy={summary.isPending}
        onClick={() => summary.mutate()}
        className="mt-3"
      >
        <Sparkles size={16} aria-hidden /> {data ? "Write it again" : "Write a summary"}
      </Button>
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
                to={`/work?due=overdue&owner=${owner}`}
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

function Phases({ data }: { data: Overview }) {
  return (
    <Card title="Progress by stage">
      <ul className="space-y-4">
        {data.phases.map(({ phase, completed, total }) => {
          const share = total ? Math.round((completed / total) * 100) : 0;
          return (
            <li key={phase}>
              <Bar
                label={stageName[phase]}
                value={`${share}%`}
                note={`${completed} of ${total} steps`}
                share={share}
              />
            </li>
          );
        })}
      </ul>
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
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">Departments</h2>
      <div className="grid gap-5 md:grid-cols-2">
        {data.departments.map((d) => (
          <Card key={d.id}>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-lg font-semibold">{d.name}</h3>
              <div className="flex flex-wrap gap-1">
                {bands.map(
                  (band) =>
                    d.bands[band] > 0 && (
                      <Badge key={band} tone={bandTone[band]}>
                        {d.bands[band]} {bandName[band].toLowerCase()}
                      </Badge>
                    ),
                )}
              </div>
            </div>
            <Progress
              label={`${d.name} progress`}
              percent={d.completion_percent}
              expected={d.expected_percent}
            />
            <ul className="mt-3 space-y-1 text-sm text-muted">
              <li>
                {d.overdue === 0
                  ? "Nothing late"
                  : `${d.overdue} late, mostly in: ${stageName[d.slowest_phase!].toLowerCase()}`}
              </li>
              <li>
                {d.completed_last_7_days} steps finished in the last 7 days,{" "}
                {trend(d.completed_last_7_days, d.completed_previous_7_days)}
              </li>
              {d.survey_average !== null && <li>Check-ins average {d.survey_average} out of 5</li>}
            </ul>
            <Link
              to={`/joiners?department=${encodeURIComponent(d.name)}`}
              className="mt-3 inline-flex items-center gap-1 font-medium text-brand underline"
            >
              See {d.joiners} {d.joiners === 1 ? "joiner" : "joiners"}
              <span className="sr-only"> in {d.name}</span>
              <ArrowRight size={16} aria-hidden />
            </Link>
          </Card>
        ))}
      </div>
    </section>
  );
}

function CheckIns({ data }: { data: Overview }) {
  const { surveys, feedback } = data;
  return (
    <Card title="Check-ins and feedback">
      <div className="space-y-2">
        {surveys.average === null ? (
          <p>
            Check-in results appear once {surveys.min_responses} people have answered. So far{" "}
            {surveys.responses} have.
          </p>
        ) : (
          <p>
            <span className="text-3xl font-bold">{surveys.average}</span> out of 5, from the latest
            check-in of {surveys.responses} people.
          </p>
        )}
        {surveys.blockers.length > 0 && (
          <p>Common blockers: {surveys.blockers.map((b) => blockerName[b]).join(", ")}</p>
        )}
        <p>
          Managers have given feedback to {feedback.joiners} of {data.active_joiners} joiners.
        </p>
        <p className="text-sm text-muted">
          Only group results are shown, so nobody's own answers can be recognised.
        </p>
      </div>
    </Card>
  );
}

export function OverviewView({ actions }: { actions: ReactNode }) {
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">Onboarding overview</h1>
        <div className="flex flex-wrap gap-2">{actions}</div>
      </div>
      <Loaded query={useOverview()}>
        {(data) =>
          data.active_joiners === 0 ? (
            <Empty>Nobody is being onboarded right now. Add a new joiner to begin.</Empty>
          ) : (
            <>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                <Figure
                  label="New joiners"
                  value={data.active_joiners}
                  note={`${data.bands.on_track} on track`}
                  to="/joiners"
                />
                <Figure
                  label="Average progress"
                  value={`${data.completion_percent}%`}
                  note={`${data.expected_percent}% planned by today`}
                  to="/joiners"
                />
                <Figure
                  label="Late steps"
                  value={data.overdue}
                  note="across everyone"
                  to="/work?due=overdue"
                />
                <Figure
                  label="Need attention"
                  value={data.bands.delayed + data.bands.at_risk}
                  note={`${data.bands.delayed} delayed, ${data.bands.at_risk} at risk`}
                  to={data.bands.delayed || !data.bands.at_risk ? "/joiners?band=delayed" : "/joiners?band=at_risk"}
                />
              </div>
              {data.without_buddy > 0 && (
                <p className="rounded-lg bg-warn-soft px-4 py-3 text-warn">
                  {data.without_buddy === 1
                    ? "1 joiner has no buddy yet. "
                    : `${data.without_buddy} joiners have no buddy yet. `}
                  <Link to="/notes" className="font-semibold underline">
                    Remind their manager
                  </Link>
                </p>
              )}
              <Summary />
              <div className="grid gap-5 md:grid-cols-2">
                <Waiting data={data} />
                <Phases data={data} />
              </div>
              <Departments data={data} />
              <CheckIns data={data} />
            </>
          )
        }
      </Loaded>
    </div>
  );
}

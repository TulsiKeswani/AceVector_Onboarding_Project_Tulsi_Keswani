import { useIsFetching, useQueryClient } from "@tanstack/react-query";
import { ChevronRight, Lock, RefreshCw, Sparkles } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link } from "react-router-dom";

import { useBrief, useToday } from "../../api/hooks";
import type { ComingUp, Need, Stuck, Today } from "../../api/types";
import { bandName, bandTone, fullDate, shortDate, timeOf } from "../../components/format";
import { Badge, Button, Empty, Loaded } from "../../components/ui";

/** Rows shown before "Show all", so the whole page fits one screen. */
const SHOWN = 3;

const count = (n: number, one: string) => `${n} ${n === 1 ? one : `${one}s`}`;

function Brief({ today }: { today: Today }) {
  const ai = useBrief(today);
  const client = useQueryClient();
  const checking = useIsFetching({ queryKey: ["/hr/today"] }) > 0 || ai.isFetching;
  const brief = ai.data ?? today.brief;
  const refresh = async () => {
    await client.invalidateQueries({ queryKey: ["/hr/today"] });
    // The same facts keep the same brief. A basic one is worth another try.
    if (brief.degraded) await ai.refetch();
  };
  return (
    <section
      aria-label="Today's brief"
      className="flex flex-col rounded-xl bg-linear-to-br from-ace-navy to-ace-petrol px-5 pt-3.5 pb-2.5 text-white lg:col-span-2"
    >
      <div className="flex-1" aria-live="polite">
        <h2 className="text-xl leading-snug font-bold">{brief.headline}</h2>
        <ul className="mt-2 space-y-1">
          {brief.points.map((point) => (
            <li key={point} className="flex gap-2.5 leading-snug text-white/90">
              <span aria-hidden className="mt-2 size-1.5 shrink-0 rounded-full bg-ace-red" />
              {point}
            </li>
          ))}
        </ul>
      </div>
      <div className="relative mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-white/75">
        <span className="flex items-center gap-1.5">
          <Sparkles size={14} aria-hidden />
          {!brief.degraded
            ? "Written by AI from today's records"
            : ai.isFetching
              ? "AI is reading today's records"
              : ai.data || ai.isError
                ? "AI is not available, so this is the basic version"
                : "Written from today's records"}
        </span>
        <span>Updated {timeOf(brief.generated_at)}</span>
        {brief.citations.length > 0 && (
          <details>
            <summary className="cursor-pointer font-semibold text-white focus-visible:outline-white">
              Based on {count(brief.citations.length, "fact")}
            </summary>
            <ul className="absolute inset-x-0 top-full z-10 mt-2 space-y-1.5 rounded-lg border border-line bg-white p-4 text-ink shadow-lg">
              {brief.citations.map((fact) => (
                <li key={fact.text}>{fact.text}</li>
              ))}
            </ul>
          </details>
        )}
        <button
          type="button"
          onClick={refresh}
          disabled={checking}
          className="ml-auto flex min-h-8 items-center gap-1.5 font-semibold text-white underline-offset-4 hover:underline focus-visible:outline-white disabled:opacity-70"
        >
          <RefreshCw size={14} aria-hidden className={checking ? "animate-spin" : ""} />
          Refresh
        </button>
      </div>
    </section>
  );
}

function Figure({ label, value, of, to, alert }: {
  label: string;
  value: number;
  of?: number;
  to: string;
  /** Marks a number above zero as something to act on. */
  alert?: boolean;
}) {
  return (
    <Link
      to={to}
      className="flex flex-col justify-center rounded-xl border border-line bg-white px-4 py-2.5 transition-colors hover:border-brand"
    >
      <span className={`text-3xl leading-tight font-bold ${alert && value > 0 ? "text-bad" : ""}`}>
        {value}
        {of !== undefined && <span className="text-lg text-muted"> of {of}</span>}
      </span>
      <span className="text-sm text-muted">{label}</span>
    </Link>
  );
}

/** A short list that opens in place, so nothing is hidden behind another page. */
function List<T>({ title, items, empty, children }: {
  title: string;
  items: T[];
  empty: string;
  children: (item: T) => ReactNode;
}) {
  const [all, setAll] = useState(false);
  const extra = items.length > SHOWN;
  return (
    <section className="flex min-w-0 flex-col rounded-xl border border-line bg-white px-4 pt-2.5 pb-2">
      <div className="mb-1 flex min-h-8 items-center justify-between gap-2">
        <h2 className="text-lg font-bold">
          {title}
          {items.length > 0 && <span className="ml-2 text-base text-muted">{items.length}</span>}
        </h2>
        {extra && (
          <Button look="quiet" aria-expanded={all} onClick={() => setAll(!all)}>
            {all ? "Show less" : "Show all"}
          </Button>
        )}
      </div>
      {items.length === 0 ? (
        <Empty>{empty}</Empty>
      ) : (
        <ul className="-mx-2 divide-y divide-line">
          {(all ? items : items.slice(0, SHOWN)).map(children)}
        </ul>
      )}
    </section>
  );
}

function Row({ to, name, badge, title, detail }: {
  to: string;
  name: string;
  badge?: ReactNode;
  title: ReactNode;
  detail: string;
}) {
  return (
    <li>
      <Link to={to} className="group flex items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-canvas">
        <span className="min-w-0 flex-1 leading-snug">
          <span className="flex items-center justify-between gap-2">
            <span className="truncate font-semibold">{name}</span>
            {badge}
          </span>
          <span className="block truncate text-sm">{title}</span>
          <span className="block truncate text-sm text-muted" title={detail}>
            {detail}
          </span>
        </span>
        <ChevronRight size={18} aria-hidden className="shrink-0 text-muted group-hover:text-brand" />
      </Link>
    </li>
  );
}

const needLink = (need: Need) =>
  ({
    check_in: "/hr/escalations?kind=low_check_in",
    approval: "/hr/escalations",
    buddy: "/hr/notes",
    sign_up: `/hr/candidates/${need.assignment_id}`,
    step: `/hr/candidates/${need.assignment_id}?task=${need.task_id}`,
  })[need.kind];

const needAction: Record<Need["kind"], string> = {
  check_in: "Follow up",
  approval: "Review",
  buddy: "Remind",
  sign_up: "Fix now",
  step: "Update",
};

function NeedRow({ need }: { need: Need }) {
  return (
    <Row
      to={needLink(need)}
      name={need.joiner_name}
      badge={<Badge tone={need.urgent ? "bad" : "neutral"}>{needAction[need.kind]}</Badge>}
      title={
        <>
          {need.confidential && <Lock size={13} aria-label="Confidential" className="mr-1 inline" />}
          {need.title}
        </>
      }
      detail={need.detail}
    />
  );
}

function StuckRow({ joiner }: { joiner: Stuck }) {
  const [first, ...rest] = joiner.missing;
  const more = rest.length ? ` and ${rest.length} more` : "";
  return (
    <Row
      to={`/hr/candidates/${joiner.assignment_id}?tab=alerts`}
      name={joiner.joiner_name}
      badge={
        joiner.band === "on_track" ? (
          <span className="shrink-0 text-sm text-muted">{count(joiner.days_late, "day")} late</span>
        ) : (
          <Badge tone={bandTone[joiner.band]}>
            {bandName[joiner.band]}, {count(joiner.days_late, "day")}
          </Badge>
        )
      }
      title={
        <span title={joiner.missing.join(", ")}>
          {joiner.training.length > 0 && <span className="font-semibold text-bad">Mandatory: </span>}
          {first}
          {more}
        </span>
      }
      detail={`Waiting on ${joiner.waiting_on.join(", ")}`}
    />
  );
}

function ComingUpRow({ item, today }: { item: ComingUp; today: string }) {
  return (
    <Row
      to={`/hr/candidates/${item.assignment_id}`}
      name={item.joiner_name}
      badge={
        <Badge tone={item.ready ? "neutral" : "bad"}>
          {item.day === today ? "Today" : shortDate(item.day)}
        </Badge>
      }
      title={item.title}
      detail={item.detail}
    />
  );
}

export function HomeView({ actions }: { actions: ReactNode }) {
  return (
    <Loaded query={useToday()}>
      {(today) => {
        const { figures } = today;
        return (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
              <h1 className="text-2xl leading-tight font-bold">{fullDate(today.day)}</h1>
              <div className="flex flex-wrap gap-2">{actions}</div>
            </div>
            {figures.joiners === 0 ? (
              <Empty>Nobody is being onboarded right now. Add a candidate to begin.</Empty>
            ) : (
              <>
                <div className="grid gap-3 lg:grid-cols-3">
                  <Brief today={today} />
                  <div className="grid grid-cols-2 gap-3">
                    <Figure
                      label="On track"
                      value={figures.on_track}
                      of={figures.joiners}
                      to="/hr/candidates"
                    />
                    <Figure
                      label="Late on mandatory training"
                      value={figures.training_late}
                      to="/hr/escalations?kind=compliance_overdue"
                      alert
                    />
                    <Figure
                      label="Missed sessions"
                      value={figures.sessions_missed}
                      to="/hr/work?due=overdue"
                    />
                    <Figure
                      label="Late steps"
                      value={figures.late_steps}
                      to="/hr/work?due=overdue"
                    />
                  </div>
                </div>
                <div className="grid items-start gap-3 md:grid-cols-2 xl:grid-cols-3">
                  <List title="Needs you" items={today.needs} empty="Nothing needs you today.">
                    {(need) => (
                      <NeedRow key={`${need.kind}${need.assignment_id}${need.task_id}${need.title}`} need={need} />
                    )}
                  </List>
                  <List title="Who is stuck" items={today.stuck} empty="Nobody has late steps.">
                    {(joiner) => <StuckRow key={joiner.assignment_id} joiner={joiner} />}
                  </List>
                  <List
                    title="Next 7 days"
                    items={today.coming_up}
                    empty="No first days, reviews or check-ins this week."
                  >
                    {(item) => (
                      <ComingUpRow
                        key={`${item.assignment_id}${item.day}${item.title}`}
                        item={item}
                        today={today.day}
                      />
                    )}
                  </List>
                </div>
              </>
            )}
          </div>
        );
      }}
    </Loaded>
  );
}

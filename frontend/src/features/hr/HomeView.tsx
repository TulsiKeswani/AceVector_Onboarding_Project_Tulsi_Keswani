import { useIsFetching, useQueryClient } from "@tanstack/react-query";
import { ChevronRight, Lock, RefreshCw, SlidersHorizontal, Sparkles } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { useBrief, useOverview, useToday } from "../../api/hooks";
import type { ComingUp, Me, Need, Stuck, Today } from "../../api/types";
import { bandName, bandTone, causeName, fullDate, shortDate, timeOf } from "../../components/format";
import { Badge, Button, Empty, Loaded } from "../../components/ui";
import { FullList } from "../../components/FullList";
import { Rating, Stages } from "./People";
import { Customize } from "./home/Customize";
import { type CardName, type Layout, type NumberName, arrange, numbers } from "./home/layout";
import { useLayout } from "./home/useLayout";
import { useFilters } from "./useFilters";

/** Rows on the page itself, however long the list is. */
const SHOWN = 3;
type ListName = "needs" | "week";

const count = (n: number, one: string) => `${n} ${n === 1 ? one : `${one}s`}`;

/** How long the result of a refresh stays on screen. */
const NOTE_MS = 6000;

/** The page's facts, without the brief, whose time of writing always differs. */
const factsOf = (today?: Today) => JSON.stringify({ ...today, brief: null });

/** The whole picture. The lists below it name people, so this never does. */
function Brief({ today }: { today: Today }) {
  const ai = useBrief(today);
  const client = useQueryClient();
  const checking = useIsFetching({ queryKey: ["/hr/today"] }) > 0 || ai.isFetching;
  const brief = ai.data ?? today.brief;
  const [note, setNote] = useState("");
  const [all, setAll] = useState(false);
  const hidden = brief.points.length - SHOWN;
  useEffect(() => {
    if (!note) return;
    const timer = setTimeout(() => setNote(""), NOTE_MS);
    return () => clearTimeout(timer);
  }, [note]);
  const refresh = async () => {
    setNote("");
    await client.invalidateQueries({ queryKey: ["/hr/today"], exact: true });
    const latest = client.getQueryState<Today>(["/hr/today"]);
    if (latest?.status === "error") return setNote("Could not check. Please try again.");
    const same = factsOf(latest?.data) === factsOf(today);
    // The same facts keep the same brief. A basic one is worth another try.
    if (brief.degraded && latest?.data?.version === today.version) await ai.refetch();
    setNote(same ? "Checked just now, nothing new" : "Updated just now");
  };
  const showNote = note !== "" && !ai.isFetching;
  return (
    <section
      aria-label="Today's brief"
      className="flex flex-col rounded-xl bg-ace-petrol px-6 pt-4 pb-2 text-white"
    >
      <ul className="flex flex-1 flex-col justify-center gap-2.5" aria-live="polite">
        {brief.points.slice(0, all ? undefined : SHOWN).map(({ text, urgent }) => (
          <li key={text} className="flex gap-3 leading-snug">
            <span
              aria-hidden
              className={`mt-2 size-1.5 shrink-0 rounded-full ${urgent ? "bg-ace-red" : "bg-white/60"}`}
            />
            {text}
          </li>
        ))}
      </ul>
      {hidden > 0 && (
        <button
          type="button"
          aria-expanded={all}
          onClick={() => setAll(!all)}
          className="mt-2 min-h-8 self-start pl-4.5 text-sm font-semibold underline-offset-4 hover:underline focus-visible:outline-white"
        >
          {all ? "Show less" : `Show ${hidden} more`}
        </button>
      )}
      <div className="relative mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-white/15 pt-2 text-sm text-white/75">
        <span role="status" className={showNote ? "font-semibold text-white" : "sr-only"}>
          {showNote && note}
        </span>
        <span className={showNote ? "hidden" : "flex items-center gap-1.5"}>
          <Sparkles size={14} aria-hidden />
          {brief.source !== "fallback"
            ? "Written by AI, checked against records"
            : ai.isFetching
              ? "AI is reading today's records"
              : brief.degraded && (ai.data || ai.isError)
                ? "AI is not available, so this is the basic version"
                : "Written from today's records"}
        </span>
        <span className={showNote ? "hidden" : ""}>Updated {timeOf(brief.generated_at)}</span>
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

function Figure({ label, value, note, to, alert }: {
  label: string;
  value: ReactNode;
  note: string;
  to: string;
  /** Marks a number to act on. */
  alert?: boolean;
}) {
  return (
    <Link
      to={to}
      className="flex min-w-0 flex-col justify-center rounded-xl border border-line bg-white px-5 py-3 leading-snug transition-colors hover:border-brand"
    >
      <span className="text-sm font-semibold">{label}</span>
      <span className={`text-3xl leading-tight font-bold ${alert ? "text-bad" : ""}`}>{value}</span>
      <span className="text-sm text-muted">{note}</span>
    </Link>
  );
}

/** What each number says and what it opens. */
function figureFor(name: NumberName, { figures, stuck }: Today) {
  const most = (values: number[]) => Math.max(0, ...values);
  const trainingDays = most(stuck.map((s) => s.training_days_late));
  const missed = stuck.filter((s) => s.sessions.length > 0).length;
  const oldest = most(stuck.map((s) => s.days_late));
  const all: Record<NumberName, { value: ReactNode; note: string; to: string; alert?: boolean }> = {
    on_track: {
      value: (
        <>
          {figures.on_track}
          <span className="text-lg text-muted"> of {figures.joiners}</span>
        </>
      ),
      note: `${figures.at_risk} at risk, ${figures.delayed} delayed`,
      to: "/hr?list=help",
    },
    training: {
      value: figures.training_late,
      note: trainingDays ? `late, up to ${count(trainingDays, "day")}` : "nobody is late",
      to: "/hr?list=help&only=training",
      alert: figures.training_late > 0,
    },
    sessions: {
      value: figures.sessions_missed,
      note: missed ? `across ${count(missed, "joiner")}` : "with manager or buddy",
      to: "/hr?list=help&only=sessions",
    },
    late_steps: {
      value: figures.late_steps,
      note: oldest ? `oldest ${count(oldest, "day")} late` : "everything is on time",
      to: "/hr/work?due=overdue",
    },
    finished_today: {
      value: figures.finished_today,
      note: figures.finished_today === 1 ? "step" : "steps",
      to: "/hr/candidates/progress",
    },
    joiners: {
      value: figures.joiners,
      note: figures.joiners === 1 ? "joiner" : "joiners",
      to: "/hr/candidates",
    },
  };
  return all[name];
}

function Figures({ today, chosen, wide }: { today: Today; chosen: NumberName[]; wide: boolean }) {
  return (
    <div className={`grid grid-cols-2 gap-4 ${wide ? "md:grid-cols-4" : ""}`}>
      {chosen.map((name) => (
        <Figure key={name} label={numbers[name]} {...figureFor(name, today)} />
      ))}
    </div>
  );
}

/** Hiding a card never hides that something is urgent. */
function StillUrgent({ today, layout }: { today: Today; layout: Layout }) {
  const shown = (name: CardName) => layout.cards.some((c) => c.name === name && c.shown);
  const urgent = today.needs.filter((n) => n.urgent).length;
  const late = today.figures.training_late;
  const lines = [
    urgent > 0 && !shown("needs") && {
      to: "/hr?list=needs",
      text: `${count(urgent, "urgent thing")} ${urgent === 1 ? "needs" : "need"} you`,
    },
    late > 0 && !(shown("numbers") && layout.numbers.includes("training")) && {
      to: "/hr?list=help&only=training",
      text: `${count(late, "joiner")} late on mandatory training`,
    },
  ].filter((line) => line !== false);
  if (lines.length === 0) return null;
  return (
    <p className="flex flex-wrap gap-x-6 gap-y-1 rounded-xl border border-line bg-white px-5 py-3">
      {lines.map(({ to, text }) => (
        <Link key={to} to={to} className="font-semibold text-bad underline underline-offset-4">
          {text}
        </Link>
      ))}
    </p>
  );
}

/** The most urgent few of a list. The rest open in a pop-up, so the page keeps its shape. */
function List<T>({ name, title, items, empty, row }: {
  name: ListName;
  title: string;
  items: T[];
  empty: string;
  row: (item: T) => ReactNode;
}) {
  return (
    <section className="flex min-w-0 flex-col rounded-xl border border-line bg-white px-5 pt-3.5 pb-1.5">
      <h2 className="mb-1 text-lg font-bold">
        {title}
        {items.length > 0 && <span className="ml-2 text-base text-muted">{items.length}</span>}
      </h2>
      {items.length === 0 ? (
        <Empty>{empty}</Empty>
      ) : (
        <ul className="-mx-2 divide-y divide-line">{items.slice(0, SHOWN).map(row)}</ul>
      )}
      {items.length > 0 && (
        <Link
          to={`/hr?list=${name}`}
          className="mt-auto flex min-h-9 items-center justify-center gap-1 border-t border-line pt-1 text-sm font-semibold text-brand hover:underline"
        >
          {items.length > SHOWN ? `View complete list (${items.length})` : "View details"}
        </Link>
      )}
    </section>
  );
}

function Row({ to, name, badge, title, detail, full }: {
  to: string;
  name: string;
  badge?: ReactNode;
  title: ReactNode;
  detail: string;
  /** In the pop-up there is room for every word. The page keeps to who and what. */
  full?: boolean;
}) {
  return (
    <li>
      <Link
        to={to}
        title={full ? undefined : detail}
        className="group flex items-center gap-3 rounded-lg px-2 py-2.5 hover:bg-canvas"
      >
        <span className="min-w-0 flex-1 space-y-1 leading-snug">
          <span className="flex items-center justify-between gap-3">
            <span className="truncate font-semibold">{name}</span>
            <span className="shrink-0">{badge}</span>
          </span>
          <span className={`block text-sm ${full ? "break-words" : "truncate text-muted"}`}>{title}</span>
          {full && <span className="block text-sm break-words text-muted">{detail}</span>}
        </span>
        <ChevronRight size={18} aria-hidden className="shrink-0 text-muted group-hover:text-brand" />
      </Link>
    </li>
  );
}

const needLink = (need: Need) =>
  ({
    message: "/hr/escalations?kind=joiner_message",
    check_in: "/hr/escalations?kind=low_check_in",
    approval: "/hr/escalations",
    follow_up: "/hr/escalations?status=sent",
    reminder: "/hr/notes",
    buddy: "/hr/notes",
    sign_up: `/hr/candidates/${need.assignment_id}`,
    call: `/hr/candidates/${need.assignment_id}`,
    help: `/hr/candidates/${need.assignment_id}?tab=feedback`,
    session: `/hr/candidates/${need.assignment_id}?task=${need.task_id}`,
    step: `/hr/candidates/${need.assignment_id}?task=${need.task_id}`,
    attach: `/hr/candidates/${need.assignment_id}?task=${need.task_id}`,
  })[need.kind];

const needAction: Record<Need["kind"], string> = {
  message: "Reply",
  check_in: "Follow up",
  approval: "Review",
  follow_up: "Check",
  reminder: "Remind",
  buddy: "Remind",
  sign_up: "Fix now",
  help: "Help",
  session: "Set time",
  step: "Update",
  attach: "Attach",
  call: "Open",
};

const needRow = (full?: boolean) => (need: Need) => (
  <Row
    key={`${need.kind}${need.assignment_id}${need.task_id}${need.title}${need.detail}`}
    full={full}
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

const helpRow = (joiner: Stuck) => {
  const late = joiner.days_late > 0 && `${count(joiner.days_late, "day")} late`;
  const what = [...joiner.missing, ...joiner.notes];
  return (
    <Row
      key={joiner.assignment_id}
      full
      to={`/hr/candidates/${joiner.assignment_id}?tab=alerts`}
      name={joiner.joiner_name}
      badge={
        joiner.band === "on_track" ? (
          <span className="text-sm text-muted">{late || "Needs a look"}</span>
        ) : (
          <Badge tone={bandTone[joiner.band]}>
            {[bandName[joiner.band], late].filter(Boolean).join(", ")}
          </Badge>
        )
      }
      title={
        <span title={what.join(", ")}>
          {joiner.training.length > 0 && <span className="font-semibold text-bad">Mandatory: </span>}
          {`${what.slice(0, 3).join(", ") || "Behind plan"}${what.length > 3 ? ` and ${what.length - 3} more` : ""}`}
        </span>
      }
      detail={`Waiting on ${joiner.waiting_on.join(", ")}`}
    />
  );
};

const weekRow = (today: string, full?: boolean) => (item: ComingUp) => (
  <Row
    key={`${item.assignment_id}${item.day}${item.title}`}
    full={full}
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

const only: Record<string, { label: string; keep: (joiner: Stuck) => boolean }> = {
  training: { label: "Late on mandatory training", keep: (j) => j.training.length > 0 },
  sessions: { label: "Missed a session", keep: (j) => j.sessions.length > 0 },
};

/** The complete list named in the address, so Back returns to the same page of it. */
function OpenList({ today }: { today: Today }) {
  const { values, offset, set, setOffset, clear } = useFilters(["list", "only", "search", "rows"]);
  const shared = { values, offset, set, setOffset, onClose: clear };
  switch (values.list) {
    case "needs":
      return (
        <FullList {...shared} title="Needs you" items={today.needs} row={needRow(true)}
          words={(n) => `${n.joiner_name} ${n.title} ${n.detail}`} />
      );
    case "help": {
      const chosen = only[values.only];
      return (
        <FullList
          {...shared}
          title="Who needs help"
          items={chosen ? today.stuck.filter(chosen.keep) : today.stuck}
          row={helpRow}
          words={(j) => [j.joiner_name, ...j.missing, ...j.notes, ...j.waiting_on].join(" ")}
          choices={Object.entries(only).map(([key, { label }]) => [key, label])}
        />
      );
    }
    case "week":
      return (
        <FullList {...shared} title="Next 7 days" items={today.coming_up} row={weekRow(today.day, true)}
          words={(c) => `${c.joiner_name} ${c.title} ${c.detail}`} />
      );
    default:
      return null;
  }
}

/** Where work is late, with the main reason. The Departments page has the rest. */
function Behind() {
  const { data, isError } = useOverview();
  const late = data?.departments.filter((d) => d.overdue > 0) ?? [];
  return (
    <section className="flex min-w-0 flex-col rounded-xl border border-line bg-white px-5 pt-3.5 pb-1.5">
      <h2 className="mb-1 text-lg font-bold">Why we are behind</h2>
      {late.length === 0 ? (
        <Empty>
          {data ? "No department has late steps." : isError ? "This could not be loaded." : "Loading…"}
        </Empty>
      ) : (
        <ul className="-mx-2 divide-y divide-line">
          {late.slice(0, SHOWN).map((d) => (
            <Row
              key={d.id}
              to="/hr/departments"
              name={d.name}
              badge={<Badge tone="bad">{d.overdue} late</Badge>}
              title={`${causeName[d.reasons[0]!.cause]}: ${d.reasons[0]!.steps} of ${d.overdue}`}
              detail={`Waiting on ${d.held_by[0]!.name}`}
            />
          ))}
        </ul>
      )}
      <Link
        to="/hr/departments"
        className="mt-auto flex min-h-9 items-center justify-center border-t border-line pt-1 text-sm font-semibold text-brand hover:underline"
      >
        See all reasons
      </Link>
    </section>
  );
}

function People({ part: Part }: { part: typeof Stages | typeof Rating }) {
  return <Loaded query={useOverview()}>{(data) => <Part data={data} />}</Loaded>;
}

function HomeCard({ name, today, layout, wide }: {
  name: CardName;
  today: Today;
  layout: Layout;
  wide: boolean;
}) {
  switch (name) {
    case "brief":
      return <Brief today={today} />;
    case "numbers":
      return <Figures today={today} chosen={layout.numbers} wide={wide} />;
    case "needs":
      return (
        <List name="needs" title="Needs you" items={today.needs} empty="Nothing needs you today."
          row={needRow()} />
      );
    case "behind":
      return <Behind />;
    case "week":
      return (
        <List name="week" title="Next 7 days" items={today.coming_up}
          empty="No first days, reviews or check-ins this week." row={weekRow(today.day)} />
      );
    case "stages":
      return <People part={Stages} />;
    case "feelings":
      return <People part={Rating} />;
  }
}

const spans = {
  2: "lg:col-span-2",
  3: "lg:col-span-3",
  4: "lg:col-span-4",
  6: "lg:col-span-6",
};

export function HomeView({ me, actions, tour }: {
  me: Me;
  actions: ReactNode;
  /** Shown over the page once all of it is there. */
  tour: ReactNode;
}) {
  const settled = !useOverview().isPending;
  const { values } = useFilters(["list"]);
  const own = useLayout(me);
  // What HR is trying out while the panel is open. Closing it without saving changes nothing.
  const [draft, setDraft] = useState<Layout>();
  const layout = draft ?? own.layout;
  return (
    <Loaded query={useToday()}>
      {(today) => (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
            <h1 className="text-2xl leading-tight font-bold">{fullDate(today.day)}</h1>
            <div className="flex flex-wrap gap-2">
              {today.figures.joiners > 0 && own.canChange && (
                <span data-tour="customize">
                  <Button look="quiet" onClick={() => setDraft(own.layout)}>
                    <SlidersHorizontal size={16} aria-hidden /> Customize
                  </Button>
                </span>
              )}
              {actions}
            </div>
          </div>
          {today.figures.joiners === 0 ? (
            <Empty>Nobody is being onboarded right now. Add a candidate to begin.</Empty>
          ) : !own.ready ? (
            <Empty>Loading…</Empty>
          ) : (
            <>
              <StillUrgent today={today} layout={layout} />
              <div className="grid gap-4 lg:grid-cols-6">
                {arrange(layout).map(({ name, span }) => (
                  // A grid of one, so the card is as tall as the others in its row.
                  <div key={name} data-tour={name} className={`grid min-w-0 ${spans[span]}`}>
                    <HomeCard name={name} today={today} layout={layout} wide={span > 3} />
                  </div>
                ))}
              </div>
              <OpenList today={today} />
            </>
          )}
          {settled && own.ready && !values.list && !draft && tour}
          {draft && (
            <Customize
              layout={draft}
              saved={own.layout}
              busy={own.saving}
              onlyHere={me.is_sample}
              onChange={setDraft}
              onSave={() => own.save(draft, () => setDraft(undefined))}
              onClose={() => setDraft(undefined)}
            />
          )}
        </div>
      )}
    </Loaded>
  );
}

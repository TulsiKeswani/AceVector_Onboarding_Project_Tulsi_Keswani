import { Check, CircleAlert, Clock, Sparkles } from "lucide-react";
import { type KeyboardEvent, type ReactNode, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { Badge } from "../../components/ui";
import { Bar, redButton, SampleFrame } from "./parts";
import { type RoleKey, roleKeys, roles, signInPath } from "./roles";

function Row({ children }: { children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-ace-line px-4 py-3">
      {children}
    </div>
  );
}

function HrPreview() {
  return (
    <SampleFrame title="Company overview">
      <dl className="grid grid-cols-3 gap-3 text-center">
        {[["New joiners", "12"], ["Late steps", "9"], ["Need attention", "2"]].map(([name, value]) => (
          <div key={name} className="flex flex-col-reverse rounded-xl bg-ace-grey px-2 py-3">
            <dt className="text-xs text-ace-text">{name}</dt>
            <dd className="text-2xl font-bold">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-5 space-y-3 text-sm">
        {([["Technology", 68], ["Customer Success", 54], ["Product", 41]] as const).map(
          ([name, percent]) => (
            <div key={name}>
              <p className="mb-1 flex justify-between">
                <span>{name}</span>
                <span className="font-semibold">{percent}% done</span>
              </p>
              <Bar percent={percent} />
            </div>
          ),
        )}
      </div>
      <div className="mt-5 rounded-xl bg-ace-soft p-4 text-sm">
        <p className="mb-1 flex items-center gap-2 font-bold">
          <Sparkles size={16} aria-hidden /> Summary for today
        </p>
        <p>Three joiners in Product are waiting for system access. Ask IT to look at it first.</p>
        <p className="mt-2 text-ace-text">
          If the AI is not available, you get a basic summary from the same records, and it says so.
        </p>
      </div>
    </SampleFrame>
  );
}

function ManagerPreview() {
  return (
    <SampleFrame title="Your team">
      <div className="space-y-3 text-sm">
        <div className="rounded-xl border border-ace-line p-4">
          <p className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-base font-bold">Ria Verma</span>
            <Badge tone="warn">At risk</Badge>
          </p>
          <ul className="mt-2 space-y-1.5 text-ace-text">
            {["Mandatory training is overdue", "Day 14 check-in rated 2/5"].map((reason) => (
              <li key={reason} className="flex items-center gap-2">
                <CircleAlert size={16} aria-hidden className="shrink-0 text-warn" /> {reason}
              </li>
            ))}
          </ul>
          <p className="mt-3 rounded-lg bg-ace-soft p-3">
            <span className="font-bold">Suggested support:</span> a 30-minute 1:1 this week. You can
            edit it, and nothing is sent until you send it.
          </p>
        </div>
        <Row>
          <span>
            <span className="block font-semibold">Agree goals with Ria</span>
            <span className="text-ace-text">Your step, due on Day 15</span>
          </span>
          <Badge tone="brand">Your turn</Badge>
        </Row>
        <Row>
          <span>
            <span className="block font-semibold">Karan Desai</span>
            <span className="text-ace-text">Day 41, 72% done</span>
          </span>
          <Badge tone="good">On track</Badge>
        </Row>
      </div>
    </SampleFrame>
  );
}

function EmployeePreview() {
  return (
    <SampleFrame title="My journey">
      <div className="space-y-4 text-sm">
        <div className="rounded-xl border border-ace-line p-4">
          <p className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-base font-bold">Shadow a Code Review</span>
            <span className="flex items-center gap-1 text-ace-text">
              <Clock size={14} aria-hidden /> Due on Day 28
            </span>
          </p>
          <p className="mt-2 text-ace-text">
            Watch a teammate review a code change, then try one with their guidance.
          </p>
          <p className="mt-2">
            <span className="font-semibold">Who can help:</span> your buddy or your manager
          </p>
        </div>
        <div>
          <p className="mb-2 font-semibold">Book a call with your buddy</p>
          <div className="flex flex-wrap gap-2">
            {["Tue 11:30", "Wed 4:00", "Thu 10:00"].map((time, i) => (
              <span
                key={time}
                className={`flex items-center gap-1 rounded-full border px-3 py-1.5 font-semibold ${i === 1 ? "border-ace-petrol bg-ace-petrol text-white" : "border-ace-line"}`}
              >
                {i === 1 && <Check size={14} aria-hidden />} {time}
              </span>
            ))}
          </div>
        </div>
        <div>
          <p className="mb-2 font-semibold">Day 30 check-in: how is it going?</p>
          <div className="flex gap-2">
            {[1, 2, 3, 4, 5].map((n) => (
              <span
                key={n}
                className={`grid size-9 place-items-center rounded-full border font-semibold ${n === 4 ? "border-ace-petrol bg-ace-petrol text-white" : "border-ace-line"}`}
              >
                {n}
              </span>
            ))}
          </div>
        </div>
      </div>
    </SampleFrame>
  );
}

const details: Record<RoleKey, { title: string; points: string[]; preview: () => ReactNode }> = {
  hr: {
    title: "See the whole company, and fix what is stuck",
    points: [
      "Add a new joiner. Their 90-day plan is ready at once.",
      "See late steps by department and by who they are waiting on.",
      "Ask questions in plain words and get a short summary.",
      "Share a note with a manager when their team needs help.",
    ],
    preview: HrPreview,
  },
  manager: {
    title: "Know who needs you, without checking every row",
    points: [
      "Get one alert per joiner, with the reasons written out.",
      "Offer a 1:1, a resource or other support in a few clicks.",
      "Review finished work and approve it or ask for changes.",
      "Choose a buddy for each new joiner.",
    ],
    preview: ManagerPreview,
  },
  employee: {
    title: "Always know what to do next, and who can help",
    points: [
      "Open any step to see what to do, the link you need and who to ask.",
      "Ask the assistant what to do first, or to explain a step.",
      "Book a call with your buddy and share how you feel in check-ins.",
      "Are you a buddy? Answer questions and offer call times here too.",
    ],
    preview: EmployeePreview,
  },
};

/** Lets a visitor look at each dashboard before choosing one. */
export function RolePreview() {
  const [current, setCurrent] = useState<RoleKey>("hr");
  const list = useRef<HTMLDivElement>(null);
  const id = useId();
  const { title, points, preview: Preview } = details[current];

  const move = (event: KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const next = (roleKeys.indexOf(current) + step + roleKeys.length) % roleKeys.length;
    setCurrent(roleKeys[next]!);
    list.current?.querySelectorAll("button")[next]?.focus();
  };

  return (
    <div>
      <div
        ref={list}
        role="tablist"
        aria-label="Dashboards"
        onKeyDown={move}
        className="mb-8 grid grid-cols-3 gap-1 rounded-full border border-ace-line bg-white p-1 sm:inline-grid"
      >
        {roleKeys.map((key) => (
          <button
            key={key}
            type="button"
            role="tab"
            id={`${id}-${key}`}
            aria-selected={current === key}
            aria-controls={`${id}-panel`}
            tabIndex={current === key ? 0 : -1}
            onClick={() => setCurrent(key)}
            className={`min-h-11 rounded-full px-2 py-2 text-sm font-semibold transition-colors duration-200 sm:px-7 sm:text-base ${current === key ? "bg-ace-petrol text-white" : "text-ace-navy hover:bg-ace-soft"}`}
          >
            {roles[key].name}
          </button>
        ))}
      </div>
      <div
        key={current}
        role="tabpanel"
        id={`${id}-panel`}
        aria-labelledby={`${id}-${current}`}
        className="ace-enter grid items-center gap-10 lg:grid-cols-2"
      >
        <div>
          <h3 className="font-display text-2xl font-semibold sm:text-3xl">{title}</h3>
          <ul className="mt-5 mb-7 space-y-3 text-lg">
            {points.map((point) => (
              <li key={point} className="flex gap-3">
                <Check size={20} aria-hidden className="mt-1 shrink-0 text-ace-red-dark" /> {point}
              </li>
            ))}
          </ul>
          <Link to={signInPath(current)} className={redButton}>
            {roles[current].visit}
          </Link>
        </div>
        <Preview />
      </div>
    </div>
  );
}

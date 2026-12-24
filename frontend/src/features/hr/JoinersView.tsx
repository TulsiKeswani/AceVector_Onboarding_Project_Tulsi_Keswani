import { ArrowRight } from "lucide-react";
import type { ReactNode } from "react";

import { PAGE_SIZE, useHrJoiners, useHrOptions } from "../../api/hooks";
import type { Band, HrJoiner, Phase } from "../../api/types";
import { bandName, bandTone, shortDate, stageName } from "../../components/format";
import { Badge, Button, Card, Empty, Loaded, Pager, inputStyle } from "../../components/ui";
import type { OpenHrJoiner } from "../../pages/HrDashboard";
import { Progress } from "../staff/Progress";
import { useFilters } from "./useFilters";

function JoinerRow({ joiner, onOpen }: { joiner: HrJoiner; onOpen: OpenHrJoiner }) {
  const day = joiner.current_day;
  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">{joiner.full_name}</h2>
          <p className="text-sm text-muted">
            {joiner.designation}, {joiner.department} ·{" "}
            {day < 1 ? `Joins ${shortDate(joiner.joining_date)}` : `Day ${Math.min(day, 90)} of 90`}
          </p>
        </div>
        <Badge tone={bandTone[joiner.band]}>{bandName[joiner.band]}</Badge>
      </div>
      <div className="mt-4">
        <Progress
          label={`${joiner.full_name}'s progress`}
          percent={joiner.completion_percent}
          expected={joiner.expected_percent}
        />
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-4 text-sm text-muted">
        {joiner.phases.map(({ phase, completed, total }) => (
          <li key={phase}>
            {stageName[phase]}: {completed} of {total}
          </li>
        ))}
      </ul>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">
          Manager: {joiner.manager_name} · Buddy: {joiner.buddy_name ?? "not chosen yet"}
          {joiner.overdue > 0 && ` · ${joiner.overdue} late`}
        </p>
        <Button
          look="secondary"
          aria-label={`Open ${joiner.full_name}`}
          onClick={() => onOpen(joiner.assignment_id)}
        >
          Open <ArrowRight size={16} aria-hidden />
        </Button>
      </div>
    </Card>
  );
}

export function JoinersView({ onOpen, actions }: { onOpen: OpenHrJoiner; actions: ReactNode }) {
  const { values, offset, set, setOffset, clear } = useFilters([
    "search",
    "department",
    "phase",
    "band",
  ]);
  const departments = useHrOptions().data?.departments ?? [];
  const filtered = Object.values(values).some(Boolean);
  const choices = [
    {
      name: "department" as const,
      label: "Department",
      all: "All departments",
      options: departments.map((d) => [d.name, d.name]),
    },
    {
      name: "phase" as const,
      label: "Stage",
      all: "All stages",
      options: (Object.keys(stageName) as Phase[]).map((p) => [p, stageName[p]]),
    },
    {
      name: "band" as const,
      label: "Status",
      all: "Any status",
      options: (Object.keys(bandName) as Band[]).map((b) => [b, bandName[b]]),
    },
  ];
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">New joiners</h1>
        <div className="flex flex-wrap gap-2">{actions}</div>
      </div>
      <div role="search" className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <input
          type="search"
          aria-label="Search by name, role or manager"
          placeholder="Name, role or manager"
          maxLength={100}
          value={values.search}
          onChange={(event) => set("search", event.target.value)}
          className={`${inputStyle} col-span-2 md:col-span-1`}
        />
        {choices.map(({ name, label, all, options }) => (
          <select
            key={name}
            aria-label={label}
            value={values[name]}
            onChange={(event) => set(name, event.target.value)}
            className={inputStyle}
          >
            <option value="">{all}</option>
            {options.map(([value, text]) => (
              <option key={value} value={value}>
                {text}
              </option>
            ))}
          </select>
        ))}
      </div>
      <Loaded query={useHrJoiners(values, offset)}>
        {({ items, total }) => (
          <>
            {items.length === 0 ? (
              <Empty>
                {filtered ? "Nobody matches these filters." : "Nobody is being onboarded right now."}
              </Empty>
            ) : (
              <div className="grid gap-5 md:grid-cols-2">
                {items.map((joiner) => (
                  <JoinerRow key={joiner.assignment_id} joiner={joiner} onOpen={onOpen} />
                ))}
              </div>
            )}
            <Pager total={total} size={PAGE_SIZE} offset={offset} onChange={setOffset} />
          </>
        )}
      </Loaded>
      {filtered && (
        <Button look="quiet" onClick={clear}>
          Clear filters
        </Button>
      )}
    </div>
  );
}

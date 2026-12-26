import { useState } from "react";

import { usePlanWriters } from "../../api/hooks";
import type { PlanWriter } from "../../api/types";
import { firstName } from "../../components/format";
import { Badge, Button, Empty, Loaded } from "../../components/ui";

const FIRST = 3;

const plans = (count: number) =>
  count === 0 ? "No plans to write" : `${count} ${count === 1 ? "plan" : "plans"} to write`;

const facts = (writer: PlanWriter) =>
  [
    writer.department_name,
    plans(writer.plans_to_write),
    `${writer.joiners} new ${writer.joiners === 1 ? "joiner" : "joiners"}`,
  ].join(" · ");

function Choices({ writers, value, onChange }: {
  writers: PlanWriter[];
  value: string;
  onChange: (writer: PlanWriter) => void;
}) {
  const [all, setAll] = useState(false);
  const best = writers[0];
  const chosen = writers.find((w) => w.id === value);
  if (!best) return <Empty>There is no other manager to ask.</Empty>;
  const shown = writers.filter((w, i) => all || i < FIRST || w.id === value);
  return (
    <div className="space-y-2">
      {shown.map((writer) => (
        <label
          key={writer.id}
          className={`flex cursor-pointer gap-3 rounded-lg border px-4 py-3 ${writer.id === value ? "border-brand bg-brand-soft" : "border-line hover:border-brand"}`}
        >
          <input
            type="radio"
            name="manager"
            required
            className="mt-1 size-4 shrink-0"
            checked={writer.id === value}
            onChange={() => onChange(writer)}
            aria-label={writer.name}
          />
          <span className="min-w-0 flex-1">
            <span className="flex flex-wrap items-center justify-between gap-2 font-medium">
              {writer.name}
              {writer === best && !writer.declined && <Badge tone="brand">Suggested</Badge>}
            </span>
            <span className="block text-sm text-muted">{facts(writer)}</span>
            {writer.declined ? (
              <span className="block text-sm">Said they cannot write this plan</span>
            ) : (
              writer.similar_role && (
                <span className="block text-sm">Knows a similar role: {writer.similar_role}</span>
              )
            )}
          </span>
        </label>
      ))}
      {writers.length > shown.length && (
        <Button look="quiet" onClick={() => setAll(true)}>
          Show all {writers.length} managers
        </Button>
      )}
      {chosen && chosen.plans_to_write > best.plans_to_write && (
        <p role="status" className="rounded-lg bg-warn-soft px-4 py-3">
          {firstName(chosen.name)} already has {plans(chosen.plans_to_write)}.{" "}
          {firstName(best.name)} has {best.plans_to_write || "none"}.
        </p>
      )}
    </div>
  );
}

/** Managers to ask for a role's plan. Those who know the work and have the most room come first. */
export function WriterPicker({ departmentId, role, templateKey, value, onChange }: {
  departmentId: string;
  role: string;
  templateKey?: string;
  value: string;
  onChange: (writer: PlanWriter) => void;
}) {
  return (
    <fieldset>
      <legend className="mb-2 text-sm font-medium">Hiring manager</legend>
      <Loaded query={usePlanWriters(departmentId, role, templateKey)}>
        {(writers) => <Choices writers={writers} value={value} onChange={onChange} />}
      </Loaded>
    </fieldset>
  );
}

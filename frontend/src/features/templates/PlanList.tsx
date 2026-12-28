import { useState } from "react";

import type { TemplateStatus, TemplateSummary } from "../../api/types";
import { inputStyle } from "../../components/ui";

/** What needs a decision comes first. */
const order: TemplateStatus[] = ["returned", "declined", "draft", "with_manager", "published"];
const SEARCH_FROM = 9;

export const byStatus = (plans: TemplateSummary[]) =>
  [...plans].sort((a, b) => order.indexOf(a.status) - order.indexOf(b.status));

export function PlanList({ plans, current, note, onPick }: {
  plans: TemplateSummary[];
  current: TemplateSummary | undefined;
  /** The short line under each role. */
  note: (plan: TemplateSummary) => string;
  onPick: (plan: TemplateSummary) => void;
}) {
  const [search, setSearch] = useState("");
  const wanted = search.trim().toLowerCase();
  const found = plans.filter((p) => p.designation.toLowerCase().includes(wanted));
  return (
    <div className="min-w-0 space-y-2">
      {plans.length >= SEARCH_FROM && (
        <input
          type="search"
          aria-label="Search roles"
          placeholder="Search roles"
          className={inputStyle}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      )}
      {found.length === 0 && <p className="px-1 text-sm text-muted">No role matches.</p>}
      <ul className={`flex gap-2 overflow-x-auto pb-1 md:flex-col ${plans.length >= SEARCH_FROM ? "md:max-h-[calc(100dvh-14rem)] md:overflow-y-auto" : "md:overflow-visible"}`}>
        {found.map((plan) => (
          <li key={plan.key} className="max-w-64 shrink-0">
            <button
              type="button"
              aria-pressed={plan === current}
              onClick={() => onPick(plan)}
              className={`w-full rounded-lg border px-4 py-3 text-left ${plan === current ? "border-brand bg-brand-soft" : "border-line bg-white hover:border-brand"}`}
            >
              <span className="block font-medium break-words">{plan.designation}</span>
              <span className="block text-sm text-muted">{note(plan)}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

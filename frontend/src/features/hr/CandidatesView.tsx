import { FileSpreadsheet, UserPlus } from "lucide-react";
import { Link } from "react-router-dom";

import { PAGE_SIZE, useHrJoiners, useHrOptions } from "../../api/hooks";
import type { HrJoiner, Phase } from "../../api/types";
import { bandName, bandTone, dayText, processName, shortDate } from "../../components/format";
import {
  Avatar,
  Badge,
  Button,
  ButtonLink,
  Empty,
  Loaded,
  Pager,
  inputStyle,
} from "../../components/ui";
import { WelcomeEmails } from "./sheet/WelcomeEmails";
import { useFilters } from "./useFilters";

const columns = [
  "Name and email",
  "Role and department",
  "Start and day",
  "Manager and buddy",
  "Progress",
  "Status",
  "",
];

const cell = "block py-1 md:table-cell md:px-3 md:py-4 md:align-top";

/** A table row on a computer. On a phone the same cells stack into a card. */
function Row({ joiner }: { joiner: HrJoiner }) {
  return (
    <tr className="block border-t border-line p-4 first:border-t-0 md:table-row md:p-0">
      <th scope="row" className={`${cell} text-left font-normal`}>
        <span className="flex items-center gap-3">
          <Avatar name={joiner.full_name} photoId={joiner.photo_id} />
          <span className="min-w-0">
            <span className="block font-semibold">{joiner.full_name}</span>
            <span className="block text-sm break-words text-muted">
              {/* A long address breaks before the @, not in the middle of a word. */}
              {joiner.email.split("@")[0]}
              <wbr />@{joiner.email.split("@")[1]}
            </span>
          </span>
        </span>
      </th>
      <td className={cell}>
        <span className="block">{joiner.designation}</span>
        <span className="block text-sm text-muted">{joiner.department}</span>
      </td>
      <td className={`${cell} md:whitespace-nowrap`}>
        <span className="block font-medium">{dayText(joiner)}</span>
        {joiner.current_day >= 1 && (
          <span className="block text-sm text-muted">Started {shortDate(joiner.joining_date)}</span>
        )}
      </td>
      <td className={cell}>
        <span className="block">{joiner.manager_name}</span>
        <span className="block text-sm text-muted">
          {joiner.buddy_name ? `Buddy: ${joiner.buddy_name}` : "No buddy yet"}
        </span>
      </td>
      <td className={cell}>
        <span className="flex items-center gap-2">
          <span
            role="progressbar"
            aria-label={`${joiner.full_name}'s progress`}
            aria-valuenow={joiner.completion_percent}
            aria-valuemin={0}
            aria-valuemax={100}
            className="block h-2 w-24 rounded-full bg-line md:w-16"
          >
            <span
              className="block h-full rounded-full bg-brand"
              style={{ width: `${joiner.completion_percent}%` }}
            />
          </span>
          <span className="text-sm font-semibold">{joiner.completion_percent}%</span>
        </span>
      </td>
      <td className={cell}>
        <Badge tone={bandTone[joiner.band]}>{bandName[joiner.band]}</Badge>
        {joiner.overdue > 0 && (
          <span className="ml-2 text-sm text-bad md:mt-1 md:ml-0 md:block">
            {joiner.overdue} overdue
          </span>
        )}
      </td>
      <td className={cell}>
        <Link
          to={`/hr/candidates/${joiner.assignment_id}`}
          aria-label={`View tracker for ${joiner.full_name}`}
          className="font-semibold whitespace-nowrap text-brand underline"
        >
          View tracker
        </Link>
      </td>
    </tr>
  );
}

/** The two risk levels and late work share one filter, because people think of them together. */
const risks: Record<string, Record<string, string>> = {
  on_track: { band: "on_track" },
  at_risk: { band: "at_risk" },
  delayed: { band: "delayed" },
  overdue: { overdue: "true" },
};

export function CandidatesView() {
  const { values, offset, set, setOffset, clear } = useFilters([
    "search",
    "department",
    "role",
    "phase",
    "risk",
  ]);
  const options = useHrOptions().data;
  const { risk, ...rest } = values;
  const query = useHrJoiners({ ...rest, ...risks[risk] }, offset);
  const filtered = Object.values(values).some(Boolean);
  const choices = [
    {
      name: "department" as const,
      label: "Department",
      all: "All departments",
      options: options?.departments.map((d) => [d.name, d.name]) ?? [],
    },
    {
      name: "role" as const,
      label: "Role",
      all: "All roles",
      options: options?.templates.map((t) => [t.designation, t.designation]) ?? [],
    },
    {
      name: "phase" as const,
      label: "Stage",
      all: "All stages",
      options: (Object.keys(processName) as Phase[]).map((p) => [p, processName[p]]),
    },
    {
      name: "risk" as const,
      label: "Status",
      all: "Any status",
      options: [...Object.entries(bandName), ["overdue", "Has overdue steps"]],
    },
  ];
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">Candidates</h1>
        <div className="flex flex-wrap gap-2">
          <ButtonLink look="quiet" to="/hr/candidates/progress">
            Compare progress
          </ButtonLink>
          <ButtonLink look="secondary" to="/hr/candidates/sheet">
            <FileSpreadsheet size={16} aria-hidden /> Add from a sheet
          </ButtonLink>
          <ButtonLink look="accent" to="/hr/candidates/new">
            <UserPlus size={16} aria-hidden /> Add candidate
          </ButtonLink>
        </div>
      </div>
      <WelcomeEmails />
      <div role="search" className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <input
          type="search"
          aria-label="Search by name or email"
          placeholder="Name or email"
          maxLength={100}
          value={values.search}
          onChange={(event) => set("search", event.target.value)}
          className={`${inputStyle} col-span-2 md:col-span-1`}
        />
        {choices.map(({ name, label, all, options: list }) => (
          <select
            key={name}
            aria-label={label}
            value={values[name]}
            onChange={(event) => set(name, event.target.value)}
            className={inputStyle}
          >
            <option value="">{all}</option>
            {list.map(([value, text]) => (
              <option key={value} value={value}>
                {text}
              </option>
            ))}
          </select>
        ))}
      </div>
      <Loaded query={query}>
        {({ items, total }) => (
          <>
            {items.length === 0 ? (
              <Empty>
                {filtered ? "Nobody matches these filters." : "Nobody is being onboarded right now."}
              </Empty>
            ) : (
              <div className="rounded-xl border border-line bg-white shadow-sm">
                <table className="block w-full md:table">
                  <caption className="sr-only">Everyone being onboarded</caption>
                  <thead className="sr-only md:not-sr-only md:table-header-group">
                    <tr className="border-b border-line text-left text-sm text-muted">
                      {columns.map((name) => (
                        <th key={name} scope="col" className="px-3 py-3 font-medium">
                          {name || <span className="sr-only">Actions</span>}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="block md:table-row-group">
                    {items.map((joiner) => (
                      <Row key={joiner.assignment_id} joiner={joiner} />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <Pager total={total} size={PAGE_SIZE} offset={offset} onChange={setOffset} />
          </>
        )}
      </Loaded>
      <div className="flex flex-wrap items-center gap-3">
        {filtered && (
          <Button look="quiet" onClick={clear}>
            Clear filters
          </Button>
        )}
        <Link to="/hr/candidates/removed" className="ml-auto text-sm font-medium text-brand underline">
          Removed people
        </Link>
      </div>
    </div>
  );
}

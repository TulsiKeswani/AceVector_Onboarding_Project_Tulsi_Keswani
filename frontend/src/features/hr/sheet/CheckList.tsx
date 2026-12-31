import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { useChange, useWaitingEmails } from "../../../api/hooks";
import type { HrOptions } from "../../../api/types";
import { Badge, Button, Card, Pager, inputStyle } from "../../../components/ui";
import { type Row, alike, firstDay, isGuess, lastDay, managersFor, needOf } from "./rows";

const PAGE = 20;
// On a smaller screen the three choices stand under the name, so their words are never cut off.
const cell = "block min-w-0 py-1.5 xl:table-cell xl:px-3 xl:py-4 xl:align-top";
const many = (n: number) => `${n} ${n === 1 ? "candidate" : "candidates"}`;

interface Changed {
  row: number;
  field: "template" | "manager";
}

function Small({ children }: { children: string }) {
  return (
    <span aria-hidden className="mb-1 block text-sm text-muted xl:hidden">
      {children}
    </span>
  );
}

function PersonRow({ row, rows, options, changed, onChange, onChangeAll }: {
  row: Row;
  rows: Row[];
  options: HrOptions;
  changed: Changed | undefined;
  onChange: (change: Partial<Row>, changed?: Changed) => void;
  onChangeAll: (people: Row[], change: Partial<Row>) => void;
}) {
  const need = row.out ? undefined : needOf(row, rows, options);
  const managers = managersFor(row, options);
  const about = row.full_name || `row ${row.row}`;
  const wrong = (field: string) => (need?.about === field ? " border-bad" : "");
  const others = changed
    ? alike(row, rows, changed.field === "template" ? "role" : "department").filter((r) =>
        changed.field === "template"
          ? r.template_key !== row.template_key
          : r.manager_id !== row.manager_id,
      )
    : [];
  const word = changed?.field === "template" ? row.role : row.department;
  return (
    <tr
      className={`relative grid gap-x-4 border-t border-line p-4 first:border-t-0 sm:grid-cols-3 xl:table-row xl:p-0 ${row.out ? "opacity-60" : ""}`}
    >
      <th scope="row" className={`${cell} pr-24 text-left font-normal sm:col-span-3 xl:w-[30%]`}>
        <span className="block font-semibold break-words">{row.full_name || "No name"}</span>
        <span className="block text-sm break-all text-muted">{row.email || "No email"}</span>
        <span className="block text-sm text-muted">
          Row {row.row}
          {row.role && `, ${row.role}`}
          {row.department && `, ${row.department}`}
        </span>
        {need && <span className="mt-1 block text-sm font-medium text-bad">{need.text}</span>}
        {!need && !row.out && isGuess(row) && (
          <span className="mt-1 block">
            <Badge tone="warn">Please check</Badge>
          </span>
        )}
        {others.length > 0 && !row.out && (
          <button
            type="button"
            className="mt-1 text-left text-sm font-semibold text-brand underline"
            onClick={() =>
              onChangeAll(
                [row, ...others],
                changed!.field === "template"
                  ? { template_key: row.template_key, template_match: "exact" }
                  : {
                      manager_id: row.manager_id,
                      department_id: row.department_id,
                      department_match: row.department_match,
                    },
              )
            }
          >
            Use this {changed!.field} for {others.length} more
            {word ? ` with “${word}”` : " without one in the sheet"}
          </button>
        )}
      </th>
      {row.out ? (
        <td className={`${cell} sm:col-span-3`} colSpan={3}>
          Left out this time
        </td>
      ) : (
        <>
          <td className={cell}>
            <Small>Template</Small>
            <select
              aria-label={`Template for ${about}`}
              value={row.template_key ?? ""}
              onChange={(event) =>
                onChange(
                  { template_key: event.target.value || null, template_match: "exact" },
                  { row: row.row, field: "template" },
                )
              }
              className={inputStyle + wrong("template")}
            >
              <option value="">Choose a template</option>
              {options.templates.map((t) => (
                <option key={t.key} value={t.key}>
                  {t.designation}
                </option>
              ))}
            </select>
          </td>
          <td className={cell}>
            <Small>Manager</Small>
            <select
              aria-label={`Manager for ${about}`}
              value={row.manager_id ?? ""}
              disabled={managers.length === 0}
              onChange={(event) => {
                const manager = managers.find((m) => m.id === event.target.value);
                onChange(
                  {
                    manager_id: manager?.id ?? null,
                    // They join the department of the manager HR chose. Still open to change.
                    ...(row.department_match !== "exact" && {
                      department_id: manager?.department_id ?? null,
                      department_match: "none" as const,
                    }),
                  },
                  { row: row.row, field: "manager" },
                );
              }}
              className={inputStyle + wrong("manager")}
            >
              <option value="">Choose a manager</option>
              {options.departments.map((d) => {
                const team = managers.filter((m) => m.department_id === d.id);
                return (
                  team.length > 0 && (
                    <optgroup key={d.id} label={d.name}>
                      {team.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.name}
                        </option>
                      ))}
                    </optgroup>
                  )
                );
              })}
            </select>
          </td>
          <td className={cell}>
            <Small>Joining date</Small>
            <input
              type="date"
              aria-label={`Joining date for ${about}`}
              min={firstDay()}
              max={lastDay()}
              value={row.joining_date}
              onChange={(event) => onChange({ joining_date: event.target.value })}
              className={inputStyle + wrong("date")}
            />
          </td>
        </>
      )}
      <td className={`${cell} absolute top-2 right-4 xl:static xl:text-right`}>
        <button
          type="button"
          aria-label={`${row.out ? "Put back" : "Leave out"} ${about}`}
          onClick={() => onChange({ out: !row.out })}
          className="min-h-10 font-semibold whitespace-nowrap text-brand underline"
        >
          {row.out ? "Put back" : "Leave out"}
        </button>
      </td>
    </tr>
  );
}

export function CheckList({ rows, options, mostAtOnce, checking, onRows, onCheck, onAdded }: {
  rows: Row[];
  options: HrOptions;
  mostAtOnce: number;
  checking: boolean;
  onRows: (rows: Row[]) => void;
  /** Checks everyone again, for example after a new template was made. */
  onCheck: () => void;
  onAdded: (people: Row[], sendEmails: boolean) => void;
}) {
  const change = useChange();
  const perHour = useWaitingEmails().data?.emails_per_hour;
  const [offset, setOffset] = useState(0);
  const [changed, setChanged] = useState<Changed>();
  const [sendEmails, setSendEmails] = useState(true);
  // Sorted once for each list, so a row never jumps away while HR is working on it.
  const numbers = rows.map((r) => r.row).join();
  const order = useMemo(() => {
    const rank = (row: Row) => (needOf(row, rows, options) ? 0 : isGuess(row) ? 1 : 2);
    return rows
      .filter((r) => !r.already_added)
      .sort((a, b) => rank(a) - rank(b) || a.row - b.row)
      .map((r) => r.row);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [numbers]);

  const byNumber = new Map(rows.map((r) => [r.row, r]));
  const people = order.map((n) => byNumber.get(n)!).filter((r) => r && !r.already_added);
  const skipped = rows.filter((r) => r.already_added);
  const chosen = people.filter((r) => !r.out);
  const stuck = chosen.filter((r) => needOf(r, rows, options));
  const guesses = chosen.filter((r) => !stuck.includes(r) && isGuess(r));
  const over = chosen.length - mostAtOnce;
  const missing = [
    ...new Set(
      stuck.filter((r) => needOf(r, rows, options)?.about === "template" && r.role).map((r) => r.role),
    ),
  ];
  const update = (numbers: number[], next: Partial<Row>) =>
    onRows(rows.map((r) => (numbers.includes(r.row) ? { ...r, ...next } : r)));

  if (people.length === 0)
    return (
      <Card className="max-w-2xl">
        <p>Everyone you selected is already in the system, so there is nobody to add.</p>
      </Card>
    );
  return (
    <div className="space-y-5">
      <Card>
        <p className="text-lg font-semibold">
          {stuck.length > 0
            ? `${stuck.length} of ${many(chosen.length)} ${stuck.length === 1 ? "needs" : "need"} your help first`
            : `${many(chosen.length)} ready to add`}
        </p>
        <p className="mt-1 text-muted">
          Check the template, manager and date, and change what is not right. Everyone is added
          together.
        </p>
        {guesses.length > 0 && (
          <p className="mt-2">
            {many(guesses.length)} marked “Please check”: the words in your sheet were close, but
            not the same.
          </p>
        )}
        {missing.length > 0 && (
          <p className="mt-2">
            No template for: <span className="font-medium">{missing.join(", ")}</span>. Choose
            another one, or{" "}
            <Link
              to="/hr/templates"
              target="_blank"
              className="font-semibold text-brand underline"
            >
              create a template in a new tab
            </Link>{" "}
            and then{" "}
            <button
              type="button"
              disabled={checking}
              onClick={onCheck}
              className="font-semibold text-brand underline"
            >
              check again
            </button>
            .
          </p>
        )}
        {skipped.length > 0 && (
          <details className="mt-2">
            <summary className="cursor-pointer">
              {many(skipped.length)} already in the system, so we skip them
            </summary>
            <p className="mt-1 text-sm text-muted">
              {skipped.map((r) => r.full_name || r.email).join(", ")}
            </p>
          </details>
        )}
      </Card>
      <div className="rounded-xl border border-line bg-white shadow-sm">
        <table className="block w-full xl:table">
          <caption className="sr-only">Selected candidates to check</caption>
          <thead className="sr-only xl:not-sr-only xl:table-header-group">
            <tr className="border-b border-line text-left text-sm text-muted">
              {["Candidate", "Template", "Manager", "Joining date"].map((name) => (
                <th key={name} scope="col" className="px-3 py-3 font-medium">
                  {name}
                </th>
              ))}
              <th scope="col">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody className="block xl:table-row-group">
            {people.slice(offset, offset + PAGE).map((row) => (
              <PersonRow
                key={row.row}
                row={row}
                rows={rows}
                options={options}
                changed={changed?.row === row.row ? changed : undefined}
                onChange={(next, what) => {
                  update([row.row], next);
                  // Stays offered while HR does something else in between.
                  if (what) setChanged(what);
                }}
                onChangeAll={(all, next) => {
                  update(
                    all.map((r) => r.row),
                    next,
                  );
                  setChanged(undefined);
                }}
              />
            ))}
          </tbody>
        </table>
      </div>
      <Pager total={people.length} size={PAGE} offset={offset} onChange={setOffset} />
      <Card>
        <label className="flex items-start gap-3">
          <input
            type="checkbox"
            checked={sendEmails}
            onChange={(event) => setSendEmails(event.target.checked)}
            className="mt-1 size-4"
          />
          <span>
            <span className="font-medium">Send the welcome emails after adding</span>
            <span className="block text-sm text-muted">
              Each has a private link to set a password.
              {perHour &&
                ` For security reasons, up to ${perHour} emails can be sent in an hour. You can send the rest later from Candidates.`}
            </span>
          </span>
        </label>
        {over > 0 && (
          <div className="mt-4 rounded-lg bg-warn-soft p-3">
            <p>
              You can add up to {mostAtOnce} at a time. Upload the same sheet again for the rest.
            </p>
            <Button
              look="secondary"
              className="mt-2"
              onClick={() => update(chosen.slice(-over).map((r) => r.row), { out: true })}
            >
              Leave out the last {over} for now
            </Button>
          </div>
        )}
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button
            busy={change.isPending || checking}
            disabled={chosen.length === 0 || stuck.length > 0 || over > 0}
            onClick={() =>
              change.save(
                {
                  path: "/hr/candidate-sheets/add",
                  body: {
                    people: chosen.map((r) => ({
                      full_name: r.full_name,
                      email: r.email,
                      template_key: r.template_key,
                      manager_id: r.manager_id,
                      joining_date: r.joining_date,
                    })),
                  },
                  success: `${many(chosen.length)} ${chosen.length === 1 ? "was" : "were"} added`,
                },
                () => onAdded(chosen, sendEmails),
                // Something changed meanwhile, for example a colleague added the same people.
                onCheck,
              )
            }
          >
            Add {many(chosen.length)}
          </Button>
          {stuck.length > 0 && (
            <p className="text-sm text-muted">
              First help or leave out:{" "}
              {stuck
                .slice(0, 3)
                .map((r) => r.full_name || `row ${r.row}`)
                .join(", ")}
              {stuck.length > 3 && ` and ${stuck.length - 3} more`}
            </p>
          )}
        </div>
      </Card>
    </div>
  );
}

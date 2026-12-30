import { useState } from "react";

import type { Sheet } from "../../../api/types";
import { Button, Card, Field, inputStyle } from "../../../components/ui";
import {
  type Columns,
  EVERYONE,
  type FieldName,
  MOST_PEOPLE,
  MOST_VALUES,
  type SheetPerson,
  fields,
  selectedPeople,
  valuesOf,
} from "./columns";
import { firstDay, lastDay } from "./rows";

const usual = (sheet: Sheet, status: string): string[] =>
  status && status !== EVERYONE
    ? valuesOf(sheet, status)
        .map((v) => v.key)
        .filter((key) => key === "selected")
    : [];

export function ChooseColumns({ sheet, busy, onSheet, onDone }: {
  sheet: Sheet;
  busy: boolean;
  /** Reads another sheet of the same file. */
  onSheet: (name: string) => void;
  onDone: (people: SheetPerson[], joiningDate: string) => void;
}) {
  const suggested = (name: string) => String(sheet.suggested[name] ?? "");
  const [columns, setColumns] = useState<Columns>({
    name: suggested("name"),
    last_name: suggested("last_name"),
    email: suggested("email"),
    role: suggested("role"),
    department: suggested("department"),
  });
  const [status, setStatus] = useState(suggested("status"));
  const [values, setValues] = useState(() => usual(sheet, suggested("status")));
  const [date, setDate] = useState("");

  const found = status && status !== EVERYONE ? valuesOf(sheet, status) : [];
  const choices = found.filter((v) => v.key);
  const empty = found.find((v) => !v.key)?.count ?? 0;
  const tooMany = choices.length > MOST_VALUES;
  const people = tooMany ? [] : selectedPeople(sheet, columns, status, values);

  const used = [...Object.values(columns), status].filter((c) => c && c !== EVERYONE);
  const problem =
    new Set(used).size < used.length
      ? "The same column is chosen twice."
      : people.length > MOST_PEOPLE
        ? `Up to ${MOST_PEOPLE} people can be checked together. Split your sheet into smaller ones.`
        : undefined;

  const example = (column: string) => {
    const text = sheet.rows.map((r) => r.cells[Number(column)]).find(Boolean);
    return column && text ? `For example: ${text.slice(0, 60)}` : undefined;
  };
  const list = sheet.columns.map((c) => (
    <option key={c.index} value={c.index}>
      {c.name}
    </option>
  ));
  return (
    <form
      className="max-w-3xl space-y-5"
      onSubmit={(event) => {
        event.preventDefault();
        onDone(people, date);
      }}
    >
      {sheet.sheets.length > 1 && (
        <Card>
          <Field label="Which sheet of the file has the list?">
            <select
              value={sheet.sheet}
              disabled={busy}
              onChange={(event) => onSheet(event.target.value)}
              className={inputStyle}
            >
              {sheet.sheets.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </Field>
        </Card>
      )}
      <Card title="Who was selected?">
        <div className="space-y-4">
          <Field label="Which column shows it?" hint={example(status)}>
            <select
              required
              value={status}
              onChange={(event) => {
                setStatus(event.target.value);
                setValues(usual(sheet, event.target.value));
              }}
              className={inputStyle}
            >
              <option value="">Choose a column</option>
              {list}
              <option value={EVERYONE}>No column, everyone in this sheet was selected</option>
            </select>
          </Field>
          {tooMany && (
            <p role="alert" className="text-sm text-bad">
              This column has {choices.length} different values. Choose the one that says Selected
              or Rejected.
            </p>
          )}
          {choices.length > 0 && !tooMany && (
            <fieldset>
              <legend className="mb-2 text-sm font-medium">Tick what means selected</legend>
              <div className="flex flex-wrap gap-x-6 gap-y-2">
                {choices.map((v) => (
                  <label key={v.key} className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      className="size-4"
                      checked={values.includes(v.key)}
                      onChange={(event) =>
                        setValues(
                          event.target.checked
                            ? [...values, v.key]
                            : values.filter((key) => key !== v.key),
                        )
                      }
                    />
                    {v.text} <span className="text-muted">({v.count})</span>
                  </label>
                ))}
              </div>
              {empty > 0 && (
                <p className="mt-2 text-sm text-muted">
                  {empty} {empty === 1 ? "row is" : "rows are"} empty here and will not be added.
                </p>
              )}
            </fieldset>
          )}
          {status !== "" && !tooMany && choices.length === 0 && status !== EVERYONE && (
            <p role="alert" className="text-sm text-bad">
              This column is empty.
            </p>
          )}
        </div>
      </Card>
      <Card title="Which column has what?">
        <div className="grid gap-4 sm:grid-cols-2">
          {fields.map((field) => (
            <Field key={field.name} label={field.label} hint={example(columns[field.name])}>
              <select
                required={field.required}
                value={columns[field.name]}
                onChange={(event) =>
                  setColumns({ ...columns, [field.name as FieldName]: event.target.value })
                }
                className={inputStyle}
              >
                <option value="">{field.required ? "Choose a column" : field.none}</option>
                {list}
              </select>
            </Field>
          ))}
          <Field label="Joining date" hint="For everyone. You can change it for one person next.">
            <input
              type="date"
              required
              min={firstDay()}
              max={lastDay()}
              value={date}
              onChange={(event) => setDate(event.target.value)}
              className={inputStyle}
            />
          </Field>
        </div>
      </Card>
      {problem && (
        <p role="alert" className="text-bad">
          {problem}
        </p>
      )}
      <Button type="submit" busy={busy} disabled={people.length === 0 || !!problem}>
        {people.length === 0
          ? "Choose who was selected"
          : `Check ${people.length} selected ${people.length === 1 ? "candidate" : "candidates"}`}
      </Button>
    </form>
  );
}

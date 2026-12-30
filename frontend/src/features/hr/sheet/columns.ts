import type { Sheet } from "../../../api/types";

/** Everything the platform can take from a sheet, in the order HR is asked. */
export const fields = [
  { name: "name", label: "Name", required: true },
  { name: "last_name", label: "Last name, if separate", required: false, none: "It is in the name column" },
  { name: "email", label: "Email", required: true },
  { name: "role", label: "Role", required: false, none: "Not in my sheet" },
  { name: "department", label: "Department", required: false, none: "Not in my sheet" },
] as const;

export type FieldName = (typeof fields)[number]["name"];
/** The chosen column of each field, or "" for none. */
export type Columns = Record<FieldName, string>;

/** For a sheet that only lists the people who were selected. */
export const EVERYONE = "everyone";
/** A status has a few values. More means it is another column. */
export const MOST_VALUES = 30;
export const MOST_PEOPLE = 500;

const same = (text: string) => text.trim().toLowerCase();

export interface StatusValue {
  key: string;
  text: string;
  count: number;
}

/** The different values of a column, however they are written, most common first. */
export function valuesOf(sheet: Sheet, column: string): StatusValue[] {
  const found = new Map<string, StatusValue>();
  for (const { cells } of sheet.rows) {
    const text = cells[Number(column)] ?? "";
    const key = same(text);
    const known = found.get(key);
    if (known) known.count += 1;
    else found.set(key, { key, text, count: 1 });
  }
  return [...found.values()].sort((a, b) => b.count - a.count);
}

export interface SheetPerson {
  row: number;
  full_name: string;
  email: string;
  role: string;
  department: string;
}

/** Only the selected people. Nobody else leaves the browser again. */
export function selectedPeople(
  sheet: Sheet,
  columns: Columns,
  status: string,
  values: string[],
): SheetPerson[] {
  return sheet.rows
    .filter(
      ({ cells }) => status === EVERYONE || values.includes(same(cells[Number(status)] ?? "")),
    )
    .map(({ row, cells }) => {
      const cell = (name: FieldName) => (columns[name] ? (cells[Number(columns[name])] ?? "") : "");
      return {
        row,
        full_name: `${cell("name")} ${cell("last_name")}`.trim(),
        email: cell("email"),
        role: cell("role"),
        department: cell("department"),
      };
    });
}

const quoted = (text: string) => `"${text.replaceAll('"', '""')}"`;

/** A small sheet to copy, with roles and departments that exist here. */
export function sampleSheet(role: string, department: string): string {
  return [
    ["Name", "Email", "Role", "Department", "Status"],
    ["Riya Sharma", "riya.sharma@example.com", role, department, "Selected"],
    ["Aman Jain", "aman.jain@example.com", role, department, "Rejected"],
  ]
    .map((row) => row.map(quoted).join(","))
    .join("\r\n");
}

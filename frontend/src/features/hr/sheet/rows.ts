import type { CheckedPerson, HrOptions } from "../../../api/types";
import { nowHere } from "../../../components/format";

/** One selected person with what HR decided for them. */
export interface Row extends CheckedPerson {
  joining_date: string;
  /** HR leaves them out this time. */
  out: boolean;
}

const dayFrom = (days: number) => {
  const day = new Date(`${nowHere().slice(0, 10)}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
};
/** The same limits as on the server, which checks them again. */
export const firstDay = () => dayFrom(-30);
export const lastDay = () => dayFrom(365);

/** A new check keeps everything HR already saw or chose, and only fills what was empty. */
export function merge(before: Row[], checked: CheckedPerson[], joiningDate: string): Row[] {
  const known = new Map(before.map((row) => [row.row, row]));
  return checked.map((person) => {
    const old = known.get(person.row);
    if (!old) return { ...person, joining_date: joiningDate, out: false };
    return {
      ...person,
      joining_date: old.joining_date,
      out: old.out,
      ...(old.template_key && {
        template_key: old.template_key,
        template_match: old.template_match,
      }),
      ...(old.manager_id && {
        manager_id: old.manager_id,
        department_id: old.department_id,
        department_match: old.department_match,
      }),
    };
  });
}

/** The managers HR can choose from: only the department's own when we are sure of it. */
export const managersFor = (row: Row, options: HrOptions) =>
  row.department_match === "exact"
    ? options.managers.filter((m) => m.department_id === row.department_id)
    : options.managers;

export interface Need {
  text: string;
  about: "sheet" | "template" | "manager" | "date";
}

/** What stops this person from being added, or undefined when they are ready. */
export function needOf(row: Row, rows: Row[], options: HrOptions): Need | undefined {
  if (row.problem)
    return { about: "sheet", text: `${row.problem} Correct your sheet or leave them out.` };
  const twin = rows.find((r) => r !== row && !r.out && !r.already_added && r.email === row.email);
  if (twin)
    return { about: "sheet", text: `Row ${twin.row} has the same email. Leave one of them out.` };
  if (!options.templates.some((t) => t.key === row.template_key))
    return {
      about: "template",
      text: row.role ? `There is no template for “${row.role}”.` : "Choose a template.",
    };
  const managers = managersFor(row, options);
  if (!managers.some((m) => m.id === row.manager_id))
    return {
      about: "manager",
      text:
        managers.length === 0
          ? `${row.department} has no manager here yet, so leave them out for now.`
          : row.department && row.department_match === "none"
            ? `There is no department “${row.department}”. Choose a manager.`
            : "Choose a manager.",
    };
  if (!row.joining_date || row.joining_date < firstDay() || row.joining_date > lastDay())
    return { about: "date", text: "Choose a date from the last 30 days or the next year." };
}

export const isGuess = (row: Row) =>
  row.template_match === "guess" || row.department_match === "guess";

/** Others with the same words in their sheet, who probably need the same choice. */
export const alike = (row: Row, rows: Row[], field: "role" | "department") =>
  rows.filter(
    (r) =>
      r !== row &&
      !r.out &&
      !r.already_added &&
      r[field].trim().toLowerCase() === row[field].trim().toLowerCase(),
  );

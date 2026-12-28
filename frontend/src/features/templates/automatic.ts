import type { Material, Party } from "../../api/types";
import { partName, planDay } from "../../components/format";

/** Matches the server: people are asked this many days before a step is due. */
const ASK_DAYS_BEFORE = 3;

export interface Planned {
  due_day: number;
  responsible: Party;
  accountable: Party;
  requires_review: boolean;
  needs_session: boolean;
  documents: string[];
  materials: Pick<Material, "title" | "given_by">[];
}

const list = (names: string[]) => names.join(", ");
const nameOf = (party: Party) =>
  ({ joiner: "the new joiner", manager: "the manager", buddy: "the buddy", hr: "HR", it: "IT" })[party];
const start = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

export const givenBy = (step: Pick<Planned, "materials">, who: Material["given_by"]) =>
  step.materials.filter((m) => m.given_by === who).map((m) => m.title);

/** What the app does by itself for a step, in the order it happens. */
export function whatHappens(step: Planned): string[] {
  const asked = planDay(step.due_day - ASK_DAYS_BEFORE).toLowerCase();
  const accountable = nameOf(step.accountable);
  const lines: string[] = [];
  const ready = givenBy(step, "company");
  if (ready.length > 0) lines.push(`Every new joiner gets ${list(ready)} with the step.`);
  for (const who of ["hr", "manager"] as const) {
    const things = givenBy(step, who);
    if (things.length > 0) lines.push(`${start(nameOf(who))} is asked to attach ${list(things)}, ${asked}.`);
  }
  if (step.needs_session) lines.push(`${start(accountable)} is asked to set a time, ${asked}.`);
  if (step.documents.length > 0) {
    lines.push(`The new joiner is asked to upload ${list(step.documents)}, and can do it any time before.`);
  }
  if (step.requires_review || step.documents.length > 0) {
    lines.push(`Once it is sent, ${accountable} is asked to check it.`);
  }
  const others = step.materials.some((m) => m.given_by !== "company") || step.needs_session;
  lines.push(
    `If it is late, it counts for ${nameOf(step.responsible)}${others ? ", or for whoever they are still waiting on" : ""}.`,
  );
  return lines;
}

/** The same in a few words, for a row of the plan. */
export function inShort(step: Planned): string[] {
  const ready = givenBy(step, "company");
  const hr = givenBy(step, "hr");
  const manager = givenBy(step, "manager");
  return [
    step.documents.length > 0 && `They upload: ${list(step.documents)}`,
    ready.length > 0 && `They get: ${list(ready)}`,
    hr.length > 0 && `HR gives: ${list(hr)}`,
    manager.length > 0 && `Manager gives: ${list(manager)}`,
    step.needs_session && `${partName[step.accountable]} sets a time`,
  ].filter((line) => line !== false);
}

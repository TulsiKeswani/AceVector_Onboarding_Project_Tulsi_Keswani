import type { Journey, Party, Task } from "../../api/types";
import { dateAndTime, firstName, nowHere } from "../../components/format";
import { newsPage } from "./news";
import { stillToCome } from "../sharing/Materials";
import { missingPapers } from "./Uploads";

/** What to do about a step, and the one button that does it. */
export interface Help {
  text: string;
  button: string;
  /** Opens the step when there is nobody to write to. */
  write?: { to: string; draft: string } | { email: string; subject: string; draft: string };
}

const isAhead = (task: Task) =>
  task.session !== null && new Date(task.session.starts_at) > new Date();

/** The joiner can work on it now. */
export const isReady = (task: Task, day: number) =>
  task.waiting_on === "joiner" &&
  !isAhead(task) &&
  (task.survey_checkpoint === null || day >= task.survey_checkpoint);

/** How many days ago it was due, on this computer's calendar. */
export function daysLate(task: Task): number {
  const day = (date: string) => Date.parse(`${date.slice(0, 10)}T00:00:00Z`);
  return Math.round((day(nowHere()) - day(task.due_date)) / 86_400_000);
}

function ownWork(task: Task): Help {
  if (task.survey_checkpoint !== null) {
    return { text: "Answer a few short questions. It takes two minutes.", button: "Answer" };
  }
  const missing = task.can_add_files ? missingPapers(task) : [];
  if (missing.length > 0) {
    return { text: `Upload: ${missing.join(", ")}.`, button: "Upload" };
  }
  if (task.documents_needed.length > 0 && task.can_add_files) {
    return { text: "Everything is uploaded. Now send it to be checked.", button: "Send" };
  }
  if (task.feedback.length > 0 && task.status === "in_progress") {
    return { text: "Changes were asked for. Read the feedback and send it again.", button: "Open" };
  }
  if (task.needs_session) {
    return { text: "The session is over. Write a few lines about it and send them.", button: "Open" };
  }
  return task.status === "in_progress"
    ? { text: "You have started this. Finish the last parts of its guide.", button: "Continue" }
    : { text: `${task.summary} Its guide shows you how, one step at a time.`, button: "Start" };
}

/** Why someone else has to act, and what to write to them. */
function reason(task: Task, who: string, planner: string): [text: string, draft: string] {
  const { title } = task;
  if (task.status === "submitted") {
    return [`You have sent this. ${who} still has to check it.`, `I have sent my work for “${title}”. Could you please check it when you have time?`];
  }
  const things = stillToCome(task)
    .filter((item) => item.given_by === task.waiting_on)
    .map((item) => item.title)
    .join(", ");
  if (task.link_requested && things) {
    return [`${who} still has to give you: ${things}.`, `I need this for “${title}” to go on: ${things}. Could you please share it?`];
  }
  if (task.link_requested && task.shared.length === 0 && task.waiting_on === "manager") {
    return [`${who} still has to send you a link for this.`, `I need the link for “${title}” to go on. Could you please share it?`];
  }
  if (task.needs_session && task.session === null) {
    return [`${who} has not set a time for this yet. Ask ${planner} to plan it.`, `My “${title}” is still pending, and no time has been set. Could you please plan it and tell me when it is?`];
  }
  if (task.confirmed_by && !isAhead(task)) {
    return [`If you came to the session, ask ${who} to mark it as done. If you missed it, ask for a new time.`, `The session “${title}” is over, but the step is still open. Could you please mark it as done, or give me a new time?`];
  }
  return [`${who} does this for you. Ask ${planner} when it will be ready.`, `“${title}” is still pending. Could you please tell me when it will be ready?`];
}

/** The way out of a step: open it, or write to whoever is holding it up. */
export function helpFor(task: Task, { manager, buddy }: Journey): Help {
  const waiting = task.waiting_on;
  if (waiting === null || waiting === "joiner") {
    return isAhead(task) ? planned(task) : ownWork(task);
  }
  if (isAhead(task)) return planned(task);
  const names: Record<Exclude<Party, "joiner">, string> = {
    // IT does not sign in, so HR passes it on.
    it: "The IT team",
    hr: "HR",
    manager: firstName(manager.full_name),
    buddy: buddy ? firstName(buddy.full_name) : "Your buddy",
  };
  const [text, ask] = reason(task, names[waiting], waiting === "it" ? "HR" : "them");
  if (waiting === "manager") {
    const draft = `Hi ${names.manager},\n\n${ask}\n\nThank you`;
    return { text, button: `Email ${names.manager}`, write: { email: manager.email, subject: task.title, draft } };
  }
  if (waiting === "buddy") {
    return { text, button: `Ask ${names.buddy}`, write: { to: newsPage.buddy, draft: `Hi, ${ask}` } };
  }
  return { text, button: "Message HR", write: { to: newsPage.hr, draft: `Hello, ${ask}` } };
}

const planned = (task: Task): Help => ({
  text: `This is planned for ${dateAndTime(task.session!.starts_at)}. Just be there on time.`,
  button: "Open",
});

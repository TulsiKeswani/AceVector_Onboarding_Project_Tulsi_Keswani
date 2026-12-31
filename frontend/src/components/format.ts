import type { Band, Blocker, CallStatus, DelayCause, Intervention, Party, Phase, TaskStatus, Visibility } from "../api/types";

export const stageName: Record<Phase, string> = {
  pre_joining: "Before joining",
  onboarding: "First 30 days",
  post_onboarding: "Day 31 to 90",
};

/** The same three stages, in the words HR uses. */
export const processName: Record<Phase, string> = {
  pre_joining: "Pre-boarding",
  onboarding: "Onboarding",
  post_onboarding: "Post-boarding",
};

/** Groups a plan the way HR talks about it. */
const milestones = [
  { last: 0, title: "Before joining" },
  { last: 7, title: "Day 1–7" },
  { last: 15, title: "Day 8–15" },
  { last: 30, title: "Day 16–30" },
  { last: 60, title: "Day 31–60" },
  { last: 90, title: "Day 61–90" },
];
export function byMilestone<T extends { due_day: number }>(steps: T[]) {
  return milestones
    .map(({ last, title }, i) => ({
      title,
      steps: steps.filter((s) => s.due_day <= last && s.due_day > (milestones[i - 1]?.last ?? -999)),
    }))
    .filter((group) => group.steps.length > 0);
}

/** When a step of a plan is due, before anyone has a joining date. */
export const planDay = (day: number) =>
  day < 1 ? `${-day} ${day === -1 ? "day" : "days"} before joining` : `Day ${day}`;

/** One person's part in a step. */
export const partName: Record<Party, string> = {
  joiner: "New joiner",
  manager: "Manager",
  buddy: "Buddy",
  hr: "HR",
  it: "IT",
};

export const visibilityName: Record<Visibility, string> = {
  private: "Private",
  anonymous: "Sent without their name",
  share_with_hr: "Shared with HR",
  hr_confidential_skip_manager: "Confidential",
};

export const ownerName: Record<Party, string> = {
  joiner: "New joiners",
  manager: "Managers",
  buddy: "Buddies",
  hr: "HR team",
  it: "IT support",
};

export const causeName: Record<DelayCause, string> = {
  no_time: "No time set for the session",
  not_confirmed: "Session over, not marked as done",
  session_ahead: "Session planned after the due date",
  not_checked: "Work sent, not checked yet",
  not_given: "File or link not given yet",
  no_buddy: "No buddy chosen",
  cannot_sign_in: "Joiner cannot sign in yet",
  sent_back: "Changes asked for, not sent again",
  started: "Started, not finished",
  not_started: "Not started",
};

export const statusName: Record<TaskStatus, string> = {
  not_started: "Not started",
  in_progress: "In progress",
  submitted: "In review",
  completed: "Completed",
};

export const partyName: Record<Party, string> = {
  joiner: "you",
  manager: "your manager",
  buddy: "your buddy",
  hr: "HR",
  it: "IT",
};

export const blockerName: Record<Blocker, string> = {
  none: "Nothing is in my way",
  access_delay: "Waiting for access or equipment",
  unclear_expectations: "Not sure what is expected",
  workload: "Too much to do",
  missing_support: "Need more support",
};

export const callName: Record<CallStatus, string> = {
  pending: "Waiting for a reply",
  confirmed: "Confirmed",
  rescheduled: "New time needed",
  declined: "Declined",
};

export const bandName: Record<Band, string> = {
  on_track: "On track",
  at_risk: "At risk",
  delayed: "Delayed",
};

export const bandTone = { on_track: "good", at_risk: "warn", delayed: "bad" } as const;

export const supportName: Record<Intervention["type"], string> = {
  one_on_one: "One-to-one meeting",
  resource: "Something to read",
  buddy_pairing: "Time with their buddy",
  escalation: "Raise it with IT or HR",
};

export const ratingName = ["Very hard", "Hard", "Okay", "Good", "Great"];

const dayFormat = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short" });
const timeFormat = new Intl.DateTimeFormat("en-IN", {
  weekday: "short",
  day: "numeric",
  month: "short",
  hour: "numeric",
  minute: "2-digit",
});

/** Formats a plain date such as 2026-01-12 without shifting it between time zones. */
export function shortDate(date: string): string {
  const [year = 0, month = 1, day = 1] = date.split("-").map(Number);
  return dayFormat.format(new Date(year, month - 1, day));
}

const fullFormat = new Intl.DateTimeFormat("en-IN", {
  weekday: "long",
  day: "numeric",
  month: "long",
});

/** Such as "Monday, 12 January". */
export function fullDate(date: string): string {
  const [year = 0, month = 1, day = 1] = date.split("-").map(Number);
  return fullFormat.format(new Date(year, month - 1, day));
}

/** Such as "Day 9 of 90", or the start date before they join. */
export function dayText(joiner: { current_day: number; joining_date: string }): string {
  const day = joiner.current_day;
  return day < 1 ? `Joins ${shortDate(joiner.joining_date)}` : `Day ${Math.min(day, 90)} / 90`;
}

/** A moment on this computer's clock, in the form a date field needs. */
export const nowHere = (moment = new Date()) =>
  new Date(moment.getTime() - moment.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);

export const dayOf = (moment: string) => dayFormat.format(new Date(moment));
export const dateAndTime = (moment: string) => timeFormat.format(new Date(moment));
const clockFormat = new Intl.DateTimeFormat("en-IN", { hour: "numeric", minute: "2-digit" });
export const timeOf = (moment: string) => clockFormat.format(new Date(moment));
export const fileSize = (bytes: number) =>
  bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
export const firstName = (name: string) => name.split(" ")[0] ?? name;

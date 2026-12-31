import type { HistoryEvent, TaskStatus } from "../../api/types";
import { dateAndTime, statusName } from "../../components/format";
import { Empty } from "../../components/ui";

const eventText: Record<string, string> = {
  // Tasks
  start: "started",
  complete: "completed",
  submit: "sent for review",
  approve: "approved",
  request_changes: "asked for changes to",
  request_link: "asked for a link for",
  attach_link: "added a link to",
  attach_file: "added a file to",
  add_file: "uploaded a file for",
  remove_file: "removed a file from",
  papers_notice: "read how documents are used for the",
  keep_papers: "kept the documents longer for the",
  paper_deleted: "deleted an old document of",
  open_file: "opened a file for",
  share_link: "shared a link for the",
  share_file: "shared a file for the",
  remove_shared: "removed a file or link from the",
  set_session: "set a time for",
  missed_session: "said that the joiner did not come to",
  review: "wrote the 90-day review for the",
  remind: "sent a reminder about",
  extend: "moved the due date of",
  override: "corrected the status of",
  survey: "sent the check-in for",
  demo: "used a demo control on",
  became_overdue: "became overdue:",
  // The plan, alerts, support and notes
  provision: "created the",
  assign_buddy: "chose the buddy for the",
  invite: "created a sign-up link for the",
  open: "opened an",
  support_sent: "answered an",
  resolved: "resolved an",
  offer: "offered",
  plan: "planned a",
  cancel: "cancelled a",
  move: "changed the time of",
  acknowledge: "saw",
  send: "sent a",
  read: "read a",
  reassign_manager: "changed the manager for the",
  switch_template: "changed the role for the",
  CANDIDATE_INVITE_SENT: "sent the welcome email for the",
  CANDIDATE_INVITE_FAILED: "could not send the welcome email for the",
  PASSWORD_LINK_SENT: "sent a new password link for the",
  PASSWORD_LINK_FAILED: "could not send a new password link for the",
  remove: "removed the joiner and closed the",
  restore: "restored the joiner and the",
  edit: "edited an",
  resolve: "resolved an",
  dismiss: "dismissed an",
  submitted: "sent the",
  write_to_hr: "wrote a",
  CONFIDENTIAL_VIEWED_BY_HR: "opened the confidential",
  CONFIDENTIAL_RESOLVED: "resolved the confidential",
};

const roleName: Record<string, string> = { hr: "HR", manager: "Manager", employee: "Employee" };

/** Alerts and escalations have other statuses, which the action already describes. */
function statusChange({ status_before: before, status_after: after }: HistoryEvent) {
  const from = statusName[before as TaskStatus];
  const to = statusName[after as TaskStatus];
  return from && to && from !== to ? ` · ${from} to ${to}` : "";
}

/** Every recorded change, newest first. */
export function History({ events }: { events: HistoryEvent[] }) {
  if (events.length === 0) return <Empty>No changes yet. Every change will be listed here.</Empty>;
  return (
    <ul className="divide-y divide-line">
      {events.map((event) => (
        <li key={event.id} className="py-3">
          <p>
            <span className="font-medium">{event.who}</span>
            {event.role && roleName[event.role] && ` (${roleName[event.role]})`}{" "}
            {eventText[event.action] ?? "changed"}{" "}
            <span className="font-medium">{event.task_title}</span>
          </p>
          <p className="text-sm text-muted">
            {dateAndTime(event.at)}
            {statusChange(event)}
          </p>
          {event.reason && <p className="text-sm">Reason: {event.reason}</p>}
        </li>
      ))}
    </ul>
  );
}

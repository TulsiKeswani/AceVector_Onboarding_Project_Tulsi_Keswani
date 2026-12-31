import { ChevronRight, Lock } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import type { Need, Today } from "../../api/types";
import { Badge } from "../../components/ui";

const forPeople: Need["kind"][] = ["sign_up", "help", "call"];

/** What HR has to do for a person that is neither a message nor a step of the plan. */
export const peopleNeeds = (today?: Today) =>
  (today?.needs ?? []).filter((need) => forPeople.includes(need.kind));

/** One person, what it is about, and where to act on it. */
export function Row({ to, name, badge, title, detail, full }: {
  to: string;
  name: string;
  badge?: ReactNode;
  title: ReactNode;
  detail?: string;
  /** In the pop-up there is room for every word. The page keeps to who and what. */
  full?: boolean;
}) {
  return (
    <li>
      <Link
        to={to}
        title={full ? undefined : detail}
        className="group flex items-center gap-3 rounded-lg px-2 py-2.5 hover:bg-canvas"
      >
        <span className="min-w-0 flex-1 space-y-1 leading-snug">
          <span className="flex items-center justify-between gap-3">
            <span className="truncate font-semibold">{name}</span>
            <span className="shrink-0">{badge}</span>
          </span>
          <span className={`block text-sm ${full ? "break-words" : "truncate text-muted"}`}>{title}</span>
          {full && detail && <span className="block text-sm break-words text-muted">{detail}</span>}
        </span>
        <ChevronRight size={18} aria-hidden className="shrink-0 text-muted group-hover:text-brand" />
      </Link>
    </li>
  );
}

/** The part of To do that holds the most urgent thing, so HR finds it there at once. */
export function toDoLink([first]: Need[]) {
  if (first?.kind === "follow_up") return "/hr/to-do?tab=sent";
  const message = !first || ["message", "check_in", "approval"].includes(first.kind);
  return message ? "/hr/to-do" : "/hr/to-do?tab=tasks";
}

const needLink = (need: Need) =>
  ({
    message: "/hr/to-do",
    check_in: "/hr/to-do",
    approval: "/hr/to-do",
    follow_up: "/hr/to-do?tab=sent",
    sign_up: `/hr/candidates/${need.assignment_id}`,
    call: `/hr/candidates/${need.assignment_id}`,
    help: `/hr/candidates/${need.assignment_id}?tab=feedback`,
    session: `/hr/candidates/${need.assignment_id}?task=${need.task_id}`,
    step: `/hr/candidates/${need.assignment_id}?task=${need.task_id}`,
    attach: `/hr/candidates/${need.assignment_id}?task=${need.task_id}`,
  })[need.kind];

const needAction: Record<Need["kind"], string> = {
  message: "Reply",
  check_in: "Follow up",
  approval: "Review",
  follow_up: "Check",
  sign_up: "Fix now",
  help: "Help",
  session: "Set time",
  step: "Update",
  attach: "Attach",
  call: "Open",
};

/** One thing HR has to do. */
export const needRow = (full?: boolean) => (need: Need) => (
  <Row
    key={`${need.kind}${need.assignment_id}${need.task_id}${need.title}${need.detail}`}
    full={full}
    to={needLink(need)}
    name={need.joiner_name}
    badge={<Badge tone={need.urgent ? "bad" : "neutral"}>{needAction[need.kind]}</Badge>}
    title={
      <>
        {need.confidential && <Lock size={13} aria-label="Confidential" className="mr-1 inline" />}
        {need.title}
      </>
    }
    detail={need.detail}
  />
);

import { ChevronDown } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useChange } from "../../api/hooks";
import type { Party, Task, TaskAction } from "../../api/types";
import { dateAndTime, dayOf, partName, shortDate, statusName } from "../../components/format";
import { SessionForm, SessionTime } from "../../components/Session";
import { Submission, SubmitForm } from "../../components/Submission";
import { Badge, Button, inputStyle } from "../../components/ui";
import { GiveMaterials } from "../sharing/Materials";
import { ShareForm } from "../sharing/ShareForm";
import { SentFiles } from "../sharing/SentFiles";
import { SharedList } from "../sharing/SharedList";

interface ActionText {
  label: string;
  success: string;
  /** What to fill in before saving. No fields means one click. */
  text?: string;
  fields?: ("text" | "due_date" | "status")[];
}

const actionText: Partial<Record<TaskAction, ActionText>> = {
  approve: { label: "Approve", success: "Work approved" },
  request_changes: {
    label: "Ask for changes",
    success: "Sent back with your feedback",
    text: "What should they change? They will see this.",
    fields: ["text"],
  },
  start: { label: "Start", success: "Task started" },
  complete: { label: "Mark as complete", success: "Task completed" },
  submit: { label: "Send for review", success: "Sent for review", fields: ["text"] },
  missed_session: { label: "They did not come", success: "Noted. Please set a new time." },
  set_session: { label: "Set a time", success: "Time saved", fields: [] },
  remind: { label: "Send a reminder", success: "Reminder sent" },
  attach_link: { label: "Share something else", success: "Shared", fields: [] },
  extend: {
    label: "Move due date",
    success: "Due date moved",
    text: "Why? This is kept on record.",
    fields: ["due_date", "text"],
  },
  override: {
    label: "Correct the status",
    success: "Status corrected",
    text: "Why? This is kept on record.",
    fields: ["status", "text"],
  },
};
// The most useful action first.
const order = Object.keys(actionText) as TaskAction[];
const rare: TaskAction[] = ["extend", "override"];

function ActionForm({ task, action, onDone }: {
  task: Task;
  action: TaskAction;
  onDone: () => void;
}) {
  const change = useChange();
  const { label, success, text: textLabel, fields = [] } = actionText[action]!;
  const [values, setValues] = useState<Record<string, string>>({});
  const input = (name: string) => ({
    required: true,
    value: values[name] ?? "",
    className: inputStyle,
    onChange: (event: { target: { value: string } }) =>
      setValues({ ...values, [name]: event.target.value }),
  });
  return (
    <form
      className="mt-3 space-y-3 rounded-lg bg-canvas p-3"
      onSubmit={(event) => {
        event.preventDefault();
        change.save({ path: `/tasks/${task.id}/${action}`, body: values, success }, onDone);
      }}
    >
      {fields.includes("due_date") && (
        <label className="block">
          <span className="mb-1 block text-sm font-medium">New due date</span>
          <input type="date" {...input("due_date")} />
          <span className="mt-1 block text-sm text-muted">Only this task moves.</span>
        </label>
      )}
      {fields.includes("status") && (
        <label className="block">
          <span className="mb-1 block text-sm font-medium">Correct status</span>
          <select {...input("status")}>
            <option value="">Choose one</option>
            {(["not_started", "in_progress", "completed"] as const)
              .filter((status) => status !== task.status)
              .map((status) => (
                <option key={status} value={status}>
                  {statusName[status]}
                </option>
              ))}
          </select>
        </label>
      )}
      {textLabel && (
        <label className="block">
          <span className="mb-1 block text-sm font-medium">{textLabel}</span>
          <textarea rows={2} maxLength={action === "request_changes" ? 2000 : 500} {...input("text")} />
        </label>
      )}
      <div className="flex gap-2">
        <Button type="submit" busy={change.isPending}>
          {label}
        </Button>
        <Button look="quiet" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function waitingName(party: Party, viewer: "manager" | "hr", joinerName: string): string {
  if (party === viewer) return "you";
  if (party === "joiner") return joinerName;
  if (party === "it" && viewer === "hr") return "IT, and you mark it as done";
  return { manager: "their manager", buddy: "their buddy", hr: "HR", it: "IT" }[party];
}

/** One task as the manager or HR sees it, with what they can do about it. */
export function StaffTask({ task, viewer, joinerName, open, assignmentId, canShareFiles }: {
  task: Task;
  /** Only for the manager, who can also share more than the plan asks for. */
  assignmentId?: string;
  canShareFiles: boolean;
  viewer: "manager" | "hr";
  joinerName: string;
  open: boolean;
}) {
  const change = useChange();
  const ref = useRef<HTMLDetailsElement>(null);
  const [form, setForm] = useState<TaskAction | null>(null);
  useEffect(() => {
    if (open) ref.current?.scrollIntoView?.({ block: "center" });
  }, [open]);

  const waiting = task.waiting_on && waitingName(task.waiting_on, viewer, joinerName);
  const remindedToday =
    task.reminded_at !== null && dayOf(task.reminded_at) === dayOf(new Date().toISOString());
  const actions = order
    .filter((name) => task.actions.includes(name))
    // Once a day, and only when it is late.
    .filter((name) => name !== "remind" || (task.is_overdue && !remindedToday));
  // A meeting without a time needs one first.
  if (!task.session && actions.includes("set_session"))
    actions.sort((a, b) => Number(b === "set_session") - Number(a === "set_session"));
  // The plan did not foresee this, so there is no name for it.
  const asksForMore =
    task.link_requested &&
    task.shared.length === 0 &&
    !task.materials.some((m) => m.given_by !== "company");
  const removePath = (id: string) => {
    if (assignmentId) return `/manager/joiners/${assignmentId}/shared/${id}`;
    const title = task.shared.find((item) => item.id === id)?.title;
    // HR takes back only what the plan asked HR for.
    return task.materials.some((m) => m.can_give && m.title === title) ? `/materials/${id}` : null;
  };
  const labelOf = (name: TaskAction) => {
    if (name === "set_session" && task.session) return "Change time";
    if (name === "complete" && task.confirmed_by) return "It took place, mark as done";
    // HR looks after IT's work, as IT does not sign in.
    if (name === "remind") return task.waiting_on === "buddy" ? "Remind the buddy" : "Remind HR";
    return actionText[name]!.label;
  };

  return (
    <details ref={ref} open={open} className="group/task py-1">
      <summary className="flex cursor-pointer list-none items-center gap-3 py-2">
        <span className="min-w-0 flex-1">
          <span className="block font-medium">{task.title}</span>
          <span className="block text-sm text-muted">
            {partName[task.responsible]} ·{" "}
            {statusName[task.status]} · Due {shortDate(task.due_date)}
            {viewer === "hr" && task.completed_at && ` · Done ${dateAndTime(task.completed_at)}`}
            {waiting && ` · Waiting on ${waiting}`}
          </span>
        </span>
        {viewer === "hr" && task.is_compliance && <Badge tone="brand">Mandatory</Badge>}
        {task.is_overdue && <Badge tone="bad">Overdue</Badge>}
        <ChevronDown size={18} aria-hidden className="shrink-0 text-muted group-open/task:rotate-180" />
      </summary>
      <div className="pb-3">
        <p className="text-muted">
          {joinerName} sees: {task.summary}
        </p>
        {task.needs_session && task.status !== "completed" && (
          <div className="mt-2">
            {task.session ? (
              <SessionTime session={task.session} />
            ) : (
              <p className="font-medium">No time has been set for this session.</p>
            )}
            {task.confirmed_by === viewer && (
              <p className="mt-1 text-sm text-muted">
                Only you can mark this as done, after the session. If {joinerName} did not come, say
                so and set a new time.
              </p>
            )}
          </div>
        )}
        {task.reminded_at && task.status !== "completed" && (
          <p className="mt-2 font-medium">
            {viewer === "manager" ? "You" : "The manager"} sent a reminder{" "}
            {remindedToday ? "today" : `on ${dayOf(task.reminded_at)}`}.
          </p>
        )}
        <GiveMaterials
          task={task}
          viewer={viewer}
          name={joinerName}
          canShareFiles={canShareFiles}
        />
        {asksForMore && (
          <p className="mt-2 font-medium">
            {joinerName} needs a link from {viewer === "manager" ? "you" : "their manager"} for this
            step.
          </p>
        )}
        {task.shared.length > 0 && (
          <div className="mt-3">
            <SharedList items={task.shared} removePath={removePath} />
          </div>
        )}
        {task.is_compliance && task.status !== "completed" && (
          <p className="mt-2 text-sm text-muted">
            {viewer === "hr" ? "You check and approve" : "HR checks and approves"} this mandatory
            training.
          </p>
        )}
        {task.documents_needed.length > 0 && task.documents.length === 0 && (
          <p className="mt-2 text-sm text-muted">
            {joinerName} has to upload: {task.documents_needed.join(", ")}.{" "}
            {viewer === "manager" && "Only HR can open these."}
          </p>
        )}
        {task.submission ? (
          <div className="mt-3">
            <p className="mb-1 font-medium">
              What {task.responsible === viewer ? "you" : joinerName} did
            </p>
            <Submission sent={task.submission} />
            {task.documents.length > 0 && (
              <div className="mt-3">
                <SentFiles items={task.documents} showName />
              </div>
            )}
          </div>
        ) : (
          task.actions.includes("approve") && (
            <p className="mt-3 text-muted">This was sent without a note on what was done.</p>
          )
        )}
        {form === "submit" ? (
          <div className="mt-3">
            <SubmitForm task={task} onDone={() => setForm(null)} />
          </div>
        ) : form === "set_session" ? (
          <SessionForm task={task} onDone={() => setForm(null)} />
        ) : form === "attach_link" && assignmentId ? (
          <ShareForm
            assignmentId={assignmentId}
            canShareFiles={canShareFiles}
            taskId={task.id}
            name={joinerName}
            onDone={() => setForm(null)}
          />
        ) : form ? (
          <ActionForm task={task} action={form} onDone={() => setForm(null)} />
        ) : (
          actions.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {actions.map((name, index) => (
                <Button
                  key={name}
                  look={rare.includes(name) ? "quiet" : index === 0 ? "primary" : "secondary"}
                  busy={change.isPending}
                  onClick={() =>
                    actionText[name]!.fields
                      ? setForm(name)
                      : change.save({
                          path: `/tasks/${task.id}/${name}`,
                          success: actionText[name]!.success,
                        })
                  }
                >
                  {labelOf(name)}
                </Button>
              ))}
            </div>
          )
        )}
      </div>
    </details>
  );
}

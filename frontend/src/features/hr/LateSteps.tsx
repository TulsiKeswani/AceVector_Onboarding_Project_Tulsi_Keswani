import { useState, type ReactNode } from "react";

import { useChange } from "../../api/hooks";
import type { HrJoinerDetail, LateStep, Task } from "../../api/types";
import { causeName, dateAndTime, dayOf, firstName, shortDate } from "../../components/format";
import { Badge, Button, Card, Drawer, Empty, Field, inputStyle } from "../../components/ui";
import { StaffTask } from "../staff/StaffTask";
import { Reassign, WelcomeEmail } from "./CandidateActions";

const columns = ["Step", "Why it is late", "Waiting on", "What to do"];
// On a phone each cell is a line of a card, with its column name in front.
const cell = "block py-1.5 lg:table-cell lg:px-3 lg:py-4 lg:align-top";

function Cell({ name, children }: { name: string; children: ReactNode }) {
  return (
    <td className={cell}>
      <span aria-hidden className="block text-sm text-muted lg:hidden">
        {name}
      </span>
      {children}
    </td>
  );
}

const days = (count: number) => (count === 1 ? "1 day late" : `${count} days late`);

/** What moves this step, in one sentence. */
function advice({ cause, owner, owner_name }: LateStep, task: Task): string {
  if (cause === "no_buddy") return "Choose a buddy.";
  if (cause === "cannot_sign_in") return "Send the welcome email again.";
  if (cause === "session_ahead") {
    const when = task.session && ` It is planned for ${dateAndTime(task.session.starts_at)}.`;
    return `Nothing to do now.${when ?? ""}`;
  }
  if (owner === "it") {
    const ask = cause === "no_time" ? "Agree a time with IT" : "Ask IT to finish it";
    return `${ask}, then mark it as done.`;
  }
  if (owner === "hr") {
    if (cause === "no_time" && task.actions.includes("set_session")) return "Set a time.";
    if (cause === "not_confirmed") return "Mark it as done, or set a new time.";
    if (cause === "not_checked") return "Check the work, then approve it.";
    if (cause === "not_given") return "Add the file or link.";
    return "Finish it, then mark it as done.";
  }
  const ask = `Ask ${firstName(owner_name)} to`;
  if (cause === "no_time") return `${ask} set a time.`;
  if (cause === "not_confirmed") return `${ask} mark it as done, or set a new time.`;
  if (cause === "not_checked") return `${ask} check the work.`;
  if (cause === "not_given") return `${ask} share it.`;
  if (cause === "sent_back") return `${ask} make the changes and send it again.`;
  return `${ask} finish it.`;
}

/** HR reads the ready message, changes it if needed, and sends it. */
function Message({ joiner, row, task, onClose }: {
  joiner: HrJoinerDetail;
  row: LateStep;
  task: Task;
  onClose: () => void;
}) {
  const change = useChange();
  const [message, setMessage] = useState(row.message ?? "");
  return (
    <Drawer title={`Message ${row.owner_name}`} onClose={onClose}>
      <p>
        About <span className="font-semibold">{task.title}</span>, {days(row.days_late)}.{" "}
        {causeName[row.cause]}.
      </p>
      {row.messaged_at && (
        <p className="text-muted">You already wrote to them about this on {dayOf(row.messaged_at)}.</p>
      )}
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          change.save(
            {
              path: `/hr/joiners/${joiner.assignment_id}/escalations`,
              body: {
                send_to: row.owner,
                task_id: row.task_id,
                reason: `${causeName[row.cause]}: ${task.title}`,
                message,
                send_now: true,
              },
              success: `Sent to ${row.owner_name}`,
            },
            onClose,
          );
        }}
      >
        <Field label="Message" hint="They see it on their dashboard.">
          <textarea
            rows={6}
            required
            maxLength={2000}
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            className={inputStyle}
          />
        </Field>
        <Button type="submit" busy={change.isPending} disabled={!message.trim()}>
          Send to {firstName(row.owner_name)}
        </Button>
      </form>
    </Drawer>
  );
}

type Opened = "message" | "step" | "buddy" | "email";

function Row({ row, task, onOpen }: { row: LateStep; task: Task; onOpen: (what: Opened) => void }) {
  const told = row.messaged_at;
  // The one thing that solves it. Opening the step is always possible.
  const [first, label]: [Opened, string] =
    row.cause === "no_buddy"
      ? ["buddy", "Choose a buddy"]
      : row.cause === "cannot_sign_in"
        ? ["email", "Welcome email"]
        : row.message
          ? ["message", told ? "Send again" : "Send message"]
          : ["step", "Open step"];
  return (
    <tr className="block border-t border-line py-3 lg:table-row lg:py-0">
      <th scope="row" className={`${cell} text-left font-normal lg:w-[30%]`}>
        <span className="block font-semibold break-words">{task.title}</span>
        <span className="block text-sm text-bad">
          {days(row.days_late)}, due {shortDate(task.due_date)}
        </span>
        {task.is_compliance && (
          <span className="mt-1 block">
            <Badge tone="brand">Mandatory</Badge>
          </span>
        )}
      </th>
      <Cell name="Why it is late">{causeName[row.cause]}</Cell>
      <Cell name="Waiting on">
        <span className="block break-words">{row.owner === "hr" ? "You (HR team)" : row.owner_name}</span>
        {told && <span className="block text-sm text-muted">Message sent {dayOf(told)}</span>}
        {task.reminded_at && (
          <span className="block text-sm text-muted">Manager reminded them {dayOf(task.reminded_at)}</span>
        )}
      </Cell>
      <Cell name="What to do">
        <span className="block">{told ? "Wait for a reply, or send it again." : advice(row, task)}</span>
        <span className="mt-2 flex flex-wrap gap-2">
          <Button
            look={told || row.cause === "session_ahead" ? "secondary" : "primary"}
            aria-label={`${label}: ${task.title}`}
            onClick={() => onOpen(first)}
          >
            {label}
          </Button>
          {first !== "step" && (
            <Button look="quiet" aria-label={`Open step: ${task.title}`} onClick={() => onOpen("step")}>
              Open step
            </Button>
          )}
        </span>
      </Cell>
    </tr>
  );
}

/** Every late step with its reason, who holds it up and the button that moves it. */
export function LateSteps({ joiner }: { joiner: HrJoinerDetail }) {
  const [opened, setOpened] = useState<{ what: Opened; row: LateStep } | null>(null);
  const close = () => setOpened(null);
  const taskOf = (row: LateStep) => joiner.tasks.find((t) => t.id === row.task_id)!;
  return (
    <Card title={joiner.late.length > 0 ? `Late steps (${joiner.late.length})` : "Late steps"}>
      {joiner.late.length === 0 ? (
        <Empty>Nothing is late.</Empty>
      ) : (
        <table className="block w-full lg:table">
          <caption className="sr-only">Late steps, why they are late and what to do</caption>
          <thead className="sr-only lg:not-sr-only lg:table-header-group">
            <tr className="text-left text-sm text-muted">
              {columns.map((name) => (
                <th key={name} scope="col" className="px-3 pb-3 font-medium">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="block lg:table-row-group">
            {joiner.late.map((row) => (
              <Row
                key={row.task_id}
                row={row}
                task={taskOf(row)}
                onOpen={(what) => setOpened({ what, row })}
              />
            ))}
          </tbody>
        </table>
      )}
      {opened?.what === "message" && (
        <Message joiner={joiner} row={opened.row} task={taskOf(opened.row)} onClose={close} />
      )}
      {opened?.what === "step" && (
        <Drawer title="Late step" onClose={close}>
          <StaffTask
            task={taskOf(opened.row)}
            viewer="hr"
            canShareFiles={joiner.can_share_files}
            joinerName={firstName(joiner.full_name)}
            open
          />
        </Drawer>
      )}
      {opened?.what === "buddy" && <Reassign joiner={joiner} onClose={close} />}
      {opened?.what === "email" && <WelcomeEmail joiner={joiner} onClose={close} />}
    </Card>
  );
}

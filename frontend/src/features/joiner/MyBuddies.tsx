import { Trash2 } from "lucide-react";
import { useState } from "react";

import { useChange, useMentoring } from "../../api/hooks";
import type { Call, MentoredJoiner, Question, Slot, Task } from "../../api/types";
import {
  callName,
  dateAndTime,
  dayOf,
  firstName,
  shortDate,
  statusName,
} from "../../components/format";
import { SessionTime } from "../../components/Session";
import { Badge, Button, Card, Empty, Loaded, inputStyle } from "../../components/ui";

function QuestionItem({ item }: { item: Question }) {
  const change = useChange();
  const [answer, setAnswer] = useState("");
  return (
    <li className="py-3">
      <p className="font-medium break-words">{item.question}</p>
      {item.answer ? (
        <p className="break-words text-muted">{item.answer}</p>
      ) : (
        <form
          className="mt-2 space-y-2"
          onSubmit={(event) => {
            event.preventDefault();
            change.save({
              path: `/mentoring/questions/${item.id}/answer`,
              body: { answer },
              success: "Reply sent",
            });
          }}
        >
          <textarea
            rows={2}
            required
            maxLength={2000}
            value={answer}
            onChange={(event) => setAnswer(event.target.value)}
            aria-label={`Reply to: ${item.question}`}
            className={inputStyle}
          />
          <Button type="submit" busy={change.isPending} disabled={!answer.trim()}>
            Send reply
          </Button>
        </form>
      )}
    </li>
  );
}

function CallItem({ call }: { call: Call }) {
  const change = useChange();
  const respond = (response: string, success: string) =>
    change.save({ path: `/mentoring/calls/${call.id}/${response}`, success });
  const active = call.status === "pending" || call.status === "confirmed";
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 py-3">
      <span>
        {dateAndTime(call.starts_at)}{" "}
        <Badge tone={call.status === "confirmed" ? "good" : "neutral"}>
          {callName[call.status]}
        </Badge>
      </span>
      {active && (
        <span className="flex flex-wrap gap-2">
          {call.status === "pending" && (
            <Button busy={change.isPending} onClick={() => respond("confirm", "Call confirmed")}>
              Confirm
            </Button>
          )}
          <Button
            look="secondary"
            disabled={change.isPending}
            onClick={() => respond("reschedule", "They can now choose another time")}
          >
            Ask for another time
          </Button>
          <Button
            look="quiet"
            disabled={change.isPending}
            onClick={() => respond("decline", "Call declined")}
          >
            Decline
          </Button>
        </span>
      )}
    </li>
  );
}

function BuddyTask({ task }: { task: Task }) {
  const change = useChange();
  const action = task.actions.find((name) => name === "start" || name === "complete");
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 py-3">
      <span>
        <span className="font-medium">{task.title}</span>
        <span className="block text-sm text-muted">
          {statusName[task.status]} · Due {shortDate(task.due_date)}
        </span>
        {task.status !== "completed" && task.session && <SessionTime session={task.session} />}
        {task.status !== "completed" && task.reminded_at && (
          <span className="block text-sm font-medium">
            The manager sent a reminder on {dayOf(task.reminded_at)}.
          </span>
        )}
      </span>
      <span className="flex items-center gap-2">
        {task.is_overdue && <Badge tone="bad">Overdue</Badge>}
        {action && (
          <Button
            look="secondary"
            busy={change.isPending}
            onClick={() =>
              change.save({
                path: `/tasks/${task.id}/${action}`,
                success: action === "start" ? "Task started" : "Task completed",
              })
            }
          >
            {action === "start" ? "Start" : "Mark as complete"}
          </Button>
        )}
      </span>
    </li>
  );
}

function Joiner({ joiner }: { joiner: MentoredJoiner }) {
  const name = firstName(joiner.full_name);
  return (
    <Card title={joiner.full_name}>
      <p className="-mt-2 mb-4 text-muted">
        {joiner.designation} · Day {joiner.current_day}
      </p>
      {joiner.from_hr.map((message) => (
        <div key={message.id} className="mb-4 rounded-lg bg-canvas px-4 py-3">
          <p className="break-words whitespace-pre-line">{message.body}</p>
          <p className="mt-1 text-sm text-muted">From HR, {dayOf(message.sent_at)}</p>
        </div>
      ))}
      <h3 className="font-semibold">Your part</h3>
      <ul className="mb-4 divide-y divide-line">
        {joiner.tasks.map((task) => (
          <BuddyTask key={task.id} task={task} />
        ))}
      </ul>
      {joiner.calls.length > 0 && (
        <>
          <h3 className="font-semibold">Calls</h3>
          <ul className="mb-4 divide-y divide-line">
            {joiner.calls.map((call) => (
              <CallItem key={call.id} call={call} />
            ))}
          </ul>
        </>
      )}
      <h3 className="mb-1 font-semibold">Questions</h3>
      {joiner.questions.length === 0 ? (
        <Empty>{name} has not asked anything yet.</Empty>
      ) : (
        <ul className="divide-y divide-line">
          {joiner.questions.map((item) => (
            <QuestionItem key={item.id} item={item} />
          ))}
        </ul>
      )}
    </Card>
  );
}

function CallTimes({ slots }: { slots: Slot[] }) {
  const change = useChange();
  const [startsAt, setStartsAt] = useState("");
  return (
    <Card title="Times you are free">
      <form
        className="mb-3 flex flex-wrap items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          const body = { starts_at: new Date(startsAt).toISOString(), minutes: 30 };
          change.save({ path: "/mentoring/slots", body, success: "Time added" }, () =>
            setStartsAt(""),
          );
        }}
      >
        <label className="block">
          <span className="mb-1 block text-sm font-medium">Add a 30-minute call time</span>
          <input
            type="datetime-local"
            required
            value={startsAt}
            onChange={(event) => setStartsAt(event.target.value)}
            className={inputStyle}
          />
        </label>
        <Button type="submit" busy={change.isPending} disabled={!startsAt}>
          Add time
        </Button>
      </form>
      {slots.length === 0 ? (
        <Empty>You have no free times. Add one so your joiner can book a call.</Empty>
      ) : (
        <ul className="divide-y divide-line">
          {slots.map((slot) => (
            <li key={slot.id} className="flex items-center justify-between py-1">
              {dateAndTime(slot.starts_at)}
              <Button
                look="quiet"
                disabled={change.isPending}
                aria-label={`Remove ${dateAndTime(slot.starts_at)}`}
                onClick={() =>
                  change.save({
                    method: "DELETE",
                    path: `/mentoring/slots/${slot.id}`,
                    success: "Time removed",
                  })
                }
              >
                <Trash2 size={16} aria-hidden />
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function MyBuddies() {
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">My buddies</h1>
      <Loaded query={useMentoring()}>
        {({ joiners, slots }) => (
          <>
            {joiners.map((joiner) => (
              <Joiner key={joiner.assignment_id} joiner={joiner} />
            ))}
            <CallTimes slots={slots} />
          </>
        )}
      </Loaded>
    </div>
  );
}

import { useState } from "react";

import { useChange } from "../../api/hooks";
import type { JoinerDetail } from "../../api/types";
import { dateAndTime, dayOf, firstName } from "../../components/format";
import { Button, Card, Field, inputStyle } from "../../components/ui";

type Meeting = JoinerDetail["interventions"][number];

const DEFAULT_MESSAGE = "I would like us to catch up. What is going well, and what would help you?";

/** The current time on this computer, in the form a date field needs. */
const nowHere = () => {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
};

function TimeField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <Field label="Date and time">
      <input
        type="datetime-local"
        required
        min={nowHere()}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={inputStyle}
      />
    </Field>
  );
}

function Plan({ joiner, onDone }: { joiner: JoinerDetail; onDone: () => void }) {
  const change = useChange();
  const [time, setTime] = useState("");
  const [message, setMessage] = useState(DEFAULT_MESSAGE);
  const name = firstName(joiner.full_name);
  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        change.save(
          {
            path: `/manager/joiners/${joiner.assignment_id}/support`,
            body: { type: "one_on_one", message, scheduled_at: new Date(time).toISOString() },
            success: `${name} can now see the one-to-one`,
          },
          onDone,
        );
      }}
    >
      <TimeField value={time} onChange={setTime} />
      <Field label={`Message to ${name}`}>
        <textarea
          rows={3}
          required
          maxLength={2000}
          value={message}
          onChange={(event) => setMessage(event.target.value)}
          className={inputStyle}
        />
      </Field>
      <div className="flex gap-2">
        <Button type="submit" busy={change.isPending} disabled={!message.trim()}>
          Plan one-to-one
        </Button>
        <Button look="quiet" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function MeetingRow({ item }: { item: Meeting }) {
  const change = useChange();
  const [form, setForm] = useState<"time" | "note" | null>(null);
  const [time, setTime] = useState("");
  const [note, setNote] = useState(item.private_note ?? "");
  const done = item.status === "completed";
  const past = item.scheduled_at !== null && new Date(item.scheduled_at) <= new Date();
  const path = `/manager/support/${item.id}`;
  const close = () => setForm(null);
  const status = done ? "Done" : past ? "Did it happen?" : item.status === "open" ? "Not seen yet" : "Seen";
  return (
    <li className="space-y-2 py-3">
      <p className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-semibold">
          {item.scheduled_at ? dateAndTime(item.scheduled_at) : `Offered ${dayOf(item.created_at)}`}
        </span>
        <span className="text-sm text-muted">{status}</span>
      </p>
      {item.private_note && form !== "note" && (
        <p className="rounded-lg bg-canvas px-3 py-2 text-sm break-words whitespace-pre-line">
          {item.private_note}
        </p>
      )}
      {form === "time" && (
        <form
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            const body = { scheduled_at: new Date(time).toISOString() };
            change.save({ path, body, success: "New time saved" }, close);
          }}
        >
          <TimeField value={time} onChange={setTime} />
          <div className="flex gap-2">
            <Button type="submit" busy={change.isPending}>
              Save time
            </Button>
            <Button look="quiet" onClick={close}>
              Cancel
            </Button>
          </div>
        </form>
      )}
      {form === "note" && (
        <form
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            const body = { private_note: note.trim() || null };
            change.save({ path, body, success: "Private note saved" }, close);
          }}
        >
          <Field label="Private note" hint="Only you can read this.">
            <textarea
              rows={3}
              maxLength={2000}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              className={inputStyle}
            />
          </Field>
          <div className="flex gap-2">
            <Button type="submit" busy={change.isPending}>
              Save note
            </Button>
            <Button look="quiet" onClick={close}>
              Cancel
            </Button>
          </div>
        </form>
      )}
      {form === null && (
        <div className="-ml-4 flex flex-wrap">
          {!done && (
            <Button
              look="quiet"
              busy={change.isPending}
              onClick={() => change.save({ path: `${path}/complete`, success: "Marked as done" })}
            >
              Mark as done
            </Button>
          )}
          {!done && (
            <Button look="quiet" onClick={() => setForm("time")}>
              {item.scheduled_at ? "Change time" : "Set a time"}
            </Button>
          )}
          {item.can_write_note && (
            <Button
              look="quiet"
              onClick={() => {
                setNote(item.private_note ?? "");
                setForm("note");
              }}
            >
              {item.private_note ? "Edit note" : "Add private note"}
            </Button>
          )}
        </div>
      )}
    </li>
  );
}

export function OneOnOnes({ joiner, planNow }: { joiner: JoinerDetail; planNow: boolean }) {
  const [planning, setPlanning] = useState(planNow);
  const meetings = joiner.interventions.filter((i) => i.type === "one_on_one");
  return (
    <Card title="One-to-ones">
      {meetings.length > 0 && (
        <ul className="mb-3 divide-y divide-line">
          {meetings.map((item) => (
            <MeetingRow key={item.id} item={item} />
          ))}
        </ul>
      )}
      {planning ? (
        <Plan joiner={joiner} onDone={() => setPlanning(false)} />
      ) : (
        <Button look="secondary" onClick={() => setPlanning(true)}>
          Plan a one-to-one
        </Button>
      )}
      <p className="mt-3 text-sm text-muted">
        HR sees only the date and status. Your notes stay with you.
      </p>
    </Card>
  );
}

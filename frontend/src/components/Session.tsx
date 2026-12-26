import { CalendarClock, ExternalLink } from "lucide-react";
import { useState } from "react";

import { useChange } from "../api/hooks";
import type { Task } from "../api/types";
import { dateAndTime, nowHere, shortDate } from "./format";
import { Button, Field, inputStyle } from "./ui";

/** Where a session is held: a link to join, or a room in words. */
export function Place({ place }: { place: string }) {
  return /^https?:\/\//i.test(place) ? (
    <a
      href={place}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 font-semibold text-brand underline"
    >
      Join online <ExternalLink size={14} aria-hidden />
    </a>
  ) : (
    <span className="break-words">{place}</span>
  );
}

/** When and where a step happens. */
export function SessionTime({ session }: { session: NonNullable<Task["session"]> }) {
  return (
    <span className="flex flex-wrap items-center gap-x-2">
      <CalendarClock size={18} aria-hidden className="shrink-0 text-brand" />
      <span className="font-medium">{dateAndTime(session.starts_at)}</span>
      <Place place={session.place} />
    </span>
  );
}

/** The time as a date field needs it, on this computer's clock. */
const forField = (moment: string) => nowHere(new Date(moment));

/** Sets when and where a session happens, or changes it. */
export function SessionForm({ task, onDone }: { task: Task; onDone: () => void }) {
  const change = useChange();
  const [time, setTime] = useState(task.session ? forField(task.session.starts_at) : "");
  const [place, setPlace] = useState(task.session?.place ?? "");
  return (
    <form
      className="mt-3 space-y-3 rounded-lg bg-canvas p-3"
      onSubmit={(event) => {
        event.preventDefault();
        change.save(
          {
            path: `/tasks/${task.id}/set_session`,
            body: { session_at: new Date(time).toISOString(), place },
            success: "Time saved. The new joiner can see it.",
          },
          onDone,
        );
      }}
    >
      <Field label="Date and time">
        <input
          type="datetime-local"
          required
          min={nowHere()}
          value={time}
          onChange={(event) => setTime(event.target.value)}
          className={inputStyle}
        />
      </Field>
      {time.slice(0, 10) > task.due_date && (
        <p className="text-sm text-muted">
          This is after the due date, {shortDate(task.due_date)}. The step will show as overdue until
          it is done, but not because of the new joiner.
        </p>
      )}
      <Field label="Place or meeting link">
        <input
          required
          maxLength={500}
          value={place}
          onChange={(event) => setPlace(event.target.value)}
          className={inputStyle}
        />
      </Field>
      <div className="flex gap-2">
        <Button type="submit" busy={change.isPending} disabled={!time || !place.trim()}>
          Save time
        </Button>
        <Button look="quiet" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

import { ExternalLink } from "lucide-react";
import { useState } from "react";

import { useChange } from "../api/hooks";
import type { Task } from "../api/types";
import { dateAndTime } from "./format";
import { Button, Field, inputStyle } from "./ui";

/** What was done, as sent for review. */
export function Submission({ sent }: { sent: NonNullable<Task["submission"]> }) {
  return (
    <div className="rounded-lg bg-canvas px-4 py-3">
      {sent.note && <p className="break-words whitespace-pre-line">{sent.note}</p>}
      {sent.link && (
        <a
          href={sent.link}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-2 inline-flex items-center gap-1 font-medium break-all text-brand underline"
        >
          Open the work <ExternalLink size={14} aria-hidden />
        </a>
      )}
      {sent.submitted_at && (
        <p className="mt-1 text-sm text-muted first:mt-0">Sent {dateAndTime(sent.submitted_at)}</p>
      )}
    </div>
  );
}

/** Says what was done, so whoever approves it has something to go by. */
export function SubmitForm({ task, onDone }: { task: Task; onDone: () => void }) {
  const change = useChange();
  // After changes are asked for, the earlier answer is there to improve.
  const [note, setNote] = useState(task.submission?.note ?? "");
  const [link, setLink] = useState(task.submission?.link ?? "");
  return (
    <form
      className="space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        const body = { text: note.trim(), link: link.trim() || null };
        change.save({ path: `/tasks/${task.id}/submit`, body, success: "Sent for review" }, onDone);
      }}
    >
      <Field label="What did you do?">
        <textarea
          rows={4}
          required
          maxLength={2000}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          className={inputStyle}
        />
      </Field>
      <Field label="Link to your work (optional)" hint="Such as a pull request or a document.">
        <input
          type="url"
          placeholder="https://"
          maxLength={2048}
          value={link}
          onChange={(event) => setLink(event.target.value)}
          className={inputStyle}
        />
      </Field>
      <div className="flex gap-2">
        <Button type="submit" busy={change.isPending} disabled={!note.trim()}>
          Send for review
        </Button>
        <Button look="quiet" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

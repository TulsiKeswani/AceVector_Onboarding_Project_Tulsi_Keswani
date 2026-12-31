import { Lock } from "lucide-react";
import { useState } from "react";

import { useChange, useJourney, useSupport } from "../../api/hooks";
import type { HrMessage, Support } from "../../api/types";
import { dayOf } from "../../components/format";
import { Button, Card, Loaded, inputStyle } from "../../components/ui";
import { MeetingRow } from "./Meetings";
import { NewBadge, useDraft, useSeen } from "./news";

function FromHr({ notes, fresh }: { notes: Support["hr_notes"]; fresh: ReadonlySet<string> }) {
  const change = useChange();
  return (
    <ul className="divide-y divide-line">
      {notes.map((note) => (
        <li key={note.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
          <div className="min-w-0 flex-1">
            <p className="break-words whitespace-pre-line">
              {note.body} {fresh.has(note.id) && <NewBadge />}
            </p>
            <p className="text-sm text-muted">From HR, {dayOf(note.created_at)}</p>
            {note.confidential && (
              <p className="mt-1 text-sm font-medium">
                Private: only you and HR can see this. Your manager has not been told.
              </p>
            )}
          </div>
          {note.acknowledged ? (
            <span className="text-sm font-semibold text-muted">Seen</span>
          ) : (
            <Button
              look="secondary"
              busy={change.isPending}
              onClick={() =>
                change.save({
                  path: `/me/hr-notes/${note.id}/acknowledge`,
                  success: "Thanks, we have let them know",
                })
              }
            >
              Got it
            </Button>
          )}
        </li>
      ))}
    </ul>
  );
}

/** A way to reach HR on any day, for things the joiner does not want their manager to know. */
function PrivateToHr({ messages, fresh }: {
  messages: HrMessage[];
  fresh: ReadonlySet<string>;
}) {
  const change = useChange();
  const [message, setMessage] = useState(useDraft());
  return (
    <Card title="Message HR privately">
      <form
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault();
          change.save(
            { path: "/me/hr-messages", body: { message }, success: "Sent to HR in private" },
            () => setMessage(""),
          );
        }}
      >
        <p id="private-to-hr" className="flex items-start gap-2 text-sm text-muted">
          <Lock size={16} aria-hidden className="mt-0.5 shrink-0" />
          Only HR can read this. Your manager and buddy are not told. Each time HR opens it, that is
          recorded.
        </p>
        <textarea
          rows={3}
          maxLength={2000}
          required
          value={message}
          onChange={(event) => setMessage(event.target.value)}
          aria-label="Private message to HR"
          aria-describedby="private-to-hr"
          className={inputStyle}
        />
        <Button type="submit" busy={change.isPending} disabled={!message.trim()}>
          Send to HR
        </Button>
      </form>
      {messages.length > 0 && (
        <ul className="mt-4 divide-y divide-line">
          {messages.map((item) => (
            <li key={item.id} className="space-y-2 py-3">
              <div>
                <p className="break-words whitespace-pre-line">{item.body}</p>
                <p className="text-sm text-muted">You, {dayOf(item.created_at)}</p>
              </div>
              {item.reply ? (
                <div className="rounded-lg bg-canvas px-4 py-3">
                  <p className="break-words whitespace-pre-line">{item.reply}</p>
                  <p className="text-sm text-muted">
                    {item.replied_by ?? "HR"} (HR), {dayOf(item.replied_at!)}{" "}
                    {fresh.has(item.id) && <NewBadge />}
                  </p>
                </div>
              ) : (
                <p className="text-sm font-medium">
                  {item.closed ? "HR has closed this message." : "Waiting for HR to reply"}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function HrCalls() {
  const calls = useJourney().data?.meetings.filter((m) => m.kind === "hr_call") ?? [];
  if (calls.length === 0) return null;
  return (
    <Card title="Your call with HR">
      <ul>
        {calls.map((call) => (
          <MeetingRow key={call.id} meeting={call} onOpen={() => undefined} />
        ))}
      </ul>
    </Card>
  );
}

/** Messages from HR, and a private way to write to them. */
export function HrView() {
  const fresh = useSeen("hr");
  return (
    <Loaded query={useSupport()}>
      {({ hr_notes: notes, hr_messages: messages }) => (
        <div className="space-y-5">
          <h1 className="text-2xl font-bold">HR</h1>
          <p className="text-muted">
            Ask HR about pay, leave, company rules, or anything you want to keep private.
          </p>
          <HrCalls />
          {notes.length > 0 && (
            <Card title="From HR">
              <FromHr notes={notes} fresh={fresh} />
            </Card>
          )}
          <PrivateToHr messages={messages} fresh={fresh} />
        </div>
      )}
    </Loaded>
  );
}

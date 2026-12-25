import { ExternalLink } from "lucide-react";
import { useState } from "react";

import { useBuddyThread, useChange, useSupport } from "../../api/hooks";
import type { Intervention, PersonCard, Support } from "../../api/types";
import { callName, dateAndTime, dayOf, firstName } from "../../components/format";
import { Badge, Button, Card, Empty, Loaded, inputStyle } from "../../components/ui";

const supportName: Record<Intervention["type"], string> = {
  one_on_one: "One-to-one meeting",
  resource: "Something to read",
  buddy_pairing: "Time with your buddy",
  escalation: "Being raised for you",
};

function Person({ label, person }: { label: string; person: PersonCard }) {
  return (
    <Card>
      <p className="text-sm text-muted">{label}</p>
      <p className="text-lg font-semibold">{person.full_name}</p>
      <p className="text-muted">{person.designation}</p>
      <a href={`mailto:${person.email}`} className="mt-2 inline-block font-medium text-brand underline">
        Send an email
      </a>
    </Card>
  );
}

function FromYourTeam({ support }: { support: Support }) {
  const change = useChange();
  const { interventions, hr_notes: notes } = support;
  if (interventions.length + notes.length === 0) {
    return <Empty>Nothing yet. Support from your manager and shared HR notes appear here.</Empty>;
  }
  const gotIt = (path: string) => (
    <Button
      look="secondary"
      busy={change.isPending}
      onClick={() => change.save({ path, success: "Thanks, we have let them know" })}
    >
      Got it
    </Button>
  );
  return (
    <ul className="divide-y divide-line">
      {interventions.map((item) => (
        <li key={item.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
          <div className="min-w-0 flex-1">
            <p className="font-semibold">{supportName[item.type]}</p>
            <p>{item.message}</p>
            {item.scheduled_at && <p className="font-medium">{dateAndTime(item.scheduled_at)}</p>}
            {item.resource_url && (
              <a
                href={item.resource_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 font-medium text-brand underline"
              >
                Open link <ExternalLink size={14} aria-hidden />
              </a>
            )}
            <p className="text-sm text-muted">From your manager, {dayOf(item.created_at)}</p>
          </div>
          {item.status === "open" ? (
            gotIt(`/me/interventions/${item.id}/acknowledge`)
          ) : (
            <Badge tone="good">Seen</Badge>
          )}
        </li>
      ))}
      {notes.map((note) => (
        <li key={note.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
          <div className="min-w-0 flex-1">
            <p>{note.body}</p>
            <p className="text-sm text-muted">From HR, {dayOf(note.created_at)}</p>
            {note.confidential && (
              <p className="mt-1 text-sm font-medium">
                Private: only you and HR can see this. Your manager has not been told.
              </p>
            )}
          </div>
          {note.acknowledged ? (
            <Badge tone="good">Seen</Badge>
          ) : (
            gotIt(`/me/hr-notes/${note.id}/acknowledge`)
          )}
        </li>
      ))}
    </ul>
  );
}

function BuddySection({ buddyName }: { buddyName: string }) {
  const change = useChange();
  const [question, setQuestion] = useState("");
  return (
    <Loaded query={useBuddyThread()}>
      {({ questions, calls, open_slots: slots }) => {
        const hasCall = calls.some((c) => c.status === "pending" || c.status === "confirmed");
        return (
          <div className="grid items-start gap-5 lg:grid-cols-2">
            <Card title={`Ask ${buddyName}`}>
              <form
                className="space-y-3"
                onSubmit={(event) => {
                  event.preventDefault();
                  change.save(
                    { path: "/me/buddy/questions", body: { question }, success: "Question sent" },
                    () => setQuestion(""),
                  );
                }}
              >
                <label className="block">
                  <span className="mb-1 block text-sm text-muted">
                    Only you and your buddy can see this.
                  </span>
                  <textarea
                    rows={3}
                    maxLength={2000}
                    required
                    value={question}
                    onChange={(event) => setQuestion(event.target.value)}
                    aria-label={`Question for ${buddyName}`}
                    className={inputStyle}
                  />
                </label>
                <Button type="submit" busy={change.isPending} disabled={!question.trim()}>
                  Send question
                </Button>
              </form>
              <ul className="mt-4 divide-y divide-line">
                {questions.map((item) => (
                  <li key={item.id} className="py-3">
                    <p className="font-medium break-words">{item.question}</p>
                    <p className="break-words text-muted">
                      {item.answer ?? `Waiting for ${buddyName} to reply`}
                    </p>
                  </li>
                ))}
              </ul>
            </Card>

            <Card title={`Book a call with ${buddyName}`}>
              {calls.length > 0 && (
                <ul className="mb-4 space-y-2">
                  {calls.map((call) => (
                    <li key={call.id} className="flex items-center justify-between gap-2">
                      {dateAndTime(call.starts_at)}
                      <Badge tone={call.status === "confirmed" ? "good" : "neutral"}>
                        {callName[call.status]}
                      </Badge>
                    </li>
                  ))}
                </ul>
              )}
              {hasCall ? null : slots.length === 0 ? (
                <Empty>{buddyName} has no free times right now. Send a question instead.</Empty>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {slots.map((slot) => (
                    <Button
                      key={slot.id}
                      look="secondary"
                      disabled={change.isPending}
                      onClick={() =>
                        change.save({
                          path: "/me/buddy/calls",
                          body: { slot_id: slot.id },
                          success: `Call requested. ${buddyName} will confirm it.`,
                        })
                      }
                    >
                      {dateAndTime(slot.starts_at)}
                    </Button>
                  ))}
                </div>
              )}
            </Card>
          </div>
        );
      }}
    </Loaded>
  );
}

export function SupportView() {
  return (
    <Loaded query={useSupport()}>
      {(support) => (
        <div className="space-y-5">
          <h1 className="text-2xl font-bold">Support & buddy</h1>
          <div className="grid gap-5 sm:grid-cols-2">
            <Person label="Your manager" person={support.manager} />
            {support.buddy ? (
              <Person label="Your buddy" person={support.buddy} />
            ) : (
              <Card>
                <p className="text-sm text-muted">Your buddy</p>
                <p>You do not have a buddy yet. Your manager will choose one for you.</p>
              </Card>
            )}
          </div>
          <Card title="From your manager and HR">
            <FromYourTeam support={support} />
          </Card>
          {support.buddy && <BuddySection buddyName={firstName(support.buddy.full_name)} />}
          {support.feedback.length > 0 && (
            <Card title="Feedback for you">
              <ul className="divide-y divide-line">
                {support.feedback.map((item) => (
                  <li key={item.id} className="py-3">
                    <p>{item.body}</p>
                    <p className="text-sm text-muted">
                      {item.author_name}, {dayOf(item.created_at)}
                      {item.rating && ` · ${item.rating} out of 5`}
                    </p>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      )}
    </Loaded>
  );
}

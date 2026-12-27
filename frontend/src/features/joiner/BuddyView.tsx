import { useState } from "react";

import { useBuddyThread, useChange, useSupport } from "../../api/hooks";
import { callName, dateAndTime, firstName } from "../../components/format";
import { Badge, Button, Card, Empty, Loaded, inputStyle } from "../../components/ui";
import { PersonHeader } from "./PersonHeader";
import { NewBadge, useDraft, useSeen } from "./news";

function BuddySection({ buddyName, fresh }: { buddyName: string; fresh: ReadonlySet<string> }) {
  const change = useChange();
  const [question, setQuestion] = useState(useDraft());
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
                    <p className="font-medium break-words">
                      {item.question} {fresh.has(item.id) && <NewBadge />}
                    </p>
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

/** A friendly colleague to ask anything. */
export function BuddyView() {
  const fresh = useSeen("buddy");
  return (
    <Loaded query={useSupport()}>
      {({ buddy }) => (
        <div className="space-y-5">
          {buddy ? (
            <>
              <PersonHeader title="My buddy" person={buddy} />
              <p className="text-muted">
                Your buddy is a colleague who helps you settle in. No question is too small.
              </p>
              <BuddySection buddyName={firstName(buddy.full_name)} fresh={fresh} />
            </>
          ) : (
            <>
              <h1 className="text-2xl font-bold">My buddy</h1>
              <Empty>You do not have a buddy yet. Your manager will choose one for you.</Empty>
            </>
          )}
        </div>
      )}
    </Loaded>
  );
}

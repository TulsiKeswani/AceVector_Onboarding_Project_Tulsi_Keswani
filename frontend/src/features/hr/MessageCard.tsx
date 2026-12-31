import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../../api/client";
import { useChange } from "../../api/hooks";
import type { EscalationDraft, MessageCard as Message, MessagePart } from "../../api/types";
import { AiNote } from "../../components/AiNote";
import { useToast } from "../../components/Toast";
import { Avatar, Badge, Button, Card, Field, inputStyle } from "../../components/ui";
import { CloseForm } from "./EscalationItem";

const keyOf = (part: MessagePart) => part.item_ids.join();

function EditPart({ part, label, value, onChange }: {
  part: MessagePart;
  label: string;
  value: string;
  onChange: (text: string) => void;
}) {
  const toast = useToast();
  const draft = useMutation({
    mutationFn: () =>
      api.post<EscalationDraft>(
        `/hr/joiners/${part.assignment_id}/escalation-draft?send_to=${part.send_to}`,
      ),
    onSuccess: (found) => {
      onChange(found.message);
      toast(
        found.degraded
          ? "AI is not available, so this is a basic draft"
          : "AI wrote a new draft",
      );
    },
    onError: (error) => toast(error.message, "error"),
  });
  return (
    <div className="space-y-2">
      <Field label={label}>
        <textarea
          rows={4}
          maxLength={2000}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          className={inputStyle}
        />
      </Field>
      {part.can_use_ai && (
        <>
          <AiNote basic={draft.data?.degraded} />
          <Button look="secondary" busy={draft.isPending} onClick={() => draft.mutate()}>
            Write with AI
          </Button>
        </>
      )}
    </div>
  );
}

/** Everything one person has to act on. HR reads it, changes it if needed, and sends it once. */
export function MessageCard({ card, showName = true }: {
  card: Message;
  /** Not needed on the page of the person it is about. */
  showName?: boolean;
}) {
  const change = useChange();
  const [editing, setEditing] = useState(false);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [closing, setClosing] = useState<string | null>(null);
  const { receiver_name: receiver, parts } = card;
  const textOf = (part: MessagePart) => edits[keyOf(part)] ?? part.message;
  const several = parts.length > 1;

  const closeForm = (part: MessagePart) => (
    <CloseForm
      dismiss
      path="/hr/messages/dismiss"
      body={(note) => ({ item_ids: part.item_ids, note })}
      onDone={() => setClosing(null)}
    />
  );
  return (
    <Card>
      <article aria-label={`Message to ${receiver}`} className="space-y-4">
        <div className="flex items-center gap-3">
          <Avatar name={receiver} />
          <h3 className="min-w-0 flex-1 font-semibold break-words">{receiver}</h3>
          {card.urgent && <Badge tone="bad">Urgent</Badge>}
        </div>
        {parts.map((part) => {
          const about = part.send_to !== "joiner";
          return (
            <div key={keyOf(part)} className="space-y-2">
              {((about && showName) || several) && (
                <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                  <p className="text-muted">
                    About{" "}
                    <Link
                      to={`/hr/candidates/${part.assignment_id}`}
                      className="font-medium text-brand underline"
                    >
                      {part.joiner_name}
                    </Link>
                    , {part.department}
                  </p>
                  {several && closing !== keyOf(part) && (
                    <button
                      type="button"
                      aria-label={`Dismiss the part about ${part.joiner_name}`}
                      onClick={() => setClosing(keyOf(part))}
                      className="font-semibold text-muted hover:text-ink hover:underline"
                    >
                      Dismiss
                    </button>
                  )}
                </div>
              )}
              {editing ? (
                <EditPart
                  part={part}
                  label={about ? `Message about ${part.joiner_name}` : `Message to ${receiver}`}
                  value={textOf(part)}
                  onChange={(text) => setEdits((now) => ({ ...now, [keyOf(part)]: text }))}
                />
              ) : (
                <p className="rounded-lg bg-canvas px-4 py-3 break-words whitespace-pre-line">
                  {textOf(part)}
                </p>
              )}
              {several && closing === keyOf(part) && closeForm(part)}
            </div>
          );
        })}
        {!card.receiver_id && (
          <p className="text-sm text-muted">
            Nobody has this part any more, so it can only be dismissed.
          </p>
        )}
        {!several && closing ? (
          closeForm(parts[0]!)
        ) : (
          <div className="flex flex-wrap gap-2">
            {card.receiver_id && (
              <>
                <Button
                  busy={change.isPending}
                  disabled={parts.some((part) => !textOf(part).trim())}
                  aria-label={`Approve and send to ${receiver}`}
                  onClick={() =>
                    change.save({
                      path: "/hr/messages/send",
                      body: {
                        receiver_id: card.receiver_id,
                        parts: parts.map((part) => ({
                          item_ids: part.item_ids,
                          message: textOf(part),
                        })),
                      },
                      success: `Sent to ${receiver}`,
                    })
                  }
                >
                  Approve and send
                </Button>
                <Button
                  look="secondary"
                  aria-label={`${editing ? "Finish editing" : "Edit"} the message to ${receiver}`}
                  onClick={() => setEditing(!editing)}
                >
                  {editing ? "Done" : "Edit"}
                </Button>
              </>
            )}
            {!several && (
              <Button
                look="quiet"
                aria-label={`Dismiss the message to ${receiver}`}
                onClick={() => setClosing(keyOf(parts[0]!))}
              >
                Dismiss
              </Button>
            )}
          </div>
        )}
      </article>
    </Card>
  );
}

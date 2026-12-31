import { useMutation } from "@tanstack/react-query";
import { CalendarClock, Lock } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../../api/client";
import { useChange, useMe } from "../../api/hooks";
import type { Escalation, EscalationDraft } from "../../api/types";
import { dateAndTime, firstName } from "../../components/format";
import { AiNote } from "../../components/AiNote";
import { useToast } from "../../components/Toast";
import { Avatar, Badge, Button, Card, Field, inputStyle } from "../../components/ui";
import { ConfidentialAnswerButton, PrivateMessageButton } from "./ConfidentialAnswer";
import { ScheduleCall } from "./HrCall";

type Step = "edit" | "dismiss" | "resolve" | null;

/** Closing an item always needs a short reason, which is kept on record. */
export function CloseForm({ path, body, dismiss = false, onDone }: {
  path: string;
  body: (note: string) => unknown;
  /** Closed without doing anything, instead of marked as solved. */
  dismiss?: boolean;
  onDone: () => void;
}) {
  const change = useChange();
  const [note, setNote] = useState("");
  return (
    <form
      className="space-y-3 rounded-lg bg-canvas p-3"
      onSubmit={(event) => {
        event.preventDefault();
        change.save(
          {
            path,
            body: body(note),
            success: dismiss ? "Dismissed" : "Marked as resolved",
          },
          onDone,
        );
      }}
    >
      <Field
        label={dismiss ? "Why is no action needed?" : "What was done?"}
        hint="Only HR can see this. It is kept on record."
      >
        <textarea
          rows={2}
          required
          maxLength={2000}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          className={inputStyle}
        />
      </Field>
      <div className="flex gap-2">
        <Button type="submit" busy={change.isPending} disabled={!note.trim()}>
          {dismiss ? "Dismiss" : "Mark as resolved"}
        </Button>
        <Button look="quiet" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function EditForm({ item, onDone }: { item: Escalation; onDone: () => void }) {
  const change = useChange();
  const toast = useToast();
  const [message, setMessage] = useState(item.message);
  // AI may only word work that is late. It never sees check-ins.
  const canUseAi = !item.confidential && item.kind !== "low_check_in" && item.tasks.length > 0;
  const draft = useMutation({
    mutationFn: () =>
      api.post<EscalationDraft>(`/hr/joiners/${item.assignment_id}/escalation-draft?send_to=${item.send_to}`),
    onSuccess: (found) => {
      setMessage(found.message);
      toast(
        found.degraded
          ? "AI is not available, so this is a basic draft"
          : "AI wrote a new draft",
      );
    },
    onError: (error) => toast(error.message, "error"),
  });
  return (
    <form
      className="space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        change.save(
          { path: `/hr/escalations/${item.id}/message`, body: { message }, success: "Draft saved" },
          onDone,
        );
      }}
    >
      <Field label={`Message to ${receiver(item)}`}>
        <textarea
          rows={5}
          required
          maxLength={2000}
          value={message}
          onChange={(event) => setMessage(event.target.value)}
          className={inputStyle}
        />
      </Field>
      {canUseAi && <AiNote basic={draft.data?.degraded} />}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" busy={change.isPending} disabled={!message.trim()}>
          Save draft
        </Button>
        {canUseAi && (
          <Button look="secondary" busy={draft.isPending} onClick={() => draft.mutate()}>
            Write with AI
          </Button>
        )}
        <Button look="quiet" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

const receiver = (item: Escalation) => item.send_to_name;

/** Whose name the message carries: whoever sent it, or until then whoever is about to. */
function route(item: Escalation, me: string | undefined) {
  if (item.sent_at) return `Sent from ${item.sent_by ?? "HR"} (HR) to ${receiver(item)}`;
  if (item.status !== "pending") return `Not sent. Draft to ${receiver(item)}`;
  return `From ${me ? `${me} (HR)` : "HR"} to ${receiver(item)}`;
}

const writtenBy: Record<string, string> = {
  hr: "Edited by HR",
  fallback: "Prepared by rules from live data",
};

export function EscalationItem({ item, showName = true }: { item: Escalation; showName?: boolean }) {
  const change = useChange();
  const [step, setStep] = useState<Step>(null);
  const me = useMe().data;
  const done = () => setStep(null);
  const open = item.status === "pending" || item.status === "sent";
  const call = { assignmentId: item.assignment_id, name: item.joiner_name, call: item.call };
  return (
    <Card className={item.confidential ? "border-2 border-bad!" : ""}>
      {item.confidential && (
        <p className="-mt-1 mb-3 flex items-center gap-2 rounded-lg bg-bad-soft px-3 py-2 text-sm font-bold text-bad">
          <Lock size={16} aria-hidden /> CONFIDENTIAL — DO NOT NOTIFY MANAGER
        </p>
      )}
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 flex-1 items-start gap-3">
          {showName && <Avatar name={item.joiner_name} />}
          <div className="min-w-0">
            <h3 className="font-semibold">{item.reason}</h3>
            <p className="text-sm text-muted">
              {showName && (
                <>
                  <Link
                    to={`/hr/candidates/${item.assignment_id}`}
                    className="font-medium text-brand underline"
                  >
                    {item.joiner_name}
                  </Link>
                  {`, ${item.department} · `}
                </>
              )}
              Hiring manager: {item.manager_name}
            </p>
          </div>
        </div>
        <Badge tone={item.severity === "high" ? "bad" : "warn"}>
          {item.severity === "high" ? "High" : "Medium"}
        </Badge>
      </div>
      {item.tasks.length > 0 && (
        <p className="mt-2 text-sm">
          <span className="font-medium">Late:</span> {item.tasks.join(", ")}
        </p>
      )}

      <div className="mt-3 space-y-3">
        {item.kind === "joiner_message" && (
          <PrivateMessageButton
            itemId={item.id}
            assignmentId={item.assignment_id}
            name={firstName(item.joiner_name)}
          />
        )}
        {step === "edit" ? (
          <EditForm item={item} onDone={done} />
        ) : (
          <div className="rounded-lg bg-canvas px-4 py-3">
            <p className="mb-1 text-sm font-semibold">
              {route(item, me?.full_name)}
              {item.confidential && ", privately"}
            </p>
            <p className="break-words whitespace-pre-line">{item.message}</p>
            <p className="mt-1 text-sm text-muted">
              {item.kind === "joiner_message" && item.source === "fallback"
                ? "Suggested reply"
                : (writtenBy[item.source] ?? "Written by AI")} · {dateAndTime(item.updated_at)}
            </p>
          </div>
        )}
        {(item.resolution || item.decided_by) && (
          <p className="text-sm">
            {item.resolution}
            <span className="text-muted">
              {item.resolution && " · "}
              {item.decided_by ?? "System"}
              {item.decided_at && `, ${dateAndTime(item.decided_at)}`}
            </span>
          </p>
        )}
        {open && showName && item.call && (
          <p className="flex flex-wrap items-center gap-x-2">
            <CalendarClock size={18} aria-hidden className="shrink-0 text-brand" />
            Call planned for {dateAndTime(item.call.starts_at)}
            <Link
              to={`/hr/candidates/${item.assignment_id}`}
              aria-label={`Open the call with ${firstName(item.joiner_name)}`}
              className="font-medium text-brand underline"
            >
              Open
            </Link>
          </p>
        )}
        {step === "dismiss" || step === "resolve" ? (
          <CloseForm
            path={`/hr/escalations/${item.id}/${step}`}
            body={(note) => ({ note })}
            dismiss={step === "dismiss"}
            onDone={done}
          />
        ) : (
          step === null && (
            <div className="flex flex-wrap items-start gap-2">
              {item.status === "pending" && (
                <>
                  <Button
                    busy={change.isPending}
                    aria-label={`${item.kind === "joiner_message" ? "Send reply" : "Approve and send"} to ${receiver(item)}`}
                    onClick={() =>
                      change.save({
                        path: `/hr/escalations/${item.id}/approve`,
                        body: { message: item.message },
                        success: `Sent to ${receiver(item)}`,
                      })
                    }
                  >
                    {item.kind === "joiner_message" ? "Send reply" : "Approve and send"}
                  </Button>
                  <Button look="secondary" onClick={() => setStep("edit")}>
                    {item.kind === "joiner_message" ? "Edit reply" : "Edit draft"}
                  </Button>
                  <Button look="quiet" onClick={() => setStep("dismiss")}>
                    Dismiss
                  </Button>
                </>
              )}
              {item.status === "sent" && (
                <Button onClick={() => setStep("resolve")}>Mark as resolved</Button>
              )}
              {open && showName && <ScheduleCall {...call} />}
              {item.confidential && item.survey_id && (
                <ConfidentialAnswerButton
                  assignmentId={item.assignment_id}
                  surveyId={item.survey_id}
                  name={firstName(item.joiner_name)}
                />
              )}
            </div>
          )
        )}
      </div>
    </Card>
  );
}

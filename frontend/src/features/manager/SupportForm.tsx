import { useMutation } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import { useEffect, useState } from "react";

import { api } from "../../api/client";
import { useChange } from "../../api/hooks";
import type { Intervention, SupportDraft } from "../../api/types";
import { firstName, supportName, timeOf } from "../../components/format";
import { SourceNote } from "../../components/SourceNote";
import { Button, inputStyle } from "../../components/ui";

type SupportType = Intervention["type"];

/** The manager decides what to send. A draft only fills in the form. */
export function SupportForm({ assignmentId, fullName, draftNow, onDone }: {
  assignmentId: string;
  fullName: string;
  /** Asks for a draft when the form opens. */
  draftNow?: boolean;
  onDone: () => void;
}) {
  const change = useChange();
  const [type, setType] = useState<SupportType>("one_on_one");
  const [message, setMessage] = useState("");
  const [link, setLink] = useState("");
  const [time, setTime] = useState("");
  const base = `/manager/joiners/${assignmentId}`;
  const name = firstName(fullName);
  const { mutate, ...suggest } = useMutation({
    mutationFn: () => api.post<SupportDraft>(`${base}/suggest-support`),
    onSuccess: (draft) => {
      setType(draft.type);
      // Never write over something the manager has already typed.
      setMessage((typed) => (typed.trim() && draftNow ? typed : draft.message));
    },
  });
  useEffect(() => {
    if (draftNow) mutate();
  }, [draftNow, mutate]);

  return (
    <form
      className="space-y-4 rounded-xl bg-canvas p-4"
      onSubmit={(event) => {
        event.preventDefault();
        const body = {
          type,
          message,
          resource_url: link || null,
          scheduled_at: type === "one_on_one" && time ? new Date(time).toISOString() : null,
        };
        change.save({ path: `${base}/support`, body, success: `Sent to ${name}` }, onDone);
      }}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">Your message to {name}</h3>
        <Button look="secondary" busy={suggest.isPending} onClick={() => mutate()}>
          <Sparkles size={16} aria-hidden /> {suggest.data ? "Draft again" : "Draft a message"}
        </Button>
      </div>
      {suggest.isError && (
        <p role="alert" className="text-sm text-bad">
          {suggest.error.message}
        </p>
      )}
      <label className="block">
        <span className="sr-only">Message</span>
        <textarea
          rows={4}
          required
          placeholder={suggest.isPending ? "Drafting a message…" : undefined}
          maxLength={2000}
          value={message}
          onChange={(event) => setMessage(event.target.value)}
          className={inputStyle}
        />
      </label>
      {suggest.data && (
        <SourceNote
          degraded={suggest.data.degraded}
          from={`${name}'s records at ${timeOf(suggest.data.generated_at)}`}
        />
      )}
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,13rem),1fr))] items-start gap-4">
        <label className="block">
          <span className="mb-1 block text-sm font-medium">What will help?</span>
          <select
            value={type}
            onChange={(event) => setType(event.target.value as SupportType)}
            className={inputStyle}
          >
            {Object.entries(supportName).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          {type === "escalation" && (
            <span className="mt-1 block text-sm text-muted">HR gets this message too.</span>
          )}
        </label>
        {type === "one_on_one" && (
          <label className="block">
            <span className="mb-1 block text-sm font-medium">When? (optional)</span>
            <input
              type="datetime-local"
              value={time}
              onChange={(event) => setTime(event.target.value)}
              className={inputStyle}
            />
          </label>
        )}
        <label className="block">
          <span className="mb-1 block text-sm font-medium">
            Link {type === "resource" ? "" : "(optional)"}
          </span>
          <input
            type="url"
            required={type === "resource"}
            placeholder="https://"
            maxLength={2048}
            value={link}
            onChange={(event) => setLink(event.target.value)}
            className={inputStyle}
          />
        </label>
      </div>
      <div className="flex gap-2">
        <Button type="submit" busy={change.isPending} disabled={!message.trim()}>
          Send to {name}
        </Button>
        <Button look="quiet" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

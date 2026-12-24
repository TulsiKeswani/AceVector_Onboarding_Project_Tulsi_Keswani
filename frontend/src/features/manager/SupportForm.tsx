import { useMutation } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import { useState } from "react";

import { api } from "../../api/client";
import { useChange } from "../../api/hooks";
import type { Intervention, JoinerDetail, SupportDraft } from "../../api/types";
import { firstName, supportName } from "../../components/format";
import { SourceNote } from "../../components/SourceNote";
import { Button, inputStyle } from "../../components/ui";

type SupportType = Intervention["type"];

export function SupportForm({ joiner, onDone }: { joiner: JoinerDetail; onDone: () => void }) {
  const change = useChange();
  const [type, setType] = useState<SupportType>("one_on_one");
  const [message, setMessage] = useState("");
  const [link, setLink] = useState("");
  const [time, setTime] = useState("");
  const base = `/manager/joiners/${joiner.assignment_id}`;
  const name = firstName(joiner.full_name);
  const suggest = useMutation({
    mutationFn: () => api.post<SupportDraft>(`${base}/suggest-support`),
    onSuccess: (draft) => {
      setType(draft.type);
      setMessage(draft.message);
    },
  });

  return (
    <form
      className="space-y-4 rounded-xl border-2 border-brand p-4"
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
        <h3 className="font-semibold">Offer support to {name}</h3>
        <Button look="secondary" busy={suggest.isPending} onClick={() => suggest.mutate()}>
          <Sparkles size={16} aria-hidden /> Suggest a message
        </Button>
      </div>
      {suggest.isError && (
        <p role="alert" className="text-sm text-bad">
          {suggest.error.message}
        </p>
      )}
      {suggest.data && (
        <div className="rounded-lg bg-brand-soft p-3 text-sm">
          <p>{suggest.data.reason}</p>
          <SourceNote degraded={suggest.data.degraded} from="this joiner's records" />
        </div>
      )}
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
      <label className="block">
        <span className="mb-1 block text-sm font-medium">Message</span>
        <textarea
          rows={4}
          required
          maxLength={2000}
          value={message}
          onChange={(event) => setMessage(event.target.value)}
          className={inputStyle}
        />
        <span className="mt-1 block text-sm text-muted">{name} will see this message.</span>
      </label>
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

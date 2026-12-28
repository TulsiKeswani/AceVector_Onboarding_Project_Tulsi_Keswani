import { useState } from "react";

import { useChange } from "../../api/hooks";
import { Button, Field, inputStyle } from "../../components/ui";

/** Closing always says why, so nobody is quietly forgotten. */
export function CloseAlert({ alertId }: { alertId: string }) {
  const change = useChange();
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  if (!open) {
    return (
      <Button look="quiet" onClick={() => setOpen(true)}>
        Close alert
      </Button>
    );
  }
  return (
    <form
      className="w-full space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        const path = `/manager/alerts/${alertId}/resolve`;
        change.save({ path, body: { note }, success: "Alert closed" });
      }}
    >
      <Field label="What was done, or why is it not needed?">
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
          Close alert
        </Button>
        <Button look="quiet" onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

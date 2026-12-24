import { useState } from "react";

import { useChange } from "../../api/hooks";
import { firstName } from "../../components/format";
import { Button, Field, inputStyle } from "../../components/ui";

/** Reviews and sends a note to a manager, with the option to show it to the joiner. */
export function NoteForm({ managerId, managerName, joiner, draft = "", onDone }: {
  managerId: string;
  managerName: string;
  joiner?: { assignmentId: string; name: string };
  draft?: string;
  onDone: () => void;
}) {
  const change = useChange();
  const [body, setBody] = useState(draft);
  const [shared, setShared] = useState(false);
  return (
    <form
      className="space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        const note = {
          manager_id: managerId,
          assignment_id: joiner?.assignmentId ?? null,
          body,
          shared_with_joiner: shared,
        };
        change.save({ path: "/hr/notes", body: note, success: `Note sent to ${managerName}` }, onDone);
      }}
    >
      <Field label={`Note to ${managerName}`}>
        <textarea
          rows={4}
          required
          maxLength={2000}
          value={body}
          onChange={(event) => setBody(event.target.value)}
          className={inputStyle}
        />
      </Field>
      {joiner && (
        <label className="flex items-start gap-2">
          <input
            type="checkbox"
            checked={shared}
            onChange={(event) => setShared(event.target.checked)}
            className="mt-1 size-4"
          />
          <span>
            Also show this note to {firstName(joiner.name)}
            <span className="block text-sm text-muted">Leave this off to keep it between you and the manager.</span>
          </span>
        </label>
      )}
      <div className="flex gap-2">
        <Button type="submit" busy={change.isPending} disabled={!body.trim()}>
          Send note
        </Button>
        <Button look="quiet" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

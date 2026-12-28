import { useState } from "react";

import { useChange } from "../../api/hooks";
import type { Template } from "../../api/types";
import { dayOf } from "../../components/format";
import { Button, Card, Drawer, Field, inputStyle } from "../../components/ui";
import { TemplateRole } from "./TemplateRole";
import { WriterPicker } from "./WriterPicker";

function HandOver({ template, onClose }: { template: Template; onClose: () => void }) {
  const change = useChange();
  const [manager, setManager] = useState<{ id: string; name: string } | null>(null);
  const [note, setNote] = useState("");
  return (
    <Drawer title="Ask a manager" onClose={onClose}>
      <p className="text-muted">
        They can add and change steps for {template.designation}. They send it back to you, and only
        you can publish it.
      </p>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          change.save(
            {
              path: `/hr/templates/${template.key}/hand-over`,
              body: { manager_id: manager!.id, note: note.trim() || null },
              success: `Draft sent to ${manager!.name}`,
            },
            onClose,
          );
        }}
      >
        <WriterPicker
          departmentId={template.department_id!}
          role={template.designation}
          templateKey={template.key}
          value={manager?.id ?? ""}
          onChange={setManager}
        />
        <Field label="Message to them (optional)">
          <textarea
            rows={3}
            maxLength={500}
            className={inputStyle}
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
        </Field>
        <Button type="submit" busy={change.isPending} disabled={!manager}>
          Send draft
        </Button>
      </form>
    </Drawer>
  );
}

const questions = {
  publish: {
    ask: "Publish this plan? You can then choose this role when you add a candidate. After that, steps can be changed but not removed.",
    yes: "Yes, publish",
  },
  discard: {
    ask: "Discard this draft? Every step in it is deleted, and this cannot be undone.",
    yes: "Yes, discard",
  },
};

/** Where a draft stands, and what HR can do with it now. */
export function DraftPanel({ template }: { template: Template }) {
  const change = useChange();
  const [asking, setAsking] = useState<keyof typeof questions | null>(null);
  const [open, setOpen] = useState<"role" | "manager" | null>(null);
  const { status, manager_name: manager, designation } = template;
  const path = `/hr/templates/${template.key}`;
  const close = () => setOpen(null);
  const refusal = template.declines[0];

  return (
    <Card>
      <p className="font-semibold">
        {status === "draft" && "This is a draft. Nobody can be given it until you publish it."}
        {status === "with_manager" && `${manager} is writing the steps.`}
        {status === "declined" &&
          (refusal
            ? `${refusal.manager_name} cannot write this plan. Ask someone else, or write it yourself.`
            : "Ask a manager, or write it yourself.")}
        {status === "returned" && `${manager} has finished. Check the steps, then publish.`}
      </p>
      {status === "with_manager" && (
        <p className="mt-1 text-muted">
          You can read it here. Take it back if you want to change it yourself.
        </p>
      )}
      {status === "declined" && refusal && (
        <blockquote className="mt-3 rounded-lg bg-canvas px-4 py-3 break-words">
          {refusal.note}
          <span className="mt-1 block text-sm text-muted">
            {refusal.manager_name}, {dayOf(refusal.created_at)}
          </span>
        </blockquote>
      )}
      {template.note && (
        <blockquote className="mt-3 rounded-lg bg-canvas px-4 py-3 break-words">
          {template.note}
          <span className="mt-1 block text-sm text-muted">
            {status === "returned" ? manager : `Your message to ${manager}`}
          </span>
        </blockquote>
      )}
      {asking ? (
        <div role="alertdialog" aria-label={questions[asking].yes} className="mt-4 space-y-3">
          <p>{questions[asking].ask}</p>
          <div className="flex flex-wrap gap-2">
            <Button
              busy={change.isPending}
              onClick={() =>
                change.save(
                  asking === "publish"
                    ? { path: `${path}/publish`, success: `${designation} is ready to use` }
                    : { method: "DELETE", path, success: "Draft discarded" },
                  () => setAsking(null),
                )
              }
            >
              {questions[asking].yes}
            </Button>
            <Button look="secondary" onClick={() => setAsking(null)}>
              Cancel
            </Button>
          </div>
        </div>
      ) : (
        <div className="mt-4 flex flex-wrap gap-2">
          {status === "with_manager" ? (
            <>
              <Button
                look="secondary"
                busy={change.isPending}
                onClick={() =>
                  change.save({ path: `${path}/take-back`, success: "You have the draft again" })
                }
              >
                Take it back
              </Button>
              <Button look="quiet" onClick={() => setOpen("manager")}>
                Ask someone else
              </Button>
            </>
          ) : (
            <>
              {status === "declined" && (
                <Button onClick={() => setOpen("manager")}>Ask someone else</Button>
              )}
              <Button
                look={status === "declined" ? "secondary" : "primary"}
                disabled={template.role_steps === 0}
                onClick={() => setAsking("publish")}
              >
                Publish
              </Button>
              {status !== "declined" && (
                <Button look="secondary" onClick={() => setOpen("manager")}>
                  {status === "returned" ? "Ask for changes" : "Ask a manager"}
                </Button>
              )}
              <Button look="quiet" onClick={() => setOpen("role")}>
                Edit role
              </Button>
              <Button look="quiet" onClick={() => setAsking("discard")}>
                Discard
              </Button>
            </>
          )}
        </div>
      )}
      {template.role_steps === 0 && status !== "with_manager" && !asking && (
        <p className="mt-3 text-sm text-muted">Add at least one step for this role to publish it.</p>
      )}
      {open === "manager" && <HandOver template={template} onClose={close} />}
      {open === "role" && <TemplateRole template={template} onSaved={close} onClose={close} />}
    </Card>
  );
}

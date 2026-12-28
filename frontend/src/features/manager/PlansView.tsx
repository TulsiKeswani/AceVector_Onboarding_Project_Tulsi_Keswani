import { useState } from "react";

import { useChange, useTemplate, useTemplates } from "../../api/hooks";
import type { Template, TemplateSummary } from "../../api/types";
import { Button, Card, Empty, Field, Loaded, inputStyle } from "../../components/ui";
import { PlanActions, PlanSteps } from "../templates/PlanEditor";
import { PlanList } from "../templates/PlanList";

const HOME = "/manager/templates";

const note = ({ status }: TemplateSummary) =>
  ({ with_manager: "Waiting for you", returned: "Sent to HR", published: "In use", draft: "With HR", declined: "With HR" })[
    status
  ];

function SendBack({ template }: { template: Template }) {
  const change = useChange();
  const [message, setMessage] = useState("");
  return (
    <Card title="Finished?">
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          change.save({
            path: `${HOME}/${template.key}/send-back`,
            body: { note: message.trim() || null },
            success: "Sent to HR",
          });
        }}
      >
        <Field label="Message to HR (optional)">
          <textarea
            rows={2}
            maxLength={500}
            className={inputStyle}
            value={message}
            onChange={(event) => setMessage(event.target.value)}
          />
        </Field>
        <Button type="submit" busy={change.isPending} disabled={template.role_steps === 0}>
          Send to HR
        </Button>
        <p className="text-sm text-muted">
          {template.role_steps === 0
            ? "Add at least one step for this role first."
            : "HR checks the plan and publishes it. You cannot change it after you send it."}
        </p>
      </form>
    </Card>
  );
}

function CannotWrite({ template }: { template: Template }) {
  const change = useChange();
  const [open, setOpen] = useState(false);
  const [why, setWhy] = useState("");
  if (!open) {
    return (
      <Button look="quiet" onClick={() => setOpen(true)}>
        I cannot write this plan
      </Button>
    );
  }
  return (
    <Card title="Tell HR you cannot write this">
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          change.save({
            path: `${HOME}/${template.key}/decline`,
            body: { note: why.trim() },
            success: "HR has been told and will ask someone else",
          });
        }}
      >
        <Field
          label="Why not?"
          hint="Only HR reads this. You can also name someone who could write it."
        >
          <textarea
            rows={3}
            required
            maxLength={500}
            className={inputStyle}
            value={why}
            onChange={(event) => setWhy(event.target.value)}
          />
        </Field>
        <p className="text-sm text-muted">
          The plan leaves your list. Any steps you added are kept for the next person.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" busy={change.isPending} disabled={!why.trim()}>
            Send to HR
          </Button>
          <Button look="quiet" onClick={() => setOpen(false)}>
            Cancel
          </Button>
        </div>
      </form>
    </Card>
  );
}

function Plan({ templateKey }: { templateKey: string }) {
  return (
    <Loaded query={useTemplate(templateKey, HOME)}>
      {(template) => (
        <div className="min-w-0 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0">
              <h2 className="text-lg font-semibold break-words">{template.designation}</h2>
              <p className="text-sm text-muted">
                {template.department_name && `${template.department_name} · `}
                {template.steps} steps
              </p>
            </div>
            <PlanActions home={HOME} template={template} />
          </div>
          {template.brief && <p className="break-words text-muted">{template.brief}</p>}
          {template.can_edit && template.note && (
            <blockquote className="rounded-lg bg-brand-soft px-4 py-3 break-words">
              {template.note}
              <span className="mt-1 block text-sm text-muted">From HR</span>
            </blockquote>
          )}
          {!template.can_edit && (
            <p className="rounded-lg bg-brand-soft px-4 py-3">
              {template.status === "published"
                ? "HR has published this plan. Thank you for writing it."
                : "You sent this to HR. They will check it and publish it."}
            </p>
          )}
          {template.can_edit && <CannotWrite template={template} />}
          <PlanSteps home={HOME} template={template} />
          {template.can_edit && <SendBack template={template} />}
        </div>
      )}
    </Loaded>
  );
}

/** Plans for new roles that HR asked this manager to write. */
export function PlansView() {
  const [picked, setPicked] = useState("");
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Role plans</h1>
        <p className="text-muted">
          HR asked you to write the onboarding steps for these new roles, because you know the work.
        </p>
      </div>
      <Loaded query={useTemplates(HOME)}>
        {(templates) => {
          const plans = [...templates].sort(
            (a, b) => Number(b.status === "with_manager") - Number(a.status === "with_manager"),
          );
          const current = plans.find((t) => t.key === picked) ?? plans[0];
          return current ? (
            <div className="grid items-start gap-5 md:grid-cols-[14rem_minmax(0,1fr)]">
              <PlanList
                plans={plans}
                current={current}
                note={note}
                onPick={(plan) => setPicked(plan.key)}
              />
              <Plan key={current.key} templateKey={current.key} />
            </div>
          ) : (
            <Empty>HR has not asked you to write a plan.</Empty>
          );
        }}
      </Loaded>
    </div>
  );
}

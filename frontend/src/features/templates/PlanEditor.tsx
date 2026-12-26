import { Pencil, Plus, Sparkles, Trash2 } from "lucide-react";
import { useState } from "react";

import { type TemplateHome, useChange } from "../../api/hooks";
import type { Party, Template, TemplateTask } from "../../api/types";
import { byMilestone, partName, planDay } from "../../components/format";
import { Badge, Button, Card, Empty } from "../../components/ui";
import { IdeasDrawer } from "./Ideas";
import { StepForm } from "./StepForm";

const names = (list: Party[]) => list.map((p) => partName[p]).join(", ") || "Nobody";

function Step({ step, onEdit, onRemove, busy }: {
  step: TemplateTask;
  onEdit: () => void;
  onRemove: () => void;
  busy: boolean;
}) {
  const people: [string, string][] = [
    ["Responsible", partName[step.responsible]],
    ["Accountable", partName[step.accountable]],
    ["Consulted", names(step.consulted)],
    ["Informed", names(step.informed)],
  ];
  return (
    <li className="py-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="flex flex-wrap items-center gap-2 font-medium">
            {step.title}
            {step.is_compliance && <Badge tone="brand">Mandatory</Badge>}
          </p>
          <p className="text-sm text-muted">
            {planDay(step.due_day)} · {step.summary}
          </p>
          {step.steps.length > 0 && (
            <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm">
              {step.steps.map((part) => (
                <li key={part}>{part}</li>
              ))}
            </ol>
          )}
          {step.needs_session && (
            <p className="text-sm">{partName[step.accountable]} sets a time for this session.</p>
          )}
          {step.needs_link && <p className="text-sm">The manager adds a link for this step.</p>}
          {step.guide && <p className="text-sm">Guide: {step.guide}</p>}
        </div>
        <div className="flex shrink-0">
          {step.can_edit && (
            <Button look="quiet" aria-label={`Edit ${step.title}`} onClick={onEdit}>
              <Pencil size={16} aria-hidden /> <span className="hidden sm:inline">Edit</span>
            </Button>
          )}
          {step.can_remove && (
            <Button
              look="quiet"
              aria-label={`Remove ${step.title}`}
              disabled={busy}
              onClick={onRemove}
            >
              <Trash2 size={16} aria-hidden />
            </Button>
          )}
        </div>
      </div>
      <dl className="mt-2 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
        {people.map(([part, who]) => (
          <div key={part}>
            <dt className="text-muted">{part}</dt>
            <dd className="font-medium">{who}</dd>
          </div>
        ))}
      </dl>
    </li>
  );
}

/** Ways to add to a plan. Shown only to the person who may change it now. */
export function PlanActions({ home, template }: { home: TemplateHome; template: Template }) {
  const [open, setOpen] = useState<"ideas" | "step" | null>(null);
  if (!template.can_edit) return null;
  const close = () => setOpen(null);
  return (
    <div className="flex flex-wrap gap-2">
      <Button look="secondary" onClick={() => setOpen("step")}>
        <Plus size={16} aria-hidden /> Add step
      </Button>
      <Button onClick={() => setOpen("ideas")}>
        <Sparkles size={16} aria-hidden /> Suggest steps
      </Button>
      {open === "ideas" && <IdeasDrawer home={home} template={template} onClose={close} />}
      {open === "step" && (
        <StepForm home={home} template={template} step={null} onClose={close} />
      )}
    </div>
  );
}

/** Every step of a plan. In a draft, the role's own steps come before the company's. */
export function PlanSteps({ home, template }: { home: TemplateHome; template: Template }) {
  const change = useChange();
  const [editing, setEditing] = useState<TemplateTask | null>(null);
  const rows = (steps: TemplateTask[]) => (
    <ul className="-my-3 divide-y divide-line">
      {steps.map((step) => (
        <Step
          key={step.id}
          step={step}
          busy={change.isPending}
          onEdit={() => setEditing(step)}
          onRemove={() =>
            change.save({
              method: "DELETE",
              path: `${home}/${template.key}/tasks/${step.id}`,
              success: `“${step.title}” removed`,
            })
          }
        />
      ))}
    </ul>
  );
  const shared = template.tasks.filter((t) => !t.for_role);
  return (
    <>
      {template.status === "published" ? (
        byMilestone(template.tasks).map(({ title, steps }) => (
          <Card key={title} title={title}>
            {rows(steps)}
          </Card>
        ))
      ) : (
        <>
          <Card title="Steps for this role">
            {template.role_steps === 0 ? (
              <Empty>
                Nothing here yet.
                {template.can_edit && " Use “Suggest steps” to start from ideas, or add your own."}
              </Empty>
            ) : (
              rows(template.tasks.filter((t) => t.for_role))
            )}
          </Card>
          {shared.length > 0 && (
            <details className="rounded-xl border border-line bg-white p-5">
              <summary className="cursor-pointer">
                <span className="text-lg font-semibold">
                  Steps every new joiner gets ({shared.length})
                </span>
                <span className="mt-1 block text-sm text-muted">
                  Already included, such as documents, laptop, mandatory training and check-ins.
                </span>
              </summary>
              <div className="mt-6">{rows(shared)}</div>
            </details>
          )}
        </>
      )}
      {editing && (
        <StepForm
          home={home}
          template={template}
          step={editing}
          onClose={() => setEditing(null)}
        />
      )}
    </>
  );
}

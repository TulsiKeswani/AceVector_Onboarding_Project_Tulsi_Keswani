import { Pencil, Plus } from "lucide-react";
import { useState } from "react";

import { useChange, useTemplate, useTemplates } from "../../api/hooks";
import type { Party, Template, TemplateTask } from "../../api/types";
import { ChartCard, Columns, Donut, countScale, ownerColor } from "../../components/charts";
import { byMilestone, partName } from "../../components/format";
import { Badge, Button, Card, Drawer, Field, Loaded, inputStyle } from "../../components/ui";
import { useFilters } from "./useFilters";

const parties = Object.keys(partName) as Party[];
const names = (list: Party[]) => list.map((p) => partName[p]).join(", ") || "Nobody";

type Part = "none" | "consulted" | "informed";

function StepForm({ template, step, onClose }: {
  template: Template;
  step: TemplateTask | null;
  onClose: () => void;
}) {
  const change = useChange();
  const [values, setValues] = useState({
    title: step?.title ?? "",
    summary: step?.summary ?? "",
    due_day: String(step?.due_day ?? ""),
    responsible: step?.responsible ?? ("joiner" as Party),
    accountable: step?.accountable ?? ("manager" as Party),
    is_compliance: step?.is_compliance ?? false,
    requires_review: step?.requires_review ?? false,
  });
  const [told, setTold] = useState<Partial<Record<Party, Part>>>(() =>
    Object.fromEntries([
      ...(step?.consulted ?? []).map((p) => [p, "consulted"]),
      ...(step?.informed ?? []).map((p) => [p, "informed"]),
    ]),
  );
  const others = parties.filter((p) => p !== values.responsible);
  const checkIn = step?.survey_checkpoint != null;
  const text = (name: "title" | "summary" | "due_day" | "responsible" | "accountable") => ({
    required: true,
    value: values[name],
    className: inputStyle,
    onChange: (event: { target: { value: string } }) =>
      setValues({ ...values, [name]: event.target.value }),
  });
  const tick = (name: "is_compliance" | "requires_review", label: string, help: string) => (
    <label className="flex items-start gap-2">
      <input
        type="checkbox"
        disabled={checkIn}
        checked={values[name]}
        onChange={(event) => setValues({ ...values, [name]: event.target.checked })}
        className="mt-1 size-4"
      />
      <span>
        {label}
        <span className="block text-sm text-muted">{help}</span>
      </span>
    </label>
  );
  return (
    <Drawer title={step ? "Edit step" : `Add a step for ${template.designation}`} onClose={onClose}>
      <p className="rounded-lg bg-brand-soft px-4 py-3">
        This changes the plan for people added from now on. Plans already running stay the same.
      </p>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          const base = `/hr/templates/${template.key}/tasks`;
          change.save(
            {
              path: step ? `${base}/${step.id}` : base,
              body: {
                ...values,
                due_day: Number(values.due_day),
                consulted: others.filter((p) => told[p] === "consulted"),
                informed: others.filter((p) => told[p] === "informed"),
              },
              success: step ? "Step saved for future joiners" : "Step added for future joiners",
            },
            onClose,
          );
        }}
      >
        <Field label="Title">
          <input minLength={2} maxLength={200} {...text("title")} />
        </Field>
        <Field label="Short guide" hint="The joiner reads this on the step.">
          <textarea rows={3} maxLength={500} {...text("summary")} />
        </Field>
        <Field label="Due day" hint="Day 1 is the start date. Use -5 for five days before it.">
          <input type="number" min={-60} max={90} step={1} {...text("due_day")} />
        </Field>
        <div className="grid grid-cols-2 gap-4">
          <Field label="Who does it?" hint="Responsible">
            <select disabled={checkIn} {...text("responsible")}>
              {parties.map((p) => (
                <option key={p} value={p}>
                  {partName[p]}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Who makes sure?" hint="Accountable">
            <select {...text("accountable")}>
              <option value="manager">{partName.manager}</option>
              <option value="hr">{partName.hr}</option>
            </select>
          </Field>
        </div>
        <fieldset>
          <legend className="mb-2 text-sm font-medium">Who else is involved?</legend>
          <div className="space-y-2">
            {others.map((p) => (
              <label key={p} className="flex items-center justify-between gap-3">
                {partName[p]}
                <select
                  value={told[p] ?? "none"}
                  onChange={(event) => setTold({ ...told, [p]: event.target.value as Part })}
                  className={`${inputStyle} max-w-52`}
                >
                  <option value="none">Not involved</option>
                  <option value="consulted">Consulted</option>
                  <option value="informed">Informed</option>
                </select>
              </label>
            ))}
          </div>
        </fieldset>
        {tick("is_compliance", "Mandatory training", "HR is told when it is late.")}
        {tick("requires_review", "Needs a check", "Someone approves it before it is complete.")}
        <Button type="submit" busy={change.isPending}>
          {step ? "Save step" : "Add step"}
        </Button>
      </form>
    </Drawer>
  );
}

function Step({ step, onEdit }: { step: TemplateTask; onEdit: () => void }) {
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
            {step.due_day < 1 ? `${-step.due_day} days before joining` : `Day ${step.due_day}`} ·{" "}
            {step.summary}
          </p>
          {step.guide && <p className="text-sm">Guide: {step.guide}</p>}
        </div>
        <Button look="quiet" aria-label={`Edit ${step.title}`} onClick={onEdit}>
          <Pencil size={16} aria-hidden /> <span className="hidden sm:inline">Edit</span>
        </Button>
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

/** The shape of a plan at a glance: when the work falls, and who does it. */
function TemplateCharts({ template }: { template: Template }) {
  const groups = byMilestone(template.tasks);
  const owners = (Object.keys(ownerColor) as Party[]).map((owner) => ({
    owner,
    steps: template.tasks.filter((t) => t.responsible === owner).length,
  }));
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <ChartCard
        title="When steps are due"
        table={{ columns: ["When", "Steps"], rows: groups.map((g) => [g.title, g.steps.length]) }}
      >
        <Columns
          tall
          max={countScale(groups.map((g) => g.steps.length))}
          items={groups.map(({ title, steps }) => ({
            label: title.replace(/^Day /, ""),
            values: [steps.length],
            tip: `${title}\n${steps.length} ${steps.length === 1 ? "step" : "steps"}`,
          }))}
        />
      </ChartCard>
      <ChartCard
        title="Who does the steps"
        table={{ columns: ["Who", "Steps"], rows: owners.map((o) => [partName[o.owner], o.steps]) }}
      >
        <Donut
          unit="steps"
          slices={owners
            .filter((o) => o.steps > 0)
            .map(({ owner, steps }) => ({
              label: partName[owner],
              value: steps,
              color: ownerColor[owner],
            }))}
        />
      </ChartCard>
    </div>
  );
}

function Steps({ template }: { template: Template }) {
  const [editing, setEditing] = useState<TemplateTask | "new" | null>(null);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">{template.designation}</h2>
          <p className="text-sm text-muted">
            {template.steps} steps · {template.joiners}{" "}
            {template.joiners === 1 ? "joiner follows" : "joiners follow"} it now
          </p>
        </div>
        <Button onClick={() => setEditing("new")}>
          <Plus size={16} aria-hidden /> Add step
        </Button>
      </div>
      <TemplateCharts template={template} />
      {byMilestone(template.tasks).map(({ title, steps }) => (
        <Card key={title} title={title}>
          <ul className="-my-3 divide-y divide-line">
            {steps.map((step) => (
              <Step key={step.id} step={step} onEdit={() => setEditing(step)} />
            ))}
          </ul>
        </Card>
      ))}
      {editing && (
        <StepForm
          template={template}
          step={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
        />
      )}
    </div>
  );
}

function Chosen({ templateKey }: { templateKey: string }) {
  return (
    <Loaded query={useTemplate(templateKey)}>
      {(template) => <Steps template={template} />}
    </Loaded>
  );
}

export function TemplatesView() {
  const { values, set } = useFilters(["role"]);
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Plan templates</h1>
        <p className="text-muted">
          Each role has one fixed 90-day plan. RACI shows who does a step, who makes sure of it, who
          is consulted and who is informed.
        </p>
      </div>
      <Loaded query={useTemplates()}>
        {(templates) => {
          const current = templates.find((t) => t.key === values.role) ?? templates[0];
          return (
            <div className="grid items-start gap-5 md:grid-cols-[14rem_1fr]">
              <ul className="flex gap-2 overflow-x-auto md:flex-col">
                {templates.map((t) => (
                  <li key={t.key} className="shrink-0">
                    <button
                      type="button"
                      aria-pressed={t === current}
                      onClick={() => set("role", t.key)}
                      className={`w-full rounded-lg border px-4 py-3 text-left ${t === current ? "border-brand bg-brand-soft" : "border-line bg-white hover:border-brand"}`}
                    >
                      <span className="block font-medium">{t.designation}</span>
                      <span className="block text-sm text-muted">{t.steps} steps</span>
                    </button>
                  </li>
                ))}
              </ul>
              {current && <Chosen key={current.key} templateKey={current.key} />}
            </div>
          );
        }}
      </Loaded>
    </div>
  );
}

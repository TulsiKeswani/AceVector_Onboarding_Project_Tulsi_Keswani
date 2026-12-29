import { type ReactNode, useState } from "react";

import { type TemplateHome, useChange } from "../../api/hooks";
import type { Party, Template, TemplateTask } from "../../api/types";
import { partName } from "../../components/format";
import { Button, Drawer, Field, inputStyle } from "../../components/ui";
import { MaterialsField, fromRow, materialProblem, toRow } from "./MaterialsField";
import { whatHappens } from "./automatic";

const parties = Object.keys(partName) as Party[];

const MOST_SMALL_STEPS = 8;
const MOST_DOCUMENTS = 10;

type Part = "none" | "consulted" | "informed";

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-4 border-t border-line pt-4">
      <h3 className="font-semibold">{title}</h3>
      {children}
    </section>
  );
}

/** Adds a step to a plan, or changes one. */
export function StepForm({ home, template, step, onClose }: {
  home: TemplateHome;
  template: Template;
  step: TemplateTask | null;
  onClose: () => void;
}) {
  const change = useChange();
  const [values, setValues] = useState({
    title: step?.title ?? "",
    summary: step?.summary ?? "",
    steps: step?.steps.join("\n") ?? "",
    documents: step?.documents.join("\n") ?? "",
    due_day: String(step?.due_day ?? ""),
    responsible: step?.responsible ?? ("joiner" as Party),
    accountable: step?.accountable ?? ("manager" as Party),
    is_compliance: step?.is_compliance ?? false,
    requires_review: step?.requires_review ?? false,
    needs_session: step?.needs_session ?? false,
  });
  const [materials, setMaterials] = useState(() => (step?.materials ?? []).map(toRow));
  const [told, setTold] = useState<Partial<Record<Party, Part>>>(() =>
    Object.fromEntries([
      ...(step?.consulted ?? []).map((p) => [p, "consulted"]),
      ...(step?.informed ?? []).map((p) => [p, "informed"]),
    ]),
  );
  const others = parties.filter((p) => p !== values.responsible);
  const live = template.status === "published";
  const checkIn = step?.survey_checkpoint != null;
  const documents = values.documents.split("\n").map((d) => d.trim()).filter(Boolean);
  const asks = values.responsible === "joiner" && !checkIn;
  const smallSteps = values.steps.split("\n").map((s) => s.trim()).filter(Boolean);
  const problem =
    smallSteps.length > MOST_SMALL_STEPS
      ? `Please keep to ${MOST_SMALL_STEPS} smaller steps.`
      : smallSteps.some((s) => s.length < 2 || s.length > 200)
        ? "Each smaller step needs 2 to 200 letters."
        : asks && (documents.length > MOST_DOCUMENTS || documents.some((d) => d.length < 2 || d.length > 100))
          ? `Name up to ${MOST_DOCUMENTS} documents, with 2 to 100 letters each.`
          : materialProblem(materials);
  // Someone has to look at what was uploaded.
  const checked = values.requires_review || (asks && documents.length > 0);
  const dueDay = Number(values.due_day);
  const text = (name: "title" | "summary" | "due_day" | "responsible" | "accountable") => ({
    required: true,
    value: values[name],
    className: inputStyle,
    onChange: (event: { target: { value: string } }) =>
      setValues({ ...values, [name]: event.target.value }),
  });
  const tick = (name: "is_compliance" | "requires_review" | "needs_session", label: string, help: string) => (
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
      {live && (
        <p className="rounded-lg bg-brand-soft px-4 py-3">
          This changes the plan for people added from now on. Plans already running stay the same.
        </p>
      )}
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          const base = `${home}/${template.key}/tasks`;
          change.save(
            {
              path: step ? `${base}/${step.id}` : base,
              body: {
                ...values,
                steps: smallSteps,
                documents: asks ? documents : [],
                materials: materials.map(fromRow),
                requires_review: checked,
                due_day: dueDay,
                consulted: others.filter((p) => told[p] === "consulted"),
                informed: others.filter((p) => told[p] === "informed"),
              },
              success: `Step ${step ? "saved" : "added"}${live ? " for future joiners" : ""}`,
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
        <Field label="Smaller steps (optional)" hint={`One on each line, up to ${MOST_SMALL_STEPS}.`}>
          <textarea
            rows={3}
            value={values.steps}
            className={inputStyle}
            onChange={(event) => setValues({ ...values, steps: event.target.value })}
          />
        </Field>
        <Group title="When and who">
          <Field label="Due day" hint="Day 1 is the start date. Use -5 for five days before it.">
            <input type="number" min={-60} max={90} step={1} {...text("due_day")} />
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field label="Who does it?">
              <select disabled={checkIn} {...text("responsible")}>
                {parties.map((p) => (
                  <option key={p} value={p}>
                    {partName[p]}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Who makes sure?">
              <select {...text("accountable")}>
                <option value="manager">{partName.manager}</option>
                <option value="hr">{partName.hr}</option>
              </select>
            </Field>
          </div>
          {tick("needs_session", "Happens at a set time", "Such as a training or a meeting.")}
          {tick("requires_review", "Needs a check", "Someone approves it before it is complete.")}
        </Group>
        {!checkIn && (
          <Group title="What does the joiner get?">
            {home === "/hr/templates" && (
              <p className="text-sm text-muted">
                For something every role needs, such as a policy, use “Company documents” on the
                Plan templates page. You add it there only once.
              </p>
            )}
            <MaterialsField
              rows={materials}
              onChange={setMaterials}
              uploadPath={template.can_add_files ? `${home}/${template.key}/files` : null}
            />
          </Group>
        )}
        {asks && (
          <Group title="What does the joiner send?">
            <Field
              label="Documents they must upload (optional)"
              hint="One on each line, such as Address proof."
            >
              <textarea
                rows={3}
                value={values.documents}
                className={inputStyle}
                onChange={(event) => setValues({ ...values, documents: event.target.value })}
              />
            </Field>
          </Group>
        )}
        <details className="border-t border-line pt-4">
          <summary className="cursor-pointer font-semibold">More options</summary>
          <div className="mt-3 space-y-4">
            {home === "/hr/templates" &&
              tick("is_compliance", "Mandatory training", "HR is told when it is late.")}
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
          </div>
        </details>
        {values.due_day !== "" && !checkIn && (
          <section className="rounded-lg bg-brand-soft px-4 py-3">
            <h3 className="font-semibold">What happens by itself</h3>
            <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">
              {whatHappens({
                ...values,
                due_day: dueDay,
                requires_review: checked,
                documents: asks ? documents : [],
                materials: materials
                  .filter((m) => m.title.trim())
                  .map((m) => ({ ...m, title: m.title.trim() })),
              }).map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </section>
        )}
        {problem && (
          <p role="alert" className="text-sm text-bad">
            {problem}
          </p>
        )}
        <Button type="submit" busy={change.isPending} disabled={problem !== null}>
          {step ? "Save step" : "Add step"}
        </Button>
      </form>
    </Drawer>
  );
}

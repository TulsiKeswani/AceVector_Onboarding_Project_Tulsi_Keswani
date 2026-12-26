import { useState } from "react";

import { useChange, useHrOptions } from "../../api/hooks";
import type { HrOptions, Template } from "../../api/types";
import { Button, Drawer, Field, Loaded, inputStyle } from "../../components/ui";

/** Managers of the role's own department come first, as they usually know the work best. */
export function ManagerSelect({ options, departmentId, value, onChange }: {
  options: HrOptions;
  departmentId: string | null;
  value: string;
  onChange: (id: string) => void;
}) {
  const near = options.managers.filter((m) => m.department_id === departmentId);
  const others = options.managers.filter((m) => m.department_id !== departmentId);
  const group = (label: string, managers: HrOptions["managers"]) =>
    managers.length > 0 && (
      <optgroup label={label}>
        {managers.map((m) => (
          <option key={m.id} value={m.id}>
            {m.name}
          </option>
        ))}
      </optgroup>
    );
  return (
    <select
      required
      className={inputStyle}
      value={value}
      onChange={(event) => onChange(event.target.value)}
    >
      <option value="">Choose a manager</option>
      {group("In this department", near)}
      {group("Other departments", others)}
    </select>
  );
}

function RoleForm({ template, options, onSaved }: {
  template: Template | null;
  options: HrOptions;
  onSaved: (id: string) => void;
}) {
  const change = useChange();
  const [values, setValues] = useState({
    designation: template?.designation ?? "",
    department_id: template?.department_id ?? "",
    brief: template?.brief ?? "",
  });
  const [ask, setAsk] = useState(false);
  const [manager, setManager] = useState("");
  const [note, setNote] = useState("");
  const input = (name: keyof typeof values) => ({
    value: values[name],
    className: inputStyle,
    onChange: (event: { target: { value: string } }) =>
      setValues({ ...values, [name]: event.target.value }),
  });
  const name = options.managers.find((m) => m.id === manager)?.name;
  return (
    <form
      className="space-y-5"
      onSubmit={(event) => {
        event.preventDefault();
        const role = { ...values, brief: values.brief.trim() || null };
        change.save(
          template
            ? { path: `/hr/templates/${template.key}/role`, body: role, success: "Role saved" }
            : {
                path: "/hr/templates",
                body: {
                  ...role,
                  hand_over: ask ? { manager_id: manager, note: note.trim() || null } : null,
                },
                success: ask ? `Draft sent to ${name}` : "Draft created",
              },
          (saved) => onSaved(saved.id),
        );
      }}
    >
      <Field label="Job role">
        <input
          required
          minLength={2}
          maxLength={120}
          placeholder="For example, Data Analyst"
          {...input("designation")}
        />
      </Field>
      <Field label="Department">
        <select required {...input("department_id")}>
          <option value="">Choose a department</option>
          {options.departments.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
      </Field>
      <Field
        label="What will this person do? (optional)"
        hint="One or two lines make the AI’s step ideas more accurate. Leave out names and private details."
      >
        <textarea rows={3} maxLength={500} {...input("brief")} />
      </Field>
      {!template && (
        <fieldset className="space-y-3">
          <legend className="mb-2 text-sm font-medium">Who will write the steps?</legend>
          {[
            [false, "I will", "Start now, with ideas from AI if you want them."],
            [true, "A hiring manager", "They know the work. You check it before it is used."],
          ].map(([value, label, help]) => (
            <label
              key={String(label)}
              className={`flex cursor-pointer gap-3 rounded-lg border px-4 py-3 ${ask === value ? "border-brand bg-brand-soft" : "border-line"}`}
            >
              <input
                type="radio"
                name="writer"
                className="mt-1 size-4"
                checked={ask === value}
                onChange={() => setAsk(value as boolean)}
              />
              <span>
                {label}
                <span className="block text-sm text-muted">{help}</span>
              </span>
            </label>
          ))}
          {ask && (
            <>
              <Field label="Hiring manager">
                <ManagerSelect
                  options={options}
                  departmentId={values.department_id}
                  value={manager}
                  onChange={setManager}
                />
              </Field>
              <Field label="Message to them (optional)">
                <textarea
                  rows={2}
                  maxLength={500}
                  className={inputStyle}
                  value={note}
                  onChange={(event) => setNote(event.target.value)}
                />
              </Field>
            </>
          )}
        </fieldset>
      )}
      <Button type="submit" busy={change.isPending}>
        {template ? "Save" : ask ? "Create and send" : "Create draft"}
      </Button>
    </form>
  );
}

/** Starts a plan for a role the company has not had before, or corrects a draft's role. */
export function TemplateRole({ template = null, onSaved, onClose }: {
  template?: Template | null;
  onSaved: (id: string) => void;
  onClose: () => void;
}) {
  return (
    <Drawer title={template ? "Edit role" : "Create a template"} onClose={onClose}>
      {!template && (
        <p className="text-muted">
          For a role you have not hired before. It already includes the steps every new joiner gets.
        </p>
      )}
      <Loaded query={useHrOptions()}>
        {(options) => <RoleForm template={template} options={options} onSaved={onSaved} />}
      </Loaded>
    </Drawer>
  );
}

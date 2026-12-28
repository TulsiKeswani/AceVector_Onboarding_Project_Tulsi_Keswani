import { useState } from "react";

import { useChange, useHrOptions } from "../../api/hooks";
import type { HrOptions, Template } from "../../api/types";
import { Button, Drawer, Field, Loaded, inputStyle } from "../../components/ui";
import { WriterPicker } from "./WriterPicker";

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
  const [manager, setManager] = useState<{ id: string; name: string } | null>(null);
  // Looked up once typing stops, so each letter is not a request.
  const [role, setRole] = useState("");
  const [note, setNote] = useState("");
  const input = (name: keyof typeof values) => ({
    value: values[name],
    className: inputStyle,
    onChange: (event: { target: { value: string } }) =>
      setValues({ ...values, [name]: event.target.value }),
  });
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
                  hand_over:
                    ask && manager ? { manager_id: manager.id, note: note.trim() || null } : null,
                },
                success: ask ? `Draft sent to ${manager?.name}` : "Draft created",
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
          onBlur={() => setRole(values.designation.trim())}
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
              {values.department_id ? (
                <WriterPicker
                  departmentId={values.department_id}
                  role={role}
                  value={manager?.id ?? ""}
                  onChange={setManager}
                />
              ) : (
                <p className="text-muted">Choose a department first to see who suits this role.</p>
              )}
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
      <Button type="submit" busy={change.isPending} disabled={ask && !manager}>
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

import { useState } from "react";

import { useChange, useHrOptions } from "../../api/hooks";
import type { HrOptions } from "../../api/types";
import { Button, Drawer, Field, Loaded, inputStyle } from "../../components/ui";

/** Values to start the form with, by name, so the person only fills in the rest. */
export interface Suggested {
  department: string;
  role: string;
}

const blank = {
  full_name: "",
  email: "",
  department_id: "",
  template_key: "",
  manager_id: "",
  joining_date: "",
};

function JoinerForm({ options, suggested, onAdded }: {
  options: HrOptions;
  suggested?: Suggested;
  onAdded: (assignmentId: string) => void;
}) {
  const change = useChange();
  const department = options.departments.find((d) => d.name === suggested?.department);
  const [values, setValues] = useState({
    ...blank,
    department_id: department?.id ?? "",
    template_key: options.templates.find((t) => t.designation === suggested?.role)?.key ?? "",
  });
  const fillSample = () => {
    const today = new Date();
    const pad = (part: number) => String(part).padStart(2, "0");
    const joining_date = `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}`;
    setValues({ ...values, ...options.sample, joining_date });
  };
  const managers = options.managers.filter((m) => m.department_id === values.department_id);
  const input = (name: keyof typeof blank) => ({
    required: true,
    value: values[name],
    className: inputStyle,
    onChange: (event: { target: { value: string } }) =>
      setValues({
        ...values,
        [name]: event.target.value,
        // A manager must work in the joiner's department.
        ...(name === "department_id" && { manager_id: "" }),
      }),
  });
  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        const name = values.full_name.trim();
        change.save(
          { path: "/hr/joiners", body: values, success: `${name} was added` },
          (saved) => onAdded(saved.id),
        );
      }}
    >
      {options.sample && (
        <div className="rounded-lg bg-brand-soft p-3">
          <p className="mb-2 text-sm">Just trying it out? Use made-up details.</p>
          <Button look="secondary" onClick={fillSample}>
            Fill in sample details
          </Button>
        </div>
      )}
      <Field label="Full name">
        <input minLength={2} maxLength={120} autoComplete="off" {...input("full_name")} />
      </Field>
      <Field label="Work email">
        <input type="email" maxLength={254} autoComplete="off" {...input("email")} />
      </Field>
      <Field label="Department">
        <select {...input("department_id")}>
          <option value="">Choose a department</option>
          {options.departments.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Role" hint="The role decides their 90-day plan.">
        <select {...input("template_key")}>
          <option value="">Choose a role</option>
          {options.templates.map((t) => (
            <option key={t.key} value={t.key}>
              {t.designation}
            </option>
          ))}
        </select>
      </Field>
      <Field
        label="Manager"
        hint={
          !values.department_id
            ? "Choose a department first."
            : managers.length === 0
              ? "This department has no manager yet."
              : "The manager will choose a buddy."
        }
      >
        <select disabled={managers.length === 0} {...input("manager_id")}>
          <option value="">Choose a manager</option>
          {managers.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Joining date">
        <input type="date" {...input("joining_date")} />
      </Field>
      <Button type="submit" busy={change.isPending}>
        Add new joiner
      </Button>
    </form>
  );
}

export function AddJoiner({ suggested, onAdded, onClose }: {
  suggested?: Suggested;
  onAdded: (assignmentId: string) => void;
  onClose: () => void;
}) {
  return (
    <Drawer title="Add a new joiner" onClose={onClose}>
      <Loaded query={useHrOptions()}>
        {(options) => <JoinerForm options={options} suggested={suggested} onAdded={onAdded} />}
      </Loaded>
    </Drawer>
  );
}

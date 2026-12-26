import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { useChange, useHrOptions, useTemplate } from "../../api/hooks";
import type { HrOptions } from "../../api/types";
import { byMilestone, partName } from "../../components/format";
import { Badge, Button, Card, Empty, Field, Loaded, inputStyle } from "../../components/ui";

/** Values to start the form with, by name, so the person only fills in the rest. */
export interface Suggested {
  department: string;
  role: string;
}

const blank = {
  full_name: "",
  email: "",
  phone: "",
  department_id: "",
  template_key: "",
  manager_id: "",
  buddy_id: "",
  joining_date: "",
};

const added: Record<string, string> = {
  invite_sent: "was added and the welcome email was sent",
  invite_failed: "was added, but the welcome email was not sent. You can send it again here.",
  invite_not_sent: "was added. Too many emails were sent just now, so send theirs a little later.",
};

function Preview({ templateKey }: { templateKey: string }) {
  const query = useTemplate(templateKey);
  return (
    <Card title="Their 90-day plan" className="lg:sticky lg:top-5">
      {!templateKey ? (
        <Empty>Choose a role to see the plan that will be created.</Empty>
      ) : (
        <Loaded query={query}>
          {(template) => (
            <>
              <p className="mb-4 text-sm text-muted">
                {template.steps} steps for a {template.designation}. The role decides the plan, not
                past experience.
              </p>
              <ol className="space-y-4">
                {byMilestone(template.tasks).map(({ title, steps }) => (
                  <li key={title}>
                    <h3 className="font-semibold">
                      {title} <span className="font-normal text-muted">({steps.length})</span>
                    </h3>
                    <ul className="mt-1 space-y-1 border-l-2 border-line pl-3 text-sm">
                      {steps.map((step) => (
                        <li key={step.id} className="flex items-start justify-between gap-2">
                          <span>
                            {step.title}
                            <span className="text-muted"> · {partName[step.responsible]}</span>
                          </span>
                          {step.is_compliance && <Badge tone="brand">Mandatory</Badge>}
                        </li>
                      ))}
                    </ul>
                  </li>
                ))}
              </ol>
            </>
          )}
        </Loaded>
      )}
    </Card>
  );
}

function CandidateForm({ options }: { options: HrOptions }) {
  const change = useChange();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [values, setValues] = useState({
    ...blank,
    department_id: options.departments.find((d) => d.name === params.get("department"))?.id ?? "",
    template_key: options.templates.find((t) => t.designation === params.get("role"))?.key ?? "",
  });
  const [sendInvite, setSendInvite] = useState(true);
  const fillSample = () => {
    const today = new Date();
    const pad = (part: number) => String(part).padStart(2, "0");
    const joining_date = `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}`;
    setValues({ ...values, ...options.sample, joining_date });
  };
  const managers = options.managers.filter((m) => m.department_id === values.department_id);
  const department = (id: string) => options.departments.find((d) => d.id === id)?.name;
  const input = (name: keyof typeof blank, required = true) => ({
    required,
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
    <div className="grid items-start gap-5 lg:grid-cols-[3fr_2fr]">
      <form
        className="space-y-5"
        onSubmit={(event) => {
          event.preventDefault();
          const name = values.full_name.trim();
          change.save(
            {
              path: "/hr/joiners",
              body: {
                ...values,
                phone: values.phone.trim() || null,
                buddy_id: values.buddy_id || null,
                send_invite: sendInvite,
              },
              success: (saved) => `${name} ${added[saved.status] ?? "was added"}`,
            },
            (saved) => navigate(`/hr/candidates/${saved.id}`, { replace: true }),
          );
        }}
      >
        {options.sample && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-brand-soft p-3">
            <p className="text-sm">Just trying it out? Use made-up details.</p>
            <Button look="secondary" onClick={fillSample}>
              Fill in sample details
            </Button>
          </div>
        )}
        <Card title="About them">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Full name">
              <input minLength={2} maxLength={120} autoComplete="off" {...input("full_name")} />
            </Field>
            <Field label="Work email">
              <input type="email" maxLength={254} autoComplete="off" {...input("email")} />
            </Field>
            <Field label="Phone (optional)">
              <input
                type="tel"
                maxLength={20}
                autoComplete="off"
                pattern="\+?[0-9][0-9 \(\)\-]{5,17}[0-9]"
                title="Use numbers, spaces and an optional + at the start"
                {...input("phone", false)}
              />
            </Field>
            <Field label="Start date" hint="This is Day 1 of their plan.">
              <input type="date" {...input("joining_date")} />
            </Field>
          </div>
        </Card>
        <Card title="Role and people">
          <div className="grid gap-4 sm:grid-cols-2">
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
            <Field label="Role" hint="Not in the list? Create it under Templates first.">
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
              label="Hiring manager"
              hint={
                !values.department_id
                  ? "Choose a department first."
                  : managers.length === 0
                    ? "This department has no manager yet."
                    : undefined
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
            <Field label="Buddy (optional)" hint="The manager can also choose one later.">
              <select {...input("buddy_id", false)}>
                <option value="">Let the manager choose</option>
                {options.buddies.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}, {department(b.department_id)}
                    {b.supporting > 0 && ` (supporting ${b.supporting})`}
                  </option>
                ))}
              </select>
            </Field>
          </div>
        </Card>
        <Card>
          <label className="flex items-start gap-3">
            <input
              type="checkbox"
              checked={sendInvite}
              onChange={(event) => setSendInvite(event.target.checked)}
              className="mt-1 size-4"
            />
            <span>
              <span className="font-medium">Send the welcome email automatically</span>
              <span className="block text-sm text-muted">
                It has a private link to set a password. The link works once, for 48 hours. No
                password is ever emailed.
              </span>
            </span>
          </label>
        </Card>
        <Button type="submit" busy={change.isPending}>
          Create and start onboarding
        </Button>
      </form>
      <Preview templateKey={values.template_key} />
    </div>
  );
}

export function NewCandidate() {
  return (
    <div className="space-y-5">
      <div>
        <Link to="/hr/candidates" className="inline-flex items-center gap-1 font-medium text-brand">
          <ArrowLeft size={16} aria-hidden /> Candidates
        </Link>
        <h1 className="mt-1 text-2xl font-bold">Add a new candidate</h1>
      </div>
      <Loaded query={useHrOptions()}>{(options) => <CandidateForm options={options} />}</Loaded>
    </div>
  );
}

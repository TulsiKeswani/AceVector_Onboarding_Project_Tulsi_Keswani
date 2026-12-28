import { Files, Plus } from "lucide-react";
import { useState } from "react";

import { useTemplate, useTemplates } from "../../api/hooks";
import type { Template, TemplateSummary } from "../../api/types";
import { Button, Empty, Loaded } from "../../components/ui";
import { PlanCharts } from "../templates/PlanCharts";
import { PlanActions, PlanSteps } from "../templates/PlanEditor";
import { PlanList, byStatus } from "../templates/PlanList";
import { CompanyDocuments } from "./CompanyDocuments";
import { DraftPanel } from "./DraftPanel";
import { TemplateRole } from "./TemplateRole";
import { useFilters } from "./useFilters";

const HOME = "/hr/templates";

const note = ({ status, steps, manager_name: manager }: TemplateSummary) =>
  ({
    published: `${steps} steps`,
    draft: "Draft",
    with_manager: `Draft with ${manager}`,
    returned: "Ready for you to check",
    declined: "Choose who writes it",
  })[status];

function Plan({ template }: { template: Template }) {
  const published = template.status === "published";
  return (
    <div className="min-w-0 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-lg font-semibold break-words">{template.designation}</h2>
          <p className="text-sm text-muted">
            {template.department_name && `${template.department_name} · `}
            {template.steps} steps
            {published &&
              ` · ${template.joiners} ${template.joiners === 1 ? "joiner follows" : "joiners follow"} it now`}
          </p>
        </div>
        <PlanActions home={HOME} template={template} />
      </div>
      {template.brief && <p className="break-words text-muted">{template.brief}</p>}
      {published ? <PlanCharts template={template} /> : <DraftPanel template={template} />}
      <PlanSteps home={HOME} template={template} />
    </div>
  );
}

function Chosen({ templateKey }: { templateKey: string }) {
  return (
    <Loaded query={useTemplate(templateKey)}>{(template) => <Plan template={template} />}</Loaded>
  );
}

export function TemplatesView() {
  const { values, set } = useFilters(["role"]);
  const [creating, setCreating] = useState(false);
  const [documents, setDocuments] = useState(false);
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-2xl">
          <h1 className="text-2xl font-bold">Plan templates</h1>
          <p className="text-muted">
            Each role has one fixed 90-day plan. RACI shows who does a step, who makes sure of it,
            who is consulted and who is informed.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button look="secondary" onClick={() => setDocuments(true)}>
            <Files size={16} aria-hidden /> Company documents
          </Button>
          <Button look="accent" onClick={() => setCreating(true)}>
            <Plus size={16} aria-hidden /> Create template
          </Button>
        </div>
      </div>
      <Loaded query={useTemplates(HOME)}>
        {(templates) => {
          const plans = byStatus(templates);
          // A new draft is opened by its id, as its address is only known once it is saved.
          const current = plans.find((t) => [t.key, t.id].includes(values.role)) ?? plans[0];
          return current ? (
            <div className="grid items-start gap-5 md:grid-cols-[14rem_minmax(0,1fr)]">
              <PlanList
                plans={plans}
                current={current}
                note={note}
                onPick={(plan) => set("role", plan.key)}
              />
              <Chosen key={current.key} templateKey={current.key} />
            </div>
          ) : (
            <Empty>There are no templates yet. Create the first one.</Empty>
          );
        }}
      </Loaded>
      {documents && <CompanyDocuments onClose={() => setDocuments(false)} />}
      {creating && (
        <TemplateRole
          onClose={() => setCreating(false)}
          onSaved={(id) => {
            setCreating(false);
            set("role", id);
          }}
        />
      )}
    </div>
  );
}

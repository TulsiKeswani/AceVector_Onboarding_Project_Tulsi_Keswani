import type { Party, Template } from "../../api/types";
import { ChartCard, Columns, Donut, countScale, ownerColor } from "../../components/charts";
import { byMilestone, partName } from "../../components/format";

/** The shape of a plan at a glance: when the work falls, and who does it. */
export function PlanCharts({ template }: { template: Template }) {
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

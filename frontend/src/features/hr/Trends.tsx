import { useState } from "react";

import type { Overview, Stage } from "../../api/types";
import { AreaLine, ChartCard, Columns, chartColor, countScale } from "../../components/charts";
import { blockerName, dayStageName, shortDate } from "../../components/format";
import { Card, Empty, inputStyle } from "../../components/ui";

const count = (n: number, one: string) => `${n} ${n === 1 ? one : `${one}s`}`;

function Progress({ data }: { data: Overview }) {
  const [chosen, setChosen] = useState("");
  const department = data.departments.find((d) => d.id === chosen);
  const days = (department ?? data).daily_progress;
  const latest = days.at(-1)!;
  const gap = latest.percent - latest.planned;
  return (
    <ChartCard
      title="Are we keeping to plan?"
      note={
        gap === 0
          ? "Exactly on plan today."
          : `${Math.abs(gap)} points ${gap < 0 ? "behind" : "ahead of"} plan today. Both lines dip when someone new starts.`
      }
      className="lg:col-span-2"
      legend={[
        { label: "Done", color: chartColor.main },
        { label: "Planned", color: chartColor.planned },
      ]}
      table={{
        columns: ["Day", "Done", "Planned", "Joiners"],
        rows: days.map((d) => [shortDate(d.day), `${d.percent}%`, `${d.planned}%`, d.joiners]),
      }}
    >
      <select
        aria-label="Whose progress to show"
        value={department?.id ?? ""}
        onChange={(event) => setChosen(event.target.value)}
        className={`${inputStyle} mb-6 sm:max-w-64`}
      >
        <option value="">All departments</option>
        {data.departments.map((d) => (
          <option key={d.id} value={d.id}>
            {d.name}
          </option>
        ))}
      </select>
      <AreaLine
        describe={`On ${shortDate(latest.day)}, ${latest.percent}% of ${department ? `the plans in ${department.name}` : "all plans"} is done and ${latest.planned}% was planned.`}
        max={100}
        unit="%"
        points={days.map((d) => ({
          label: shortDate(d.day),
          value: d.percent,
          planned: d.planned,
          tip: `${shortDate(d.day)}\n${d.percent}% done, ${d.planned}% planned\n${count(d.joiners, "joiner")}`,
        }))}
      />
    </ChartCard>
  );
}

function Stages({ data }: { data: Overview }) {
  const shown = (Object.keys(dayStageName) as Stage[]).filter(
    (stage) => stage !== "after_90" || data.stages.after_90 > 0,
  );
  return (
    <ChartCard
      title="Where people are in 90 days"
      table={{
        columns: ["Day of plan", "Joiners"],
        rows: shown.map((stage) => [dayStageName[stage], data.stages[stage]]),
      }}
    >
      <Columns
        tall
        max={countScale(Object.values(data.stages))}
        items={shown.map((stage) => ({
          label: dayStageName[stage].replace(/^Day /, ""),
          values: [data.stages[stage]],
          to: `/hr/candidates?stage=${stage}`,
          tip: `${dayStageName[stage]}: ${count(data.stages[stage], "joiner")}`,
        }))}
      />
    </ChartCard>
  );
}

function CheckIns({ data }: { data: Overview }) {
  const { surveys, departments } = data;
  const shown = departments.filter((d) => d.survey_average !== null);
  return (
    <Card title="How joiners feel">
      {surveys.average === null ? (
        <Empty>
          The average score shows once at least {surveys.min_responses} people have answered, so
          nobody can be singled out.
        </Empty>
      ) : (
        <>
          <p>
            <span className="text-4xl font-bold">{surveys.average}</span>
            <span className="text-muted"> out of 5, from the latest answers of {surveys.responses} people</span>
          </p>
          {shown.length > 0 && (
            <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-1">
              {shown.map((d) => (
                <li key={d.id}>
                  {d.name}: <span className="font-bold">{d.survey_average}</span>
                </li>
              ))}
            </ul>
          )}
          {surveys.blockers.length > 0 && (
            <p className="mt-3">
              Common blockers: {surveys.blockers.map((b) => blockerName[b]).join(", ")}
            </p>
          )}
          <p className="mt-3 text-sm text-muted">
            A department's own score shows once {surveys.min_responses} of its people answer.
          </p>
        </>
      )}
    </Card>
  );
}

/** Trends for reviews, under the reasons. */
export function Trends({ data }: { data: Overview }) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Progress data={data} />
      <Stages data={data} />
      <CheckIns data={data} />
    </div>
  );
}

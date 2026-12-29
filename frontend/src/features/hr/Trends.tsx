import { useState } from "react";

import type { Overview } from "../../api/types";
import { AreaLine, ChartCard, chartColor } from "../../components/charts";
import { shortDate } from "../../components/format";
import { inputStyle } from "../../components/ui";

const count = (n: number, one: string) => `${n} ${n === 1 ? one : `${one}s`}`;

/** Done against planned, for everyone or one department. */
export function Trends({ data }: { data: Overview }) {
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

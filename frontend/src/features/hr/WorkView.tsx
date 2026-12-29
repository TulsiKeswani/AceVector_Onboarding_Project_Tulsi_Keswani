import { useState } from "react";

import { PAGE_SIZE, useHrOptions, useWork } from "../../api/hooks";
import type { DelayCause, Party, WorkItem } from "../../api/types";
import { causeName, dayOf, ownerName, shortDate } from "../../components/format";
import { Badge, Card, Empty, Loaded, Pager, inputStyle } from "../../components/ui";
import type { OpenHrJoiner } from "../../pages/HrDashboard";
import { useFilters } from "./useFilters";

function Items({ items, onOpen }: { items: WorkItem[]; onOpen: OpenHrJoiner }) {
  return (
    <ul className="-mx-2 divide-y divide-line">
      {items.map((item) => (
        <li key={item.task_id}>
          <button
            type="button"
            onClick={() => onOpen(item.assignment_id, item.task_id)}
            className="flex w-full items-center gap-3 rounded-lg px-2 py-3 text-left hover:bg-canvas"
          >
            <span className="min-w-0 flex-1">
              <span className="block font-medium">{item.title}</span>
              <span className="block text-sm text-muted">
                For {item.joiner_name}, {item.department} · Due {shortDate(item.due_date)}
              </span>
              <span className="block text-sm">
                Waiting on {item.owner_name}
                {item.cause && ` · ${causeName[item.cause]}`}
                {item.reminded_at && ` · Manager sent a reminder on ${dayOf(item.reminded_at)}`}
              </span>
            </span>
            <span className="flex flex-col items-end gap-1">
              {item.is_overdue && <Badge tone="bad">Overdue</Badge>}
              {item.is_compliance && <Badge tone="brand">Mandatory</Badge>}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

function ForHr({ onOpen }: { onOpen: OpenHrJoiner }) {
  const [offset, setOffset] = useState(0);
  return (
    <Card title="Waiting on you">
      <p className="mb-2 text-sm text-muted">
        Work for the HR team. IT support does not sign in here, so you mark their steps as done.
      </p>
      <Loaded query={useWork({ for_hr: "true" }, offset)}>
        {({ items, total }) =>
          total === 0 ? (
            <Empty>Nothing is waiting on you.</Empty>
          ) : (
            <>
              <Items items={items} onOpen={onOpen} />
              <Pager total={total} size={PAGE_SIZE} offset={offset} onChange={setOffset} />
            </>
          )
        }
      </Loaded>
    </Card>
  );
}

export function WorkView({ onOpen }: { onOpen: OpenHrJoiner }) {
  const { values, offset, set, setOffset } = useFilters(["due", "owner", "department", "cause"]);
  // Someone who came for certain steps, from another page, sees those first.
  const [cameFor] = useState(() => Object.values(values).some(Boolean));
  const departments = useHrOptions().data?.departments ?? [];
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">Work</h1>
      {!cameFor && <ForHr onOpen={onOpen} />}
      <Card title="Everyone's work">
        <div className="mb-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <select
            aria-label="When it is due"
            value={values.due}
            onChange={(event) => set("due", event.target.value)}
            className={inputStyle}
          >
            <option value="">Late and coming up</option>
            <option value="overdue">Late only</option>
            <option value="soon">Coming up in 7 days</option>
          </select>
          <select
            aria-label="Who it is waiting on"
            value={values.owner}
            onChange={(event) => set("owner", event.target.value)}
            className={inputStyle}
          >
            <option value="">Waiting on anyone</option>
            {(Object.keys(ownerName) as Party[]).map((owner) => (
              <option key={owner} value={owner}>
                {ownerName[owner]}
              </option>
            ))}
          </select>
          <select
            aria-label="Department"
            value={values.department}
            onChange={(event) => set("department", event.target.value)}
            className={inputStyle}
          >
            <option value="">All departments</option>
            {departments.map((d) => (
              <option key={d.id} value={d.name}>
                {d.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Why it is late"
            value={values.cause}
            onChange={(event) => set("cause", event.target.value)}
            className={inputStyle}
          >
            <option value="">Any reason</option>
            {(Object.keys(causeName) as DelayCause[]).map((cause) => (
              <option key={cause} value={cause}>
                {causeName[cause]}
              </option>
            ))}
          </select>
        </div>
        <Loaded query={useWork(values, offset)}>
          {({ items, total }) => (
            <>
              {items.length === 0 ? (
                <Empty>Nothing matches these filters.</Empty>
              ) : (
                <Items items={items} onOpen={onOpen} />
              )}
              <Pager total={total} size={PAGE_SIZE} offset={offset} onChange={setOffset} />
            </>
          )}
        </Loaded>
      </Card>
      {cameFor && <ForHr onOpen={onOpen} />}
    </div>
  );
}

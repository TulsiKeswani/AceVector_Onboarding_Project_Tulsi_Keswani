import { type ReactNode, useId } from "react";

import { useCompanyDocuments } from "../../api/hooks";
import type { CompanyDocument, Journey, Party, Task } from "../../api/types";
import { byMilestone, dateAndTime, partyName, shortDate, statusName } from "../../components/format";
import { Badge, Empty, Popup } from "../../components/ui";
import { OpenCompanyDocument, OpenMaterial, stillToCome } from "../sharing/Materials";
import { MyFiles } from "./news";

const columns = ["Step", "Date and status", "Who does it", "Who manages it", "Files and links"];
// On a phone each cell is a line of a card, with its column name in front.
const cell = "block py-1.5 lg:table-cell lg:px-3 lg:py-4 lg:align-top";

function Cell({ name, children }: { name: string; children: ReactNode }) {
  return (
    <td className={cell}>
      <span aria-hidden className="block text-sm text-muted lg:hidden">
        {name}
      </span>
      {children}
    </td>
  );
}

/** A person by name, with who they are to the joiner. */
function Who({ party, journey }: { party: Party; journey: Journey }) {
  const [name, about] = {
    joiner: ["You", null],
    manager: [journey.manager.full_name, "Your manager"],
    buddy: journey.buddy ? [journey.buddy.full_name, "Your buddy"] : ["Your buddy", "Not chosen yet"],
    hr: ["HR team", null],
    it: ["IT support", null],
  }[party] as [string, string | null];
  return (
    <>
      <span className="block break-words">{name}</span>
      {about && <span className="block text-sm text-muted">{about}</span>}
    </>
  );
}

/** Everything attached to a step, and what somebody still has to add. */
function Attached({ task, documents, onOpen }: {
  task: Task;
  documents: CompanyDocument[];
  onOpen: () => void;
}) {
  const company = task.materials.filter((item) => item.given_by === "company");
  const toCome = stillToCome(task);
  const { resource, shared } = task;
  if (!resource && company.length + documents.length + shared.length + toCome.length === 0) {
    return <span className="text-muted">Nothing attached</span>;
  }
  return (
    <div className="space-y-2">
      {resource && (
        <button
          type="button"
          onClick={onOpen}
          className="block text-left font-medium break-words text-brand underline"
        >
          {resource.title}
        </button>
      )}
      {company.map((item) => (
        <OpenMaterial key={item.title} item={item} />
      ))}
      {documents.map((item) => (
        <OpenCompanyDocument key={item.id} item={item} />
      ))}
      {shared.length > 0 && <MyFiles items={shared} />}
      {toCome.map((item) => (
        <span key={item.title} className="block text-sm text-muted">
          {item.title}: {partyName[item.given_by as Party]} will add it
        </span>
      ))}
    </div>
  );
}

function Row({ task, journey, documents, onOpen }: {
  task: Task;
  journey: Journey;
  documents: CompanyDocument[];
  onOpen: () => void;
}) {
  const waiting = task.waiting_on;
  return (
    <tr className="block border-t border-line py-3 lg:table-row lg:py-0">
      <th scope="row" className={`${cell} text-left font-normal lg:w-[26%]`}>
        <button
          type="button"
          onClick={onOpen}
          className="text-left font-semibold break-words hover:underline"
        >
          {task.title}
        </button>
        {task.is_compliance && (
          <span className="mt-1 block">
            <Badge tone="brand">Mandatory</Badge>
          </span>
        )}
      </th>
      <Cell name="Date and status">
        <span className="block">{shortDate(task.due_date)}</span>
        <span className="block text-sm text-muted">
          {statusName[task.status]}
          {waiting && waiting !== "joiner" && `, waiting on ${partyName[waiting]}`}
        </span>
        {task.session && task.status !== "completed" && (
          <span className="block text-sm">Meeting: {dateAndTime(task.session.starts_at)}</span>
        )}
        {task.is_overdue && <Badge tone="bad">Overdue</Badge>}
      </Cell>
      <Cell name="Who does it">
        <Who party={task.responsible} journey={journey} />
      </Cell>
      <Cell name="Who manages it">
        <Who party={task.accountable} journey={journey} />
      </Cell>
      <Cell name="Files and links">
        <Attached task={task} documents={documents} onOpen={onOpen} />
      </Cell>
    </tr>
  );
}

/** The whole plan at once: who does each step, who manages it and what is attached to it. */
export function PlanTable({ journey, onOpen, onClose }: {
  journey: Journey;
  onOpen: (id: string) => void;
  onClose: () => void;
}) {
  const id = useId();
  const documents = useCompanyDocuments().data ?? [];
  return (
    <Popup title="Your 90-day plan" wide onClose={onClose}>
      {journey.tasks.length === 0 ? (
        <Empty>Your plan has no steps yet.</Empty>
      ) : (
        <>
          <p className="text-muted">
            Report to the person who manages the step. Press a step to see how to do it.
          </p>
          <table className="block w-full lg:table">
            <caption className="sr-only">Every step of your plan</caption>
            <thead className="sr-only lg:not-sr-only lg:table-header-group">
              <tr className="text-left text-sm text-muted">
                {columns.map((name) => (
                  <th key={name} scope="col" className="px-3 pb-3 font-medium">
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            {byMilestone(journey.tasks).map(({ title, steps }, index) => (
              <tbody
                key={title}
                aria-labelledby={`${id}${index}`}
                className="block lg:table-row-group"
              >
                <tr className="block lg:table-row">
                  <th
                    id={`${id}${index}`}
                    scope="rowgroup"
                    colSpan={columns.length}
                    className="block rounded-lg bg-canvas px-3 py-2 text-left font-semibold lg:table-cell"
                  >
                    {title}
                  </th>
                </tr>
                {steps.map((task) => (
                  <Row
                    key={task.id}
                    task={task}
                    journey={journey}
                    documents={documents.filter((d) => d.task_id === task.id)}
                    onOpen={() => onOpen(task.id)}
                  />
                ))}
              </tbody>
            ))}
          </table>
        </>
      )}
    </Popup>
  );
}

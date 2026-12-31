import { ArrowLeft } from "lucide-react";
import { Fragment } from "react";
import { Link } from "react-router-dom";

import { PAGE_SIZE, useHrOptions, useReviewResults } from "../../api/hooks";
import { facts, ratingName } from "../../components/ReviewFacts";
import { Empty, Loaded, Pager, inputStyle } from "../../components/ui";
import { useFilters } from "./useFilters";

/** Enough to understand the manager's view. The full record is on the candidate's page. */
const shown = facts.filter((f) => ["Steps done", "Late by them", "Mandatory training"].includes(f.name));

/** What managers wrote after 90 days, by department and role. HR reads it and changes nothing. */
export function ReviewResults() {
  const { values, offset, set, setOffset } = useFilters(["department"]);
  const departments = useHrOptions().data?.departments ?? [];
  return (
    <div className="space-y-5">
      <Link to="/hr/candidates" className="inline-flex items-center gap-1 font-medium text-brand">
        <ArrowLeft size={16} aria-hidden /> Candidates
      </Link>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">90-day reviews</h1>
          <p className="text-muted">Each manager’s own view, once the 90 days are over.</p>
        </div>
        <select
          aria-label="Department"
          className={`${inputStyle} w-auto!`}
          value={values.department}
          onChange={(event) => set("department", event.target.value)}
        >
          <option value="">All departments</option>
          {departments.map((d) => (
            <option key={d.id}>{d.name}</option>
          ))}
        </select>
      </div>
      <Loaded query={useReviewResults(values, offset)}>
        {({ items, total }) =>
          items.length === 0 ? (
            <Empty>
              {values.department
                ? "Nobody in this department has completed 90 days yet."
                : "Nobody has completed 90 days yet. Reviews appear here from Day 90."}
            </Empty>
          ) : (
            <>
              <div className="overflow-x-auto rounded-xl border border-line bg-white">
                <table className="w-full min-w-3xl text-left text-sm">
                  <thead className="border-b border-line text-muted">
                    <tr>
                      <th scope="col" className="px-4 py-3 font-medium">Candidate</th>
                      {shown.map(({ name }) => (
                        <th key={name} scope="col" className="px-3 py-3 font-medium">{name}</th>
                      ))}
                      <th scope="col" className="w-2/5 px-4 py-3 font-medium">Manager’s view</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line align-top">
                    {items.map((person, i) => (
                      <Fragment key={person.assignment_id}>
                        {person.department !== items[i - 1]?.department && (
                          <tr>
                            <th colSpan={shown.length + 2} scope="colgroup" className="bg-canvas px-4 py-2 font-semibold">
                              {person.department}
                            </th>
                          </tr>
                        )}
                        <tr>
                          <th scope="row" className="px-4 py-4 font-normal">
                            <Link
                              to={`/hr/candidates/${person.assignment_id}`}
                              className="font-semibold hover:underline"
                            >
                              {person.full_name}
                            </Link>
                            <span className="block text-muted">{person.designation}</span>
                          </th>
                          {shown.map(({ name, value, note }) => (
                            <td key={name} className="px-3 py-4">
                              {value(person)}
                              {note?.(person) && <span className="block text-muted">{note(person)}</span>}
                            </td>
                          ))}
                          <td className="px-4 py-4">
                            <span className="font-semibold">
                              {person.rating ? ratingName[person.rating] : "Review pending"}
                            </span>
                            {person.summary && <span className="block break-words">{person.summary}</span>}
                            <span className="block text-muted">
                              {person.written_by ?? `Waiting on ${person.manager_name}`}
                            </span>
                          </td>
                        </tr>
                      </Fragment>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pager total={total} size={PAGE_SIZE} offset={offset} onChange={setOffset} />
            </>
          )
        }
      </Loaded>
    </div>
  );
}

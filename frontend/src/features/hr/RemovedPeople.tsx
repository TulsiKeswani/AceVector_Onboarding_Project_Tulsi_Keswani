import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { PAGE_SIZE, useChange, useRemovedPeople } from "../../api/hooks";
import { dayOf } from "../../components/format";
import { Button, Card, Empty, Loaded, Pager } from "../../components/ui";

/** Everyone HR has taken out of onboarding, with a way back. */
export function RemovedPeople() {
  const [offset, setOffset] = useState(0);
  const change = useChange();
  return (
    <div className="space-y-5">
      <Link to="/hr/candidates" className="inline-flex items-center gap-1 font-medium text-brand">
        <ArrowLeft size={16} aria-hidden /> Candidates
      </Link>
      <div>
        <h1 className="text-2xl font-bold">Removed people</h1>
        <p className="text-muted">They cannot sign in. Restore someone to continue their plan where it stopped.</p>
      </div>
      <Loaded query={useRemovedPeople(offset)}>
        {({ items, total }) => (
          <>
            {items.length === 0 ? (
              <Empty>Nobody has been removed.</Empty>
            ) : (
              <Card>
                <ul className="-my-3 divide-y divide-line">
                  {items.map((person) => (
                    <li key={person.assignment_id} className="flex flex-wrap items-center gap-3 py-4">
                      <div className="min-w-52 flex-1">
                        <p className="font-semibold">{person.full_name}</p>
                        <p className="text-sm text-muted">
                          {person.designation}, {person.department} · Removed {dayOf(person.removed_at)}
                        </p>
                        <p className="text-sm break-words">Reason: {person.reason}</p>
                      </div>
                      <Button
                        look="secondary"
                        aria-label={`Restore ${person.full_name}`}
                        busy={change.isPending}
                        onClick={() =>
                          change.save({
                            path: `/hr/joiners/${person.assignment_id}/restore`,
                            success: `${person.full_name} is back in Candidates`,
                          })
                        }
                      >
                        Restore
                      </Button>
                    </li>
                  ))}
                </ul>
              </Card>
            )}
            <Pager total={total} size={PAGE_SIZE} offset={offset} onChange={setOffset} />
          </>
        )}
      </Loaded>
    </div>
  );
}

import { ArrowLeft } from "lucide-react";
import { Link } from "react-router-dom";

import { useToday } from "../../api/hooks";
import type { PersonProgress } from "../../api/types";
import { FullList } from "../../components/FullList";
import { Empty, Loaded } from "../../components/ui";
import { PeopleProgress, PersonRow, byRole } from "./PeopleProgress";
import { useFilters } from "./useFilters";

function OpenList({ people }: { people: PersonProgress[] }) {
  const { values, offset, set, setOffset, clear } = useFilters(["list", "only", "search", "rows"]);
  if (values.list !== "team") return null;
  const roles = byRole(people).map(([role]) => role);
  return (
    <FullList
      {...{ values, offset, set, setOffset }}
      onClose={clear}
      title="How candidates are doing"
      items={people.filter((p) => !roles.includes(values.only) || p.role === values.only)}
      row={(p) => <PersonRow key={p.assignment_id} person={p} showRole />}
      words={(p) => `${p.full_name} ${p.role}`}
      choices={roles.toSorted().map((role) => [role, role])}
    />
  );
}

/** Everyone's score by role. Only HR can open this. */
export function CandidateProgress() {
  return (
    <div className="space-y-4">
      <Link to="/hr/candidates" className="inline-flex items-center gap-1.5 font-semibold text-brand">
        <ArrowLeft size={16} aria-hidden /> Candidates
      </Link>
      <Loaded query={useToday()}>
        {({ progress }) =>
          progress.length === 0 ? (
            <Empty>Nobody is being onboarded right now.</Empty>
          ) : (
            <>
              <PeopleProgress people={progress} />
              <OpenList people={progress} />
            </>
          )
        }
      </Loaded>
    </div>
  );
}

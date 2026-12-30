import {
  ChartNoAxesColumn,
  CircleHelp,
  FileStack,
  FlaskConical,
  House,
  ListTodo,
  MessageSquareText,
  ShieldAlert,
  UserPlus,
  Users,
} from "lucide-react";
import { useState } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";

import { useEscalations, useSuggestedNotes, useTemplates, useWork } from "../api/hooks";
import type { HrAnswer, Me } from "../api/types";
import { AskDrawer } from "../components/AskDrawer";
import { SideShell } from "../components/SideShell";
import { Tour, useTour } from "../components/Tour";
import { Button, ButtonLink } from "../components/ui";
import { CandidateProgress } from "../features/hr/CandidateProgress";
import { CandidateView } from "../features/hr/CandidateView";
import { CandidatesView } from "../features/hr/CandidatesView";
import { DemoDrawer } from "../features/hr/DemoDrawer";
import { DepartmentsView } from "../features/hr/DepartmentsView";
import { EscalationsView } from "../features/hr/EscalationsView";
import { HomeView } from "../features/hr/HomeView";
import { HrNotesView } from "../features/hr/HrNotesView";
import { NewCandidate } from "../features/hr/NewCandidate";
import { CandidateSheet } from "../features/hr/sheet/CandidateSheet";
import { TemplatesView } from "../features/hr/TemplatesView";
import { WorkView } from "../features/hr/WorkView";
import { hrStops } from "../features/hr/tourStops";

export type OpenHrJoiner = (assignmentId: string, taskId?: string | null) => void;

const examples = [
  "Where are the onboarding bottlenecks?",
  "Which department needs help?",
  "Who is waiting on IT?",
];

/** Addresses from before the HR pages moved, so saved links still work. */
function OldAddress() {
  const { pathname, search } = useLocation();
  const params = new URLSearchParams(search);
  const joiner = params.get("joiner");
  if (joiner) {
    const task = params.get("task");
    return <Navigate to={`/hr/candidates/${joiner}${task ? `?task=${task}` : ""}`} replace />;
  }
  const moved: Record<string, string> = {
    "/joiners": "/hr/candidates",
    "/work": "/hr/work",
    "/notes": "/hr/notes",
  };
  return <Navigate to={{ pathname: moved[pathname] ?? "/hr", search }} replace />;
}

export function HrDashboard({ me }: { me: Me }) {
  const [panel, setPanel] = useState<"ask" | "demo" | null>(null);
  const [tour, setTour] = useTour(me.id);
  const navigate = useNavigate();
  const work = useWork({ for_hr: "true" });
  const waiting = useEscalations({ status: "pending" });
  const suggested = useSuggestedNotes();
  const plans = useTemplates();
  const close = () => setPanel(null);
  const open: OpenHrJoiner = (assignmentId, taskId) => {
    close();
    navigate(`/hr/candidates/${assignmentId}${taskId ? `?task=${taskId}` : ""}`);
  };

  const tabs = [
    { to: "/hr", label: "Home", icon: House, end: true },
    { to: "/hr/departments", label: "Departments", icon: ChartNoAxesColumn },
    { to: "/hr/candidates", label: "Candidates", icon: Users },
    {
      to: "/hr/escalations",
      label: "Escalations",
      icon: ShieldAlert,
      count: waiting.data?.total,
    },
    {
      to: "/hr/templates",
      label: "Templates",
      icon: FileStack,
      count: plans.data?.filter((t) => ["returned", "declined"].includes(t.status)).length,
    },
    { to: "/hr/work", label: "Work", icon: ListTodo, count: work.data?.total },
    {
      to: "/hr/notes",
      label: "Notes",
      icon: MessageSquareText,
      count: suggested.data?.items.filter((n) => !n.last_note_at).length,
    },
  ];
  const homeActions = (
    <>
      <Button look="quiet" onClick={() => setTour(true)}>
        <CircleHelp size={16} aria-hidden /> Show me around
      </Button>
      {me.demo_controls && (
        <Button look="quiet" onClick={() => setPanel("demo")}>
          <FlaskConical size={16} aria-hidden /> Demo controls
        </Button>
      )}
      <span data-tour="add">
        <ButtonLink look="accent" to="/hr/candidates/new">
          <UserPlus size={16} aria-hidden /> Add candidate
        </ButtonLink>
      </span>
    </>
  );

  return (
    <SideShell me={me} tabs={tabs} onAsk={() => setPanel("ask")}>
      <Routes>
        <Route path="/hr" element={
            <HomeView
              me={me}
              actions={homeActions}
              tour={tour && !panel && <Tour stops={hrStops} onClose={() => setTour(false)} />}
            />
          } />
        <Route path="/hr/candidates" element={<CandidatesView />} />
        <Route path="/hr/departments" element={<DepartmentsView />} />
        <Route path="/hr/candidates/progress" element={<CandidateProgress />} />
        <Route path="/hr/candidates/new" element={<NewCandidate />} />
        <Route path="/hr/candidates/sheet" element={<CandidateSheet />} />
        <Route path="/hr/candidates/:id" element={<CandidateView />} />
        <Route path="/hr/escalations" element={<EscalationsView />} />
        <Route path="/hr/templates" element={<TemplatesView />} />
        <Route path="/hr/work" element={<WorkView onOpen={open} />} />
        <Route path="/hr/notes" element={<HrNotesView />} />
        <Route path="*" element={<OldAddress />} />
      </Routes>

      {panel === "demo" && (
        <DemoDrawer
          onAdd={(chosen) => {
            close();
            navigate(`/hr/candidates/new?${new URLSearchParams({ ...chosen })}`);
          }}
          onClose={close}
        />
      )}
      {panel === "ask" && (
        <AskDrawer<HrAnswer>
          title="Ask about onboarding"
          path="/hr/ask"
          examples={examples}
          from="everyone's onboarding records"
          onClose={close}
        >
          {({ citations }) => {
            const people = citations.filter((c) => c.assignment_id);
            const facts = citations.filter((c) => !c.assignment_id);
            return (
              <>
                {facts.length > 0 && (
                  <div>
                    <h3 className="font-semibold">Based on</h3>
                    <ul className="list-disc space-y-1 pl-5 text-sm">
                      {facts.map((fact) => (
                        <li key={fact.text}>{fact.text}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {people.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {people.map((person) => (
                      <Button
                        key={person.assignment_id}
                        look="secondary"
                        onClick={() => open(person.assignment_id!)}
                      >
                        Open {person.text}
                      </Button>
                    ))}
                  </div>
                )}
              </>
            );
          }}
        </AskDrawer>
      )}
    </SideShell>
  );
}

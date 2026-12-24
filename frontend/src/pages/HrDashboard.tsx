import { BarChart3, FlaskConical, ListTodo, MessageSquareText, UserPlus, Users } from "lucide-react";
import { useState } from "react";
import { Navigate, Route, Routes, useLocation, useSearchParams } from "react-router-dom";

import { useSuggestedNotes, useWork } from "../api/hooks";
import type { HrAnswer, Me } from "../api/types";
import { AskDrawer } from "../components/AskDrawer";
import { Shell } from "../components/Shell";
import { Button } from "../components/ui";
import { AddJoiner, type Suggested } from "../features/hr/AddJoiner";
import { DemoDrawer } from "../features/hr/DemoDrawer";
import { HrJoinerDrawer } from "../features/hr/HrJoinerDrawer";
import { HrNotesView } from "../features/hr/HrNotesView";
import { JoinersView } from "../features/hr/JoinersView";
import { OverviewView } from "../features/hr/OverviewView";
import { WorkView } from "../features/hr/WorkView";

export type OpenHrJoiner = (assignmentId: string, taskId?: string | null) => void;

type Panel = { name: "ask" | "demo" } | { name: "add"; suggested?: Suggested };

const examples = [
  "Where are the onboarding bottlenecks?",
  "Which department needs help?",
  "Who is waiting on IT?",
];

export function HrDashboard({ me }: { me: Me }) {
  const [panel, setPanel] = useState<Panel | null>(null);
  const [params, setParams] = useSearchParams();
  const { search } = useLocation();
  const work = useWork({ for_hr: "true" });
  const suggested = useSuggestedNotes();
  const joinerId = params.get("joiner");

  // Filters stay in the address, so closing a joiner returns to the same list.
  const show = (assignmentId: string | null, taskId?: string | null) => {
    setPanel(null);
    setParams((current) => {
      const next = new URLSearchParams(current);
      next.delete("joiner");
      next.delete("task");
      if (assignmentId) next.set("joiner", assignmentId);
      if (taskId) next.set("task", taskId);
      return next;
    });
  };
  const open: OpenHrJoiner = (assignmentId, taskId) => show(assignmentId, taskId);
  const close = () => setPanel(null);

  const tabs = [
    { to: "/overview", label: "Overview", icon: BarChart3 },
    { to: "/joiners", label: "Joiners", icon: Users },
    { to: "/work", label: "Work", icon: ListTodo, count: work.data?.total },
    {
      to: "/notes",
      label: "Notes",
      icon: MessageSquareText,
      count: suggested.data?.items.filter((n) => !n.last_note_at).length,
    },
  ];
  const add = (
    <Button look="secondary" onClick={() => setPanel({ name: "add" })}>
      <UserPlus size={16} aria-hidden /> Add new joiner
    </Button>
  );
  const overviewActions = (
    <>
      {me.demo_controls && (
        <Button look="quiet" onClick={() => setPanel({ name: "demo" })}>
          <FlaskConical size={16} aria-hidden /> Demo controls
        </Button>
      )}
      {add}
    </>
  );

  return (
    <Shell me={me} tabs={tabs} onAsk={() => setPanel({ name: "ask" })}>
      <Routes>
        <Route path="/overview" element={<OverviewView actions={overviewActions} />} />
        <Route path="/joiners" element={<JoinersView onOpen={open} actions={add} />} />
        <Route path="/work" element={<WorkView onOpen={open} />} />
        <Route path="/notes" element={<HrNotesView />} />
        <Route path="*" element={<Navigate to={{ pathname: "/overview", search }} replace />} />
      </Routes>

      {joinerId && !panel && (
        <HrJoinerDrawer
          key={joinerId}
          assignmentId={joinerId}
          taskId={params.get("task")}
          onClose={() => show(null)}
        />
      )}
      {panel?.name === "add" && (
        <AddJoiner suggested={panel.suggested} onAdded={(id) => open(id)} onClose={close} />
      )}
      {panel?.name === "demo" && (
        <DemoDrawer onAdd={(chosen) => setPanel({ name: "add", suggested: chosen })} onClose={close} />
      )}
      {panel?.name === "ask" && (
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
    </Shell>
  );
}

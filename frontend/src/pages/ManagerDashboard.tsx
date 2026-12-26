import { Bell, FileStack, MessageSquareText, Users } from "lucide-react";
import { useState } from "react";
import { Navigate, Route, Routes, useLocation, useSearchParams } from "react-router-dom";

import { useAlerts, useNotes, useTemplates } from "../api/hooks";
import type { Me, TeamAnswer } from "../api/types";
import { AskDrawer } from "../components/AskDrawer";
import { Shell } from "../components/Shell";
import { Button } from "../components/ui";
import { AlertsView } from "../features/manager/AlertsView";
import { JoinerDrawer } from "../features/manager/JoinerDrawer";
import { NotesView } from "../features/manager/NotesView";
import { PlansView } from "../features/manager/PlansView";
import { TeamView } from "../features/manager/TeamView";

export type OpenJoiner = (assignmentId: string, taskId?: string | null) => void;

const examples = ["Who needs attention?", "What is waiting on me?", "Who is waiting on IT?"];

export function ManagerDashboard({ me }: { me: Me }) {
  const [asking, setAsking] = useState(false);
  const [params, setParams] = useSearchParams();
  const { search } = useLocation();
  const alerts = useAlerts();
  const notes = useNotes();
  const plans = useTemplates("/manager/templates");
  const joinerId = params.get("joiner");

  const openJoiner: OpenJoiner = (assignmentId, taskId) => {
    setAsking(false);
    setParams({ joiner: assignmentId, ...(taskId ? { task: taskId } : {}) });
  };
  const tabs = [
    { to: "/team", label: "My team", icon: Users },
    {
      to: "/alerts",
      label: "Alerts",
      icon: Bell,
      count: alerts.data?.filter((a) => a.status === "open").length,
    },
    {
      to: "/notes",
      label: "HR notes",
      icon: MessageSquareText,
      count: notes.data?.filter((n) => !n.read).length,
    },
    // Only managers whom HR has asked to write a plan need this page.
    ...(plans.data?.length
      ? [
          {
            to: "/plans",
            label: "Role plans",
            icon: FileStack,
            count: plans.data.filter((t) => t.status === "with_manager").length,
          },
        ]
      : []),
  ];

  return (
    <Shell me={me} tabs={tabs} onAsk={() => setAsking(true)}>
      <Routes>
        <Route path="/team" element={<TeamView onOpen={openJoiner} />} />
        <Route path="/alerts" element={<AlertsView onOpen={openJoiner} />} />
        <Route path="/notes" element={<NotesView />} />
        <Route path="/plans" element={<PlansView />} />
        <Route path="*" element={<Navigate to={{ pathname: "/team", search }} replace />} />
      </Routes>

      {joinerId && (
        <JoinerDrawer
          key={joinerId}
          assignmentId={joinerId}
          taskId={params.get("task")}
          onClose={() => setParams({})}
        />
      )}
      {asking && (
        <AskDrawer<TeamAnswer>
          title="Ask about your team"
          path="/manager/ask"
          examples={examples}
          from="your team's onboarding records"
          onClose={() => setAsking(false)}
        >
          {({ citations }) =>
            citations.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {citations.map((person) => (
                  <Button
                    key={person.assignment_id}
                    look="secondary"
                    onClick={() => openJoiner(person.assignment_id)}
                  >
                    Open {person.name}
                  </Button>
                ))}
              </div>
            )
          }
        </AskDrawer>
      )}
    </Shell>
  );
}

import { Bell, ClipboardCheck, FileStack, House, MessageCircleHeart, MessageSquareText } from "lucide-react";
import { useState } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";

import { useAlerts, useNotes, useReviews, useTemplates } from "../api/hooks";
import type { Me, TeamAnswer } from "../api/types";
import { AskDrawer } from "../components/AskDrawer";
import { SideShell } from "../components/SideShell";
import { Button } from "../components/ui";
import { AlertsView } from "../features/manager/AlertsView";
import { JoinerView } from "../features/manager/JoinerView";
import { NotesView } from "../features/manager/NotesView";
import { Overview } from "../features/manager/Overview";
import { PlansView } from "../features/manager/PlansView";
import { ReviewsView } from "../features/manager/ReviewsView";
import { FeedbackView } from "../features/staff/FeedbackView";

const examples = ["Who needs attention?", "What is waiting on me?", "Who is waiting on IT?"];

/** Addresses from before these pages moved, so saved links still work. */
function OldAddress() {
  const { pathname, search } = useLocation();
  const params = new URLSearchParams(search);
  const joiner = params.get("joiner");
  if (joiner) {
    const task = params.get("task");
    return <Navigate to={`/manager/joiners/${joiner}${task ? `?task=${task}` : ""}`} replace />;
  }
  const moved: Record<string, string> = {
    "/alerts": "/manager/escalations",
    "/notes": "/manager/notes",
    "/plans": "/manager/plans",
  };
  return <Navigate to={moved[pathname] ?? "/manager"} replace />;
}

export function ManagerDashboard({ me }: { me: Me }) {
  const [asking, setAsking] = useState(false);
  const navigate = useNavigate();
  const alerts = useAlerts();
  const notes = useNotes();
  const reviews = useReviews();
  const plans = useTemplates("/manager/templates");
  const tabs = [
    { to: "/manager", label: "Overview", icon: House, end: true },
    {
      to: "/manager/escalations",
      label: "Alerts",
      icon: Bell,
      count: alerts.data?.filter((a) => a.status === "open").length,
    },
    { to: "/manager/feedback", label: "Feedback", icon: MessageCircleHeart },
    {
      to: "/manager/notes",
      label: "HR notes",
      icon: MessageSquareText,
      count: notes.data?.filter((n) => !n.read).length,
    },
    {
      to: "/manager/reviews",
      label: "90-day reviews",
      icon: ClipboardCheck,
      count: reviews.data?.people.filter((p) => !p.rating).length,
    },
    // Only managers whom HR has asked to write a plan need this page.
    ...(plans.data?.length
      ? [
          {
            to: "/manager/plans",
            label: "Role plans",
            icon: FileStack,
            count: plans.data.filter((t) => t.status === "with_manager").length,
          },
        ]
      : []),
  ];

  return (
    <SideShell me={me} tabs={tabs} onAsk={() => setAsking(true)}>
      <Routes>
        <Route path="/manager" element={<Overview />} />
        <Route path="/manager/joiners/:id" element={<JoinerView />} />
        <Route path="/manager/escalations" element={<AlertsView />} />
        <Route path="/manager/feedback" element={<FeedbackView side="manager" />} />
        <Route path="/manager/notes" element={<NotesView />} />
        <Route path="/manager/reviews" element={<ReviewsView />} />
        <Route path="/manager/plans" element={<PlansView />} />
        <Route path="*" element={<OldAddress />} />
      </Routes>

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
                    onClick={() => {
                      setAsking(false);
                      navigate(`/manager/joiners/${person.assignment_id}`);
                    }}
                  >
                    Open {person.name}
                  </Button>
                ))}
              </div>
            )
          }
        </AskDrawer>
      )}
    </SideShell>
  );
}

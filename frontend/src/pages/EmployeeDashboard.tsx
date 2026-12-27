import { ClipboardCheck, FolderOpen, House, LifeBuoy, Users } from "lucide-react";
import { useState } from "react";
import { Navigate, Route, Routes, useLocation, useSearchParams } from "react-router-dom";

import type { Me } from "../api/types";
import { useSupport, useSurveys } from "../api/hooks";
import { SideShell } from "../components/SideShell";
import { Assistant } from "../features/joiner/Assistant";
import { CheckIns } from "../features/joiner/CheckIns";
import { Documents } from "../features/joiner/Documents";
import { JourneyView } from "../features/joiner/JourneyView";
import { MyBuddies } from "../features/joiner/MyBuddies";
import { SupportView } from "../features/joiner/SupportView";
import { TaskDrawer } from "../features/joiner/TaskDrawer";

/** The small numbers say that something new is waiting for them there. */
function useJoinerTabs(on: boolean) {
  const surveys = useSurveys(on);
  const support = useSupport(on);
  if (!on) return [];
  const unseen =
    (support.data?.interventions.filter((i) => i.status === "open").length ?? 0) +
    (support.data?.hr_notes.filter((n) => !n.acknowledged).length ?? 0);
  return [
    { to: "/journey", label: "Home", icon: House },
    {
      to: "/check-ins",
      label: "Check-ins",
      icon: ClipboardCheck,
      count: surveys.data?.filter((s) => s.state === "open").length,
    },
    { to: "/documents", label: "Files and guides", icon: FolderOpen },
    { to: "/support", label: "Get help", icon: LifeBuoy, count: unseen },
  ];
}
const buddyTab = { to: "/my-buddies", label: "My buddies", icon: Users };

export function EmployeeDashboard({ me }: { me: Me }) {
  const [asking, setAsking] = useState(false);
  const [params, setParams] = useSearchParams();
  const { search } = useLocation();
  const taskId = params.get("task");
  const tabs = [...useJoinerTabs(me.has_onboarding), ...(me.is_buddy ? [buddyTab] : [])];

  const openTask = (id: string) => {
    setAsking(false);
    setParams({ task: id });
  };

  return (
    <SideShell me={me} tabs={tabs} onAsk={me.has_onboarding ? () => setAsking(true) : undefined}>
        {tabs.length === 0 ? (
          <p className="rounded-xl border border-line bg-white p-6">
            You do not have an onboarding plan or anyone to support right now.
          </p>
        ) : (
          <Routes>
            {me.has_onboarding && (
              <>
                <Route path="/journey" element={<JourneyView me={me} onOpenTask={openTask} />} />
                <Route path="/support" element={<SupportView />} />
                <Route path="/documents" element={<Documents />} />
                <Route path="/check-ins" element={<CheckIns />} />
              </>
            )}
            {me.is_buddy && <Route path="/my-buddies" element={<MyBuddies />} />}
            <Route
              path="*"
              element={<Navigate to={{ pathname: tabs[0]!.to, search }} replace />}
            />
          </Routes>
        )}

      {taskId && me.has_onboarding && (
        <TaskDrawer key={taskId} taskId={taskId} onClose={() => setParams({})} />
      )}
      {asking && <Assistant onClose={() => setAsking(false)} onOpenTask={openTask} />}
    </SideShell>
  );
}

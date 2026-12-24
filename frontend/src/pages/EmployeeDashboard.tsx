import { BookOpen, ClipboardCheck, LifeBuoy, Map, Users } from "lucide-react";
import { useState } from "react";
import { Navigate, Route, Routes, useLocation, useSearchParams } from "react-router-dom";

import type { Me } from "../api/types";
import { Shell } from "../components/Shell";
import { Assistant } from "../features/joiner/Assistant";
import { CheckIns } from "../features/joiner/CheckIns";
import { Documents } from "../features/joiner/Documents";
import { JourneyView } from "../features/joiner/JourneyView";
import { MyBuddies } from "../features/joiner/MyBuddies";
import { SupportView } from "../features/joiner/SupportView";
import { TaskDrawer } from "../features/joiner/TaskDrawer";

const joinerTabs = [
  { to: "/journey", label: "My journey", icon: Map },
  { to: "/support", label: "Support & buddy", icon: LifeBuoy },
  { to: "/documents", label: "Documents", icon: BookOpen },
  { to: "/check-ins", label: "Check-ins", icon: ClipboardCheck },
];
const buddyTab = { to: "/my-buddies", label: "My buddies", icon: Users };

export function EmployeeDashboard({ me }: { me: Me }) {
  const [asking, setAsking] = useState(false);
  const [params, setParams] = useSearchParams();
  const { search } = useLocation();
  const taskId = params.get("task");
  const tabs = [...(me.has_onboarding ? joinerTabs : []), ...(me.is_buddy ? [buddyTab] : [])];

  const openTask = (id: string) => {
    setAsking(false);
    setParams({ task: id });
  };

  return (
    <Shell me={me} tabs={tabs} onAsk={me.has_onboarding ? () => setAsking(true) : undefined}>
        {tabs.length === 0 ? (
          <p className="rounded-xl border border-line bg-white p-6">
            {me.role === "employee"
              ? "You do not have an onboarding plan or anyone to support right now."
              : "Your dashboard is not ready yet. It is being built next."}
          </p>
        ) : (
          <Routes>
            {me.has_onboarding && (
              <>
                <Route path="/journey" element={<JourneyView onOpenTask={openTask} />} />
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
    </Shell>
  );
}

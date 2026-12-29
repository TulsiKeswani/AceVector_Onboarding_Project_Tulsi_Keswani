import { ClipboardCheck, FolderOpen, Handshake, House, ShieldCheck, UserRound, Users } from "lucide-react";
import { useState } from "react";
import { Navigate, Route, Routes, useLocation, useSearchParams } from "react-router-dom";

import type { Me, NewItem } from "../api/types";
import { useNews, useSurveys } from "../api/hooks";
import { TopShell } from "../components/TopShell";
import { Assistant } from "../features/joiner/Assistant";
import { BuddyView } from "../features/joiner/BuddyView";
import { CheckIns } from "../features/joiner/CheckIns";
import { Documents } from "../features/joiner/Documents";
import { HrView } from "../features/joiner/HrView";
import { JourneyView } from "../features/joiner/JourneyView";
import { ManagerView } from "../features/joiner/ManagerView";
import { MyBuddies } from "../features/joiner/MyBuddies";
import { PlanView } from "../features/joiner/PlanView";
import { TaskDrawer } from "../features/joiner/TaskDrawer";
import { newsPage } from "../features/joiner/news";

/** The small numbers say that something new is waiting for them there. */
function useJoinerTabs(on: boolean) {
  const surveys = useSurveys(on);
  const news = useNews(on).data ?? [];
  if (!on) return [];
  const count = (section: NewItem["section"]) => news.filter((n) => n.section === section).length;
  return [
    { to: "/journey", label: "Home", icon: House },
    { to: newsPage.files, label: "Resources", icon: FolderOpen, count: count("files") },
    { to: newsPage.manager, label: "Manager", icon: UserRound, count: count("manager") },
    { to: newsPage.buddy, label: "Buddy", icon: Handshake, count: count("buddy") },
    { to: newsPage.hr, label: "HR", icon: ShieldCheck, count: count("hr") },
    {
      to: "/check-ins",
      label: "Check-ins",
      icon: ClipboardCheck,
      count: surveys.data?.filter((s) => s.state === "open").length,
    },
  ];
}
const buddyTab = { to: "/my-buddies", label: "My buddies", icon: Users };

export function EmployeeDashboard({ me }: { me: Me }) {
  const [asking, setAsking] = useState(false);
  const [params, setParams] = useSearchParams();
  const { search } = useLocation();
  const taskId = params.get("task");
  const tabs = [...useJoinerTabs(me.has_onboarding), ...(me.is_buddy ? [buddyTab] : [])];

  const closeTask = () =>
    setParams((now) => {
      now.delete("task");
      return now;
    });
  const openTask = (id: string) => {
    setAsking(false);
    setParams((now) => {
      now.set("task", id);
      return now;
    });
  };

  return (
    <TopShell me={me} tabs={tabs} onAsk={me.has_onboarding ? () => setAsking(true) : undefined}>
        {tabs.length === 0 ? (
          <p className="rounded-xl border border-line bg-white p-6">
            You do not have an onboarding plan or anyone to support right now.
          </p>
        ) : (
          <Routes>
            {me.has_onboarding && (
              <>
                <Route path="/journey" element={<JourneyView me={me} onOpenTask={openTask} busy={taskId !== null || asking} />} />
                <Route path="/journey/plan" element={<PlanView onOpenTask={openTask} />} />
                <Route path={newsPage.manager} element={<ManagerView />} />
                <Route path={newsPage.buddy} element={<BuddyView />} />
                <Route path={newsPage.hr} element={<HrView />} />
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
        <TaskDrawer
          key={taskId}
          taskId={taskId}
          onClose={closeTask}
          onAsk={() => {
            closeTask();
            setAsking(true);
          }}
          sample={me.is_sample}
        />
      )}
      {asking && <Assistant onClose={() => setAsking(false)} onOpenTask={openTask} />}
    </TopShell>
  );
}

import { useQueryClient } from "@tanstack/react-query";
import { BookOpen, ClipboardCheck, LifeBuoy, LogOut, Map, Sparkles, Users } from "lucide-react";
import { useState } from "react";
import { NavLink, Navigate, Route, Routes, useLocation, useSearchParams } from "react-router-dom";

import { api } from "../api/client";
import { endSession } from "../api/session";
import type { Me } from "../api/types";
import { useToast } from "../components/Toast";
import { Button } from "../components/ui";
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
  const queries = useQueryClient();
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const [params, setParams] = useSearchParams();
  const { search } = useLocation();
  const taskId = params.get("task");
  const tabs = [...(me.has_onboarding ? joinerTabs : []), ...(me.is_buddy ? [buddyTab] : [])];

  const openTask = (id: string) => {
    setAsking(false);
    setParams({ task: id });
  };
  const signOut = async () => {
    try {
      await api.post("/auth/logout");
      endSession(queries);
    } catch {
      toast("We could not sign you out. Please try again.", "error");
    }
  };

  return (
    <div className="min-h-dvh">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-3">
          <p className="font-bold">
            AceVector <span className="text-brand">Onboarding</span>
          </p>
          <div className="flex items-center gap-2">
            <span className="hidden text-sm text-muted sm:inline">{me.full_name}</span>
            {me.has_onboarding && (
              <Button onClick={() => setAsking(true)}>
                <Sparkles size={16} aria-hidden /> Ask <span className="hidden sm:inline">a question</span>
              </Button>
            )}
            <Button look="secondary" onClick={signOut} aria-label="Sign out" title="Sign out">
              <LogOut size={16} aria-hidden />
            </Button>
          </div>
        </div>
        <nav aria-label="Main" className="mx-auto flex max-w-5xl px-1 sm:gap-1 sm:px-2">
          {tabs.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex flex-1 flex-col items-center gap-1 border-b-2 px-1 py-2 text-center text-xs font-semibold sm:flex-none sm:flex-row sm:gap-2 sm:px-3 sm:py-3 sm:text-sm ${isActive ? "border-brand text-brand" : "border-transparent text-muted hover:text-ink"}`
              }
            >
              <Icon size={16} aria-hidden /> {label}
            </NavLink>
          ))}
        </nav>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-6">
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
      </main>

      {taskId && me.has_onboarding && (
        <TaskDrawer key={taskId} taskId={taskId} onClose={() => setParams({})} />
      )}
      {asking && <Assistant onClose={() => setAsking(false)} onOpenTask={openTask} />}
    </div>
  );
}

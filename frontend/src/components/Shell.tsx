import { useQueryClient } from "@tanstack/react-query";
import { LogOut, type LucideIcon, Sparkles } from "lucide-react";
import { type ReactNode, useEffect } from "react";
import { NavLink, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import { endSession } from "../api/session";
import type { Me } from "../api/types";
import { useToast } from "./Toast";
import { Button } from "./ui";

export interface Tab {
  to: string;
  label: string;
  icon: LucideIcon;
  /** Shown as a small number when something is waiting. */
  count?: number;
  /** Only this exact address counts, not the pages below it. */
  end?: boolean;
}

/** Tells people which of the dashboards they are looking at. */
export function dashboardName(me: Me): string {
  if (me.role === "hr") return "HR dashboard";
  if (me.role === "manager") return "Hiring manager dashboard";
  return me.has_onboarding ? "New joiner dashboard" : "Buddy dashboard";
}

/** Names the browser tab, and returns what the sign-out button does. */
export function useSignOut(me: Me) {
  const queries = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  const dashboard = dashboardName(me);
  useEffect(() => {
    document.title = `${dashboard} | AceVector Onboarding`;
  }, [dashboard]);
  return async () => {
    try {
      await api.post("/auth/logout");
      endSession(queries);
      navigate("/");
    } catch {
      toast("We could not sign you out. Please try again.", "error");
    }
  };
}

/** The header, tabs and page area shared by every dashboard. */
export function Shell({ me, tabs, onAsk, children }: {
  me: Me;
  tabs: Tab[];
  onAsk?: () => void;
  children: ReactNode;
}) {
  const signOut = useSignOut(me);
  return (
    <div className="min-h-dvh">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-3">
          <div className="min-w-0">
            <p className="font-bold">
              AceVector <span className="text-brand">Onboarding</span>
            </p>
            <p className="mt-1 inline-block rounded-md bg-brand px-2 py-0.5 text-sm font-semibold text-white">
              {dashboardName(me)}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span className="hidden text-right text-sm sm:block">
              <span className="block font-semibold">{me.full_name}</span>
              <span className="block text-muted">{me.designation}</span>
            </span>
            {onAsk && (
              <Button onClick={onAsk}>
                <Sparkles size={16} aria-hidden />
                <span>
                  Ask <span className="hidden sm:inline">a question</span>
                </span>
              </Button>
            )}
            <Button look="secondary" onClick={signOut} aria-label="Sign out" title="Sign out">
              <LogOut size={16} aria-hidden />
              <span className="hidden md:inline">Sign out</span>
            </Button>
          </div>
        </div>
        <nav aria-label="Main" className="mx-auto flex max-w-5xl overflow-x-auto px-1 sm:gap-1 sm:px-2">
          {tabs.map(({ to, label, icon: Icon, count, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex flex-1 flex-col items-center gap-1 border-b-2 px-1 py-2 text-center text-xs font-semibold sm:flex-none sm:flex-row sm:gap-2 sm:px-3 sm:py-3 sm:text-sm ${isActive ? "border-brand text-brand" : "border-transparent text-muted hover:text-ink"}`
              }
            >
              <Icon size={16} aria-hidden />
              <span>
                {label}
                {!!count && (
                  <span className="ml-1.5 rounded-full bg-bad px-1.5 py-0.5 text-xs text-white">
                    {count}
                  </span>
                )}
              </span>
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">{children}</main>
    </div>
  );
}

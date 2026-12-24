import { useQueryClient } from "@tanstack/react-query";
import { LogOut, type LucideIcon, Sparkles } from "lucide-react";
import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";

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
}

/** The header, tabs and page area shared by every dashboard. */
export function Shell({ me, tabs, onAsk, children }: {
  me: Me;
  tabs: Tab[];
  onAsk?: () => void;
  children: ReactNode;
}) {
  const queries = useQueryClient();
  const toast = useToast();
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
            </Button>
          </div>
        </div>
        <nav aria-label="Main" className="mx-auto flex max-w-5xl px-1 sm:gap-1 sm:px-2">
          {tabs.map(({ to, label, icon: Icon, count }) => (
            <NavLink
              key={to}
              to={to}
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

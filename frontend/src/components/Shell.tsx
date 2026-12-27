import { useQueryClient } from "@tanstack/react-query";
import type { LucideIcon } from "lucide-react";
import { useEffect } from "react";
import { useNavigate } from "react-router-dom";

import { api } from "../api/client";
import { endSession } from "../api/session";
import type { Me } from "../api/types";
import { useToast } from "./Toast";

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

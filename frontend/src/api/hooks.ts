import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useToast } from "../components/Toast";
import { ApiError, NetworkError, api } from "./client";
import type {
  ActionItem,
  Alert,
  BuddyOption,
  BuddyThread,
  JoinerCard,
  JoinerDetail,
  Journey,
  ManagerNote,
  Me,
  Mentoring,
  Resource,
  Saved,
  Support,
  Survey,
} from "./types";

function useData<T>(path: string) {
  return useQuery({ queryKey: [path], queryFn: () => api.get<T>(path) });
}

/** The signed-in person, or null when signed out. */
export function useMe() {
  return useQuery({
    queryKey: ["me"],
    staleTime: Infinity,
    queryFn: async () => {
      try {
        return await api.get<Me>("/auth/me");
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }
    },
  });
}

export const useJourney = () => useData<Journey>("/me/journey");
export const useSupport = () => useData<Support>("/me/support");
export const useResources = () => useData<Resource[]>("/me/resources");
export const useSurveys = () => useData<Survey[]>("/me/surveys");
export const useBuddyThread = () => useData<BuddyThread>("/me/buddy");
export const useMentoring = () => useData<Mentoring>("/mentoring");

export const useTeam = () => useData<JoinerCard[]>("/manager/joiners?limit=100");
export const useActions = () => useData<ActionItem[]>("/manager/actions");
export const useAlerts = () => useData<Alert[]>("/manager/alerts?limit=50");
export const useNotes = () => useData<ManagerNote[]>("/manager/notes?limit=50");
export const useJoiner = (id: string) => useData<JoinerDetail>(`/manager/joiners/${id}`);
export const useBuddyOptions = (id: string) =>
  useData<BuddyOption[]>(`/manager/joiners/${id}/buddy-options`);

interface ChangeRequest {
  path: string;
  body?: unknown;
  method?: "POST" | "DELETE";
  /** Shown when the change is saved. */
  success: string;
}

/**
 * Saves a change, then reloads everything on screen.
 * Each click gets one key that its automatic retries reuse, so nothing is ever saved twice.
 */
export function useChange() {
  const queries = useQueryClient();
  const toast = useToast();
  const mutation = useMutation({
    mutationFn: ({ method = "POST", path, body, key }: ChangeRequest & { key: string }) =>
      api.change<Saved>(method, path, key, body),
    retry: (count, error) => error instanceof NetworkError && count < 2,
    onSuccess: (_, { success }) => toast(success),
    onError: (error) => toast(error.message, "error"),
    // Reload after errors too, because the screen may be out of date.
    onSettled: () => queries.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "me" }),
  });
  return {
    isPending: mutation.isPending,
    save: (change: ChangeRequest, onSaved?: () => void) =>
      mutation.mutate({ ...change, key: crypto.randomUUID() }, { onSuccess: () => onSaved?.() }),
  };
}

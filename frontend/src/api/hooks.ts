import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useToast } from "../components/Toast";
import { ApiError, NetworkError, api } from "./client";
import type {
  ActionItem,
  Alert,
  Brief,
  BuddyOption,
  BuddyThread,
  CompanyDocument,
  CompanySettings,
  DemoOptions,
  Escalation,
  Guide,
  HomeLayout,
  HrCompanyDocuments,
  HrJoiner,
  HrJoinerDetail,
  FeedbackInsights,
  HrOptions,
  JoinerCard,
  JoinerDetail,
  Journey,
  ManagerNote,
  Me,
  Mentoring,
  MessageCard,
  NewItem,
  Overview,
  PlanWriter,
  RemovedJoiner,
  Resource,
  ReviewRow,
  Reviews,
  SampleAccount,
  Saved,
  SentMessage,
  SharedItem,
  Support,
  Survey,
  TeamFigures,
  Template,
  TemplateSummary,
  Today,
  WaitingEmails,
  WorkItem,
} from "./types";

function useData<T>(path: string, enabled = true) {
  return useQuery({ queryKey: [path], queryFn: () => api.get<T>(path), enabled });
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

export const useSampleAccounts = () => useData<SampleAccount[]>("/auth/samples");
export const useJourney = () => useData<Journey>("/me/journey");
export const useSupport = (on = true) => useData<Support>("/me/support", on);
export const useShared = () => useData<SharedItem[]>("/me/shared");
export const useCompanyDocuments = () => useData<CompanyDocument[]>("/company-documents");
export const useHrCompanyDocuments = () => useData<HrCompanyDocuments>("/hr/company-documents");
export const useNews = (on = true) => useData<NewItem[]>("/me/new", on);
/** How to do a task. It rarely changes, so it is asked for once. */
export const useGuide = (taskId: string) =>
  useQuery({
    queryKey: ["guide", taskId],
    queryFn: () => api.post<Guide>(`/assistant/tasks/${taskId}/explain`),
    staleTime: Infinity,
    refetchInterval: false,
  });
export const useSurveys = (on = true) => useData<Survey[]>("/me/surveys", on);
export const useBuddyThread = () => useData<BuddyThread>("/me/buddy");
export const useMentoring = () => useData<Mentoring>("/mentoring");

export const useTeam = () => useData<JoinerCard[]>("/manager/joiners?limit=100");
export const useTeamFigures = () => useData<TeamFigures>("/manager/overview");
export const useActions = () => useData<ActionItem[]>("/manager/actions?limit=100");
export const useAlerts = () => useData<Alert[]>("/manager/alerts?limit=50");
export const useReviews = () => useData<Reviews>("/manager/reviews");
export const useNotes = () => useData<ManagerNote[]>("/manager/notes?limit=50");
export const useJoiner = (id: string) => useData<JoinerDetail>(`/manager/joiners/${id}`);
export const useBuddyOptions = (id: string) =>
  useData<BuddyOption[]>(`/manager/joiners/${id}/buddy-options`);

export const PAGE_SIZE = 20;

/** One page of a list. Empty filters are left out, and the old page stays until the new one loads. */
function usePage<T>(path: string, filters: Record<string, string>, offset = 0) {
  const query = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  query.set("limit", String(PAGE_SIZE));
  query.set("offset", String(offset));
  const url = `${path}?${query}`;
  return useQuery({
    queryKey: [url],
    queryFn: () => api.page<T>(url),
    placeholderData: keepPreviousData,
  });
}

export const useResources = (offset: number) => usePage<Resource>("/me/resources", {}, offset);
export const useOverview = () => useData<Overview>("/hr/overview");
export const useFeedbackInsights = (side: "hr" | "manager") =>
  useData<FeedbackInsights>(`/${side}/feedback-insights`);
export const useHrOptions = () => useData<HrOptions>("/hr/options");
export const useHrJoiner = (id: string) => useData<HrJoinerDetail>(`/hr/joiners/${id}`);
export const useHrJoiners = (filters: Record<string, string>, offset: number) =>
  usePage<HrJoiner>("/hr/joiners", filters, offset);
export const useReviewResults = (filters: Record<string, string>, offset: number) =>
  usePage<ReviewRow>("/hr/reviews", filters, offset);
export const useCompanySettings = () => useData<CompanySettings>("/hr/settings");
export const useRemovedPeople = (offset: number) =>
  usePage<RemovedJoiner>("/hr/joiners/removed", {}, offset);
export const useWork = (filters: Record<string, string>, offset = 0) =>
  usePage<WorkItem>("/hr/work", filters, offset);
/** What HR has to send, one card for each person. */
export const useMessages = (offset = 0) => usePage<MessageCard>("/hr/messages", {}, offset);
export const useSentMessages = (offset: number) =>
  usePage<SentMessage>("/hr/messages/sent", {}, offset);
export const useHomeLayout = (on: boolean) =>
  useData<{ layout: HomeLayout | null }>("/hr/home-layout", on);
export const useToday = () => useData<Today>("/hr/today");
/** The AI's brief for these facts. Asked for once, and again only when the facts change. */
export const useBrief = (today: Today) =>
  useQuery({
    queryKey: ["/hr/today/brief", today.version],
    queryFn: () => api.post<Brief>("/hr/today/brief"),
    enabled: today.brief.degraded && today.figures.joiners > 0,
    staleTime: Infinity,
    retry: false,
  });
export const useEscalations = (filters: Record<string, string>, offset = 0) =>
  usePage<Escalation>("/hr/escalations", filters, offset);
/** Where the signed-in person works on templates. */
export type TemplateHome = "/hr/templates" | "/manager/templates";
export const useTemplates = (home: TemplateHome = "/hr/templates") =>
  useData<TemplateSummary[]>(home);
export const useTemplate = (key: string, home: TemplateHome = "/hr/templates") => {
  const path = `${home}/${encodeURIComponent(key)}`;
  return useQuery({ queryKey: [path], queryFn: () => api.get<Template>(path), enabled: !!key });
};
export const usePlanWriters = (departmentId: string, role: string, template = "") =>
  useData<PlanWriter[]>(
    `/hr/plan-writers?${new URLSearchParams({ department_id: departmentId, role, ...(template && { template }) })}`,
  );
/** Who still needs the email with their sign-up link. */
export const useWaitingEmails = () =>
  useData<WaitingEmails>("/hr/candidate-sheets/waiting-emails");
export const useDemoOptions = () => useData<DemoOptions>("/hr/demo");

interface ChangeRequest {
  path: string;
  body?: unknown;
  method?: "POST" | "DELETE";
  /** Shown when the change is saved. */
  success: string | ((saved: Saved) => string);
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
    onSuccess: (saved, { success }) =>
      toast(typeof success === "string" ? success : success(saved)),
    onError: (error) => toast(error.message, "error"),
    // Reload after errors too, because the screen may be out of date.
    onSettled: () =>
      queries.invalidateQueries({ predicate: ({ queryKey: [name] }) => name !== "me" && name !== "guide" }),
  });
  return {
    isPending: mutation.isPending,
    save: (change: ChangeRequest, onSaved?: (saved: Saved) => void, onFailed?: () => void) =>
      mutation.mutate(
        { ...change, key: crypto.randomUUID() },
        { onSuccess: onSaved, onError: onFailed },
      ),
  };
}

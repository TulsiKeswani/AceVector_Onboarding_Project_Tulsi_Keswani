// Mirrors backend/app/schemas. Change both together.

export type Phase = "pre_joining" | "onboarding" | "post_onboarding";
export type TaskStatus = "not_started" | "in_progress" | "submitted" | "completed";
export type Party = "joiner" | "manager" | "buddy" | "hr" | "it";
export type TaskAction =
  | "start"
  | "complete"
  | "submit"
  | "approve"
  | "request_changes"
  | "request_link"
  | "attach_link";
export type Blocker =
  | "none"
  | "access_delay"
  | "unclear_expectations"
  | "workload"
  | "missing_support";
export type CallStatus = "pending" | "confirmed" | "rescheduled" | "declined";
export type Source = "groq" | "gemini" | "fallback";

export interface Me {
  id: string;
  full_name: string;
  role: "employee" | "manager" | "hr";
  designation: string;
  has_onboarding: boolean;
  is_buddy: boolean;
}

export interface Resource {
  id: string;
  title: string;
  kind: "policy" | "document" | "learning";
  content: string;
  url: string | null;
}

export interface Feedback {
  id: string;
  task_id: string | null;
  author_name: string;
  body: string;
  rating: number | null;
  created_at: string;
}

export interface Task {
  id: string;
  title: string;
  summary: string;
  phase: Phase;
  status: TaskStatus;
  due_date: string;
  due_day: number;
  is_overdue: boolean;
  is_compliance: boolean;
  requires_review: boolean;
  survey_checkpoint: number | null;
  responsible: Party;
  waiting_on: Party | null;
  needs_link: boolean;
  external_link: string | null;
  link_requested: boolean;
  contacts: { relation: "manager" | "buddy" | "hr" | "it"; name: string }[];
  resource: Resource | null;
  feedback: Feedback[];
  actions: TaskAction[];
}

export interface Journey {
  full_name: string;
  designation: string;
  department: string;
  joining_date: string;
  current_day: number;
  phase: Phase;
  completion_percent: number;
  expected_percent: number;
  pace: "on_pace" | "catch_up" | "waiting";
  phases: { phase: Phase; completed: number; total: number }[];
  focus: { title: string; message: string; task_id: string | null };
  tasks: Task[];
}

export interface PersonCard {
  full_name: string;
  designation: string;
  email: string;
}

export interface Intervention {
  id: string;
  type: "one_on_one" | "resource" | "buddy_pairing" | "escalation";
  status: "open" | "acknowledged" | "completed";
  message: string;
  resource_url: string | null;
  scheduled_at: string | null;
  created_at: string;
}

export interface Support {
  manager: PersonCard;
  buddy: PersonCard | null;
  interventions: Intervention[];
  feedback: Feedback[];
  hr_notes: { id: string; body: string; created_at: string; acknowledged: boolean }[];
}

export interface Question {
  id: string;
  question: string;
  answer: string | null;
  created_at: string;
}

export interface Slot {
  id: string;
  starts_at: string;
  ends_at: string;
}

export interface Call extends Slot {
  status: CallStatus;
}

export interface BuddyThread {
  questions: Question[];
  calls: Call[];
  open_slots: Slot[];
}

export interface Survey {
  checkpoint_day: number;
  state: "submitted" | "open" | "upcoming";
  opens_on: string;
  rating: number | null;
  blocker_tag: Blocker | null;
  comment: string | null;
}

export interface MentoredJoiner {
  assignment_id: string;
  full_name: string;
  designation: string;
  current_day: number;
  tasks: Task[];
  questions: Question[];
  calls: Call[];
}

export interface Mentoring {
  joiners: MentoredJoiner[];
  slots: Slot[];
}

export interface Answer {
  answer: string;
  citations: { kind: "task" | "resource"; id: string; title: string }[];
  suggested_tasks: { id: string; title: string }[];
  confidence_band: "low" | "medium" | "high";
  source: Source;
  degraded: boolean;
}

export interface Explanation {
  steps: string[];
  source: Source;
  degraded: boolean;
}

export interface Saved {
  id: string;
  status: string;
}

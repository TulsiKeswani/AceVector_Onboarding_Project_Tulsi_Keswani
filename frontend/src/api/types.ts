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
  | "attach_link"
  | "set_session"
  | "missed_session"
  | "remind"
  | "extend"
  | "override";
export type Blocker =
  | "none"
  | "access_delay"
  | "unclear_expectations"
  | "workload"
  | "missing_support";
/** Who may read a check-in answer besides the group average. */
export type Visibility = "private" | "share_with_hr" | "hr_confidential_skip_manager" | "anonymous";
export type CallStatus = "pending" | "confirmed" | "rescheduled" | "declined";
export type Source = "groq" | "gemini" | "fallback";

export interface Me {
  id: string;
  full_name: string;
  role: "employee" | "manager" | "hr";
  designation: string;
  has_onboarding: boolean;
  is_buddy: boolean;
  demo_controls: boolean;
  /** A shared account that anyone can open. */
  is_sample: boolean;
}

export interface SampleAccount {
  key: string;
  title: string;
  about: string;
  full_name: string;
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

/** A file the joiner uploaded. `name` is the paper it was asked for as, if any. */
export interface SentFile {
  id: string;
  name: string | null;
  file_name: string;
  size_bytes: number;
  created_at: string;
  /** The file is gone. The record that it was received stays. */
  deleted_at: string | null;
}

/** A file or link given to one joiner. */
export interface SharedItem {
  id: string;
  kind: "link" | "file";
  title: string;
  url: string | null;
  file_name: string | null;
  size_bytes: number | null;
  created_at: string;
  /** Empty when it is for the whole plan. */
  task_id: string | null;
  task_title: string | null;
}

export type GivenBy = "company" | "manager" | "hr";

/** Something the joiner gets for a step. Only the company's own has a link or a file here. */
export interface Material {
  title: string;
  given_by: GivenBy;
  url: string | null;
  file_id: string | null;
  file_name: string | null;
  size_bytes: number | null;
}

/** A link or file that HR adds once for every role. */
export interface CompanyDocument extends Pick<Material, "title" | "url" | "file_name" | "size_bytes"> {
  id: string;
  changed_at: string;
  /** The step it belongs to. */
  step_title: string | null;
  /** That step, when it shows the document too. */
  task_id: string | null;
}

export interface HrCompanyDocuments {
  documents: (Omit<CompanyDocument, "task_id"> & { changed_by: string })[];
  steps: { key: string; title: string }[];
  can_add_files: boolean;
}

export interface TaskMaterial extends Material {
  given: boolean;
  /** Whether the person looking is the one who gives it. */
  can_give: boolean;
}

export interface Task {
  id: string;
  title: string;
  summary: string;
  steps: string[];
  phase: Phase;
  status: TaskStatus;
  due_date: string;
  due_day: number;
  completed_at: string | null;
  is_overdue: boolean;
  is_compliance: boolean;
  requires_review: boolean;
  survey_checkpoint: number | null;
  responsible: Party;
  /** Who makes sure it gets done. */
  accountable: Party;
  waiting_on: Party | null;
  materials: TaskMaterial[];
  shared: SharedItem[];
  link_requested: boolean;
  /** Held at a set time. `session` is empty until someone sets it. */
  needs_session: boolean;
  session: { starts_at: string; place: string } | null;
  /** Who marks a session as done once it was held. Empty when the joiner finishes the step. */
  confirmed_by: Party | null;
  /** When the manager last reminded whoever this waits on. Always empty for the joiner. */
  reminded_at: string | null;
  /** What was sent for review. Only for whoever did the work and whoever approves it. */
  submission: { note: string | null; link: string | null; submitted_at: string | null } | null;
  /** Papers this step asks the joiner for, and what they uploaded so far. */
  documents_needed: string[];
  documents: SentFile[];
  can_add_files: boolean;
  contacts: { relation: "manager" | "buddy" | "hr" | "it"; name: string }[];
  resource: Resource | null;
  feedback: Feedback[];
  actions: TaskAction[];
}

/** Something the joiner has to be at, whoever planned it. */
export interface Meeting {
  id: string;
  kind: "session" | "one_on_one" | "buddy_call" | "hr_call";
  /** The step it belongs to, if any. */
  task_id: string | null;
  title: string;
  about: string | null;
  starts_at: string;
  ends_at: string | null;
  place: string | null;
  planned_by: string;
  planned_by_role: Party;
  /** Whose yes is still missing. */
  waiting_for: string | null;
}

export interface Journey {
  full_name: string;
  designation: string;
  department: string;
  joining_date: string;
  manager: PersonCard;
  buddy: PersonCard | null;
  current_day: number;
  phase: Phase;
  completion_percent: number;
  expected_percent: number;
  pace: "on_pace" | "catch_up" | "waiting";
  phases: { phase: Phase; completed: number; total: number }[];
  focus: { title: string; message: string; task_id: string | null };
  /** Soonest first. */
  meetings: Meeting[];
  /** What is told before the first upload, and whether it was read. */
  papers: { read: boolean; keep_days: number };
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

/** What the joiner wrote to HR in private, and the answer. */
export interface HrMessage {
  id: string;
  body: string;
  created_at: string;
  reply: string | null;
  replied_by: string | null;
  replied_at: string | null;
  closed: boolean;
}

export interface Support {
  manager: PersonCard;
  buddy: PersonCard | null;
  interventions: Intervention[];
  feedback: Feedback[];
  hr_messages: HrMessage[];
  hr_notes: {
    id: string;
    body: string;
    created_at: string;
    acknowledged: boolean;
    confidential: boolean;
  }[];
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
  visibility: Visibility | null;
}

export interface MentoredJoiner {
  assignment_id: string;
  full_name: string;
  designation: string;
  current_day: number;
  tasks: Task[];
  questions: Question[];
  calls: Call[];
  /** What HR sent this buddy about their own part. */
  from_hr: { id: string; body: string; sent_at: string }[];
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

/** Everything a beginner needs to do one task. */
export interface Guide {
  about: string;
  steps: { do: string; how: string }[];
  words: { word: string; meaning: string }[];
  /** Ready to copy. Both are empty when the task needs none. */
  example_title: string;
  example_text: string;
  done: string;
  /** "company" was written by a person, not by AI. */
  source: Source | "company";
  degraded: boolean;
}

/** Something that arrived and was not looked at yet. */
export interface NewItem {
  id: string;
  section: "files" | "manager" | "buddy" | "hr";
  title: string;
  detail: string;
  created_at: string;
  task_id: string | null;
  shared: SharedItem | null;
}

export interface Saved {
  id: string;
  status: string;
}

// Manager dashboard

export type Band = "on_track" | "at_risk" | "delayed";
export type AlertStatus = "open" | "support_sent" | "resolved";

export interface Signal {
  code: string;
  detail: string;
  tasks: string[];
  /** The same tasks, in the same order. */
  task_ids: string[];
}

/** One thing the manager can do for a joiner. */
export interface NextStep {
  text: string;
  task_id: string | null;
  opens: "task" | "buddy" | "one_on_one";
}

export interface JoinerCard {
  assignment_id: string;
  full_name: string;
  designation: string;
  joining_date: string;
  current_day: number;
  phase: Phase;
  completion_percent: number;
  expected_percent: number;
  band: Band;
  signals: Signal[];
  overdue_joiner: number;
  overdue_others: number;
  /** Those of the others that wait on this manager. */
  overdue_you: number;
  /** The most useful one first. */
  next_steps: NextStep[];
  buddy_name: string | null;
  alert_status: AlertStatus | null;
}

export interface ActionItem {
  kind:
    | "review"
    | "link"
    | "session"
    | "held"
    | "task"
    | "assign_buddy"
    | "plan_one_on_one"
    | "finish_one_on_one"
    | "write_review";
  assignment_id: string;
  joiner_name: string;
  task_id: string | null;
  title: string;
  /** What the plan says the manager gives for this step, by name. */
  missing: string[];
  due_date: string | null;
  is_overdue: boolean;
  support_id: string | null;
}

export interface TeamFigures {
  joiners: number;
  average_progress: number | null;
  overdue: number;
  upcoming_one_on_ones: number;
  next_one_on_one: { assignment_id: string; joiner_name: string; scheduled_at: string } | null;
}

export interface Alert {
  id: string;
  assignment_id: string;
  joiner_name: string;
  band: Band;
  status: AlertStatus;
  signals: Signal[];
  created_at: string;
  resolution_note: string | null;
  resolved_at: string | null;
}

export interface HistoryEvent {
  id: string;
  at: string;
  who: string;
  role: string | null;
  action: string;
  task_title: string;
  /** A task's status, or that of an alert, support item or escalation. */
  status_before: string | null;
  status_after: string | null;
  reason: string | null;
}

export interface JoinerDetail extends JoinerCard {
  /** What the manager and HR gave them, newest first. */
  shared: SharedItem[];
  can_share_files: boolean;
  email: string;
  department: string;
  tasks: Task[];
  alert: Alert | null;
  /** The answer is empty when the joiner kept it private. */
  surveys: {
    checkpoint_day: number;
    rating: number | null;
    blocker_tag: Blocker | null;
    comment: string | null;
    created_at: string;
  }[];
  feedback: (Feedback & { shared_with_joiner: boolean })[];
  interventions: (Intervention & { private_note: string | null; can_write_note: boolean })[];
  history: HistoryEvent[];
}

export interface BuddyOption {
  id: string;
  full_name: string;
  designation: string;
  department: string;
  supporting: number;
}

export interface ManagerNote {
  id: string;
  author_name: string;
  joiner_name: string | null;
  body: string;
  shared_with_joiner: boolean;
  created_at: string;
  read: boolean;
}

export interface TeamAnswer {
  answer: string;
  citations: { assignment_id: string; name: string }[];
  source: Source;
  degraded: boolean;
}

export interface SupportDraft {
  type: Intervention["type"];
  message: string;
  reason: string;
  evidence: Signal[];
  generated_at: string;
  source: Source;
  degraded: boolean;
}

// HR dashboard

export type Stage =
  | "pre_joining"
  | "day_1_15"
  | "day_16_30"
  | "day_31_60"
  | "day_61_90"
  | "after_90";

export type EscalationKind =
  | "compliance_overdue"
  | "work_overdue"
  | "low_check_in"
  | "raised_by_hr"
  | "joiner_message"
  | "no_buddy"
  | "alert_unanswered";
export type EscalationStatus = "pending" | "sent" | "resolved" | "dismissed";

/** The call HR has planned with a joiner. Managers never get this. */
export interface HrCall {
  id: string;
  topic: string;
  starts_at: string;
  place: string;
  planned_by: string;
}

export interface Escalation {
  id: string;
  assignment_id: string;
  joiner_name: string;
  department: string;
  manager_name: string;
  kind: EscalationKind;
  status: EscalationStatus;
  severity: "high" | "medium";
  /** The manager must not hear about it, so its message goes to the joiner. */
  confidential: boolean;
  /** Whoever the late steps wait on. */
  send_to: Party;
  send_to_name: string;
  reason: string;
  message: string;
  tasks: string[];
  survey_id: string | null;
  source: string;
  created_at: string;
  updated_at: string;
  sent_at: string | null;
  sent_by: string | null;
  decided_by: string | null;
  decided_at: string | null;
  resolution: string | null;
  /** Planned with this joiner, whatever it is about. */
  call: HrCall | null;
}

/** Someone HR can write to, because a late step waits on them. */
export interface Recipient {
  party: Party;
  name: string;
}

export interface EscalationDraft {
  reason: string;
  message: string;
  evidence: string[];
  source: Source;
  degraded: boolean;
  generated_at: string;
}

export interface HrCheckIn {
  id: string | null;
  checkpoint_day: number;
  state: "submitted" | "waiting" | "upcoming";
  visibility: Visibility | null;
  submitted_at: string | null;
  rating: number | null;
  blocker_tag: Blocker | null;
  comment: string | null;
}

export interface ConfidentialAnswer {
  checkpoint_day: number;
  rating: number;
  blocker_tag: Blocker;
  comment: string | null;
}

export type TemplateStatus = "draft" | "with_manager" | "returned" | "declined" | "published";

export interface TemplateSummary {
  id: string;
  key: string;
  designation: string;
  status: TemplateStatus;
  department_name: string | null;
  manager_name: string | null;
  steps: number;
  joiners: number;
}

export interface TemplateTask {
  id: string;
  title: string;
  summary: string;
  steps: string[];
  phase: Phase;
  due_day: number;
  responsible: Party;
  accountable: Party;
  consulted: Party[];
  informed: Party[];
  requires_review: boolean;
  is_compliance: boolean;
  materials: Material[];
  needs_session: boolean;
  documents: string[];
  survey_checkpoint: number | null;
  guide: string | null;
  /** Written for this role, not one of the steps every new joiner gets. */
  for_role: boolean;
  can_edit: boolean;
  can_remove: boolean;
}

/** A step someone may choose to add. It is not saved until they do. */
export interface Idea {
  title: string;
  summary: string;
  steps: string[];
  due_day: number;
  responsible: Party;
  accountable: Party;
  consulted: Party[];
  informed: Party[];
  materials: Material[];
  needs_session: boolean;
  requires_review: boolean;
  documents: string[];
  /** The role whose plan it is from, or null when AI wrote it. */
  from_role: string | null;
}

export interface Ideas {
  ideas: Idea[];
  source: string;
  degraded: boolean;
}

/** A manager HR could ask for a plan, most suitable first. */
export interface PlanWriter {
  id: string;
  name: string;
  department_name: string;
  in_department: boolean;
  plans_to_write: number;
  joiners: number;
  similar_role: string | null;
  declined: boolean;
}

export interface Template extends TemplateSummary {
  department_id: string | null;
  manager_id: string | null;
  brief: string | null;
  note: string | null;
  /** Managers who could not write it, latest first. Only for HR. */
  declines: { manager_name: string; note: string; created_at: string }[];
  role_steps: number;
  can_edit: boolean;
  /** Whether a file can be added for everyone. */
  can_add_files: boolean;
  tasks: TemplateTask[];
}

export interface PersonSteps {
  assignment_id: string;
  full_name: string;
  /** Steps of the stage they are in now. */
  completed: number;
  total: number;
  current_day: number;
  /** The stage they should have reached by now. Null when they are where they should be. */
  expected_phase: Phase | null;
}

export interface PhaseProgress {
  phase: Phase;
  completed: number;
  total: number;
}

/** What holds up a late step, read from its record. */
export type DelayCause =
  | "no_time"
  | "not_confirmed"
  | "session_ahead"
  | "not_checked"
  | "not_given"
  | "no_buddy"
  | "cannot_sign_in"
  | "sent_back"
  | "started"
  | "not_started";

export interface DayProgress {
  day: string;
  percent: number;
  planned: number;
  joiners: number;
}

/** Something that may lower the check-in scores. */
export interface FeedbackReason {
  theme: Exclude<Blocker, "none">;
  /** Enough joiners chose it in a check-in. How many is never said. */
  named: boolean;
  /** Joiners who chose it in an answer that the reader may open. */
  shared: number;
  /** Joiners whose plan shows it, from work records alone. */
  joiners: number;
}

/** What the latest check-ins teach, for everyone or for one manager's team. */
export interface FeedbackInsights {
  joiners: number;
  responses: number;
  min_responses: number;
  /** Null when too few people answered to show it safely. */
  average: number | null;
  /** What joiners said comes first, then what affects the most of them. */
  reasons: FeedbackReason[];
  /** Written without a name. Null for a manager. */
  comments: string[] | null;
}

export interface Overview {
  active_joiners: number;
  completion_percent: number;
  expected_percent: number;
  bands: Record<Band, number>;
  overdue: number;
  overdue_by_owner: { owner: Party; tasks: number; joiners: number }[];
  without_buddy: number;
  /** Everyone is in one stage, until its steps are done. Whoever should have moved on is first. */
  phases: (PhaseProgress & { people: PersonSteps[] })[];
  /** The steps of every joiner, whichever stage they are in. */
  plan_phases: PhaseProgress[];
  departments: {
    id: string;
    name: string;
    joiners: number;
    completion_percent: number;
    expected_percent: number;
    completed: number;
    overdue: number;
    bands: Record<Band, number>;
    slowest_phase: Phase | null;
    completed_last_7_days: number;
    completed_previous_7_days: number;
    survey_average: number | null;
    /** Why its steps are late and who they wait on, most first. */
    reasons: { cause: DelayCause; steps: number }[];
    held_by: { owner: Party; name: string; steps: number; oldest_days: number }[];
    /** Oldest first. */
    daily_progress: DayProgress[];
  }[];
  surveys: { responses: number; min_responses: number; average: number | null; reasons: FeedbackReason[] };
  feedback: { given: number; joiners: number; joiners_without: number };
  /** Share of all running plans done at the end of each day, oldest first. */
  daily_progress: DayProgress[];
  pulse_alerts: number;
  pending_escalations: number;
}

export interface HrJoiner {
  assignment_id: string;
  full_name: string;
  photo_id: string | null;
  email: string;
  designation: string;
  department: string;
  manager_id: string;
  manager_name: string;
  buddy_name: string | null;
  joining_date: string;
  current_day: number;
  phase: Phase;
  stage: Stage;
  completion_percent: number;
  expected_percent: number;
  band: Band;
  phases: PhaseProgress[];
  signals: Signal[];
  overdue: number;
  alert_status: AlertStatus | null;
}

export interface SentNote {
  id: string;
  author_name: string;
  manager_name: string;
  joiner_name: string | null;
  body: string;
  shared_with_joiner: boolean;
  created_at: string;
  read: boolean;
}

/** Why one step is late, and what HR can send to move it. */
export interface LateStep {
  task_id: string;
  cause: DelayCause;
  owner: Party;
  owner_name: string;
  days_late: number;
  /** Ready to send. Null when a message would not help, or the work is HR's own. */
  message: string | null;
  messaged_at: string | null;
}

export interface RemovedJoiner {
  assignment_id: string;
  full_name: string;
  email: string;
  designation: string;
  department: string;
  removed_at: string;
  reason: string;
}

export interface HrJoinerDetail extends HrJoiner {
  /** What the manager gave them, newest first. */
  can_share_files: boolean;
  shared: SharedItem[];
  phone: string | null;
  buddy_id: string | null;
  template_key: string;
  invite_status: "not_sent" | "sent" | "failed" | "activated";
  invite_sent_at: string | null;
  can_sign_in: boolean;
  call: HrCall | null;
  check_ins: HrCheckIn[];
  escalations: Escalation[];
  /** What waits to be sent about them, as one message for each person. */
  messages: MessageCard[];
  /** Empty when only HR or IT has something late. */
  can_write_to: Recipient[];
  tasks: Task[];
  /** Mandatory steps first, then the latest. */
  late: LateStep[];
  feedback_count: number;
  support: (Pick<Intervention, "id" | "type" | "status" | "scheduled_at" | "created_at"> & {
    /** Only for a request to IT or HR. */
    message: string | null;
  })[];
  notes: SentNote[];
  history: HistoryEvent[];
}

export interface WorkItem {
  task_id: string;
  assignment_id: string;
  joiner_name: string;
  department: string;
  title: string;
  owner: Party;
  owner_name: string;
  is_compliance: boolean;
  due_date: string;
  is_overdue: boolean;
  /** Why it is late. */
  cause: DelayCause | null;
  reminded_at: string | null;
  for_hr: boolean;
  /** What HR has to add, even if the step waits on someone else. */
  asked_of_hr: string | null;
}

/** What one person has to know about one joiner, from every open item about it. */
export interface MessagePart {
  assignment_id: string;
  joiner_name: string;
  department: string;
  send_to: Party;
  item_ids: string[];
  message: string;
  can_use_ai: boolean;
}

/** All that waits to be sent to one person. */
export interface MessageCard {
  /** Null when nobody has this part any more. */
  receiver_id: string | null;
  receiver_name: string;
  urgent: boolean;
  parts: MessagePart[];
}

export interface SentMessage {
  id: string;
  /** Null for something HR wrote directly, which has no outcome to follow. */
  status: EscalationStatus | null;
  receiver_name: string;
  joiner_name: string | null;
  assignment_id: string | null;
  message: string;
  confidential: boolean;
  shared_with_joiner: boolean;
  sent_at: string;
  sent_by: string | null;
  read: boolean | null;
  resolution: string | null;
}

export interface HrOptions {
  departments: { id: string; name: string }[];
  managers: { id: string; name: string; department_id: string }[];
  buddies: {
    id: string;
    name: string;
    department_id: string;
    designation: string;
    supporting: number;
  }[];
  templates: { key: string; designation: string }[];
  sample: {
    full_name: string;
    email: string;
    department_id: string;
    template_key: string;
    manager_id: string;
  } | null;
}

/** What an Excel or CSV file holds. The server keeps nothing of it. */
export interface Sheet {
  sheets: string[];
  sheet: string;
  columns: { index: number; name: string }[];
  rows: { row: number; cells: string[] }[];
  suggested: Partial<Record<string, number>>;
}

export type SheetMatch = "exact" | "guess" | "none";

export interface CheckedPerson {
  row: number;
  full_name: string;
  email: string;
  role: string;
  department: string;
  already_added: boolean;
  problem: string | null;
  template_key: string | null;
  template_match: SheetMatch;
  department_id: string | null;
  department_match: SheetMatch;
  manager_id: string | null;
}

export interface CheckedSheet {
  people: CheckedPerson[];
  most_at_once: number;
}

export interface WaitingEmails {
  people: { assignment_id: string; full_name: string; email: string; failed: boolean }[];
  emails_per_hour: number;
}

export interface Invite {
  token: string;
  expires_at: string;
}

export interface InviteEmail {
  status: "sent" | "failed";
  message: string;
}

export interface HrAnswer {
  answer: string;
  citations: { text: string; assignment_id: string | null }[];
  source: Source;
  degraded: boolean;
}

/** The few things that matter most, most urgent first. */
export interface Brief {
  points: { text: string; urgent: boolean }[];
  citations: HrAnswer["citations"];
  source: HrAnswer["source"];
  degraded: boolean;
  generated_at: string;
}

/** Something only HR can move. */
export interface Need {
  kind:
    | "message"
    | "check_in"
    | "sign_up"
    | "approval"
    | "help"
    | "session"
    | "step"
    | "attach"
    | "follow_up"
    | "call";
  assignment_id: string;
  task_id: string | null;
  joiner_name: string;
  title: string;
  detail: string;
  confidential: boolean;
  urgent: boolean;
}

/** A joiner who needs help: what is missing or wrong, and who has to act. */
export interface Stuck {
  assignment_id: string;
  joiner_name: string;
  band: Band;
  late_steps: number;
  days_late: number;
  missing: string[];
  training: string[];
  training_days_late: number;
  sessions: string[];
  notes: string[];
  waiting_on: string[];
}

export interface ComingUp {
  kind: "joins" | "review" | "check_in" | "training";
  day: string;
  assignment_id: string;
  joiner_name: string;
  title: string;
  detail: string;
  ready: boolean;
}

export type ReviewRating = "very_good" | "good" | "needs_improvement";

/** One joiner's 90 days in facts, and the manager's opinion once it is written. */
export interface ReviewRow {
  assignment_id: string;
  full_name: string;
  designation: string;
  department: string;
  manager_name: string;
  current_day: number;
  steps: number;
  done: number;
  on_time: number;
  late_own: number;
  late_others: number;
  checked: number;
  approved_first_time: number;
  changes_asked: number;
  training: number;
  training_done: number;
  sessions: number;
  sessions_attended: number;
  sessions_missed: number;
  one_on_ones: number;
  buddy_calls: number;
  rating: ReviewRating | null;
  summary: string | null;
  written_by: string | null;
  updated_at: string | null;
}

export interface Reviews {
  people: ReviewRow[];
  next: { full_name: string; opens_on: string } | null;
}

export interface PapersLeaving {
  assignment_id: string;
  full_name: string;
  papers: number;
  deletes_on: string;
  removed: boolean;
}

export interface CompanySettings {
  keep_papers_days: number;
  stores_files: boolean;
  daily_emails: boolean;
  can_email: boolean;
  /** The sample accounts are open to everyone, so only listed addresses get email. */
  emails_limited: boolean;
  /** False for the sample account, which anyone may open. */
  can_change: boolean;
  leaving: PapersLeaving[];
}

/** HR's first page. */
export interface Today {
  day: string;
  figures: {
    joiners: number;
    on_track: number;
    at_risk: number;
    delayed: number;
    late_steps: number;
    training_late: number;
    sessions_missed: number;
    finished_today: number;
  };
  needs: Need[];
  stuck: Stuck[];
  coming_up: ComingUp[];
  brief: Brief;
  version: string;
}

/** How an HR person arranged their Home page. Names may be from an older version of the page. */
export interface HomeLayout {
  cards: { name: string; shown: boolean }[];
  numbers: string[];
}

export interface DemoOptions {
  ai_off: boolean;
  missed_training: { assignment_id: string; full_name: string }[];
  low_day_30: { assignment_id: string; full_name: string }[];
}

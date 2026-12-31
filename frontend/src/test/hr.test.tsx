import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, test } from "vitest";

import type {
  Brief,
  Escalation,
  HrCall,
  HrJoiner,
  HrJoinerDetail,
  Me,
  MessageCard,
  Need,
  Overview,
  SentMessage,
  Template,
  Today,
  WorkItem,
} from "../api/types";
import { arrange, cards, fit, move, putNumber, usual } from "../features/hr/home/layout";
import { hrStops } from "../features/hr/tourStops";
import { type Reply, open, reply } from "./open";

// The first visit has its own test.
beforeEach(() => localStorage.setItem("tour-seen:h1", "yes"));

const me: Me = {
  id: "h1",
  full_name: "Meera Nair",
  role: "hr",
  designation: "People Lead",
  has_onboarding: false,
  is_buddy: false,
  demo_controls: false,
  is_sample: false,
};

const overview: Overview = {
  active_joiners: 5,
  completion_percent: 61,
  expected_percent: 69,
  bands: { on_track: 4, at_risk: 0, delayed: 1 },
  overdue: 8,
  overdue_by_owner: [{ owner: "it", tasks: 1, joiners: 1 }],
  without_buddy: 1,
  phases: [
    {
      phase: "onboarding",
      completed: 6,
      total: 12,
      people: [
        { assignment_id: "a1", full_name: "Sneha Iyer", completed: 1, total: 6, current_day: 37, expected_phase: "post_onboarding" },
        { assignment_id: "a2", full_name: "Kabir Malhotra", completed: 5, total: 6, current_day: 18, expected_phase: null },
      ],
    },
  ],
  plan_phases: [
    { phase: "pre_joining", completed: 9, total: 12 },
    { phase: "onboarding", completed: 6, total: 24 },
    { phase: "post_onboarding", completed: 0, total: 0 },
  ],
  departments: [
    {
      id: "d1",
      name: "HR",
      joiners: 2,
      completion_percent: 62,
      expected_percent: 75,
      completed: 25,
      overdue: 5,
      bands: { on_track: 1, at_risk: 0, delayed: 1 },
      slowest_phase: "onboarding",
      completed_last_7_days: 3,
      completed_previous_7_days: 1,
      survey_average: null,
      reasons: [
        { cause: "no_time", steps: 4 },
        { cause: "not_checked", steps: 1 },
      ],
      held_by: [
        { owner: "manager", name: "Ananya Sharma", steps: 3, oldest_days: 6 },
        { owner: "it", name: "IT support", steps: 2, oldest_days: 1 },
      ],
      daily_progress: [
        ...Array.from({ length: 7 }, (_, n) => ({ day: `2026-01-${13 + n}`, percent: 60, planned: 62, joiners: 2 })),
        { day: "2026-01-20", percent: 62, planned: 75, joiners: 2 },
      ],
    },
  ],
  surveys: { responses: 2, min_responses: 3, average: null, reasons: [
    { theme: "access_delay", named: true, joiners: 0 },
    { theme: "missing_support", named: false, joiners: 1 },
  ] },
  feedback: { given: 1, joiners: 1, joiners_without: 4 },
  daily_progress: [
    { day: "2026-01-19", percent: 58, planned: 66, joiners: 4 },
    { day: "2026-01-20", percent: 61, planned: 69, joiners: 5 },
  ],
  pulse_alerts: 2,
  pending_escalations: 1,
};

const joiner: HrJoiner = {
  assignment_id: "a1",
  full_name: "Sneha Iyer",
  photo_id: null,
  email: "sneha.iyer@example.com",
  designation: "People Operations Associate",
  department: "HR",
  manager_id: "m1",
  manager_name: "Ananya Sharma",
  buddy_name: null,
  joining_date: "2026-01-12",
  current_day: 9,
  phase: "onboarding",
  stage: "day_1_15",
  completion_percent: 35,
  expected_percent: 60,
  band: "delayed",
  phases: [{ phase: "onboarding", completed: 1, total: 12 }],
  signals: [{ code: "compliance_overdue", detail: "Mandatory training is overdue", tasks: ["POSH"], task_ids: ["t9"] }],
  overdue: 5,
  alert_status: "open",
};

const escalation: Escalation = {
  id: "x1",
  assignment_id: "a1",
  joiner_name: "Sneha Iyer",
  department: "HR",
  manager_name: "Ananya Sharma",
  kind: "compliance_overdue",
  status: "pending",
  severity: "high",
  confidential: false,
  send_to: "manager",
  send_to_name: "Ananya Sharma",
  reason: "Mandatory training overdue: POSH",
  message: "POSH is overdue.",
  tasks: ["POSH"],
  survey_id: null,
  source: "fallback",
  created_at: "2026-01-20T10:00:00Z",
  updated_at: "2026-01-20T10:00:00Z",
  sent_at: null,
  sent_by: null,
  decided_by: null,
  decided_at: null,
  resolution: null,
  call: null,
};
const confidential: Escalation = {
  ...escalation,
  id: "x2",
  kind: "low_check_in",
  confidential: true,
  send_to: "joiner",
  send_to_name: "Sneha Iyer",
  reason: "Day 7 check-in was low and sent to HR in confidence",
  message: "Can we talk?",
  tasks: [],
  survey_id: "s7",
};

const noAnswer = { rating: null, blocker_tag: null, comment: null };

const detail: HrJoinerDetail = {
  shared: [],
  can_share_files: true,
  ...joiner,
  phone: null,
  buddy_id: null,
  template_key: "people_operations",
  invite_status: "failed",
  invite_sent_at: null,
  call: null,
  check_ins: [
    {
      id: "s7",
      checkpoint_day: 7,
      state: "submitted",
      visibility: "hr_confidential_skip_manager",
      submitted_at: "2026-01-19T10:00:00Z",
      ...noAnswer,
    },
    {
      id: "s14",
      checkpoint_day: 14,
      state: "submitted",
      visibility: "private",
      submitted_at: "2026-01-20T10:00:00Z",
      ...noAnswer,
    },
    {
      id: null,
      checkpoint_day: 30,
      state: "upcoming",
      visibility: null,
      submitted_at: null,
      ...noAnswer,
    },
  ],
  escalations: [escalation],
  messages: [],
  can_write_to: [{ party: "manager", name: "Ananya Sharma" }],
  can_sign_in: false,
  tasks: [
    {
      id: "t1",
      title: "Set Up Workspace",
      summary: "Get your laptop.",
      steps: [],
      phase: "onboarding",
      status: "in_progress",
      due_date: "2026-01-13",
      due_day: 1,
      completed_at: null,
      is_overdue: true,
      is_compliance: false,
      requires_review: false,
      survey_checkpoint: null,
      responsible: "it",
      accountable: "manager",
      waiting_on: "it",
      materials: [],
      shared: [],
      link_requested: false,
      needs_session: false,
      confirmed_by: null,
      documents_needed: [],
      documents: [],
      can_add_files: false,
      session: null,
      reminded_at: null,
      submission: null,
      contacts: [],
      resource: null,
      feedback: [],
      actions: ["complete"],
    },
  ],
  late: [
    {
      task_id: "t1",
      cause: "no_time",
      owner: "manager",
      owner_name: "Ananya Sharma",
      days_late: 7,
      message: "Set Up Workspace for Sneha has no time yet. Please set one this week.",
      messaged_at: null,
    },
  ],
  feedback_count: 1,
  support: [{ id: "s1", type: "one_on_one", status: "open", scheduled_at: null, created_at: "2026-01-20T10:00:00Z", message: null }],
  notes: [],
  history: [
    {
      id: "e2",
      at: "2026-01-03T10:00:00Z",
      who: "Meera Nair",
      role: "hr",
      action: "approve",
      task_title: "Escalation",
      status_before: "pending",
      status_after: "sent",
      reason: null,
    },
    {
      id: "e1",
      at: "2026-01-02T10:00:00Z",
      who: "Meera Nair",
      role: "hr",
      action: "provision",
      task_title: "Onboarding plan",
      status_before: null,
      status_after: null,
      reason: null,
    },
  ],
};

const work: WorkItem = {
  task_id: "t1",
  assignment_id: "a1",
  joiner_name: "Sneha Iyer",
  department: "HR",
  title: "Set Up Workspace",
  owner: "it",
  owner_name: "IT support",
  is_compliance: false,
  due_date: "2026-01-13",
  is_overdue: true,
  cause: "no_time",
  reminded_at: null,
  for_hr: true,
  asked_of_hr: null,
};

const manager: MessageCard = {
  receiver_id: "m1",
  receiver_name: "Ananya Sharma",
  urgent: true,
  parts: [
    {
      assignment_id: "a1",
      joiner_name: "Sneha Iyer",
      department: "HR",
      send_to: "manager",
      item_ids: ["x1", "x5"],
      message: "POSH is overdue. Sneha does not have a buddy yet.",
      can_use_ai: false,
    },
  ],
};
const sent: SentMessage = {
  id: "x7",
  status: "sent",
  receiver_name: "Ananya Sharma",
  joiner_name: "Sneha Iyer",
  assignment_id: "a1",
  message: "Please choose a buddy.",
  confidential: false,
  shared_with_joiner: false,
  sent_at: "2026-01-20T10:00:00Z",
  sent_by: "Meera Nair",
  read: true,
  resolution: null,
};

const template: Template = {
  id: "tp1",
  key: "product_associate",
  designation: "Product Associate",
  status: "published",
  department_id: null,
  department_name: null,
  manager_id: null,
  manager_name: null,
  brief: null,
  note: null,
  declines: [],
  can_add_files: true,
  role_steps: 0,
  can_edit: true,
  steps: 1,
  joiners: 0,
  tasks: [
    {
      id: "tt1",
      title: "Shadow a Product Session",
      summary: "Join one session.",
      steps: [],
      for_role: false,
      can_edit: true,
      can_remove: false,
      phase: "onboarding",
      due_day: 10,
      responsible: "joiner",
      accountable: "manager",
      consulted: ["buddy"],
      informed: ["hr"],
      requires_review: false,
      is_compliance: false,
      materials: [],
      needs_session: false,
      documents: [],
      survey_checkpoint: null,
      guide: null,
    },
  ],
};

const basic: Brief = {
  points: [
    { urgent: false, text: "The Technology department has 3 late steps for each joiner." },
    { urgent: true, text: "1 of 6 joiners is late on mandatory training." },
  ],
  citations: [],
  source: "fallback",
  degraded: true,
  generated_at: "2026-01-21T10:00:00Z",
};
const written: Brief = {
  ...basic,
  points: [{ urgent: false, text: "Technology is most stuck, with 3 late steps for each joiner." }],
  citations: [{ text: "The Technology department has 3 late steps for each joiner.", assignment_id: null }],
  source: "groq",
  degraded: false,
};

const need: Need = {
  kind: "step",
  assignment_id: "a1",
  task_id: "t1",
  joiner_name: "Sneha Iyer",
  title: "Set Up Workspace",
  detail: "Waiting on IT support, 9 days late.",
  confidential: false,
  urgent: true,
};

const today: Today = {
  day: "2026-01-21",
  figures: {
    joiners: 5,
    on_track: 4,
    at_risk: 0,
    delayed: 1,
    late_steps: 8,
    training_late: 1,
    sessions_missed: 3,
    finished_today: 0,
  },
  needs: [
    {
      ...need,
      kind: "check_in",
      task_id: null,
      joiner_name: "Kabir Malhotra",
      title: "Follow up on a low check-in",
      detail: "In confidence. Do not tell the manager.",
      confidential: true,
    },
    { ...need, kind: "sign_up", task_id: null, title: "Sign-up email failed", detail: "Joins today." },
    need,
  ],
  stuck: [
    {
      assignment_id: "a1",
      joiner_name: "Sneha Iyer",
      band: "delayed",
      late_steps: 5,
      days_late: 9,
      missing: ["POSH", "Set Up Workspace"],
      training: ["POSH"],
      training_days_late: 3,
      sessions: [],
      notes: [],
      waiting_on: ["Sneha Iyer", "IT support"],
    },
  ],
  coming_up: [
    {
      kind: "joins",
      day: "2026-01-21",
      assignment_id: "a6",
      joiner_name: "Devika Shah",
      title: "First day",
      detail: "no buddy",
      ready: false,
    },
  ],
  brief: basic,
  version: "v1",
};

const page = "limit=20&offset=0";
const routes: Record<string, Reply> = {
  "GET /auth/me": me,
  "GET /hr/overview": overview,
  "GET /hr/today": today,
  "GET /hr/home-layout": { layout: null },
  [`GET /hr/escalations?status=pending&confidential=true&${page}`]: [confidential],
  [`GET /hr/messages?${page}`]: [manager],
  [`GET /hr/messages/sent?${page}`]: [sent],
  "GET /hr/templates": [template],
  "GET /hr/templates/product_associate": template,
  [`GET /hr/work?for_hr=true&${page}`]: [work],
  [`GET /hr/work?due=overdue&for_hr=true&${page}`]: [work],
  [`GET /hr/joiners?${page}`]: [joiner],
  "GET /hr/joiners/a1": detail,
  "GET /hr/options": {
    departments: [
      { id: "d1", name: "HR" },
      { id: "d2", name: "Product" },
    ],
    managers: [
      { id: "m1", name: "Ananya Sharma", department_id: "d1" },
      { id: "m2", name: "Tara Bose", department_id: "d2" },
    ],
    buddies: [
      { id: "b1", name: "Arjun Das", department_id: "d2", designation: "PM", supporting: 1 },
    ],
    templates: [{ key: "product_associate", designation: "Product Associate" }],
    sample: null,
  },
};

const sentBody = (call: [string, RequestInit]) => JSON.parse(call[1].body as string);

test("HR is shown around on the first visit, with what AI does and how to use it", async () => {
  localStorage.clear();
  const { user } = open("/hr", routes);
  const tour = within(await screen.findByRole("dialog"));
  const seen: Record<string, boolean> = {};
  for (;;) {
    const title = tour.getByRole("heading").textContent!;
    seen[title] = tour.queryByText("AI helps you here") !== null;
    if (tour.queryByRole("button", { name: "Start" })) break;
    await user.click(tour.getByRole("button", { name: "Next" }));
  }
  expect(Object.keys(seen).filter((title) => seen[title])).toEqual([
    "Start with this brief",
    "Candidates",
    "To do",
    "Templates",
    "Ask a question",
  ]);
  // Every stop points at something that is really on the page.
  expect(Object.keys(seen)).toHaveLength(hrStops.length);
  await user.click(tour.getByRole("button", { name: "Start" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  await user.click(screen.getByRole("button", { name: "Show me around" }));
  expect(screen.getByRole("dialog")).toBeVisible();
});

test("home shows only the things that matter, and the list goes on in To do", async () => {
  open("/", { ...routes, "POST /hr/today/brief": written });
  expect(await screen.findByRole("heading", { name: /Needs you/ })).toBeVisible();
  expect(screen.getByRole("heading", { name: "Wednesday, 21 January" })).toBeVisible();
  const list = (name: RegExp) => within(screen.getByRole("heading", { name }).closest("section")!);
  const needs = list(/Needs you/).getAllByRole("link");
  expect(needs[0]).toHaveTextContent(/Kabir Malhotra.*Follow up on a low check-in/);
  expect(needs.map((n) => n.getAttribute("href"))).toEqual([
    "/hr/to-do",
    "/hr/candidates/a1",
    "/hr/candidates/a1?task=t1",
    "/hr/to-do",
  ]);
  expect(cardsOnPage()).toEqual(["brief", "numbers", "needs", "feelings", "stages"]);
  expect(screen.getByRole("link", { name: /Mandatory training\s*1\s*late, up to 3 days/ })).toHaveAttribute(
    "href",
    "/hr?list=help&only=training",
  );
  expect(screen.queryByRole("button", { name: "Demo controls" })).toBeNull();
});

test("the on track figure opens everyone who needs help", async () => {
  const { user } = open("/hr", routes);
  await user.click(await screen.findByRole("link", { name: /On track/ }));
  const popup = within(screen.getByRole("dialog", { name: "Who needs help" }));
  expect(popup.getAllByRole("listitem")[0]).toHaveTextContent(/Waiting on Sneha Iyer, IT support/);
});

test("the brief shows the three most important points until asked for more", async () => {
  const points = [1, 2, 3, 4, 5].map((n) => ({ ...written.points[0]!, text: `Point ${n}.` }));
  const { user } = open("/hr", { ...routes, "GET /hr/today": { ...today, brief: { ...written, points } } });
  expect(await screen.findByText("Point 3.")).toBeVisible();
  expect(screen.queryByText("Point 4.")).toBeNull();
  await user.click(screen.getByRole("button", { name: "Show 2 more" }));
  expect(screen.getByText("Point 5.")).toBeVisible();
});

test("the AI brief replaces the basic one by itself and shows what it is based on", async () => {
  const { user, calls } = open("/hr", { ...routes, "POST /hr/today/brief": written });
  expect(await screen.findByText(written.points[0]!.text)).toBeVisible();
  expect(screen.getByText("Written by AI, checked against records")).toBeVisible();
  await user.click(screen.getByText("Based on 1 fact"));
  expect(screen.getByText(written.citations[0]!.text)).toBeVisible();
  // The facts have not changed, so a refresh reads them again without asking the AI again.
  await user.click(screen.getByRole("button", { name: "Refresh" }));
  await waitFor(() => expect(calls("GET").filter(([u]) => u === "/api/hr/today")).toHaveLength(2));
  expect(calls("POST")).toHaveLength(1);
  expect(await screen.findByText("Checked just now, nothing new")).toBeVisible();
});

test("a refresh says when something changed, and when it could not check", async () => {
  let answer = () => reply({ ...today, brief: written });
  const { user } = open("/hr", { ...routes, "GET /hr/today": () => answer() });
  expect(await screen.findByText(written.points[0]!.text)).toBeVisible();
  // A list can change while the brief stays the same.
  answer = () => reply({ ...today, needs: [], brief: written });
  await user.click(screen.getByRole("button", { name: "Refresh" }));
  expect(await screen.findByText("Updated just now")).toBeVisible();
  expect(screen.getByText("Nothing needs you today.")).toBeVisible();
  answer = () => reply("The server had a problem.", 400);
  await user.click(screen.getByRole("button", { name: "Refresh" }));
  expect(await screen.findByText("Could not check. Please try again.")).toBeVisible();
  expect(screen.getByText(written.points[0]!.text)).toBeVisible();
});

test("without AI the basic brief stays, says so, and can be tried again", async () => {
  const { user, calls } = open("/hr", { ...routes, "POST /hr/today/brief": basic });
  expect(await screen.findByText(/AI is not available/)).toBeVisible();
  expect(screen.getByText(basic.points[0]!.text)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Refresh" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(2));
});

test("a long list opens in a pop-up that turns pages, searches and changes size", async () => {
  const stuck = Array.from({ length: 50 }, (_, n) => ({
    ...today.stuck[0]!,
    assignment_id: `a${n + 1}`,
    joiner_name: `Person ${n + 1}`,
    training: n < 2 ? ["POSH"] : [],
  }));
  const { user } = open("/hr", { ...routes, "GET /hr/today": { ...today, stuck } });
  await user.click(await screen.findByRole("link", { name: /On track/ }));
  const popup = within(screen.getByRole("dialog", { name: "Who needs help" }));
  expect(popup.getAllByRole("listitem")).toHaveLength(7);
  await user.click(popup.getByRole("button", { name: "Next" }));
  expect(popup.getByText("8 to 14 of 50")).toBeVisible();
  expect(popup.getAllByRole("listitem")[0]).toHaveTextContent("Person 8");
  await user.selectOptions(popup.getByLabelText("Rows at a time"), "12");
  expect(popup.getByText("1 to 12 of 50")).toBeVisible();
  await user.type(popup.getByRole("searchbox"), "person 50");
  expect(popup.getAllByRole("listitem")).toHaveLength(1);
  await user.type(popup.getByRole("searchbox"), "0");
  expect(popup.getByText("Nothing matches your search.")).toBeVisible();
  await user.click(popup.getByRole("button", { name: "Clear search" }));
  await user.selectOptions(popup.getByLabelText("Show"), "training");
  expect(popup.getAllByRole("listitem")).toHaveLength(2);
  await user.click(popup.getByRole("button", { name: "Close" }));
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("an open list survives a page that no longer exists", async () => {
  open("/hr?list=help&from=700&rows=abc", routes);
  const popup = within(await screen.findByRole("dialog", { name: "Who needs help" }));
  expect(popup.getAllByRole("listitem")).toHaveLength(1);
});

test("See all opens the part of To do that holds the most urgent thing", async () => {
  open("/hr", { ...routes, "GET /hr/today": { ...today, needs: today.needs.slice(1) } });
  expect(await screen.findByRole("link", { name: "See all in To do" })).toHaveAttribute(
    "href",
    "/hr/to-do?tab=tasks",
  );
});

test("HR can add the next 7 days to Home, with the complete list one press away", async () => {
  const { user } = open("/hr", { ...routes, "GET /hr/home-layout": saved(["week"]) });
  expect(await screen.findByRole("link", { name: /Devika Shah.*Today/ })).toBeVisible();
  await user.click(screen.getByRole("link", { name: "View complete list" }));
  expect(screen.getByRole("dialog", { name: "Next 7 days" })).toBeVisible();
});

test("To do also has people who need HR, so nothing is only on Home", async () => {
  const work2 = { ...work, task_id: "t2", asked_of_hr: "Set a time for the session" };
  open("/hr/to-do?tab=tasks", { ...routes, [`GET /hr/work?for_hr=true&${page}`]: [work, work2] });
  const people = within(
    (await screen.findByRole("heading", { name: "People who need you" })).closest("section")!,
  );
  expect(people.getAllByRole("listitem")).toHaveLength(1);
  expect(people.getByRole("link", { name: /Sign-up email failed/ })).toHaveAttribute(
    "href",
    "/hr/candidates/a1",
  );
  expect(screen.getByText("Set a time for the session")).toBeVisible();
  expect(screen.getByRole("tab", { name: "HR’s own tasks (3)" })).toBeVisible();
});

test("a failed load offers another try", async () => {
  let fail = true;
  const { user } = open("/hr", {
    ...routes,
    "GET /hr/today": () => (fail ? reply("The server had a problem.", 400) : reply(today)),
  });
  expect(await screen.findByText("The server had a problem.")).toBeVisible();
  fail = false;
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("heading", { name: /Needs you/ })).toBeVisible();
});

test("the departments page says who is behind, why, and who the steps wait on", async () => {
  const { user } = open("/hr/departments", routes);
  const hr = within(await screen.findByRole("region", { name: "HR" }));
  expect(hr.getByText("62% done")).toBeVisible();
  expect(hr.getByText("Slipping")).toBeVisible();
  expect(hr.getByText(/13 points behind, was 2 points behind a week ago/)).toBeVisible();
  expect(hr.getByRole("link", { name: "No time set for the session 4" })).toHaveAttribute(
    "href",
    "/hr/steps?due=overdue&department=HR&cause=no_time",
  );
  expect(hr.getByRole("link", { name: "See all 5 late steps" })).toBeVisible();
  expect(hr.getByText("Ananya Sharma").closest("li")).toHaveTextContent("manager3, up to 6 days late");
  expect(screen.getByText(/The most common reason is/)).toHaveTextContent(
    "no time set for the session (4 steps in 1 department)",
  );
  // The trend below can be narrowed to one department.
  expect(screen.getByText(/8 points behind plan today/)).toBeVisible();
  await user.selectOptions(screen.getByLabelText("Whose progress to show"), "HR");
  expect(screen.getByText(/13 points behind plan today/)).toBeVisible();
});

test("Home shows how many people are in each stage", async () => {
  open("/hr", routes);
  const link = await screen.findByRole("link", { name: /Onboarding: 2 people/ });
  expect(link).toHaveAttribute("href", "/hr/candidates?phase=onboarding");
  expect(screen.getByRole("link", { name: /Post-boarding: 0 people/ })).toBeVisible();
  // How much of their stage the people in it have done.
  expect(screen.getByText("50%")).toBeVisible();
  expect(screen.getByText("6 done, 6 remaining")).toBeVisible();
  expect(screen.getByText("1 person should have moved on by now")).toBeVisible();
  expect(screen.getAllByText("Nobody is here now")).toHaveLength(2);
  // How much of the whole plan everyone has done.
  expect(screen.getByText("75%").parentElement).toHaveTextContent("9 of 12 steps 75%");
  expect(screen.getByText("25%").parentElement).toHaveTextContent("6 of 24 steps 25%");
  expect(screen.getByText("No steps")).toBeVisible();
});

test("a stage opens who has done how much, and a name opens the tracker", async () => {
  const { user } = open("/hr", routes);
  await user.click(await screen.findByRole("button", { name: /Onboarding.*6 remaining/ }));
  const list = within(await screen.findByRole("dialog", { name: "Onboarding steps" }));
  const rows = list.getAllByRole("listitem");
  expect(rows[0]).toHaveTextContent("Sneha IyerDay 37, should be in Post-boarding1 done5 remaining");
  expect(rows[1]).toHaveTextContent("Kabir Malhotra5 done1 remaining");
  await user.click(list.getByRole("link", { name: "Sneha Iyer" }));
  expect(await screen.findByRole("heading", { level: 1, name: "Sneha Iyer" })).toBeVisible();
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("the rating comes with likely reasons, and never says how many people chose one", async () => {
  const surveys = { ...overview.surveys, responses: 4, average: 3.5 };
  const { user } = open("/hr", { ...routes, "GET /hr/overview": { ...overview, surveys } });
  expect(await screen.findByText("3.5")).toBeVisible();
  // The card keeps to the score until HR asks for more.
  expect(screen.queryByText(/access or equipment/)).toBeNull();
  await user.click(screen.getByRole("link", { name: "See reasons" }));
  const reasons = within(screen.getByRole("dialog", { name: "What may be pulling the score down" }));
  const [access, support] = reasons.getAllByRole("listitem");
  expect(access).toHaveTextContent(/access or equipment.*Several joiners chose this in their check-in/);
  expect(within(support!).getByRole("link")).toHaveAttribute("href", "/hr?list=help&only=sessions");
  // One pop-up takes the place of the other.
  await user.click(within(support!).getByRole("link"));
  expect(screen.getAllByRole("dialog")).toHaveLength(1);
  expect(screen.getByRole("dialog", { name: "Who needs help" })).toBeVisible();
});

test("the rating stays hidden while too few people have answered", async () => {
  const { user } = open("/hr", routes);
  expect(await screen.findByText(/shows once at least 3 people have answered/)).toBeVisible();
  await user.click(screen.getByRole("link", { name: "See reasons" }));
  expect(screen.getByRole("dialog", { name: "What may make onboarding hard" })).toBeVisible();
});

test("Home still opens when a late department has no reason left to name", async () => {
  const odd = { ...overview.departments[0]!, reasons: [], held_by: [] };
  open("/hr", {
    ...routes,
    "GET /hr/home-layout": saved(["behind"]),
    "GET /hr/overview": { ...overview, departments: [odd] },
  });
  expect(await screen.findByText("See the late steps")).toBeVisible();
});

test("departments that are on time are named without details", async () => {
  const calm = { ...overview.departments[0]!, overdue: 0, reasons: [], held_by: [] };
  open("/hr/departments", {
    ...routes,
    "GET /hr/overview": { ...overview, overdue: 0, departments: [calm] },
  });
  expect(await screen.findByText("Every department is on time.")).toBeVisible();
  expect(screen.queryByText("Why steps are late")).toBeNull();
});

test("Home can give the main reason for each late department", async () => {
  open("/hr", { ...routes, "GET /hr/home-layout": saved(["behind"]) });
  const row = await screen.findByRole("link", { name: /HR.*5 late.*No time set for the session: 4 of 5/ });
  expect(row).toHaveAttribute("href", "/hr/departments");
  expect(screen.queryByText("How candidates are doing")).toBeNull();
});

test("the work list can be narrowed to one reason", async () => {
  const { calls } = open("/hr/work?due=overdue&cause=no_time", {
    ...routes,
    [`GET /hr/work?due=overdue&cause=no_time&${page}`]: [work],
  });
  expect(await screen.findByLabelText("Why it is late")).toHaveValue("no_time");
  expect(screen.getByRole("heading", { name: "Everyone’s open steps" })).toBeVisible();
  await waitFor(() => expect(calls("GET").some(([url]) => url.includes("cause=no_time"))).toBe(true));
});

test("HR reads what managers wrote after 90 days, by department", async () => {
  const row = {
    assignment_id: "a1", full_name: "Rohan Gupta", designation: "HR Executive", department: "Human Resources",
    manager_name: "Ananya Sharma", current_day: 91, steps: 20, done: 19, on_time: 16, late_own: 1, late_others: 2,
    checked: 5, approved_first_time: 4, changes_asked: 1, training: 2, training_done: 2, sessions: 4,
    sessions_attended: 4, sessions_missed: 0, one_on_ones: 2, buddy_calls: 1, updated_at: null,
    rating: null, summary: null, written_by: null,
  };
  const written = {
    ...row,
    assignment_id: "a2", full_name: "Asha Rao", rating: "good", summary: "Learns fast.", written_by: "Ananya Sharma",
  };
  const { user } = open("/hr/candidates", {
    ...routes,
    [`GET /hr/reviews?${page}`]: [row, written],
    [`GET /hr/reviews?department=People+Operations&${page}`]: [],
  });
  await user.click(await screen.findByRole("link", { name: "90-day reviews" }));
  const waiting = await screen.findByRole("row", { name: /Rohan Gupta/ });
  expect(waiting).toHaveTextContent("Review pending");
  expect(waiting).toHaveTextContent("Waiting on Ananya Sharma");
  expect(waiting).toHaveTextContent("2 more late, waiting on others");
  const done = screen.getByRole("row", { name: /Asha Rao/ });
  expect(done).toHaveTextContent("Learns fast.");
  expect(within(done).queryByRole("button")).toBeNull();
});

const companySettings = {
  keep_papers_days: 90,
  stores_files: true,
  daily_emails: false,
  can_email: true,
  emails_limited: false,
  can_change: true,
  leaving: [{ assignment_id: "a1", full_name: "Sneha Iyer", papers: 3, deletes_on: "2026-01-22", removed: false }],
};

test("HR shortens the time documents are kept, and keeps one person's longer", async () => {
  const { user, calls } = open("/hr/settings", {
    ...routes,
    "GET /hr/settings": companySettings,
    "POST /hr/settings/papers": { id: "s", status: "saved" },
    "POST /hr/joiners/a1/keep-papers": { id: "a1", status: "kept" },
  });
  expect(await screen.findByText(/3 documents, deleted on/)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
  await user.selectOptions(screen.getByRole("combobox", { name: "Delete them after" }), "30");
  expect(screen.getByRole("status")).toHaveTextContent("cannot be brought back");
  await user.click(screen.getByRole("button", { name: "Yes, delete them sooner" }));
  await user.click(screen.getByRole("button", { name: "Keep Sneha Iyer's documents longer" }));
  fireEvent.change(screen.getByLabelText("Keep until"), { target: { value: "2027-05-01" } });
  await user.type(screen.getByLabelText(/Why/), "An open question");
  await user.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(2));
  expect(calls("POST").map(([, o]) => JSON.parse(o.body as string))).toEqual([
    { days: 30 },
    { until: "2027-05-01", reason: "An open question" },
  ]);
});

test("the daily reminder email is off until HR turns it on", async () => {
  const { user, calls } = open("/hr/settings", {
    ...routes,
    "GET /hr/settings": companySettings,
    "POST /hr/settings/emails": { id: "s", status: "on" },
  });
  const card = within((await screen.findByRole("heading", { name: "Daily reminder email" })).closest("section")!);
  expect(card.getByText("Off")).toBeVisible();
  await user.click(card.getByRole("button", { name: "Turn on" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
  expect(JSON.parse(calls("POST")[0]![1].body as string)).toEqual({ on: true });
});

test("the sample account looks at the settings and cannot change them", async () => {
  open("/hr/settings", { ...routes, "GET /hr/settings": { ...companySettings, can_change: false } });
  expect(await screen.findByText(/needs an HR account with its own password/)).toBeVisible();
  expect(screen.getByRole("combobox", { name: "Delete them after" })).toBeDisabled();
  expect(screen.queryByRole("button", { name: /longer/ })).toBeNull();
});

test("candidates can be filtered and opened", async () => {
  const { user, calls } = open("/joiners", {
    ...routes,
    [`GET /hr/joiners?overdue=true&${page}`]: [joiner],
  });
  await user.selectOptions(await screen.findByRole("combobox", { name: "Status" }), "overdue");
  await waitFor(() =>
    expect(calls("GET").some(([url]) => url.includes("overdue=true"))).toBe(true),
  );
  const row = await screen.findByRole("row", { name: /Sneha Iyer/ });
  expect(row).toHaveTextContent("Day 9 / 90");
  await user.click(within(row).getByRole("link", { name: "View tracker for Sneha Iyer" }));
  expect(await screen.findByRole("heading", { name: "Sneha Iyer" })).toBeVisible();
  expect(screen.getByText("Email failed")).toBeVisible();
});

test("HR marks IT work as done from its own tasks", async () => {
  const { user, calls } = open("/hr/work", {
    ...routes,
    "POST /tasks/t1/complete": { id: "t1", status: "completed" },
  });
  const [mine] = await screen.findAllByRole("button", { name: /Set Up Workspace/ });
  await user.click(mine!);
  expect(await screen.findByText(/IT, and you mark it as done/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Mark as complete" }));
  expect(await screen.findByText("Task completed")).toBeVisible();
  expect(calls("POST")[0]![0]).toBe("/api/tasks/t1/complete");
});

test("one card holds everything for a manager, and goes only after HR reads it", async () => {
  const { user, calls } = open("/hr/notes", {
    ...routes,
    "POST /hr/messages/send": { id: "x1", status: "sent" },
  });
  const card = within(await screen.findByRole("article", { name: "Message to Ananya Sharma" }));
  expect(card.getByRole("link", { name: "Sneha Iyer" })).toHaveAttribute("href", "/hr/candidates/a1");
  // It is not only about late work, which is all that AI may word.
  await user.click(card.getByRole("button", { name: "Edit the message to Ananya Sharma" }));
  expect(card.queryByRole("button", { name: "Write with AI" })).toBeNull();
  await user.type(card.getByRole("textbox", { name: "Message about Sneha Iyer" }), " Thanks!");
  await user.click(card.getByRole("button", { name: "Finish editing the message to Ananya Sharma" }));
  expect(card.getByText(/Thanks!/)).toBeVisible();
  expect(calls("POST")).toHaveLength(0);
  await user.click(card.getByRole("button", { name: "Approve and send to Ananya Sharma" }));
  expect(await screen.findByText("Sent to Ananya Sharma")).toBeVisible();
  expect(sentBody(calls("POST")[0]!)).toEqual({
    receiver_id: "m1",
    parts: [{ item_ids: ["x1", "x5"], message: `${manager.parts[0]!.message} Thanks!` }],
  });
});

test("HR can dismiss the part about one person and keep the rest", async () => {
  const other = { ...manager.parts[0]!, assignment_id: "a2", joiner_name: "Kabir Malhotra", item_ids: ["x9"] };
  const { user, calls } = open("/hr/to-do", {
    ...routes,
    [`GET /hr/escalations?status=pending&confidential=true&${page}`]: [],
    [`GET /hr/messages?${page}`]: [{ ...manager, parts: [other, manager.parts[0]!] }],
    "POST /hr/messages/dismiss": { id: "x9", status: "dismissed" },
  });
  await user.click(await screen.findByRole("button", { name: "Dismiss the part about Kabir Malhotra" }));
  await user.type(screen.getByRole("textbox", { name: /Why is no action needed/ }), "Booked");
  await user.click(screen.getByRole("button", { name: "Dismiss" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
  expect(sentBody(calls("POST")[0]!)).toEqual({ item_ids: ["x9"], note: "Booked" });
});

test("a message nobody can receive any more can only be dismissed", async () => {
  open("/hr/to-do", {
    ...routes,
    [`GET /hr/messages?${page}`]: [{ ...manager, receiver_id: null, receiver_name: "Their buddy" }],
  });
  const card = within(await screen.findByRole("article", { name: "Message to Their buddy" }));
  expect(card.getByText(/can only be dismissed/)).toBeVisible();
  expect(card.queryByRole("button", { name: /Approve and send/ })).toBeNull();
});

test("the sent tab says what was read, and HR closes it with what was done", async () => {
  const { user, calls } = open("/hr/escalations?status=sent", {
    ...routes,
    [`GET /hr/messages/sent?${page}`]: [
      sent,
      { ...sent, id: "n1", status: null, joiner_name: null, assignment_id: null, read: false },
    ],
    "POST /hr/escalations/x7/resolve": { id: "x7", status: "resolved" },
  });
  expect(await screen.findByText(/Meera Nair, .* · Read$/)).toBeVisible();
  expect(screen.getByText(/· Not read yet$/)).toBeVisible();
  // What HR wrote directly has no outcome to follow.
  await user.click(screen.getByRole("button", { name: /as resolved/ }));
  await user.type(screen.getByRole("textbox", { name: /What was done/ }), "They chose one");
  await user.click(screen.getByRole("button", { name: "Mark as resolved" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
  expect(sentBody(calls("POST")[0]!)).toEqual({ note: "They chose one" });
});

test("the menu has one count, and HR can write to a manager from To do", async () => {
  const { user, calls } = open("/hr/to-do", { ...routes, "POST /hr/notes": { id: "n1", status: "sent" } });
  // One private item, one card, one failed sign-up and one late step.
  const menu = within(await screen.findByRole("navigation", { name: "Main" }));
  expect(await menu.findByRole("link", { name: /^To do ?4$/ })).toBeVisible();
  expect(menu.getAllByRole("link")).toHaveLength(6);
  await user.click(screen.getByRole("button", { name: "Write a message" }));
  await user.selectOptions(await screen.findByLabelText(/^Manager/), "m1");
  await user.type(screen.getByLabelText("Note to Ananya Sharma"), "Thank you");
  await user.click(screen.getByRole("button", { name: "Send note" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
});

test("an empty To do page says so", async () => {
  open("/hr/to-do", {
    ...routes,
    [`GET /hr/escalations?status=pending&confidential=true&${page}`]: [],
    [`GET /hr/messages?${page}`]: [],
  });
  expect(await screen.findByText("No message is waiting to be sent.")).toBeVisible();
});

test("adding a candidate previews the plan and only sends what was chosen", async () => {
  const { user, calls } = open("/hr/candidates/new", {
    ...routes,
    "POST /hr/joiners": { id: "a1", status: "invite_failed" },
  });
  await user.type(await screen.findByLabelText("Full name"), "Devika Shah");
  await user.type(screen.getByLabelText("Work email"), "devika@example.com");
  await user.selectOptions(screen.getByLabelText("Department"), "Product");
  await user.selectOptions(screen.getByLabelText(/^Role/), "Product Associate");
  expect(await screen.findByText(/Shadow a Product Session/)).toBeVisible();
  const manager = screen.getByLabelText(/^Hiring manager/);
  expect(within(manager).queryByText("Ananya Sharma")).toBeNull();
  await user.selectOptions(manager, "Tara Bose");
  await user.selectOptions(screen.getByLabelText(/^Buddy/), "b1");
  await user.type(screen.getByLabelText(/^Start date/), "2026-02-01");
  expect(screen.getByRole("checkbox", { name: /welcome email/ })).toBeChecked();
  await user.click(screen.getByRole("button", { name: "Create and start onboarding" }));
  expect(await screen.findByText(/was added, but the welcome email was not sent/)).toBeVisible();
  expect(sentBody(calls("POST")[0]!)).toMatchObject({
    manager_id: "m2",
    buddy_id: "b1",
    phone: null,
    send_invite: true,
  });
  expect(await screen.findByRole("heading", { name: "Sneha Iyer" })).toBeVisible();
});

test("a failed welcome email can be sent again, or replaced by a link", async () => {
  const { user } = open("/hr/candidates/a1", {
    ...routes,
    "POST /hr/joiners/a1/invite-email": { status: "sent", message: "The email was sent." },
    "POST /hr/joiners/a1/invite": { token: "secret-token", expires_at: "2026-01-28T10:00:00Z" },
  });
  await user.click(await screen.findByRole("button", { name: "Resend welcome email" }));
  await user.click(screen.getByRole("button", { name: "Send welcome email" }));
  expect(await screen.findByText("The email was sent.")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Create sign-up link" }));
  const link = await screen.findByRole("textbox", { name: "Sign-up link" });
  expect(link).toHaveValue(`${window.location.origin}/welcome#secret-token`);
});

test("removing someone needs a reason, and they can be restored", async () => {
  const gone = {
    assignment_id: "a1", full_name: "Sneha Iyer", email: "sneha.iyer@example.com",
    designation: "People Operations Associate", department: "HR",
    removed_at: "2026-01-20T10:00:00Z", reason: "Offer withdrawn",
  };
  const { user, calls } = open("/hr/candidates/a1", {
    ...routes,
    "POST /hr/joiners/a1/remove": { id: "a1", status: "removed" },
    "GET /hr/joiners/removed?limit=20&offset=0": [gone],
    "POST /hr/joiners/a1/restore": { id: "a1", status: "restored" },
  });
  await user.click(await screen.findByRole("button", { name: "Remove" }));
  expect(screen.getByRole("button", { name: "Remove Sneha" })).toBeDisabled();
  await user.type(screen.getByLabelText(/^Why/), "Offer withdrawn");
  await user.click(screen.getByRole("button", { name: "Remove Sneha" }));
  expect(await screen.findByRole("heading", { name: "Candidates" })).toBeVisible();
  expect(sentBody(calls("POST")[0]!)).toEqual({ reason: "Offer withdrawn" });
  await user.click(await screen.findByRole("link", { name: "Removed people" }));
  await user.click(await screen.findByRole("button", { name: "Restore Sneha Iyer" }));
  expect(await screen.findByText("Sneha Iyer is back in Candidates")).toBeVisible();
});

test("someone with an account can be sent a new password link, never shown to HR", async () => {
  const { user } = open("/hr/candidates/a1", {
    ...routes,
    "GET /hr/joiners/a1": { ...detail, invite_status: "activated", can_sign_in: true },
    "POST /hr/joiners/a1/invite-email": { status: "sent", message: "The email is on its way." },
  });
  await user.click(await screen.findByRole("button", { name: "Send new password link" }));
  expect(screen.queryByRole("button", { name: "Create sign-up link" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "Send link" }));
  expect(await screen.findByText("The email is on its way.")).toBeVisible();
});

test("private answers stay private, and opening a confidential one needs a second step", async () => {
  const { user, calls } = open("/hr/candidates/a1?tab=feedback", {
    ...routes,
    "POST /hr/joiners/a1/check-ins/s7/open": {
      checkpoint_day: 7,
      rating: 1,
      blocker_tag: "none",
      comment: "Please keep this quiet",
    },
  });
  expect(await screen.findByText("They kept this answer private. Their manager cannot read it either.")).toBeVisible();
  expect(screen.getByText("CONFIDENTIAL — DO NOT NOTIFY MANAGER")).toBeVisible();
  expect(screen.getByText(/What was said stays between Sneha and their manager/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Read their answer" }));
  expect(screen.getByText(/Your name and the time will be recorded/)).toBeVisible();
  expect(calls("POST")).toHaveLength(0);
  await user.click(screen.getByRole("button", { name: "Open answer" }));
  expect(await screen.findByText(/Please keep this quiet/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Hide answer" }));
  expect(screen.queryByText(/Please keep this quiet/)).toBeNull();
});

test("the audit trail names who did what, for escalations as well as steps", async () => {
  open("/hr/candidates/a1?tab=audit", routes);
  expect(await screen.findByText(/approved/)).toHaveTextContent("Meera Nair (HR) approved Escalation");
  expect(screen.queryByText(/undefined/)).toBeNull();
});

test("a confidential message has its own card, and only a person sends or dismisses it", async () => {
  const { user, calls } = open("/hr/escalations", {
    ...routes,
    "POST /hr/escalations/x2/message": { id: "x2", status: "pending" },
    "POST /hr/escalations/x2/approve": { id: "x2", status: "sent" },
    "POST /hr/escalations/x2/dismiss": { id: "x2", status: "dismissed" },
  });
  expect(await screen.findByText("CONFIDENTIAL — DO NOT NOTIFY MANAGER")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Edit draft" }));
  expect(screen.queryByRole("button", { name: "Write with AI" })).toBeNull();
  await user.type(screen.getByRole("textbox", { name: "Message to Sneha Iyer" }), " Thanks!");
  await user.click(screen.getByRole("button", { name: "Save draft" }));
  expect(await screen.findByText("Draft saved")).toBeVisible();
  expect(sentBody(calls("POST")[0]!)).toEqual({ message: "Can we talk? Thanks!" });

  // The confidential message goes to the joiner, never to the manager.
  await user.click(screen.getByRole("button", { name: "Approve and send to Sneha Iyer" }));
  expect(await screen.findByText("Sent to Sneha Iyer")).toBeVisible();

  await user.click(screen.getByRole("button", { name: "Dismiss" }));
  await user.type(screen.getByRole("textbox", { name: /Why is no action needed/ }), "Booked");
  await user.click(screen.getByRole("button", { name: "Dismiss" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(3));
  expect(sentBody(calls("POST")[2]!)).toEqual({ note: "Booked" });
});

test("a template shows every RACI owner, and a new step is sent with its owners", async () => {
  const { user, calls } = open("/hr/templates", {
    ...routes,
    "POST /hr/templates/product_associate/tasks": { id: "tt2", status: "added" },
  });
  expect(await screen.findByText("Shadow a Product Session")).toBeVisible();
  for (const part of ["Responsible", "Accountable", "Consulted", "Informed"]) {
    expect(screen.getByText(part)).toBeVisible();
  }
  await user.click(screen.getByRole("button", { name: "Add step" }));
  const form = screen.getByRole("dialog");
  expect(within(form).getByText(/Plans already running stay the same/)).toBeVisible();
  await user.type(within(form).getByLabelText("Title"), "Meet a customer");
  await user.type(within(form).getByLabelText(/^Short guide/), "Listen and take notes.");
  await user.type(within(form).getByLabelText(/^Due day/), "20");
  await user.selectOptions(within(form).getByLabelText("Buddy"), "consulted");
  await user.click(within(form).getByRole("button", { name: "Add step" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
  expect(sentBody(calls("POST")[0]!)).toMatchObject({
    title: "Meet a customer",
    due_day: 20,
    responsible: "joiner",
    consulted: ["buddy"],
    informed: [],
  });
});

test("answers list their facts and open the people they mention", async () => {
  const { user } = open("/hr", {
    ...routes,
    "POST /hr/ask": {
      answer: "Sneha Iyer is waiting on IT support.",
      citations: [
        { text: "1 overdue step is waiting on IT support.", assignment_id: null },
        { text: "Sneha Iyer", assignment_id: "a1" },
      ],
      source: "groq",
      degraded: false,
    },
  });
  await user.click(await screen.findByRole("button", { name: "Ask a question" }));
  await user.click(screen.getByRole("button", { name: "Who is waiting on IT?" }));
  expect(await screen.findByText("1 overdue step is waiting on IT support.")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Open Sneha Iyer" }));
  expect(await screen.findByRole("heading", { name: "Sneha Iyer" })).toBeVisible();
});

test("demo controls appear only when the server allows them", async () => {
  const { user, calls } = open("/hr", {
    ...routes,
    "GET /auth/me": { ...me, demo_controls: true },
    "GET /hr/today": { ...today, brief: written },
    "GET /hr/demo": {
      ai_off: false,
      missed_training: [{ assignment_id: "a2", full_name: "Aarav Mehta" }],
      low_day_30: [],
    },
    "POST /hr/demo/a2/missed-training": { id: "t9", status: "overdue" },
  });
  await user.click(await screen.findByRole("button", { name: "Demo controls" }));
  await user.selectOptions(
    await screen.findByRole("combobox", { name: /misses POSH/ }),
    "Aarav Mehta",
  );
  await user.click(screen.getByRole("button", { name: "Miss training" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
  await user.click(screen.getByRole("button", { name: "Add a Product joiner" }));
  expect(await screen.findByLabelText("Department")).toHaveValue("d2");
  expect(screen.getByLabelText(/^Role/)).toHaveValue("product_associate");
});

test("a sign-up link sets the first password and opens the plan", async () => {
  const { user, calls } = open("/welcome#secret-token", {
    "GET /auth/me": () => reply("Please sign in.", 401),
    "POST /auth/accept-invite": { ...me, role: "employee" },
  });
  await user.type(await screen.findByLabelText(/^New password/), "a-long-new-password");
  await user.type(screen.getByLabelText("Type it again"), "different");
  expect(screen.getByRole("alert")).toHaveTextContent("do not match");
  expect(screen.getByRole("button", { name: "Open my plan" })).toBeDisabled();
  await user.clear(screen.getByLabelText("Type it again"));
  await user.type(screen.getByLabelText("Type it again"), "a-long-new-password");
  await user.click(screen.getByRole("button", { name: "Open my plan" }));
  expect(await screen.findByText(/do not have an onboarding plan/)).toBeVisible();
  expect(sentBody(calls("POST")[0]!)).toEqual({
    token: "secret-token",
    password: "a-long-new-password",
  });
});

test("a new password link says what happens to the old one", async () => {
  open("/welcome?reset#secret-token", { "GET /auth/me": () => reply("Please sign in.", 401) });
  expect(await screen.findByRole("heading", { name: "Choose a new password" })).toBeVisible();
  expect(screen.getByText(/Your old password stops working/)).toBeVisible();
});

test("a sign-up link without its code explains what to do", async () => {
  open("/welcome", { "GET /auth/me": () => reply("Please sign in.", 401) });
  expect(await screen.findByText("This link is not complete")).toBeVisible();
});

test("sample details fill in the whole form when the server offers them", async () => {
  const sample = {
    full_name: "Maya Thomas",
    email: "maya.thomas.1a2b3c@example.com",
    department_id: "d2",
    template_key: "product_associate",
    manager_id: "m2",
  };
  const { user, calls } = open("/hr/candidates/new", {
    ...routes,
    "GET /hr/options": { ...(routes["GET /hr/options"] as object), sample },
    "POST /hr/joiners": { id: "a1", status: "invite_sent" },
  });
  await user.click(await screen.findByRole("button", { name: "Fill in sample details" }));
  await user.click(screen.getByRole("button", { name: "Create and start onboarding" }));
  expect(await screen.findByText(/Maya Thomas was added and the welcome email/)).toBeVisible();
  const body = sentBody(calls("POST")[0]!);
  expect(body).toMatchObject(sample);
  expect(body.joining_date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
});

test("a private message opens on a second step, and cards name the sender", async () => {
  const message: Escalation = {
    ...confidential,
    id: "x3",
    kind: "joiner_message",
    survey_id: null,
    reason: "Private message to HR",
  };
  const { user } = open("/hr/escalations?status=pending", {
    ...routes,
    [`GET /hr/escalations?status=pending&confidential=true&${page}`]: [message],
    "POST /hr/escalations/x3/open": { body: "I need to talk about my manager" },
  });
  expect(await screen.findByText(/^From Meera Nair \(HR\) to Sneha Iyer, privately$/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Read their message" }));
  expect(screen.queryByText(/I need to talk/)).toBeNull();
  await user.click(screen.getByRole("button", { name: "Open message" }));
  expect(await screen.findByText("I need to talk about my manager")).toBeVisible();
});

test("HR gives what the plan asks HR for, from the joiner's own step", async () => {
  const thing = { url: null, file_id: null, file_name: null, size_bytes: null, given: false };
  const step = {
    ...detail.tasks[0]!,
    id: "t9",
    status: "not_started" as const,
    waiting_on: "hr" as const,
    link_requested: true,
    materials: [
      { ...thing, title: "Appointment letter", given_by: "hr" as const, can_give: true },
      { ...thing, title: "Code repository", given_by: "manager" as const, can_give: false },
    ],
  };
  const { user, calls } = open("/hr/candidates/a1?task=t9", {
    ...routes,
    "GET /hr/joiners/a1": { ...detail, tasks: [step] },
    "POST /tasks/t9/materials/link": { id: "i1", status: "shared" },
  });
  expect(await screen.findByText("Their manager still has to give Code repository.")).toBeVisible();
  expect(screen.getByLabelText("Choose a file: Appointment letter")).toBeEnabled();
  await user.type(screen.getByLabelText("Link: Appointment letter"), "https://example.com/letter");
  await user.click(screen.getByRole("button", { name: "Give link" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
  const [path, request] = calls("POST")[0] as [string, RequestInit];
  expect(path).toBe("/api/tasks/t9/materials/link");
  expect(JSON.parse(request.body as string)).toEqual({
    title: "Appointment letter",
    url: "https://example.com/letter",
  });
});

const call: HrCall = {
  id: "c1",
  topic: "Your first weeks",
  starts_at: "2099-01-21T10:30:00Z",
  place: "Room 4",
  planned_by: "Meera Nair",
};

test("HR schedules a call from the candidate page, and is told who can see it", async () => {
  const { user, calls } = open("/hr/candidates/a1", {
    ...routes,
    "POST /hr/joiners/a1/calls": { id: "c1", status: "planned" },
  });
  await user.click(await screen.findByRole("button", { name: "Schedule a call" }));
  const drawer = within(screen.getByRole("dialog"));
  expect(drawer.getByText(/Their manager is not told.*has not signed up yet/)).toBeInTheDocument();
  const save = drawer.getByRole("button", { name: "Schedule call" });
  expect(save).toBeDisabled();
  await user.type(drawer.getByLabelText(/What is it about/), call.topic);
  fireEvent.change(drawer.getByLabelText("Date and time"), { target: { value: "2099-01-21T16:00" } });
  await user.type(drawer.getByLabelText("Place or meeting link"), call.place);
  await user.click(save);
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
  expect(sentBody(calls("POST")[0]!)).toEqual({
    topic: call.topic,
    place: call.place,
    starts_at: new Date("2099-01-21T16:00").toISOString(),
  });
});

test("cancelling a planned call asks first", async () => {
  const { user, calls } = open("/hr/candidates/a1", {
    ...routes,
    "GET /hr/joiners/a1": { ...detail, call },
    "POST /hr/calls/c1/cancel": { id: "c1", status: "cancelled" },
  });
  const planned = within(await screen.findByRole("region", { name: "Call with Sneha" }));
  expect(planned.getByText(call.topic)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Schedule a call" })).toBeNull();
  // It has not taken place yet.
  expect(planned.queryByRole("button", { name: "It took place" })).toBeNull();
  await user.click(planned.getByRole("button", { name: "Cancel call" }));
  expect(calls("POST")).toHaveLength(0);
  await user.click(planned.getByRole("button", { name: "Yes, cancel it" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
});

test("an escalation offers a call, or shows when it is", async () => {
  open("/hr/escalations", {
    ...routes,
    [`GET /hr/escalations?status=pending&confidential=true&${page}`]: [
      { ...confidential, call },
      { ...confidential, id: "x8", joiner_name: "Kabir Malhotra" },
    ],
  });
  expect(await screen.findByRole("link", { name: "Open the call with Sneha" })).toHaveAttribute(
    "href",
    "/hr/candidates/a1",
  );
  expect(screen.getAllByRole("button", { name: "Schedule a call" })).toHaveLength(1);
});

test("after its time, HR says whether the call took place", async () => {
  const over = { ...call, starts_at: "2020-01-21T10:30:00Z" };
  const { user, calls } = open("/hr/candidates/a1", {
    ...routes,
    "GET /hr/joiners/a1": { ...detail, call: over },
    "POST /hr/calls/c1/complete": { id: "c1", status: "done" },
  });
  await user.click(await screen.findByRole("button", { name: "It took place" }));
  await waitFor(() => expect(calls("POST")[0]![0]).toBe("/api/hr/calls/c1/complete"));
});

test("HR can only write to the people a late step waits on", async () => {
  const people = [
    { party: "joiner", name: "Sneha Iyer" },
    { party: "buddy", name: "Isha Menon" },
  ] as const;
  const draft = (message: string) => ({
    reason: "Steps overdue", message, evidence: [], source: "fallback", degraded: true, generated_at: "2026-01-20T10:00:00Z",
  });
  const { user, calls } = open("/hr/candidates/a1", {
    ...routes,
    "GET /hr/joiners/a1": { ...detail, can_write_to: [...people] },
    "POST /hr/joiners/a1/escalation-draft?send_to=joiner": draft("Hello Sneha"),
    "POST /hr/joiners/a1/escalation-draft?send_to=buddy": draft("Sneha is waiting on you"),
    "POST /hr/joiners/a1/escalations": { id: "x9", status: "pending" },
  });
  await user.click(await screen.findByRole("button", { name: "Draft escalation" }));
  const drawer = within(await screen.findByRole("dialog"));
  expect(drawer.queryByText(/Ananya Sharma/)).not.toBeInTheDocument();
  await user.click(drawer.getByRole("button", { name: "Write a draft for me" }));
  expect(await drawer.findByDisplayValue("Hello Sneha")).toBeVisible();
  // Another person has other steps, so the words for the first one are cleared.
  await user.selectOptions(drawer.getByLabelText(/Send to/), "buddy");
  expect(drawer.getByLabelText("Message to Isha Menon")).toHaveValue("");
  await user.click(drawer.getByRole("button", { name: "Write a draft for me" }));
  expect(await drawer.findByDisplayValue("Sneha is waiting on you")).toBeVisible();
  await user.click(drawer.getByRole("button", { name: "Add to To do" }));
  const saved = () => calls("POST").find(([url]) => url === "/api/hr/joiners/a1/escalations");
  await waitFor(() => expect(saved()).toBeDefined());
  expect(JSON.parse(saved()![1].body as string)).toMatchObject({ send_to: "buddy" });
});

test("when only HR or IT is late, there is nobody to write to", async () => {
  const { user } = open("/hr/candidates/a1", {
    ...routes,
    "GET /hr/joiners/a1": { ...detail, can_write_to: [] },
  });
  await user.click(await screen.findByRole("button", { name: "Draft escalation" }));
  const drawer = within(await screen.findByRole("dialog"));
  expect(drawer.getByText(/waiting on HR or IT/)).toBeVisible();
  expect(drawer.queryByRole("textbox")).not.toBeInTheDocument();
});

test("a late step says why, who holds it up, and sends them one ready message", async () => {
  const { user, calls } = open("/hr/candidates/a1?tab=alerts", {
    ...routes,
    "POST /hr/joiners/a1/escalations": { id: "x9", status: "sent" },
  });
  const row = within(await screen.findByRole("row", { name: /Set Up Workspace/ }));
  expect(row.getByText("No time set for the session")).toBeVisible();
  expect(row.getByText("Ananya Sharma")).toBeVisible();
  expect(row.getByText("Ask Ananya to set a time.")).toBeVisible();
  await user.click(row.getByRole("button", { name: /Send message/ }));
  const drawer = within(await screen.findByRole("dialog"));
  // Nothing is sent before HR has read it.
  expect(calls("POST")).toHaveLength(0);
  await user.type(drawer.getByRole("textbox"), " Thanks!");
  await user.click(drawer.getByRole("button", { name: "Send to Ananya" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
  expect(sentBody(calls("POST")[0]!)).toMatchObject({
    send_to: "manager",
    task_id: "t1",
    send_now: true,
    message: "Set Up Workspace for Sneha has no time yet. Please set one this week. Thanks!",
  });
});

test("under the table, each person gets one message about everything", async () => {
  const twin = { ...escalation, status: "sent" as const, sent_at: "2026-01-20T10:00:00Z" };
  const { user, calls } = open("/hr/candidates/a1?tab=alerts", {
    ...routes,
    "GET /hr/joiners/a1": {
      ...detail,
      messages: [manager],
      escalations: [
        // Two reasons to write to one person are already in the one message.
        { ...escalation, id: "x1" },
        { ...escalation, id: "x5" },
        { ...twin, id: "x6" },
        { ...twin, id: "x7" },
        { ...escalation, id: "x8", status: "dismissed" },
      ],
    },
    "POST /hr/messages/send": { id: "x1", status: "sent" },
  });
  expect(await screen.findAllByRole("button", { name: /^Approve and send/ })).toHaveLength(1);
  expect(screen.getAllByRole("button", { name: "Mark as resolved" })).toHaveLength(1);
  expect(screen.getByText("Closed messages (1)")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Approve and send to Ananya Sharma" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
  expect(sentBody(calls("POST")[0]!)).toEqual({
    receiver_id: "m1",
    parts: [{ item_ids: ["x1", "x5"], message: manager.parts[0]!.message }],
  });
});

test("reasons the table already gives are not repeated under it", async () => {
  const signals = [
    { code: "others_overdue" as const, detail: "Waiting on others", tasks: ["Set Up Workspace"], task_ids: [] },
    { code: "support_suggested" as const, detail: "A manager check-in may help", tasks: [], task_ids: [] },
  ];
  open("/hr/candidates/a1?tab=alerts", { ...routes, "GET /hr/joiners/a1": { ...detail, signals } });
  expect(await screen.findByText("A manager check-in may help")).toBeVisible();
  expect(screen.queryByText("Waiting on others")).toBeNull();
});

test("each late step offers what solves it, not always a message", async () => {
  const step = detail.tasks[0]!;
  const base = { ...detail.late[0]!, message: null };
  const late = [
    { ...base, task_id: "a", cause: "no_buddy" as const },
    { ...base, task_id: "b", cause: "cannot_sign_in" as const, owner: "joiner" as const },
    { ...base, task_id: "c", cause: "not_started" as const, owner: "it" as const, owner_name: "IT support" },
    { ...detail.late[0]!, task_id: "d", messaged_at: "2026-01-20T10:00:00Z" },
  ];
  const tasks = late.map(({ task_id }) => ({ ...step, id: task_id, title: `Step ${task_id}` }));
  const { user } = open("/hr/candidates/a1?tab=alerts", {
    ...routes,
    "GET /hr/joiners/a1": { ...detail, late, tasks },
  });
  expect(await screen.findByRole("button", { name: "Choose a buddy: Step a" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Welcome email: Step b" })).toBeVisible();
  expect(screen.getByText("Ask IT to finish it, then mark it as done.")).toBeVisible();
  expect(screen.getByRole("button", { name: "Send again: Step d" })).toBeVisible();
  // The step opens beside the table, with what HR can do.
  await user.click(screen.getByRole("button", { name: "Open step: Step c" }));
  const drawer = within(await screen.findByRole("dialog"));
  expect(drawer.getByRole("button", { name: "Mark as complete" })).toBeVisible();
});

const cardsOnPage = () =>
  [...document.querySelectorAll("main [data-tour]")]
    .map((e) => e.getAttribute("data-tour")!)
    .filter((name) => name in cards);
const saved = (names: string[], numbers = usual.numbers) => ({
  layout: {
    cards: [
      ...names.map((name) => ({ name, shown: true })),
      ...usual.cards.filter((c) => !names.includes(c.name)).map((c) => ({ ...c, shown: false })),
    ],
    numbers,
  },
});

test("HR chooses which cards and numbers Home shows, and it is saved", async () => {
  let layout: unknown = { layout: null };
  const { user, calls } = open("/hr", {
    ...routes,
    "GET /hr/home-layout": () => reply(layout),
    "POST /hr/home-layout": () => {
      layout = { layout: sentLayout() };
      return reply({ id: "h1", status: "saved" });
    },
  });
  const sentLayout = () =>
    sentBody(calls("POST").find(([url]) => url.includes("home-layout")) as [string, RequestInit]);
  await user.click(await screen.findByRole("button", { name: "Customize" }));
  const panel = within(screen.getByRole("dialog", { name: "Customize your Home" }));
  expect(panel.getByRole("button", { name: "Save" })).toBeDisabled();
  await user.click(panel.getByRole("checkbox", { name: /Next 7 days/ }));
  await user.click(panel.getByRole("button", { name: "Move Needs you up" }));
  await user.click(panel.getByRole("button", { name: "Move Needs you up" }));
  await user.selectOptions(panel.getByRole("combobox", { name: "Top left" }), "Late steps");
  // The page behind already shows it.
  expect(cardsOnPage()).toEqual(["needs", "brief", "numbers", "feelings", "stages", "week"]);
  await user.click(panel.getByRole("button", { name: "Save" }));
  expect(await screen.findByText("Your Home page is saved")).toBeVisible();
  expect(screen.queryByRole("dialog")).toBeNull();
  const body = sentLayout();
  expect(body.numbers).toEqual(["late_steps", "training", "sessions", "on_track"]);
  expect(body.cards).toContainEqual({ name: "week", shown: true });
  expect(cardsOnPage()[0]).toBe("needs");
});

test("closing the Customize panel without saving changes nothing", async () => {
  const { user, calls } = open("/hr", routes);
  await user.click(await screen.findByRole("button", { name: "Customize" }));
  await user.click(screen.getByRole("checkbox", { name: /Needs you/ }));
  expect(cardsOnPage()).not.toContain("needs");
  await user.click(screen.getByRole("button", { name: "Close" }));
  expect(cardsOnPage()).toHaveLength(5);
  expect(calls("POST").filter(([url]) => url.includes("home-layout"))).toHaveLength(0);
});

test("the usual layout comes back in one press", async () => {
  const { user, calls } = open("/hr", {
    ...routes,
    "GET /hr/home-layout": saved(["needs"]),
    "DELETE /hr/home-layout": { id: "h1", status: "reset" },
  });
  await user.click(await screen.findByRole("button", { name: "Customize" }));
  // The last card cannot be hidden.
  expect(screen.getByRole("checkbox", { name: /Needs you/ })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Use the usual layout" }));
  await user.click(screen.getByRole("button", { name: "Save" }));
  expect(await screen.findByText("Your Home page is back to the usual one")).toBeVisible();
  expect(calls("DELETE")).toHaveLength(1);
});

test("hiding a card never hides that something is urgent", async () => {
  open("/hr", { ...routes, "GET /hr/home-layout": saved(["stages"]) });
  const urgent = today.needs.filter((n) => n.urgent).length;
  expect(
    await screen.findByRole("link", { name: new RegExp(`^${urgent} urgent things? needs? you$`) }),
  ).toHaveAttribute("href", "/hr/to-do");
  expect(screen.getByRole("link", { name: "1 joiner late on mandatory training" })).toBeVisible();
});

test("the shared sample account keeps its layout in this browser only", async () => {
  const { user, calls } = open("/hr", { ...routes, "GET /auth/me": { ...me, is_sample: true } });
  await user.click(await screen.findByRole("button", { name: "Customize" }));
  expect(screen.getByText(/your layout stays in this browser/)).toBeVisible();
  await user.click(screen.getByRole("checkbox", { name: /Next 7 days/ }));
  await user.click(screen.getByRole("button", { name: "Save" }));
  expect(cardsOnPage()).toContain("week");
  expect(localStorage.getItem("hr-home-layout")).toContain("week");
  expect(calls("POST").filter(([url]) => url.includes("home-layout"))).toHaveLength(0);
  localStorage.removeItem("hr-home-layout");
});

test("if the saved layout cannot be loaded, Home still opens and cannot overwrite it", async () => {
  open("/hr", { ...routes, "GET /hr/home-layout": () => reply("Not possible", 400) });
  expect(await screen.findByRole("heading", { name: /Needs you/ })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Customize" })).toBeNull();
});

test("any saved layout is made to fit the page of today", () => {
  for (const broken of [null, undefined, {}, { cards: 1, numbers: [] }, { cards: [null], numbers: [] }])
    expect(fit(broken as never)).toEqual(usual);
  const old = fit({
    cards: [{ name: "gone", shown: true }, { name: "week", shown: true }, { name: "week", shown: false }],
    numbers: ["joiners", "gone", "joiners"],
  });
  expect(old.cards).toHaveLength(7);
  expect(old.cards[0]).toEqual({ name: "week", shown: true });
  expect(old.numbers).toEqual(["joiners", "on_track", "training", "sessions"]);
  expect(fit({ cards: usual.cards.map((c) => ({ ...c, shown: false })), numbers: [] })).toEqual(usual);
  expect(move(usual, "brief", -1)).toBe(usual);
  expect(putNumber(usual, 0, "joiners").numbers).toEqual(["joiners", "training", "sessions", "late_steps"]);
});

test("every row of Home is full, whatever is hidden or moved", () => {
  expect(arrange(usual).map((c) => c.span)).toEqual([4, 2, 3, 3, 6]);
  // A tall card never stands beside a short one, which would leave empty space.
  const some = ["behind", "stages", "week"].map((name) => ({ name, shown: true }));
  expect(arrange({ ...usual, cards: some as typeof usual.cards }).map((c) => c.span)).toEqual([6, 6, 6]);
  for (let mask = 1; mask < 128; mask += 1) {
    for (const order of [usual.cards, [...usual.cards].reverse()]) {
      const layout = { ...usual, cards: order.map((c, n) => ({ ...c, shown: (mask & (1 << n)) > 0 })) };
      let row = 0;
      for (const { span } of arrange(layout)) {
        row += span;
        expect(row).toBeLessThanOrEqual(6);
        if (row === 6) row = 0;
      }
      expect(row).toBe(0);
    }
  }
});

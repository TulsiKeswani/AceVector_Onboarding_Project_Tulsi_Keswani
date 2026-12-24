import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";

import type { HrJoiner, HrJoinerDetail, Me, Overview, SuggestedNote, WorkItem } from "../api/types";
import { type Reply, open, reply } from "./open";

const me: Me = {
  id: "h1",
  full_name: "Meera Nair",
  role: "hr",
  designation: "People Lead",
  has_onboarding: false,
  is_buddy: false,
  demo_controls: false,
};

const overview: Overview = {
  active_joiners: 5,
  completion_percent: 61,
  expected_percent: 69,
  bands: { on_track: 4, at_risk: 0, delayed: 1 },
  overdue: 8,
  overdue_by_owner: [{ owner: "it", tasks: 1, joiners: 1 }],
  without_buddy: 1,
  phases: [{ phase: "onboarding", completed: 6, total: 12 }],
  departments: [
    {
      id: "d1",
      name: "HR",
      joiners: 2,
      completion_percent: 62,
      expected_percent: 75,
      overdue: 5,
      bands: { on_track: 1, at_risk: 0, delayed: 1 },
      slowest_phase: "onboarding",
      completed_last_7_days: 3,
      completed_previous_7_days: 1,
      survey_average: null,
    },
  ],
  surveys: { responses: 2, min_responses: 3, average: null, blockers: [] },
  feedback: { given: 1, joiners: 1, joiners_without: 4 },
};

const joiner: HrJoiner = {
  assignment_id: "a1",
  full_name: "Sneha Iyer",
  designation: "People Operations Associate",
  department: "HR",
  manager_id: "m1",
  manager_name: "Ananya Sharma",
  buddy_name: null,
  joining_date: "2026-01-12",
  current_day: 9,
  phase: "onboarding",
  completion_percent: 35,
  expected_percent: 60,
  band: "delayed",
  phases: [{ phase: "onboarding", completed: 1, total: 12 }],
  signals: [{ code: "compliance_overdue", detail: "Mandatory training is overdue", tasks: ["POSH"] }],
  overdue: 5,
  alert_status: "open",
};

const detail: HrJoinerDetail = {
  ...joiner,
  email: "sneha.iyer@example.com",
  can_sign_in: false,
  tasks: [
    {
      id: "t1",
      title: "Set Up Workspace",
      summary: "Get your laptop.",
      phase: "onboarding",
      status: "in_progress",
      due_date: "2026-01-13",
      due_day: 1,
      is_overdue: true,
      is_compliance: false,
      requires_review: false,
      survey_checkpoint: null,
      responsible: "it",
      waiting_on: "it",
      needs_link: false,
      external_link: null,
      link_requested: false,
      contacts: [],
      resource: null,
      feedback: [],
      actions: ["complete"],
    },
  ],
  feedback_count: 1,
  support: [{ id: "s1", type: "one_on_one", status: "open", created_at: "2026-01-20T10:00:00Z" }],
  notes: [],
  history: [
    {
      id: "e1",
      at: "2026-01-02T10:00:00Z",
      who: "Meera Nair",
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
  for_hr: true,
};

const suggestion: SuggestedNote = {
  assignment_id: "a1",
  joiner_name: "Sneha Iyer",
  manager_id: "m1",
  manager_name: "Ananya Sharma",
  reasons: ["Mandatory training is overdue: POSH"],
  draft: "POSH is mandatory and overdue for Sneha.",
  last_note_at: null,
};

const page = "limit=20&offset=0";
const routes: Record<string, Reply> = {
  "GET /auth/me": me,
  "GET /hr/overview": overview,
  [`GET /hr/work?for_hr=true&${page}`]: [work],
  [`GET /hr/suggested-notes?${page}`]: [suggestion],
  [`GET /hr/notes?${page}`]: [],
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
    templates: [{ key: "product_associate", designation: "Product Associate" }],
    sample: null,
  },
};

const sentBody = (call: [string, RequestInit]) => JSON.parse(call[1].body as string);

test("overview shows group figures and hides small survey groups", async () => {
  open("/", routes);
  expect(await screen.findByText("61%")).toBeVisible();
  expect(screen.getByText(/1 joiner has no buddy yet/)).toBeVisible();
  expect(screen.getByText("IT support")).toBeVisible();
  expect(screen.getByText(/appear once 3 people have answered/)).toBeVisible();
  expect(screen.getByText(/up from 1 the week before/)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Demo controls" })).toBeNull();
});

test("a failed load offers another try", async () => {
  let fail = true;
  const { user } = open("/overview", {
    ...routes,
    "GET /hr/overview": () => (fail ? reply("The server had a problem.", 400) : reply(overview)),
  });
  expect(await screen.findByText("The server had a problem.")).toBeVisible();
  fail = false;
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("61%")).toBeVisible();
});

test("the summary shows next steps and says when AI was not used", async () => {
  const { user } = open("/overview", {
    ...routes,
    "POST /hr/summary": {
      answer: "One joiner is delayed.",
      actions: ["Chase IT support for 1 overdue step."],
      citations: [],
      source: "fallback",
      degraded: true,
      generated_at: "2026-01-21T10:00:00Z",
    },
  });
  await user.click(await screen.findByRole("button", { name: "Write a summary" }));
  expect(await screen.findByText("One joiner is delayed.")).toBeVisible();
  expect(screen.getByText(/Chase IT support/)).toBeVisible();
  expect(screen.getByText(/AI assistant is not available/)).toBeVisible();
});

test("joiners can be filtered, and closing one returns to the same list", async () => {
  const { user, calls } = open("/joiners", {
    ...routes,
    [`GET /hr/joiners?band=delayed&${page}`]: [joiner],
  });
  await user.selectOptions(await screen.findByRole("combobox", { name: "Status" }), "delayed");
  await waitFor(() =>
    expect(calls("GET").some(([url]) => url.includes("band=delayed"))).toBe(true),
  );
  await user.click(await screen.findByRole("button", { name: "Open Sneha Iyer" }));
  const drawer = await screen.findByRole("dialog", { name: "Sneha Iyer" });
  await user.click(within(drawer).getByRole("button", { name: "Close" }));
  expect(screen.getByRole("combobox", { name: "Status" })).toHaveValue("delayed");
});

test("HR marks IT work as done from the work list", async () => {
  const { user, calls } = open("/work", {
    ...routes,
    [`GET /hr/work?${page}`]: [work],
    "POST /tasks/t1/complete": { id: "t1", status: "completed" },
  });
  const [mine] = await screen.findAllByRole("button", { name: /Set Up Workspace/ });
  await user.click(mine!);
  const drawer = await screen.findByRole("dialog");
  expect(await within(drawer).findByText(/IT, and you mark it as done/)).toBeVisible();
  await user.click(within(drawer).getByRole("button", { name: "Mark as complete" }));
  expect(await screen.findByText("Task completed")).toBeVisible();
  expect(calls("POST")[0]![0]).toBe("/api/tasks/t1/complete");
});

test("a suggested note is edited and only sent after review", async () => {
  const { user, calls } = open("/notes", {
    ...routes,
    "POST /hr/notes": { id: "n1", status: "sent" },
  });
  await user.click(await screen.findByRole("button", { name: "Review note about Sneha Iyer" }));
  expect(calls("POST")).toHaveLength(0);
  const box = screen.getByRole("textbox", { name: "Note to Ananya Sharma" });
  expect(box).toHaveValue(suggestion.draft);
  await user.type(box, " Thanks!");
  await user.click(screen.getByRole("button", { name: "Send note" }));
  expect(await screen.findByText("Note sent to Ananya Sharma")).toBeVisible();
  expect(sentBody(calls("POST")[0]!)).toEqual({
    manager_id: "m1",
    assignment_id: "a1",
    body: `${suggestion.draft} Thanks!`,
    shared_with_joiner: false,
  });
});

test("adding a joiner offers only that department's managers, then a sign-up link", async () => {
  const { user, calls } = open("/joiners", {
    ...routes,
    "POST /hr/joiners": { id: "a1", status: "added" },
    "POST /hr/joiners/a1/invite": { token: "secret-token", expires_at: "2026-01-28T10:00:00Z" },
  });
  await user.click(await screen.findByRole("button", { name: "Add new joiner" }));
  const form = await screen.findByRole("dialog", { name: "Add a new joiner" });
  await user.type(await within(form).findByLabelText("Full name"), "Devika Shah");
  await user.type(within(form).getByLabelText("Work email"), "devika@example.com");
  await user.selectOptions(within(form).getByLabelText("Department"), "Product");
  await user.selectOptions(within(form).getByLabelText(/^Role/), "Product Associate");
  const manager = within(form).getByLabelText(/^Manager/);
  expect(within(manager).queryByText("Ananya Sharma")).toBeNull();
  await user.selectOptions(manager, "Tara Bose");
  await user.type(within(form).getByLabelText("Joining date"), "2026-02-01");
  await user.click(within(form).getByRole("button", { name: "Add new joiner" }));
  expect(await screen.findByText("Devika Shah was added")).toBeVisible();
  expect(sentBody(calls("POST")[0]!)).toMatchObject({ manager_id: "m2", department_id: "d2" });

  await user.click(await screen.findByRole("button", { name: "Create sign-up link" }));
  const link = await screen.findByRole("textbox", { name: "Sign-up link" });
  expect(link).toHaveValue(`${window.location.origin}/welcome#secret-token`);
});

test("HR sees that support happened, but not what was said", async () => {
  open("/joiners?joiner=a1", routes);
  const drawer = await screen.findByRole("dialog", { name: "Sneha Iyer" });
  expect(await within(drawer).findByText(/One-to-one meeting/)).toBeVisible();
  expect(within(drawer).getByText("Feedback given: 1 time")).toBeVisible();
  expect(within(drawer).getByText(/stay between them and their manager/)).toBeVisible();
});

test("answers list their facts and open the people they mention", async () => {
  const { user } = open("/overview", {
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
  expect(await screen.findByRole("dialog", { name: "Sneha Iyer" })).toBeVisible();
});

test("demo controls appear only when the server allows them", async () => {
  const { user, calls } = open("/overview", {
    ...routes,
    "GET /auth/me": { ...me, demo_controls: true },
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
  const { user, calls } = open("/joiners", {
    ...routes,
    "GET /hr/options": { ...(routes["GET /hr/options"] as object), sample },
    "POST /hr/joiners": { id: "a1", status: "added" },
  });
  await user.click(await screen.findByRole("button", { name: "Add new joiner" }));
  const form = await screen.findByRole("dialog", { name: "Add a new joiner" });
  await user.click(await within(form).findByRole("button", { name: "Fill in sample details" }));
  await user.click(within(form).getByRole("button", { name: "Add new joiner" }));
  expect(await screen.findByText("Maya Thomas was added")).toBeVisible();
  const body = sentBody(calls("POST")[0]!);
  expect(body).toMatchObject(sample);
  expect(body.joining_date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
});

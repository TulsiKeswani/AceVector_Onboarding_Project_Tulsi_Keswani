import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";

import type { ActionItem, Alert, JoinerCard, JoinerDetail, Me, Task } from "../api/types";
import { open, reply } from "./open";

const me: Me = {
  id: "m1",
  full_name: "Ananya Sharma",
  role: "manager",
  designation: "HR Manager",
  has_onboarding: false,
  is_buddy: false,
  demo_controls: false,
};

const card: JoinerCard = {
  assignment_id: "a1",
  full_name: "Sneha Iyer",
  designation: "People Operations Associate",
  joining_date: "2026-01-12",
  current_day: 9,
  phase: "onboarding",
  completion_percent: 35,
  expected_percent: 60,
  band: "delayed",
  signals: [{ code: "compliance_overdue", detail: "Mandatory training is overdue", tasks: ["POSH"] }],
  overdue_joiner: 3,
  overdue_others: 2,
  buddy_name: "Divya Rao",
  alert_status: "open",
};

const alert: Alert = {
  id: "al1",
  assignment_id: "a1",
  joiner_name: "Sneha Iyer",
  band: "delayed",
  status: "open",
  signals: card.signals,
  created_at: "2026-01-20T10:00:00Z",
  resolution_note: null,
  resolved_at: null,
};

const task: Task = {
  id: "t1",
  title: "Shadow an Interview",
  summary: "Watch and take notes.",
  steps: [],
  phase: "onboarding",
  status: "submitted",
  due_date: "2026-01-20",
  completed_at: null,
  due_day: 9,
  is_overdue: false,
  is_compliance: false,
  requires_review: true,
  survey_checkpoint: null,
  responsible: "joiner",
  waiting_on: "manager",
  needs_link: true,
  external_link: null,
  link_requested: true,
  contacts: [],
  resource: null,
  feedback: [],
  actions: ["approve", "attach_link", "extend", "override", "request_changes"],
};

const joiner: JoinerDetail = {
  ...card,
  email: "sneha.iyer@example.com",
  department: "HR",
  tasks: [task],
  alert,
  surveys: [
    {
      checkpoint_day: 7,
      rating: 2,
      blocker_tag: "access_delay",
      comment: "Still waiting.",
      created_at: "2026-01-19T10:00:00Z",
    },
  ],
  feedback: [],
  interventions: [],
  history: [],
};

const review: ActionItem = {
  kind: "review",
  assignment_id: "a1",
  joiner_name: "Sneha Iyer",
  task_id: "t1",
  title: "Shadow an Interview",
  due_date: "2026-01-20",
  is_overdue: false,
};

const signedIn = {
  "GET /auth/me": me,
  "GET /manager/joiners?limit=100": [card],
  "GET /manager/actions?limit=20&offset=0": [review],
  "GET /manager/alerts?limit=50": [alert],
  "GET /manager/notes?limit=50": [],
  "GET /manager/joiners/a1": joiner,
};

const sent = (calls: ReturnType<typeof open>["calls"]) =>
  calls("POST").map(([url, options]) => [url, JSON.parse((options.body as string) ?? "null")]);

test("the team page shows who needs help and what waits on the manager", async () => {
  open("/", signedIn);
  expect(await screen.findByText("Delayed")).toBeInTheDocument();
  expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "35");
  expect(screen.getByText(/3 late on their side, 2 late with others/)).toBeInTheDocument();
  expect(await screen.findByText(/Review work · Sneha Iyer/)).toBeInTheDocument();
  expect(await screen.findByRole("link", { name: /Alerts\s*1/ })).toBeInTheDocument();
});

test("a manager with no joiners sees a helpful message", async () => {
  open("/", {
    ...signedIn,
    "GET /manager/joiners?limit=100": [],
    "GET /manager/actions?limit=20&offset=0": [],
  });
  expect(await screen.findByText(/You have no new joiners right now/)).toBeInTheDocument();
  expect(await screen.findByText(/Nothing is waiting on you/)).toBeInTheDocument();
});

test("asking for changes needs feedback and sends it", async () => {
  const { user, calls } = open("/", {
    ...signedIn,
    "POST /tasks/t1/request_changes": { id: "t1", status: "in_progress" },
  });
  await user.click(await screen.findByRole("button", { name: /Shadow an Interview/ }));
  const drawer = within(screen.getByRole("dialog"));
  await user.click(await drawer.findByRole("button", { name: "Ask for changes" }));
  await user.click(drawer.getByRole("button", { name: "Ask for changes" }));
  expect(calls("POST")).toHaveLength(0);
  await user.type(drawer.getByLabelText(/What should they change/), "Add your notes");
  await user.click(drawer.getByRole("button", { name: "Ask for changes" }));
  expect(await screen.findByText("Sent back with your feedback")).toBeInTheDocument();
  expect(sent(calls)).toEqual([["/api/tasks/t1/request_changes", { text: "Add your notes" }]]);
});

test("a suggested message is only sent after the manager edits and sends it", async () => {
  const { user, calls } = open("/alerts", {
    ...signedIn,
    "POST /manager/joiners/a1/suggest-support": {
      type: "escalation",
      message: "I am raising your access with IT.",
      reason: "They are blocked by IT.",
      evidence: ["Mandatory training is overdue"],
      source: "groq",
      degraded: false,
    },
    "POST /manager/joiners/a1/support": { id: "i1", status: "open" },
  });
  await user.click(await screen.findByRole("button", { name: "Offer support" }));
  const drawer = within(screen.getByRole("dialog"));
  await user.click(await drawer.findByRole("button", { name: "Offer support" }));
  await user.click(drawer.getByRole("button", { name: "Suggest a message" }));
  await waitFor(() =>
    expect(drawer.getByLabelText(/^Message/)).toHaveValue("I am raising your access with IT."),
  );
  expect(drawer.getByText(/Written by AI/)).toBeInTheDocument();
  expect(calls("POST")).toHaveLength(1);

  await user.type(drawer.getByLabelText(/^Message/), " Today.");
  await user.click(drawer.getByRole("button", { name: "Send to Sneha" }));
  expect(await screen.findByText("Sent to Sneha")).toBeInTheDocument();
  expect(sent(calls)[1]).toEqual([
    "/api/manager/joiners/a1/support",
    {
      type: "escalation",
      message: "I am raising your access with IT. Today.",
      resource_url: null,
      scheduled_at: null,
    },
  ]);
});

test("private feedback is clearly marked before saving", async () => {
  const { user, calls } = open("/?joiner=a1", {
    ...signedIn,
    "POST /manager/joiners/a1/feedback": { id: "f1", status: "saved" },
  });
  await user.click(await screen.findByRole("tab", { name: "Feedback" }));
  expect(screen.getByText(/Day 7: Hard/)).toBeInTheDocument();
  await user.type(screen.getByLabelText("Your feedback"), "Quiet this week");
  await user.click(screen.getByLabelText("Share this with Sneha"));
  await user.click(screen.getByRole("button", { name: "Save private note" }));
  expect(await screen.findByText("Private note saved")).toBeInTheDocument();
  expect(sent(calls)[0]![1]).toEqual({
    body: "Quiet this week",
    rating: null,
    shared_with_joiner: false,
  });
});

test("a joiner from another team shows a clear message", async () => {
  open("/?joiner=other", {
    ...signedIn,
    "GET /manager/joiners/other": () => reply("This joiner is not on your team.", 403),
  });
  expect(await screen.findByText("This joiner is not on your team.")).toBeInTheDocument();
});

test("a long list of work is shown one page at a time", async () => {
  const more = { ...review, task_id: "t2", title: "Second page work" };
  const { user } = open("/team", {
    ...signedIn,
    "GET /manager/actions?limit=20&offset=0": () =>
      new Response(JSON.stringify({ data: [review], meta: { pagination: { total: 21 } } })),
    "GET /manager/actions?limit=20&offset=20": () =>
      new Response(JSON.stringify({ data: [more], meta: { pagination: { total: 21 } } })),
  });
  await user.click(await screen.findByRole("button", { name: "Next" }));
  expect(await screen.findByText("Second page work")).toBeVisible();
  expect(screen.getByText("21 to 21 of 21")).toBeVisible();
  expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
});

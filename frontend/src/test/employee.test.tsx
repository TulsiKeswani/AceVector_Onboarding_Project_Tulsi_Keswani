import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";

import type { Journey, Me, Survey, Task } from "../api/types";
import { open, reply } from "./open";

const me: Me = {
  id: "u1",
  full_name: "Sneha Iyer",
  role: "employee",
  designation: "People Operations Associate",
  has_onboarding: true,
  is_buddy: false,
  demo_controls: false,
};

const task: Task = {
  id: "t1",
  title: "Business Orientation",
  summary: "Get to know the company.",
  steps: [],
  phase: "onboarding",
  status: "not_started",
  due_date: "2026-01-12",
  completed_at: null,
  due_day: 1,
  is_overdue: true,
  is_compliance: false,
  requires_review: false,
  survey_checkpoint: null,
  responsible: "joiner",
  waiting_on: "joiner",
  needs_link: true,
  external_link: null,
  link_requested: false,
  contacts: [{ relation: "manager", name: "Ananya Sharma" }],
  resource: null,
  feedback: [],
  actions: ["start", "request_link"],
};

const journey: Journey = {
  full_name: "Sneha Iyer",
  designation: "People Operations Associate",
  department: "HR",
  joining_date: "2026-01-12",
  current_day: 9,
  phase: "onboarding",
  completion_percent: 35,
  expected_percent: 60,
  pace: "catch_up",
  phases: [{ phase: "onboarding", completed: 0, total: 2 }],
  focus: { title: "Business Orientation", message: "This is your oldest overdue task.", task_id: "t1" },
  tasks: [
    task,
    { ...task, id: "t2", title: "Workspace Setup", responsible: "it", waiting_on: "it", actions: [] },
  ],
};

const signedIn = { "GET /auth/me": me, "GET /me/journey": journey };

test("signed-out people see sign-in, and a wrong password is explained", async () => {
  const { user } = open("/journey", {
    "GET /auth/me": () => reply("Please sign in.", 401),
    "GET /auth/samples": [],
    "POST /auth/login": () => reply("That email and password do not match.", 401),
  });
  await user.type(await screen.findByLabelText("Work email"), "a@example.com");
  await user.type(screen.getByLabelText("Password"), "wrong");
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("do not match");
});

test("the journey shows progress, the next step and who is holding things up", async () => {
  open("/", signedIn);
  expect(await screen.findByText("Hi Sneha")).toBeInTheDocument();
  expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "35");
  expect(screen.getByText("Do this next")).toBeInTheDocument();
  expect(screen.getByText("Overdue for you (1)")).toBeInTheDocument();
  expect(screen.getByText("Overdue, waiting on others (1)")).toBeInTheDocument();
  expect(screen.getAllByText(/Waiting on IT/).length).toBeGreaterThan(0);
  expect(screen.queryByRole("link", { name: "My buddies" })).not.toBeInTheDocument();
});

test("starting a task sends one keyed request, and a retry reuses the key", async () => {
  let attempts = 0;
  const { user, calls } = open("/", {
    ...signedIn,
    "POST /tasks/t1/start": () => {
      attempts += 1;
      if (attempts === 1) throw new TypeError("offline");
      return reply({ id: "t1", status: "in_progress" });
    },
  });
  await user.click(await screen.findByRole("button", { name: "Open task" }));
  const drawer = within(screen.getByRole("dialog"));
  await user.click(drawer.getByRole("button", { name: "Start task" }));
  expect(await screen.findByText("Task started", {}, { timeout: 4000 })).toBeInTheDocument();
  const keys = calls("POST").map(([, o]) => (o.headers as Record<string, string>)["Idempotency-Key"]);
  expect(keys).toHaveLength(2);
  expect(keys[0]).toBeTruthy();
  expect(keys[0]).toBe(keys[1]);
});

test("a refused change shows the reason", async () => {
  const { user } = open("/?task=t1", {
    ...signedIn,
    "POST /tasks/t1/request_link": () => reply("You cannot do this right now.", 403),
  });
  await user.click(await screen.findByRole("button", { name: "Ask manager for the link" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("You cannot do this right now.");
});

test("a failed page can be tried again", async () => {
  let broken = true;
  const { user } = open("/", {
    ...signedIn,
    "GET /me/journey": () => (broken ? reply("Server problem", 500) : reply(journey)),
  });
  expect(await screen.findByText("Server problem")).toBeInTheDocument();
  broken = false;
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Hi Sneha")).toBeInTheDocument();
});

test("a check-in explains who sees it and needs a rating", async () => {
  const survey: Survey = {
    checkpoint_day: 7,
    state: "open",
    opens_on: "2026-01-18",
    rating: null,
    blocker_tag: null,
    comment: null,
    visibility: null,
  };
  const { user, calls } = open("/check-ins", {
    ...signedIn,
    "GET /me/surveys": [survey],
    "POST /me/surveys": { id: "s1", status: "submitted" },
  });
  const send = await screen.findByRole("button", { name: "Send check-in" });
  expect(send).toBeDisabled();
  // Nothing goes to HR unless they choose it.
  expect(screen.getByRole("radio", { name: /My manager only/ })).toBeChecked();
  await user.click(screen.getByRole("radio", { name: /HR only, in confidence/ }));
  await user.click(screen.getByLabelText("Hard"));
  await user.selectOptions(screen.getByRole("combobox"), "access_delay");
  await user.click(send);
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
  expect(JSON.parse(calls("POST")[0]![1].body as string)).toEqual({
    checkpoint_day: 7,
    rating: 2,
    blocker_tag: "access_delay",
    comment: null,
    visibility: "hr_confidential_skip_manager",
  });
});

test("the assistant shows its sources and says when AI is unavailable", async () => {
  const { user } = open("/", {
    ...signedIn,
    "POST /assistant/ask": {
      answer: "Start with Business Orientation.",
      citations: [{ kind: "task", id: "t1", title: "Business Orientation" }],
      suggested_tasks: [{ id: "t1", title: "Business Orientation" }],
      confidence_band: "medium",
      source: "fallback",
      degraded: true,
    },
  });
  await user.click(await screen.findByRole("button", { name: "Ask a question" }));
  await user.click(screen.getByRole("button", { name: "What should I complete this week?" }));
  expect(await screen.findByText("Start with Business Orientation.")).toBeInTheDocument();
  expect(screen.getByText("Based on: Business Orientation")).toBeInTheDocument();
  expect(screen.getByText(/AI assistant is not available/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Open Business Orientation" }));
  expect(await screen.findByRole("button", { name: "Start task" })).toBeInTheDocument();
});

test("a buddy without a plan goes straight to their buddies", async () => {
  open("/", {
    "GET /auth/me": { ...me, has_onboarding: false, is_buddy: true },
    "GET /mentoring": { joiners: [], slots: [] },
  });
  expect(await screen.findByRole("heading", { name: "My buddies" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "My journey" })).not.toBeInTheDocument();
});

test("signing out clears the screen", async () => {
  const { user } = open("/", {
    ...signedIn,
    "POST /auth/logout": () => new Response(null, { status: 204 }),
  });
  await screen.findByText("Hi Sneha");
  await user.click(screen.getByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("heading", { level: 1, name: /first 90 days/ })).toBeInTheDocument();
  expect(screen.queryByText("Hi Sneha")).not.toBeInTheDocument();
});

test("when a session ends, the next person never sees the previous person's data", async () => {
  const neverLoads = () => new Promise<Response>(() => undefined);
  let expired = false;
  const { user } = open("/", {
    "GET /auth/me": me,
    "GET /me/journey": () => (expired ? neverLoads() : reply(journey)),
    "GET /me/support": () => {
      if (expired) return neverLoads();
      expired = true;
      return reply("Please sign in again.", 401);
    },
    "POST /auth/login": { ...me, id: "u2", full_name: "Priya Nair" },
  });
  await screen.findByText("Hi Sneha");
  await user.click(screen.getByRole("link", { name: "Support & buddy" }));
  await user.type(await screen.findByLabelText("Work email"), "priya@example.com");
  await user.type(screen.getByLabelText("Password"), "secret");
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  await user.click(await screen.findByRole("link", { name: "My journey" }));
  expect(screen.getByText("Priya Nair")).toBeInTheDocument();
  expect(screen.queryByText("Hi Sneha")).not.toBeInTheDocument();
});

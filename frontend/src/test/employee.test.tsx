import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";

import type { Guide, Journey, Me, NewItem, SharedItem, Survey, Task } from "../api/types";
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
  shared: [],
  link_requested: false,
  needs_session: false,
  confirmed_by: null,
  session: null,
  reminded_at: null,
  submission: null,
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
  manager: { full_name: "Ananya Sharma", designation: "Manager", email: "a@example.com" },
  buddy: { full_name: "Isha Menon", designation: "Engineer", email: "i@example.com" },
  current_day: 9,
  phase: "onboarding",
  completion_percent: 35,
  expected_percent: 60,
  pace: "catch_up",
  phases: [{ phase: "onboarding", completed: 0, total: 2 }],
  focus: { title: "Business Orientation", message: "This is your oldest overdue task.", task_id: "t1" },
  sessions: [],
  tasks: [
    task,
    { ...task, id: "t2", title: "Workspace Setup", responsible: "it", waiting_on: "it", actions: [] },
  ],
};

const guide: Guide = {
  about: "HR tells you what the company does.",
  steps: [
    { do: "Read the overview", how: "It takes a few minutes." },
    { do: "Ask one question", how: "Any question is fine." },
  ],
  words: [{ word: "Orientation", meaning: "An introduction for new people." }],
  example_title: "Questions you can ask",
  example_text: "Who are our main customers?",
  done: "You can say what the company does.",
  source: "company",
  degraded: false,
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
  expect(screen.getByText(/1 late step is waiting on other people/)).toBeInTheDocument();
  const row = screen.getByRole("button", { name: /^Business Orientation/ });
  expect(row).toHaveTextContent("Not started · Due 12 Jan · Your step");
  expect(row).toHaveTextContent("Overdue");
  expect(screen.getByRole("button", { name: /^Workspace Setup/ })).toHaveTextContent("Waiting on IT");
  expect(screen.getByText("Isha Menon")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "My buddies" })).not.toBeInTheDocument();
});

test("the tips show once, and can be opened again", async () => {
  const { user } = open("/", signedIn);
  const tips = await screen.findByRole("region", { name: "How this works" });
  await user.click(within(tips).getByRole("button", { name: "Got it" }));
  expect(screen.queryByRole("region", { name: "How this works" })).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "How does this work?" }));
  expect(screen.getByRole("region", { name: "How this works" })).toBeInTheDocument();
});

test("what is new is numbered on Home and its tab, and goes once it is opened", async () => {
  const item: SharedItem = {
    id: "s1",
    kind: "file",
    title: "Team handbook",
    url: null,
    file_name: "handbook.pdf",
    size_bytes: 2 * 1024 * 1024,
    created_at: "2026-01-14T10:00:00Z",
    task_id: "t1",
    task_title: "Business Orientation",
  };
  const link: SharedItem = {
    ...item,
    id: "s2",
    kind: "link",
    title: "Wiki",
    url: "https://example.com/wiki",
    task_id: null,
    task_title: null,
  };
  const asNews = (shared: SharedItem): NewItem => ({
    id: shared.id,
    section: "files",
    title: shared.title,
    detail: "From your manager",
    created_at: shared.created_at,
    task_id: shared.task_id,
    shared,
  });
  let news: NewItem[] = [
    asNews(link),
    asNews(item),
    { ...asNews(link), id: "h1", section: "hr", title: "HR answered you", shared: null },
  ];
  const { user, calls } = open("/", {
    ...signedIn,
    "GET /me/new": () => reply(news),
    "GET /me/shared": [item, link],
    "GET /me/resources?limit=20&offset=0": [],
    "POST /me/shared/s2/opened": () => {
      news = news.filter((n) => n.id !== "s2");
      return new Response(null, { status: 204 });
    },
  });
  expect(await screen.findByRole("heading", { name: "New for you (3)" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "HR answered you" })).toHaveAttribute("href", "/my-hr");
  expect(screen.getByRole("link", { name: /^HR\s*1\s*new$/ })).toBeInTheDocument();
  await user.click(screen.getByRole("link", { name: /^Files\s*2\s*new$/ }));
  expect(await screen.findByText("File, 2.0 MB · For Business Orientation")).toBeInTheDocument();
  expect(screen.getAllByText("New")).toHaveLength(2);
  const wiki = screen.getByRole("link", { name: "Wiki" });
  expect(wiki).toHaveAttribute("href", link.url);
  await user.click(wiki);
  expect(await screen.findByRole("link", { name: /^Files\s*1\s*new$/ })).toBeInTheDocument();
  // A file that cannot be opened says why, and stays new.
  await user.click(screen.getByRole("button", { name: "Team handbook" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Not found");
  expect(calls("POST").map(([url]) => url)).toEqual(["/api/me/shared/s2/opened"]);
});

test("a task explains itself, and its steps can be ticked off", async () => {
  const { user } = open("/journey?task=t1", {
    ...signedIn,
    "POST /assistant/tasks/t1/explain": guide,
  });
  const drawer = within(await screen.findByRole("dialog"));
  expect(await drawer.findByText(guide.about)).toBeInTheDocument();
  expect(drawer.getByText("It takes a few minutes.")).toBeInTheDocument();
  expect(drawer.getByText("An introduction for new people.")).toBeInTheDocument();
  expect(drawer.getByText(guide.done)).toBeInTheDocument();
  // A person wrote this one, so nothing says that AI did.
  expect(drawer.queryByText(/Written by AI/)).not.toBeInTheDocument();
  const step = drawer.getByRole("checkbox", { name: "Read the overview" });
  await user.click(step);
  expect(step).toBeChecked();
  await user.click(drawer.getByRole("button", { name: "Copy" }));
  expect(await screen.findByText(/^Copied/)).toBeInTheDocument();
  expect(await navigator.clipboard.readText()).toBe(guide.example_text);
});

test("a task can still be done when its guide does not load", async () => {
  open("/journey?task=t1", {
    ...signedIn,
    "POST /assistant/tasks/t1/explain": () => reply("Too many requests", 429),
  });
  const drawer = within(await screen.findByRole("dialog"));
  expect(await drawer.findByText("Too many requests")).toBeInTheDocument();
  expect(drawer.getByText(task.summary)).toBeInTheDocument();
  expect(drawer.getByRole("button", { name: "Ask manager for the link" })).toBeEnabled();
  expect(drawer.getByRole("button", { name: "Start task" })).toBeEnabled();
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
  await user.click(await screen.findByRole("button", { name: /Open this step/ }));
  const drawer = within(screen.getByRole("dialog"));
  await user.click(drawer.getByRole("button", { name: "Start task" }));
  expect(await screen.findByText("Task started", {}, { timeout: 4000 })).toBeInTheDocument();
  const starts = calls("POST").filter(([url]) => url === "/api/tasks/t1/start");
  const keys = starts.map(([, o]) => (o.headers as Record<string, string>)["Idempotency-Key"]);
  expect(keys).toHaveLength(2);
  expect(keys[0]).toBeTruthy();
  expect(keys[0]).toBe(keys[1]);
});

test("work sent for review says what was done, and an earlier answer can be improved", async () => {
  const back: Task = {
    ...task,
    status: "in_progress",
    requires_review: true,
    submission: { note: "Read the guide.", link: null, submitted_at: "2026-01-14T10:00:00Z" },
    feedback: [
      {
        id: "f1",
        task_id: "t1",
        author_name: "Ananya Sharma",
        body: "Add your notes.",
        rating: null,
        created_at: "2026-01-15T10:00:00Z",
      },
    ],
    actions: ["submit"],
  };
  const { user, calls } = open("/journey?task=t1", {
    ...signedIn,
    "GET /me/journey": { ...journey, tasks: [back] },
    "POST /tasks/t1/submit": { id: "t1", status: "submitted" },
  });
  const drawer = within(await screen.findByRole("dialog"));
  expect(await drawer.findByText("Add your notes.")).toBeInTheDocument();
  await user.click(drawer.getByRole("button", { name: "Send for review" }));
  const answer = drawer.getByLabelText("What did you do?");
  expect(answer).toHaveValue("Read the guide.");
  await user.clear(answer);
  expect(drawer.getByRole("button", { name: "Send for review" })).toBeDisabled();
  await user.type(answer, "Notes added.");
  await user.type(drawer.getByLabelText(/Link to your work/), "https://example.com/notes");
  await user.click(drawer.getByRole("button", { name: "Send for review" }));
  expect(await screen.findByText("Sent for review")).toBeInTheDocument();
  const sent = calls("POST").find(([url]) => url === "/api/tasks/t1/submit")!;
  expect(JSON.parse(String(sent[1].body))).toEqual({
    text: "Notes added.",
    link: "https://example.com/notes",
  });
});

test("a refused change shows the reason", async () => {
  const { user } = open("/?task=t1", {
    ...signedIn,
    "POST /tasks/t1/request_link": () => reply("You cannot do this right now.", 403),
  });
  await user.click(await screen.findByRole("button", { name: "Ask manager for the link" }));
  expect(await screen.findByText("You cannot do this right now.")).toBeInTheDocument();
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
  expect(screen.getByRole("radio", { name: /Keep it private/ })).toBeChecked();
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
  expect(screen.queryByRole("link", { name: "Home" })).not.toBeInTheDocument();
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
    "GET /me/shared": () => {
      if (expired) return neverLoads();
      expired = true;
      return reply("Please sign in again.", 401);
    },
    "POST /auth/login": { ...me, id: "u2", full_name: "Priya Nair" },
  });
  await screen.findByText("Hi Sneha");
  await user.click(screen.getByRole("link", { name: "Files" }));
  await user.type(await screen.findByLabelText("Work email"), "priya@example.com");
  await user.type(screen.getByLabelText("Password"), "secret");
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  await user.click(await screen.findByRole("link", { name: "Home" }));
  expect(screen.getByText("Priya Nair")).toBeInTheDocument();
  expect(screen.queryByText("Hi Sneha")).not.toBeInTheDocument();
});

test("a joiner writes to HR in private and sees who answered", async () => {
  const support = {
    manager: { full_name: "Ananya Sharma", designation: "Manager", email: "a@example.com" },
    buddy: null,
    interventions: [],
    feedback: [],
    hr_notes: [],
    hr_messages: [
      {
        id: "m2",
        body: "Is my leave confirmed?",
        created_at: "2026-01-20T10:00:00Z",
        reply: null,
        replied_by: null,
        replied_at: null,
        closed: false,
      },
      {
        id: "m1",
        body: "I need some advice",
        created_at: "2026-01-19T10:00:00Z",
        reply: "Can we talk on Friday?",
        replied_by: "Meera Nair",
        replied_at: "2026-01-19T12:00:00Z",
        closed: true,
      },
    ],
  };
  const { user, calls } = open("/my-hr", {
    "GET /auth/me": me,
    "GET /me/journey": journey,
    "GET /me/support": support,
    "POST /me/hr-messages": { id: "m3", status: "pending" },
  });
  const box = await screen.findByRole("textbox", { name: "Private message to HR" });
  expect(box).toHaveAccessibleDescription(/Your manager and buddy are not told/);
  expect(screen.getByText("Waiting for HR to reply")).toBeVisible();
  expect(screen.getByText(/Meera Nair \(HR\)/)).toBeVisible();
  const send = screen.getByRole("button", { name: "Send to HR" });
  expect(send).toBeDisabled();
  await user.type(box, "Please call me");
  await user.click(send);
  await waitFor(() => expect(box).toHaveValue(""));
  expect(JSON.parse(calls("POST")[0]![1].body as string)).toEqual({ message: "Please call me" });
});

test("today's session is shown first, and a missing time is not held against the joiner", async () => {
  const late: Task = { ...task, needs_link: false, needs_session: true, waiting_on: "hr" };
  open("/journey?task=t1", {
    ...signedIn,
    "GET /me/journey": {
      ...journey,
      tasks: [late],
      sessions: [
        {
          task_id: "t2",
          title: "POSH Training",
          starts_at: "2026-01-20T05:30:00Z",
          place: "https://example.com/meet",
          is_today: true,
        },
        {
          task_id: "t3",
          title: "Team Lunch",
          starts_at: "2026-01-21T07:30:00Z",
          place: "javascript:alert(1)",
          is_today: false,
        },
      ],
    },
  });
  const sessions = within(await screen.findByRole("region", { name: "Your sessions", hidden: true }));
  expect(sessions.getByText(/^Today, .*: POSH Training$/)).toBeInTheDocument();
  expect(sessions.getByText(/^Tomorrow, .*: Team Lunch$/)).toBeInTheDocument();
  // Only a web address becomes a link.
  const links = sessions.getAllByRole("link", { hidden: true });
  expect(links.map((l) => l.getAttribute("href"))).toEqual(["https://example.com/meet"]);

  const drawer = within(screen.getByRole("dialog"));
  expect(drawer.getByText(/does not count against you/)).toBeInTheDocument();
  expect(drawer.getByText("The time will appear here once it is set.")).toBeInTheDocument();
});

test("a meeting has no finish button, and says who marks it as done", async () => {
  const meeting: Task = {
    ...task,
    needs_link: false,
    needs_session: true,
    confirmed_by: "hr",
    session: { starts_at: "2026-01-20T05:30:00Z", place: "Room 2" },
    waiting_on: "hr",
    actions: [],
  };
  open("/journey?task=t1", { ...signedIn, "GET /me/journey": { ...journey, tasks: [meeting] } });
  const drawer = within(await screen.findByRole("dialog"));
  expect(await drawer.findByText(/HR marks this step as done/)).toBeVisible();
  expect(drawer.getByText(/They will mark it as done if you came/)).toBeVisible();
  for (const name of ["Start task", "Mark as complete", "Send for review"])
    expect(drawer.queryByRole("button", { name })).not.toBeInTheDocument();
});

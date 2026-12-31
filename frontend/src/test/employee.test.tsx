import { screen, waitFor, within } from "@testing-library/react";
import { expect, onTestFinished, test, vi } from "vitest";

import type { Meeting, Guide, Journey, Me, NewItem, SharedItem, Survey, Task } from "../api/types";
import { open, reply } from "./open";

const me: Me = {
  id: "u1",
  full_name: "Sneha Iyer",
  role: "employee",
  designation: "People Operations Associate",
  has_onboarding: true,
  is_buddy: false,
  demo_controls: false,
  is_sample: false,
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
  accountable: "manager",
  waiting_on: "joiner",
  materials: [{ title: "Repository link", given_by: "manager", url: null, file_id: null, file_name: null, size_bytes: null, given: false, can_give: false }],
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
  meetings: [],
  papers: { read: true, keep_days: 90 },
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

const section = (name: string | RegExp) =>
  within(screen.getByRole("heading", { name }).closest("section")!);

test("Home shows today, then what is late and how to finish it, and links to the plan", async () => {
  const today: Task = { ...task, id: "t3", title: "Read the handbook", is_overdue: false, status: "in_progress" };
  const posh: Task = {
    ...task,
    id: "t4",
    title: "POSH Training",
    is_compliance: true,
    needs_session: true,
    confirmed_by: "hr",
    waiting_on: "hr",
    actions: [],
  };
  const { user } = open("/", {
    ...signedIn,
    "GET /me/journey": { ...journey, tasks: [...journey.tasks, today, posh] },
    "GET /me/support": { manager: journey.manager, buddy: null, interventions: [], feedback: [], hr_notes: [], hr_messages: [] },
  });
  expect(await screen.findByText("Hi Sneha")).toBeInTheDocument();
  expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "35");
  expect(section("Today's tasks").getByRole("button", { name: "Continue: Read the handbook" })).toBeVisible();

  const late = section("Overdue tasks (3)");
  expect(late.getByRole("button", { name: "Start: Business Orientation" })).toBeVisible();
  expect(late.getByText("Mandatory")).toBeVisible();
  expect(late.getByText("HR has not set a time for this yet. Ask them to plan it.")).toBeVisible();
  expect(late.getByText("The IT team does this for you. Ask HR when it will be ready.")).toBeVisible();
  // A step held up by someone else, but not late in itself, is not listed as today's work.
  expect(section("Today's tasks").queryByText("Workspace Setup")).not.toBeInTheDocument();

  // The full plan has its own page, one press away.
  expect(screen.getByText("0 of 4 steps done (35%)")).toBeVisible();
  expect(screen.getByRole("link", { name: "View your 90-day plan" })).toHaveAttribute("href", "/journey/plan");

  await user.click(late.getByRole("link", { name: "Message HR: POSH Training" }));
  expect(await screen.findByRole("textbox", { name: "Private message to HR" })).toHaveValue(
    "Hello, My “POSH Training” is still pending, and no time has been set. Could you please plan it and tell me when it is?",
  );
});

test("the whole plan can be seen in one table, with who does and manages each step", async () => {
  const letter = { title: "Welcome letter", url: "https://example.com/welcome", file_id: null, file_name: null, size_bytes: null };
  const lunch: Task = {
    ...task,
    id: "t3",
    title: "Team Lunch",
    due_day: 45,
    is_overdue: false,
    responsible: "buddy",
    waiting_on: "buddy",
    materials: [{ ...letter, given_by: "company", given: true, can_give: false }],
    session: { starts_at: "2026-02-20T07:30:00Z", place: "Cafe" },
  };
  const last: Task = { ...task, id: "t4", title: "Survey", due_day: 90, accountable: "hr", materials: [] };
  const { user } = open("/journey/plan", {
    ...signedIn,
    "GET /me/journey": { ...journey, buddy: null, tasks: [...journey.tasks, lunch, last] },
    "GET /company-documents": [
      { id: "d1", title: "Code of Conduct", url: "https://example.com/code", file_name: null, size_bytes: null, changed_at: "2026-01-01T00:00:00Z", step_title: null, task_id: "t4" },
      { id: "d2", title: "Leave policy", url: "https://example.com/leave", file_name: null, size_bytes: null, changed_at: "2026-01-01T00:00:00Z", step_title: null, task_id: null },
    ],
  });
  await user.click(await screen.findByRole("button", { name: "View in table" }));
  const table = within(await screen.findByRole("table", { name: "Steps of your plan" }));
  const row = (name: string) => table.getByRole("button", { name }).closest("tr")!;
  expect(row("Business Orientation")).toHaveTextContent(/You.*Ananya Sharma.*Repository link: your manager will add it/);
  expect(row("Business Orientation")).toHaveTextContent("Overdue");
  expect(row("Workspace Setup")).toHaveTextContent("IT support");
  // Nobody has been chosen as their buddy yet.
  expect(row("Team Lunch")).toHaveTextContent(/Your buddyNot chosen yet/);
  expect(within(row("Team Lunch")).getByRole("link", { name: "Welcome letter" })).toHaveAttribute("href", letter.url);
  expect(row("Survey")).toHaveTextContent("HR team");
  expect(within(row("Survey")).getByRole("link", { name: "Code of Conduct" })).toBeVisible();
  expect(table.queryByText("Leave policy")).not.toBeInTheDocument();
  // A step opens over the table, and closing it leads back there.
  await user.click(table.getByRole("button", { name: "Survey" }));
  const step = await screen.findByRole("dialog", { name: "Survey" });
  await user.click(within(step).getByRole("button", { name: "Close" }));
  expect(screen.getByRole("table", { name: "Steps of your plan" })).toBeVisible();
});

test("the plan page sorts the steps by status, in the list and in the table", async () => {
  const at = (id: string, title: string, status: Task["status"]): Task => ({ ...task, id, title, status });
  const tasks = [at("a", "Laptop", "not_started"), at("b", "Handbook", "in_progress"), at("c", "Report", "submitted")];
  const { user } = open("/", { ...signedIn, "GET /me/journey": { ...journey, tasks } });
  await user.click(await screen.findByRole("link", { name: "View your 90-day plan" }));
  const steps = () => within(screen.getByRole("tabpanel"));
  expect(await screen.findByRole("tab", { name: "All (3)" })).toHaveAttribute("aria-selected", "true");
  expect(steps().getAllByRole("button")).toHaveLength(3);

  await user.click(screen.getByRole("tab", { name: "Not started (1)" }));
  expect(steps().getAllByRole("button")).toHaveLength(1);
  expect(steps().getByRole("button", { name: /Laptop/ })).toBeVisible();

  // Work somebody is checking is not finished yet.
  await user.click(screen.getByRole("tab", { name: "In progress (2)" }));
  expect(steps().getByRole("button", { name: /Handbook/ })).toBeVisible();
  expect(steps().getByRole("button", { name: /Report.*In review/ })).toBeVisible();

  // The table keeps the chosen tab, and so does opening and closing a step.
  await user.click(screen.getByRole("button", { name: "View in table" }));
  await user.click(steps().getByRole("button", { name: "Handbook" }));
  await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Close" }));
  expect(steps().getByRole("table")).toBeVisible();
  expect(steps().queryByText("Laptop")).not.toBeInTheDocument();

  await user.click(screen.getByRole("tab", { name: "Completed (0)" }));
  expect(steps().getByText(/No step is completed yet/)).toBeVisible();
  await user.click(screen.getByRole("link", { name: "Back to Home" }));
  expect(await screen.findByText("Hi Sneha")).toBeVisible();
});

test("each part of the plan says how much of it is done, whichever tab is open", async () => {
  const at = (id: string, due_day: number, status: Task["status"]): Task => ({ ...task, id, title: id, due_day, status });
  const tasks = [at("a", -3, "completed"), at("b", 2, "completed"), at("c", 5, "submitted"), at("d", 6, "not_started")];
  const { user } = open("/journey/plan", { ...signedIn, "GET /me/journey": { ...journey, tasks } });
  expect(await screen.findByText("1 of 1 done")).toBeVisible();
  expect(screen.getByText("1 of 3 done")).toBeVisible();
  await user.click(screen.getByRole("tab", { name: "Not started (1)" }));
  expect(screen.queryByText("1 of 1 done")).not.toBeInTheDocument();
  expect(screen.getByText("1 of 3 done")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "View in table" }));
  expect(screen.getByText("1 of 3 done")).toBeVisible();
});

test("the tour runs on the first visit, leaves out what is not there, and can be seen again", async () => {
  localStorage.clear();
  const { user } = open("/", { ...signedIn, "GET /me/journey": { ...journey, tasks: [] } });
  const tour = within(await screen.findByRole("dialog"));
  expect(tour.getByRole("heading")).toHaveTextContent("Welcome!");
  expect(tour.getByRole("button", { name: "Next" })).toHaveFocus();
  const titles: string[] = [];
  while (!tour.queryByRole("button", { name: "Start" })) {
    await user.click(tour.getByRole("button", { name: "Next" }));
    titles.push(tour.getByRole("heading").textContent!);
  }
  expect(titles).toEqual(expect.arrayContaining(["Resources", "Your manager", "Your buddy", "HR"]));
  expect(titles).not.toContain("Then look at what is late");
  await user.click(tour.getByRole("button", { name: "Back" }));
  expect(tour.getByRole("heading")).toHaveTextContent("Stuck? Ask here");
  expect(tour.getByText("AI helps you here")).toBeVisible();
  await user.click(tour.getByRole("button", { name: "Next" }));
  await user.click(tour.getByRole("button", { name: "Start" }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Show me around" }));
  await user.click(screen.getByRole("button", { name: "Close the tour" }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("papers are uploaded one by one, then sent to HR", async () => {
  let papers: Task = {
    ...task,
    title: "Joining Documentation",
    materials: [],
    requires_review: true,
    documents_needed: ["Identity proof", "Address proof"],
    can_add_files: true,
    contacts: [{ relation: "hr", name: "Meera Nair" }],
    actions: ["start", "submit"],
  };
  const add = (name: string) => {
    const file = { id: name, name, file_name: `${name}.pdf`, size_bytes: 2048, created_at: "2026-01-14T10:00:00Z", deleted_at: null };
    papers = { ...papers, status: "in_progress", documents: [...papers.documents, file] };
  };
  let read = false;
  const { user, calls } = open("/?task=t1", {
    ...signedIn,
    "GET /me/journey": () => reply({ ...journey, papers: { read, keep_days: 90 }, tasks: [papers] }),
    "POST /me/papers-notice": () => {
      read = true;
      return reply({ id: "a1", status: "read" });
    },
    "POST /me/tasks/t1/files": () => {
      add(papers.documents.length === 0 ? "Identity proof" : "Address proof");
      return reply({ id: "d", status: "uploaded" });
    },
    "POST /tasks/t1/submit": { id: "t1", status: "submitted" },
  });
  const drawer = within(await screen.findByRole("dialog"));
  expect(await drawer.findByText(/Only you and HR can open these/)).toBeVisible();
  const send = () => drawer.getByRole("button", { name: "Send to HR" });
  expect(send()).toBeDisabled();
  expect(drawer.queryByRole("button", { name: "Start task" })).not.toBeInTheDocument();
  // First they read why, who and how long.
  expect(drawer.getByText(/deleted 90 days after your onboarding ends/)).toBeVisible();
  expect(drawer.queryByLabelText("Choose a file for Identity proof")).toBeNull();
  await user.click(drawer.getByRole("checkbox", { name: "I have read this." }));
  await drawer.findByLabelText("Choose a file for Identity proof");
  expect(drawer.queryByText("Before you upload")).toBeNull();
  const pick = (name: string) => drawer.getByLabelText(`Choose a file for ${name}`);
  await user.upload(pick("Identity proof"), new File([], "empty.pdf"));
  expect(drawer.getByText("This file is empty.")).toBeVisible();
  await user.upload(pick("Identity proof"), new File(["%PDF"], "id card.pdf"));
  expect(await drawer.findByRole("button", { name: "Identity proof.pdf" })).toBeVisible();
  await user.upload(pick("Address proof"), new File(["%PDF"], "address.pdf"));
  expect(await drawer.findByRole("button", { name: "Address proof.pdf" })).toBeVisible();
  const [first] = calls("POST").filter(([url]) => url === "/api/me/tasks/t1/files");
  expect(first![1].headers).toMatchObject({
    "X-File-Name": "id%20card.pdf",
    "X-Document-Name": "Identity%20proof",
  });
  await user.click(send());
  expect(await screen.findByText("Sent to HR")).toBeInTheDocument();
});

test("feedback says which task it is about, what was sent, and what to do", async () => {
  const back: Task = {
    ...task,
    status: "in_progress",
    submission: { note: "Read the guide.", link: null, submitted_at: "2026-01-14T10:00:00Z" },
  };
  const said = (id: string, task_id: string | null, body: string) => ({
    id,
    task_id,
    author_name: "Ananya Sharma",
    body,
    rating: null,
    created_at: "2026-01-15T10:00:00Z",
  });
  open("/my-manager", {
    ...signedIn,
    "GET /me/journey": { ...journey, tasks: [back] },
    "GET /me/support": {
      manager: journey.manager,
      buddy: null,
      interventions: [],
      feedback: [said("f1", "t1", "Add your notes."), said("f2", null, "Good first week.")],
      hr_notes: [],
      hr_messages: [],
    },
  });
  const first = within((await screen.findByRole("heading", { name: "About “Business Orientation”" })).closest("li")!);
  expect(first.getByText("Add your notes.")).toBeVisible();
  expect(first.getByText("Read the guide.")).toBeVisible();
  expect(first.getByText("Make the changes, then send it again.")).toBeVisible();
  expect(first.getByRole("link", { name: "Open this task" })).toHaveAttribute("href", "/my-manager?task=t1");
  expect(screen.getByRole("heading", { name: "About your work in general" })).toBeVisible();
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
    "GET /company-documents": [],
    "GET /me/resources?limit=20&offset=0": [],
    "POST /me/shared/s2/opened": () => {
      news = news.filter((n) => n.id !== "s2");
      return new Response(null, { status: 204 });
    },
  });
  expect(await screen.findByRole("heading", { name: "New for you (3)" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "HR answered you" })).toHaveAttribute("href", "/my-hr");
  expect(screen.getByRole("link", { name: /^HR\s*1\s*new$/ })).toBeInTheDocument();
  await user.click(screen.getByRole("link", { name: /^Resources\s*2\s*new$/ }));
  expect(await screen.findByText("File, 2.0 MB · For Business Orientation")).toBeInTheDocument();
  expect(screen.getAllByText("New")).toHaveLength(2);
  const wiki = screen.getByRole("link", { name: "Wiki" });
  expect(wiki).toHaveAttribute("href", link.url);
  await user.click(wiki);
  expect(await screen.findByRole("link", { name: /^Resources\s*1\s*new$/ })).toBeInTheDocument();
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
  expect(drawer.getByRole("button", { name: "Ask for it now" })).toBeEnabled();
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
  await user.click(await screen.findByRole("button", { name: "Start: Business Orientation" }));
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
  await user.click(await screen.findByRole("button", { name: "Ask for it now" }));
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
  await user.click(screen.getByLabelText("Hard"));
  // Nobody chooses for them who reads it.
  expect(send).toBeDisabled();
  expect(screen.queryByRole("radio", { name: /Keep it private/ })).toBeNull();
  await user.click(screen.getByRole("radio", { name: /Share without my name/ }));
  expect(screen.getByRole("status")).toHaveTextContent(/nobody can help you directly/);
  await user.click(screen.getByRole("radio", { name: /HR only, in confidence/ }));
  expect(screen.queryByText(/nobody can help you directly/)).toBeNull();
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

test("a buddy reads what HR sent them about their part", async () => {
  const joiner = {
    assignment_id: "a1", full_name: "Sneha Iyer", designation: "Associate", current_day: 9, tasks: [], questions: [], calls: [],
    from_hr: [{ id: "m1", body: "Sneha is waiting on you for Team Lunch.", sent_at: "2026-01-20T10:00:00Z" }],
  };
  open("/", {
    "GET /auth/me": { ...me, has_onboarding: false, is_buddy: true },
    "GET /mentoring": { joiners: [joiner], slots: [] },
  });
  expect(await screen.findByText("Sneha is waiting on you for Team Lunch.")).toBeVisible();
  expect(screen.getByText(/From HR/)).toBeVisible();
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
  await user.click(screen.getByRole("link", { name: "Resources" }));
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

const meeting: Meeting = {
  id: "m1",
  kind: "session",
  task_id: null,
  title: "Training",
  about: null,
  starts_at: "2026-01-20T05:30:00Z",
  ends_at: null,
  place: "Room 2",
  planned_by: "Meera Nair",
  planned_by_role: "hr",
  waiting_for: null,
};

test("meetings say when, where, what about and who planned them, and a missing time is not held against the joiner", async () => {
  vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-01-20T03:00:00Z") });
  onTestFinished(() => void vi.useRealTimers());
  const late: Task = { ...task, materials: [], needs_session: true, waiting_on: "hr" };
  open("/journey?task=t1", {
    ...signedIn,
    "GET /me/journey": {
      ...journey,
      tasks: [late],
      meetings: [
        {
          ...meeting,
          task_id: "t2",
          title: "POSH Training",
          starts_at: "2026-01-20T05:30:00Z",
          place: "https://example.com/meet",
        },
        {
          ...meeting,
          id: "m2",
          kind: "buddy_call",
          title: "Call with Divya Rao",
          starts_at: "2026-01-21T07:30:00Z",
          ends_at: "2026-01-21T08:00:00Z",
          place: null,
          planned_by_role: "joiner",
          waiting_for: "Divya Rao",
        },
        {
          ...meeting,
          id: "m3",
          title: "Team Lunch",
          about: "Meet everyone",
          starts_at: "2026-01-23T07:30:00Z",
          place: "javascript:alert(1)",
          planned_by: "Ananya Sharma",
          planned_by_role: "manager",
        },
      ],
    },
  });
  const heading = await screen.findByRole("heading", { name: "Upcoming meetings (3)", hidden: true });
  const today = screen.getByRole("heading", { name: "Today's tasks", hidden: true });
  // On the day of a meeting, it comes before the tasks.
  expect(heading.compareDocumentPosition(today)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  const card = within(heading.closest("section")!);
  expect(card.getByText(/^Today, /)).toBeInTheDocument();
  expect(card.getByText(/^Tomorrow, .* to /)).toBeInTheDocument();
  expect(card.getByText("Planned by Meera Nair, HR")).toBeInTheDocument();
  expect(card.getByText("Booked by you. Divya Rao still has to confirm")).toBeInTheDocument();
  expect(card.getByText("Planned by Ananya Sharma, your manager")).toBeInTheDocument();
  expect(card.getByText("Meet everyone")).toBeInTheDocument();
  // Only a web address becomes a link to join.
  const joins = card.getAllByRole("link", { name: /Join online/, hidden: true });
  expect(joins.map((l) => l.getAttribute("href"))).toEqual(["https://example.com/meet"]);

  const drawer = within(screen.getByRole("dialog"));
  expect(drawer.getByText(/does not count against you/)).toBeInTheDocument();
  expect(drawer.getByText("The time will appear here once it is set.")).toBeInTheDocument();
});

test("a meeting has no finish button, and says who marks it as done", async () => {
  const meeting: Task = {
    ...task,
    materials: [],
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

test("a step shows what is ready, what was given and who still has to give the rest", async () => {
  const thing = { url: null, file_id: null, file_name: null, size_bytes: null, can_give: false };
  open("/?task=t1", {
    ...signedIn,
    "GET /me/journey": {
      ...journey,
      tasks: [
        {
          ...task,
          waiting_on: "hr",
          link_requested: true,
          materials: [
            { ...thing, title: "Company wiki", given_by: "company", url: "https://example.com/wiki", given: true },
            { ...thing, title: "Appointment letter", given_by: "hr", given: false },
          ],
        },
      ],
    },
  });
  const drawer = within(await screen.findByRole("dialog"));
  expect(await drawer.findByRole("link", { name: "Company wiki" })).toHaveAttribute("href", "https://example.com/wiki");
  expect(drawer.getByText(/Appointment letter: HR has been asked for it/)).toBeVisible();
  expect(drawer.queryByRole("button", { name: "Ask for it now" })).toBeNull();
});

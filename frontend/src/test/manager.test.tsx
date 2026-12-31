import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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
  is_sample: false,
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
  signals: [{ code: "compliance_overdue", detail: "Mandatory training is overdue", tasks: ["POSH"], task_ids: ["t9"] }],
  overdue_joiner: 3,
  overdue_others: 2,
  overdue_you: 1,
  next_steps: [
    { text: "Review Shadow an Interview", task_id: "t1", opens: "task" },
    { text: "Remind HR about POSH", task_id: "t9", opens: "task" },
  ],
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
  accountable: "manager",
  waiting_on: "manager",
  materials: [{ title: "Repository link", given_by: "manager", url: null, file_id: null, file_name: null, size_bytes: null, given: false, can_give: true }],
  shared: [],
  link_requested: true,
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
  actions: ["approve", "attach_link", "extend", "override", "request_changes"],
};

const joiner: JoinerDetail = {
  shared: [],
  can_share_files: true,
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
  missing: [],
  due_date: "2026-01-20",
  is_overdue: false,
  support_id: null,
};

const signedIn = {
  "GET /auth/me": me,
  "GET /manager/joiners?limit=100": [card],
  "GET /manager/overview": {
    joiners: 1,
    average_progress: 35,
    overdue: 5,
    upcoming_one_on_ones: 0,
    next_one_on_one: null,
  },
  "GET /manager/actions?limit=100": [review],
  "GET /manager/alerts?limit=50": [alert],
  "GET /manager/notes?limit=50": [],
  "GET /manager/joiners/a1": joiner,
  "GET /manager/reviews": { people: [], next: null },
};

const sent = (calls: ReturnType<typeof open>["calls"]) =>
  calls("POST").map(([url, options]) => [url, JSON.parse((options.body as string) ?? "null")]);

const draft = {
  type: "escalation",
  message: "I am raising your access with IT.",
  reason: "They are blocked by IT.",
  evidence: card.signals,
  generated_at: "2026-01-20T10:05:00Z",
  source: "groq",
  degraded: false,
};

test("the overview shows the figures, what needs the manager and who needs help", async () => {
  open("/", signedIn);
  expect(await screen.findByText("35%", { selector: "p" })).toBeInTheDocument();
  const help = within(screen.getByRole("region", { name: "Who needs help" }));
  expect(help.getByText("Delayed")).toBeInTheDocument();
  expect(help.getByText("Mandatory training is overdue: POSH")).toBeInTheDocument();
  expect(help.getByText("5 late steps: 3 on Sneha, 1 on you, 1 on others")).toBeInTheDocument();
  // One clear action for each person, not every one of them.
  expect(help.getByRole("link", { name: "Review Shadow an Interview" })).toHaveAttribute(
    "href",
    "/manager/joiners/a1?task=t1",
  );
  expect(help.queryByText("Remind HR about POSH")).toBeNull();
  // The list says where everyone is in the plan, and whether that is in time.
  const all = within(screen.getByRole("region", { name: "Your joinees" }));
  expect(all.getByText("Onboarding")).toBeInTheDocument();
  expect(all.getByText("Delayed")).toBeInTheDocument();
  expect(await screen.findByRole("link", { name: /^Review: Shadow an Interview/ })).toHaveAttribute(
    "href",
    "/manager/joiners/a1?task=t1",
  );
  expect(await screen.findByRole("link", { name: /Alerts\s*1/ })).toBeInTheDocument();
});

test("someone who is on time shows their stage without a warning", async () => {
  const fine = { ...card, band: "on_track" as const, alert_status: null, phase: "post_onboarding" as const, signals: [], overdue_joiner: 0, overdue_others: 0, overdue_you: 0, next_steps: [] };
  const worried = { ...fine, assignment_id: "a2", full_name: "Rohan Gupta", alert_status: "open" as const, signals: [{ code: "pulse_low" as const, detail: "Day 30 check-in rated 2/5", tasks: [], task_ids: [] }], next_steps: [{ text: "Talk with them about how things are going", task_id: null, opens: "one_on_one" as const }] };
  open("/", { ...signedIn, "GET /manager/joiners?limit=100": [worried, fine] });
  const help = within(await screen.findByRole("region", { name: "Who needs help" }));
  expect(help.queryByText("Sneha Iyer")).toBeNull();
  expect(help.getByText("Day 30 check-in rated 2/5")).toBeInTheDocument();
  expect(help.getByRole("link", { name: /^Talk with them/ })).toHaveAttribute(
    "href",
    "/manager/joiners/a2?do=one_on_one",
  );
  const all = within(screen.getByRole("region", { name: "Your joinees" }));
  expect(all.getAllByText("Post-boarding")).toHaveLength(2);
  expect(all.getAllByText("On track")).toHaveLength(2);
});

test("a manager with no joiners sees a helpful message", async () => {
  open("/manager", { ...signedIn, "GET /manager/joiners?limit=100": [] });
  expect(await screen.findByText(/You have no new joiners right now/)).toBeInTheDocument();
});

test("nothing to do and nobody behind is said plainly", async () => {
  const fine: JoinerCard = { ...card, band: "on_track", alert_status: null, signals: [] };
  open("/manager", {
    ...signedIn,
    "GET /manager/joiners?limit=100": [fine],
    "GET /manager/actions?limit=100": [],
  });
  expect(await screen.findByText("Everyone is on track.")).toBeInTheDocument();
  expect(await screen.findByText(/Nothing needs you right now/)).toBeInTheDocument();
});

test("a link a joiner needs is added without leaving the overview", async () => {
  const { user, calls } = open("/manager", {
    ...signedIn,
    "GET /manager/actions?limit=100": [{ ...review, kind: "link" }],
    "POST /tasks/t1/attach_link": { id: "t1", status: "not_started" },
  });
  await user.click(await screen.findByRole("button", { name: /^Add link/ }));
  await user.type(screen.getByLabelText("Link Sneha needs"), "https://example.com/pull/1");
  await user.click(screen.getByRole("button", { name: "Save link" }));
  expect(await screen.findByText("Link added to Sneha's step")).toBeInTheDocument();
  expect(sent(calls)).toEqual([
    ["/api/tasks/t1/attach_link", { link: "https://example.com/pull/1" }],
  ]);
});

test("what the plan asks for by name is given by name", async () => {
  const { user, calls } = open("/manager", {
    ...signedIn,
    "GET /manager/actions?limit=100": [{ ...review, kind: "link", missing: ["Code repository"] }],
    "POST /tasks/t1/materials/link": { id: "i1", status: "shared" },
  });
  expect(await screen.findByText(/Needs Code repository/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: /^Add link/ }));
  await user.type(screen.getByLabelText("Code repository for Sneha"), "https://example.com/repo");
  await user.click(screen.getByRole("button", { name: "Save link" }));
  await waitFor(() =>
    expect(sent(calls)).toEqual([
      ["/api/tasks/t1/materials/link", { title: "Code repository", url: "https://example.com/repo" }],
    ]),
  );
});

test("the manager reads what was done before approving", async () => {
  const sent = { note: "Watched two interviews.", link: "https://example.com/notes" };
  const { user, calls } = open("/manager/joiners/a1?task=t1", {
    ...signedIn,
    "GET /manager/joiners/a1": {
      ...joiner,
      tasks: [{ ...task, submission: { ...sent, submitted_at: "2026-01-20T10:00:00Z" } }],
    },
    "POST /tasks/t1/approve": { id: "t1", status: "completed" },
  });
  expect(await screen.findByText("What Sneha did")).toBeInTheDocument();
  expect(screen.getByText(sent.note)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Open the work/ })).toHaveAttribute("href", sent.link);
  await user.click(screen.getByRole("button", { name: "Approve" }));
  expect(await screen.findByText("Work approved")).toBeInTheDocument();
  expect(calls("POST")).toHaveLength(1);
});

test("asking for changes needs feedback and sends it", async () => {
  const { user, calls } = open("/manager/joiners/a1?task=t1", {
    ...signedIn,
    "POST /tasks/t1/request_changes": { id: "t1", status: "in_progress" },
  });
  await user.click(await screen.findByRole("button", { name: "Ask for changes" }));
  await user.click(screen.getByRole("button", { name: "Ask for changes" }));
  expect(calls("POST")).toHaveLength(0);
  await user.type(screen.getByLabelText(/What should they change/), "Add your notes");
  await user.click(screen.getByRole("button", { name: "Ask for changes" }));
  expect(await screen.findByText("Sent back with your feedback")).toBeInTheDocument();
  expect(sent(calls)).toEqual([["/api/tasks/t1/request_changes", { text: "Add your notes" }]]);
});

test("a drafted message is only sent after the manager edits and sends it", async () => {
  const { user, calls } = open("/alerts", {
    ...signedIn,
    "POST /manager/joiners/a1/suggest-support": draft,
    "POST /manager/joiners/a1/support": { id: "i1", status: "open" },
  });
  const message = await screen.findByRole("textbox", { name: "Message" });
  await waitFor(() => expect(message).toHaveValue(draft.message));
  expect(screen.getByText(/From Sneha's records at .* AI can make mistakes/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "POSH" })).toHaveAttribute(
    "href",
    "/manager/joiners/a1?task=t9",
  );
  expect(calls("POST")).toHaveLength(1);

  await user.type(message, " Today.");
  await user.click(screen.getByRole("button", { name: "Send to Sneha" }));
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

test("closing an alert needs a reason", async () => {
  const { user, calls } = open("/manager/escalations", {
    ...signedIn,
    "POST /manager/joiners/a1/suggest-support": { ...draft, source: "fallback", degraded: true },
    "POST /manager/alerts/al1/resolve": { id: "al1", status: "resolved" },
  });
  expect(await screen.findByText(/AI is not available right now/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Close alert" }));
  expect(screen.getByRole("button", { name: "Close alert" })).toBeDisabled();
  await user.type(screen.getByLabelText(/What was done/), "We spoke today");
  await user.click(screen.getByRole("button", { name: "Close alert" }));
  expect(await screen.findByText("Alert closed")).toBeInTheDocument();
  expect(sent(calls)[1]).toEqual(["/api/manager/alerts/al1/resolve", { note: "We spoke today" }]);
});

test("a one-to-one is planned from its reminder", async () => {
  const { user, calls } = open("/manager/joiners/a1?do=one_on_one", {
    ...signedIn,
    "POST /manager/joiners/a1/support": { id: "i1", status: "open" },
  });
  const time = await screen.findByLabelText("Date and time");
  await user.type(time, "2099-01-01T10:00");
  await user.click(screen.getByRole("button", { name: "Plan one-to-one" }));
  expect(await screen.findByText("Sneha can now see the one-to-one")).toBeInTheDocument();
  expect(sent(calls)[0]![1]).toMatchObject({
    type: "one_on_one",
    scheduled_at: new Date("2099-01-01T10:00").toISOString(),
  });
});

test("a note on a one-to-one says who can read it", async () => {
  const meeting = {
    id: "i1",
    type: "one_on_one" as const,
    status: "completed" as const,
    message: "Let us talk.",
    resource_url: null,
    scheduled_at: "2026-01-19T10:00:00Z",
    created_at: "2026-01-18T10:00:00Z",
    private_note: null,
    can_write_note: true,
  };
  const { user, calls } = open("/manager/joiners/a1", {
    ...signedIn,
    "GET /manager/joiners/a1": { ...joiner, interventions: [meeting] },
    "POST /manager/support/i1": { id: "i1", status: "completed" },
  });
  await user.click(await screen.findByRole("button", { name: "Add private note" }));
  expect(screen.getByText("Only you can read this.")).toBeInTheDocument();
  await user.type(screen.getByLabelText(/Private note/), "Doing better");
  await user.click(screen.getByRole("button", { name: "Save note" }));
  expect(await screen.findByText("Private note saved")).toBeInTheDocument();
  expect(sent(calls)).toEqual([["/api/manager/support/i1", { private_note: "Doing better" }]]);
});

test("private feedback is clearly marked, and a private check-in shows only that it was sent", async () => {
  const secret = { checkpoint_day: 14, rating: null, blocker_tag: null, comment: null };
  const { user, calls } = open("/?joiner=a1", {
    ...signedIn,
    "GET /manager/joiners/a1": {
      ...joiner,
      surveys: [{ ...secret, created_at: "2026-01-25T10:00:00Z" }, ...joiner.surveys],
    },
    "POST /manager/joiners/a1/feedback": { id: "f1", status: "saved" },
  });
  await user.click(await screen.findByRole("tab", { name: "Check-ins and feedback" }));
  expect(screen.getByText(/Day 7: Hard/)).toBeInTheDocument();
  expect(screen.getByText("Day 14: Submitted, answers not shared with you")).toBeInTheDocument();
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
  open("/manager/joiners/other", {
    ...signedIn,
    "GET /manager/joiners/other": () => reply("This joiner is not on your team.", 403),
  });
  expect(await screen.findByText("This joiner is not on your team.")).toBeInTheDocument();
});

test("a long list of work opens in a searchable window", async () => {
  const many = Array.from({ length: 9 }, (_, i) => ({
    ...review,
    task_id: `t${i}`,
    title: `Work ${i}`,
  }));
  const { user } = open("/manager", { ...signedIn, "GET /manager/actions?limit=100": many });
  await user.click(await screen.findByRole("button", { name: "View complete list (9)" }));
  const list = within(screen.getByRole("dialog"));
  await user.type(list.getByRole("searchbox"), "Work 8");
  expect(list.getByText("Work 8")).toBeVisible();
  expect(list.queryByText("Work 1")).not.toBeInTheDocument();
});

test("a manager sets a session time, and reminds HR once about late work", async () => {
  const [first] = joiner.tasks;
  const base = { ...first!, materials: [], submission: null, status: "not_started" as const };
  const training = {
    ...base,
    id: "s1",
    title: "Role Training",
    needs_session: true,
    due_date: "2026-01-20",
    actions: ["set_session" as const],
  };
  const setup = {
    ...base,
    id: "s2",
    title: "Workspace Setup",
    responsible: "it" as const,
    waiting_on: "it" as const,
    is_overdue: true,
    actions: ["remind" as const],
  };
  const reminded = { ...setup, id: "s3", title: "Laptop", reminded_at: new Date().toISOString() };
  const { user, calls } = open("/manager/joiners/a1?task=s1", {
    ...signedIn,
    "GET /manager/joiners/a1": { ...joiner, tasks: [training, setup, reminded] },
    "POST /tasks/s1/set_session": { id: "s1", status: "not_started" },
    "POST /tasks/s2/remind": { id: "s2", status: "not_started" },
  });
  await user.click(await screen.findByRole("button", { name: "Set a time" }));
  await user.type(screen.getByLabelText("Date and time"), "2099-01-21T11:00");
  expect(screen.getByText(/after the due date/)).toBeInTheDocument();
  await user.type(screen.getByLabelText("Place or meeting link"), "Room 2");
  await user.click(screen.getByRole("button", { name: "Save time" }));
  expect(await screen.findByText("Time saved. The new joiner can see it.")).toBeInTheDocument();

  // The one already reminded today has no button.
  const remind = screen.getAllByRole("button", { name: "Remind HR", hidden: true });
  expect(remind).toHaveLength(1);
  expect(screen.getByText(/You sent a reminder today/)).toBeInTheDocument();
  await user.click(remind[0]!);
  expect(await screen.findByText("Reminder sent")).toBeInTheDocument();
  expect(sent(calls)).toEqual([
    [
      expect.stringContaining("/tasks/s1/set_session"),
      { session_at: new Date("2099-01-21T11:00").toISOString(), place: "Room 2" },
    ],
    [expect.stringContaining("/tasks/s2/remind"), null],
  ]);
});

test("several files and links are shared at once, and a failed file can be sent again", async () => {
  let attempts = 0;
  const { user, calls } = open(`/manager/joiners/${joiner.assignment_id}`, {
    ...signedIn,
    [`GET /manager/joiners/${joiner.assignment_id}`]: joiner,
    [`POST /manager/joiners/${joiner.assignment_id}/files`]: () => {
      attempts += 1;
      return attempts === 2 ? reply("Try again soon.", 503) : reply({ id: "s", status: "shared" });
    },
    [`POST /manager/joiners/${joiner.assignment_id}/links`]: { id: "a", status: "shared" },
  });
  const card = within(
    (await screen.findByRole("heading", { name: "Files and links" })).closest("section")!,
  );
  await user.click(card.getByRole("button", { name: "Share files or links" }));
  const pdf = (name: string) => new File(["%PDF-"], name, { type: "application/pdf" });
  await user.upload(card.getByLabelText("Choose files"), [pdf("a.pdf"), pdf("b.pdf")]);
  await user.type(card.getByLabelText("Link 1"), "https://example.com/a");
  await user.type(card.getByLabelText("Name of link 1"), "Wiki");
  await user.click(card.getByRole("button", { name: "Add another link" }));
  await user.type(card.getByLabelText("Link 2"), "https://example.com/b");
  await user.click(card.getByRole("button", { name: /^Share with/ }));

  // Only the one that failed stays, with its reason.
  expect(await card.findByText("Try again soon.")).toBeInTheDocument();
  expect(card.queryByText("a.pdf")).not.toBeInTheDocument();
  const links = calls("POST").filter(([url]) => String(url).endsWith("/links"));
  expect(JSON.parse(links[0]![1].body as string)).toEqual({
    task_id: null,
    links: [
      { title: "Wiki", url: "https://example.com/a" },
      { title: "", url: "https://example.com/b" },
    ],
  });
  await user.click(card.getByRole("button", { name: /^Share with/ }));
  await waitFor(() =>
    expect(card.queryByRole("button", { name: "Add another link" })).not.toBeInTheDocument(),
  );
  const keys = calls("POST")
    .filter(([url]) => String(url).endsWith("/files"))
    .map(([, o]) => (o.headers as Record<string, string>)["Idempotency-Key"]);
  expect(keys).toHaveLength(3);
  expect(keys[2]).toBe(keys[1]);
});

test("a file of the wrong kind is stopped before it is sent", async () => {
  const { user } = open(`/manager/joiners/${joiner.assignment_id}`, {
    ...signedIn,
    [`GET /manager/joiners/${joiner.assignment_id}`]: joiner,
  });
  const card = (await screen.findByRole("heading", { name: "Files and links" })).closest("section")!;
  await user.click(within(card).getByRole("button", { name: "Share files or links" }));
  const upload = userEvent.setup({ applyAccept: false });
  await upload.upload(screen.getByLabelText("Choose files"), new File(["x"], "run.exe"));
  expect(screen.getByText(/Only PDF, Word/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /^Share with/ })).toBeDisabled();
});

test("whoever held a meeting marks it as done", async () => {
  const [first] = joiner.tasks;
  const meeting = {
    ...first!,
    id: "s1",
    materials: [],
    submission: null,
    status: "not_started" as const,
    needs_session: true,
    confirmed_by: "manager" as const,
    session: { starts_at: "2026-01-20T05:30:00Z", place: "Room 2" },
    actions: ["complete" as const, "set_session" as const],
  };
  const { user, calls } = open("/manager/joiners/a1?task=s1", {
    ...signedIn,
    "GET /manager/joiners/a1": { ...joiner, tasks: [meeting] },
    "POST /tasks/s1/complete": { id: "s1", status: "completed" },
  });
  expect(await screen.findByText(/Only you can mark this as done/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "It took place, mark as done" }));
  expect(await screen.findByText("Task completed")).toBeInTheDocument();
  expect(sent(calls)).toHaveLength(1);
});

test("the manager writes a 90-day review next to the facts", async () => {
  const person = {
    assignment_id: "a1", full_name: "Sneha Iyer", designation: "HR Executive", department: "HR",
    manager_name: "Ananya Sharma", current_day: 91, steps: 20, done: 19, on_time: 16, late_own: 1, late_others: 2,
    checked: 5, approved_first_time: 4, changes_asked: 1, training: 2, training_done: 2, sessions: 4,
    sessions_attended: 3, sessions_missed: 1, one_on_ones: 2, buddy_calls: 1, updated_at: null,
    rating: null, summary: null, written_by: null,
  };
  const { user, calls } = open("/", {
    ...signedIn,
    "GET /manager/actions?limit=100": [
      { ...review, kind: "write_review", task_id: null, title: "Write the 90-day review" },
    ],
    "GET /manager/reviews": { people: [person], next: null },
    "POST /manager/joiners/a1/review": { id: "r1", status: "saved" },
  });
  await user.click(await screen.findByRole("link", { name: /^Write: Write the 90-day review/ }));
  const row = await screen.findByRole("row", { name: /Sneha Iyer/ });
  expect(row).toHaveTextContent("19 of 20");
  expect(row).toHaveTextContent("Missed 1×");
  expect(screen.queryByText(/score/i)).toBeNull();
  await user.click(within(row).getByRole("button", { name: "Write review for Sneha Iyer" }));
  await user.click(screen.getByRole("radio", { name: "Very good" }));
  await user.type(screen.getByRole("textbox", { name: /Why/ }), "Learns fast.");
  await user.click(screen.getByRole("button", { name: "Save review" }));
  await waitFor(() =>
    expect(sent(calls)).toEqual([
      ["/api/manager/joiners/a1/review", { rating: "very_good", summary: "Learns fast." }],
    ]),
  );
});

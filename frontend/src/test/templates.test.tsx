import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";

import type { Idea, Me, PlanWriter, Template, TemplateSummary, TemplateTask } from "../api/types";
import { open, reply } from "./open";

const person = (role: "hr" | "manager"): Me => ({
  id: "p1",
  full_name: role === "hr" ? "Meera Nair" : "Rahul Verma",
  role,
  designation: "Lead",
  has_onboarding: false,
  is_buddy: false,
  demo_controls: false,
  is_sample: false,
});

const step = (title: string, more: Partial<TemplateTask> = {}): TemplateTask => ({
  id: title,
  title,
  summary: "Do this first.",
  steps: ["Open the report", "Write two questions"],
  phase: "onboarding",
  due_day: 12,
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
  for_role: true,
  can_edit: true,
  can_remove: true,
  ...more,
});

const company = step("POSH Training", {
  for_role: false,
  is_compliance: true,
  steps: [],
  can_edit: false,
  can_remove: false,
});

const draft = (more: Partial<Template> = {}): Template => {
  const tasks = more.tasks ?? [company];
  return {
    id: "t1",
    key: "data_analyst",
    designation: "Data Analyst",
    status: "draft",
    department_id: "d1",
    department_name: "Technology",
    manager_id: null,
    manager_name: null,
    brief: null,
    note: null,
    declines: [],
    steps: tasks.length,
    joiners: 0,
    role_steps: tasks.filter((t) => t.for_role).length,
    can_edit: true,
    can_add_files: true,
    tasks,
    ...more,
  };
};

const idea: Idea = {
  title: "Learn the sales data",
  summary: "See where the numbers come from.",
  steps: ["Open the data list", "Ask one question"],
  due_day: 7,
  responsible: "joiner",
  accountable: "manager",
  consulted: ["buddy"],
  informed: ["hr"],
  materials: [],
  needs_session: false,
  requires_review: false,
  documents: [],
  from_role: null,
};

const options = {
  departments: [
    { id: "d1", name: "Technology" },
    { id: "d2", name: "HR" },
  ],
  managers: [
    { id: "m1", name: "Rahul Verma", department_id: "d1" },
    { id: "m2", name: "Ananya Sharma", department_id: "d2" },
  ],
  buddies: [],
  templates: [],
  sample: null,
};

const writer = (id: string, name: string, more: Partial<PlanWriter> = {}): PlanWriter => ({
  id,
  name,
  department_name: "Technology",
  in_department: true,
  plans_to_write: 0,
  joiners: 1,
  similar_role: null,
  declined: false,
  ...more,
});

const writers = [
  writer("m3", "Neha Kapoor", { similar_role: "Product Analyst" }),
  writer("m1", "Rahul Verma", { plans_to_write: 2 }),
  writer("m2", "Ananya Sharma", { department_name: "HR", in_department: false }),
  writer("m4", "Vikram Singh", { declined: true }),
];

const asHr = (plan: Template | null) => ({
  "GET /auth/me": person("hr"),
  "GET /hr/options": options,
  "GET /hr/templates": plan ? [plan as TemplateSummary] : [],
  "GET /hr/templates/data_analyst": plan,
});

const asManager = (plan: Template | null) => ({
  "GET /auth/me": person("manager"),
  "GET /manager/templates": plan ? [plan as TemplateSummary] : [],
  "GET /manager/templates/data_analyst": plan,
});

const body = (call: [string, RequestInit]) => JSON.parse(String(call[1].body));

test("HR creates a draft for a new role and hands it to a manager", async () => {
  const { user, calls } = open("/hr/templates", {
    ...asHr(null),
    [`GET /hr/plan-writers?department_id=d1&role=Data+Analyst`]: writers,
    "POST /hr/templates": { id: "t1", status: "with_manager" },
  });
  expect(await screen.findByText(/no templates yet/i)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Create template" }));
  const form = screen.getByRole("dialog");
  await user.type(await within(form).findByLabelText("Job role"), "Data Analyst");
  await user.selectOptions(within(form).getByLabelText("Department"), "Technology");
  await user.click(within(form).getByRole("radio", { name: /A hiring manager/ }));
  const options = await within(form).findAllByRole("radio", { name: /^(Neha|Rahul|Ananya)/ });
  // The most suitable comes first, and nobody is chosen for HR.
  expect(options.map((o) => o.getAttribute("aria-label"))).toEqual([
    "Neha Kapoor",
    "Rahul Verma",
    "Ananya Sharma",
  ]);
  expect(options.some((o) => (o as HTMLInputElement).checked)).toBe(false);
  expect(within(form).getByRole("button", { name: "Create and send" })).toBeDisabled();
  expect(within(form).getAllByText("Suggested")).toHaveLength(1);
  await user.click(within(form).getByRole("radio", { name: "Rahul Verma" }));
  expect(within(form).getByRole("status")).toHaveTextContent(
    "Rahul already has 2 plans to write. Neha has none.",
  );
  await user.click(within(form).getByRole("button", { name: "Create and send" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
  expect(body(calls("POST")[0] as [string, RequestInit])).toEqual({
    designation: "Data Analyst",
    department_id: "d1",
    brief: null,
    hand_over: { manager_id: "m1", note: null },
  });
});

test("a draft cannot be published until it has a step for the role", async () => {
  open("/hr/templates", asHr(draft()));
  expect(await screen.findByRole("button", { name: "Publish" })).toBeDisabled();
  expect(screen.getByText(/Add at least one step for this role/)).toBeVisible();
  expect(screen.getByText("Steps every new joiner gets (1)")).toBeVisible();
});

test("publishing and discarding ask first", async () => {
  const { user, calls } = open("/hr/templates", {
    ...asHr(draft({ status: "returned", manager_name: "Rahul Verma", note: "Ready", tasks: [step("Read a report"), company] })),
    "POST /hr/templates/data_analyst/publish": { id: "t1", status: "published" },
  });
  expect(await screen.findByText(/Rahul Verma has finished/)).toBeVisible();
  expect(screen.getByRole("link", { name: /Templates/ })).toHaveTextContent("1");
  await user.click(screen.getByRole("button", { name: "Discard" }));
  expect(screen.getByText(/cannot be undone/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Cancel" }));
  await user.click(screen.getByRole("button", { name: "Publish" }));
  expect(calls("POST")).toHaveLength(0);
  await user.click(screen.getByRole("button", { name: "Yes, publish" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
});

test("HR can only read a draft that a manager has", async () => {
  open(
    "/hr/templates",
    asHr(
      draft({
        status: "with_manager",
        manager_name: "Rahul Verma",
        can_edit: false,
        tasks: [step("Read a report", { can_edit: false, can_remove: false })],
      }),
    ),
  );
  expect(await screen.findByText("Rahul Verma is writing the steps.")).toBeVisible();
  expect(screen.getByRole("button", { name: "Take it back" })).toBeVisible();
  for (const name of ["Publish", "Add step", "Suggest steps", "Edit Read a report"]) {
    expect(screen.queryByRole("button", { name })).toBeNull();
  }
});

test("only the ideas a person chooses are added", async () => {
  const { user, calls } = open("/hr/templates", {
    ...asHr(draft()),
    "POST /hr/templates/data_analyst/ideas": {
      ideas: [idea, { ...idea, title: "Build a small report" }],
      source: "groq",
      degraded: false,
    },
    "POST /hr/templates/data_analyst/ideas/add": { id: "t1", status: "added" },
  });
  await user.click(await screen.findByRole("button", { name: "Suggest steps" }));
  expect(await screen.findByText(/Written by AI/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Choose steps to add" })).toBeDisabled();
  await user.click(screen.getByRole("checkbox", { name: "Learn the sales data" }));
  await user.click(screen.getByRole("button", { name: "Add 1 step" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  const sent = body(calls("POST").at(-1) as [string, RequestInit]);
  expect(sent.tasks.map((t: Idea) => t.title)).toEqual(["Learn the sales data"]);
  expect(sent.tasks[0]).not.toHaveProperty("from_role");
});

test("ideas say plainly when they are not from AI, or have run out", async () => {
  let asked = 0;
  const { user } = open("/hr/templates", {
    ...asHr(draft()),
    "POST /hr/templates/data_analyst/ideas": () =>
      reply({
        ideas: asked++ ? [] : [{ ...idea, from_role: "Software Engineer" }],
        source: "fallback",
        degraded: true,
      }),
  });
  await user.click(await screen.findByRole("button", { name: "Suggest steps" }));
  expect(await screen.findByText(/AI assistant is not available/)).toBeVisible();
  expect(screen.getByText(/From the Software Engineer plan/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Show other ideas" }));
  expect(await screen.findByText(/no more ideas right now/)).toBeVisible();
});

test("a manager writes the plan HR asked for and sends it back", async () => {
  const { user, calls } = open("/plans", {
    ...asManager(
      draft({ status: "with_manager", note: "You know this best", tasks: [step("Read a report"), company] }),
    ),
    "POST /manager/templates/data_analyst/tasks": { id: "s2", status: "added" },
    "POST /manager/templates/data_analyst/send-back": { id: "t1", status: "returned" },
  });
  expect(await screen.findByText("You know this best")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Edit POSH Training" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "Add step" }));
  const form = screen.getByRole("dialog");
  expect(within(form).queryByText("Mandatory training")).toBeNull();
  await user.type(within(form).getByLabelText("Title"), "Meet a customer");
  await user.type(within(form).getByLabelText(/^Short guide/), "Listen and take notes.");
  await user.type(within(form).getByLabelText(/^Smaller steps/), "Join a call{enter}{enter}Write notes");
  await user.type(within(form).getByLabelText(/^Documents they must upload/), "Signed form{enter}");
  await user.type(within(form).getByLabelText(/^Due day/), "20");
  const save = within(form).getByRole("button", { name: "Add step" });
  const add = within(form).getByRole("button", { name: /Add a file, link or document/ });
  await user.click(add);
  expect(save).toBeDisabled();
  await user.type(within(form).getByLabelText("Name of thing 1"), "Wiki");
  expect(within(form).getByRole("alert")).toHaveTextContent("Add the link or file for “Wiki”");
  await user.type(within(form).getByLabelText("Link for Wiki"), "https://example.com/wiki");
  await user.click(add);
  await user.type(within(form).getByLabelText("Name of thing 2"), "Appointment letter");
  await user.selectOptions(within(form).getByLabelText("Who gives Appointment letter"), "hr");
  // The form says what will happen before it is saved.
  expect(within(form).getByText("HR is asked to attach Appointment letter, day 17.")).toBeVisible();
  expect(within(form).getByText("Every new joiner gets Wiki with the step.")).toBeVisible();
  await user.click(within(form).getByRole("button", { name: "Add step" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
  expect(body(calls("POST")[0] as [string, RequestInit])).toMatchObject({
    steps: ["Join a call", "Write notes"],
    documents: ["Signed form"],
    materials: [
      { title: "Wiki", given_by: "company", url: "https://example.com/wiki" },
      { title: "Appointment letter", given_by: "hr" },
    ],
    // Asking for a document means someone checks it.
    requires_review: true,
  });
  await user.click(screen.getByRole("button", { name: "Send to HR" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(2));
}, 15_000); // It types a whole plan, which is slow on a busy machine.

test("a manager with nothing to write does not see the page in the menu", async () => {
  open("/plans", asManager(null));
  expect(await screen.findByText("HR has not asked you to write a plan.")).toBeVisible();
  expect(screen.queryByRole("link", { name: /Role plans/ })).toBeNull();
});

test("a manager who cannot write a plan tells HR why", async () => {
  const { user, calls } = open("/plans", {
    ...asManager(draft({ status: "with_manager" })),
    "POST /manager/templates/data_analyst/decline": { id: "t1", status: "declined" },
  });
  await user.click(await screen.findByRole("button", { name: "I cannot write this plan" }));
  const send = screen.getAllByRole("button", { name: "Send to HR" });
  expect(send[0]).toBeDisabled();
  await user.type(screen.getByLabelText(/^Why not/), "We have a release this month.");
  await user.click(send[0]!);
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
  expect(body(calls("POST")[0] as [string, RequestInit])).toEqual({
    note: "We have a release this month.",
  });
});

test("HR reads why, and can ask someone else", async () => {
  const { user, calls } = open("/hr/templates", {
    ...asHr(
      draft({
        status: "declined",
        declines: [
          { manager_name: "Vikram Singh", note: "I am on leave.", created_at: "2026-01-20T10:00:00Z" },
        ],
      }),
    ),
    "GET /hr/plan-writers?department_id=d1&role=Data+Analyst&template=data_analyst": writers,
    "POST /hr/templates/data_analyst/hand-over": { id: "t1", status: "with_manager" },
  });
  expect(await screen.findByText(/Vikram Singh cannot write this plan/)).toBeVisible();
  expect(screen.getByText("I am on leave.")).toBeVisible();
  expect(screen.getByRole("link", { name: /Templates/ })).toHaveTextContent("1");
  await user.click(screen.getByRole("button", { name: "Ask someone else" }));
  const form = within(screen.getByRole("dialog"));
  await user.click(await form.findByRole("button", { name: "Show all 4 managers" }));
  expect(form.getByText("Said they cannot write this plan")).toBeVisible();
  await user.click(form.getByRole("radio", { name: "Neha Kapoor" }));
  await user.click(form.getByRole("button", { name: "Send draft" }));
  await waitFor(() => expect(calls("POST")).toHaveLength(1));
  expect(body(calls("POST")[0] as [string, RequestInit])).toEqual({ manager_id: "m3", note: null });
});

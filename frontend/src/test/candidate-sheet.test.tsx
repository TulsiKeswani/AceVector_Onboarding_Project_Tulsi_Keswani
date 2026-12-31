import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, test } from "vitest";

import type { CheckedPerson, HrOptions, Me, Sheet } from "../api/types";
import { selectedPeople, valuesOf } from "../features/hr/sheet/columns";
import { firstDay, merge, needOf } from "../features/hr/sheet/rows";
import { type Reply, open, reply } from "./open";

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

const options: HrOptions = {
  departments: [
    { id: "d1", name: "Technology" },
    { id: "d2", name: "Product" },
    { id: "d3", name: "Finance" },
  ],
  managers: [
    { id: "m1", name: "Rahul Verma", department_id: "d1" },
    { id: "m2", name: "Neha Kapoor", department_id: "d1" },
    { id: "m3", name: "Tara Bose", department_id: "d2" },
  ],
  buddies: [],
  templates: [
    { key: "sde_2", designation: "SDE-2" },
    { key: "analyst", designation: "Data Analyst" },
  ],
  sample: null,
};

const sheet: Sheet = {
  sheets: ["Hiring", "Old"],
  sheet: "Hiring",
  columns: ["Name", "Email", "Role", "Team", "Final Status"].map((name, index) => ({ index, name })),
  rows: [
    { row: 2, cells: ["Riya Sharma", "riya@example.com", "SDE 2", "Technology", "Selected"] },
    { row: 3, cells: ["Aman Jain", "aman@example.com", "SDE 2", "Technology", "Rejected"] },
    { row: 4, cells: ["Karan Rao", "karan@example.com", "Chef", "Technology", "selected "] },
    { row: 5, cells: ["Simran Kaur", "simran@example.com", "Chef", "Tech", "Selected"] },
    { row: 6, cells: ["", "", "", "", ""] },
  ],
  suggested: { name: 0, email: 1, role: 2, department: 3, status: 4 },
};

const person = (row: number, changes: Partial<CheckedPerson> = {}): CheckedPerson => ({
  row,
  full_name: `Person ${row}`,
  email: `p${row}@example.com`,
  role: "SDE 2",
  department: "Technology",
  already_added: false,
  problem: null,
  template_key: "sde_2",
  template_match: "exact",
  department_id: "d1",
  department_match: "exact",
  manager_id: "m1",
  ...changes,
});

const none = { template_key: null, template_match: "none" } as const;
const checked = [
  person(2, { full_name: "Riya Sharma", email: "riya@example.com" }),
  person(4, { full_name: "Karan Rao", email: "karan@example.com", role: "Chef", ...none }),
  person(5, {
    full_name: "Simran Kaur",
    email: "simran@example.com",
    role: "Chef",
    ...none,
    department: "Tech",
    department_match: "guess",
  }),
];
const waiting = (people: string[]) => ({
  emails_per_hour: 30,
  people: people.map((email) => ({ assignment_id: email, full_name: email, email, failed: false })),
});

const BASE = "/hr/candidate-sheets";
const routes = (more: Record<string, Reply> = {}): Record<string, Reply> => ({
  "GET /auth/me": me,
  "GET /hr/options": options,
  [`POST ${BASE}/read`]: sheet,
  [`POST ${BASE}/check`]: { people: checked, most_at_once: 100 },
  [`GET ${BASE}/waiting-emails`]: waiting([]),
  ...more,
});

const file = (name = "list.xlsx", body = "PK") => new File([body], name);
const today = () => new Date().toISOString().slice(0, 10);

async function upload(more?: Record<string, Reply>) {
  const page = open("/hr/candidates/sheet", routes(more));
  await page.user.upload(await screen.findByLabelText("Choose an Excel or CSV file"), file());
  return page;
}

async function toList(more?: Record<string, Reply>) {
  const page = await upload(more);
  fireEvent.change(await screen.findByLabelText(/Joining date/), { target: { value: today() } });
  await page.user.click(screen.getByRole("button", { name: "Check 3 selected candidates" }));
  await screen.findByRole("table", { name: "Selected candidates to check" });
  return page;
}

const sent = (calls: ReturnType<typeof open>["calls"], path: string) =>
  calls("POST").filter(([url]) => url === `/api${path}`);

test("says which columns are needed before anything is uploaded", async () => {
  open("/hr/candidates/sheet", routes());
  expect(await screen.findByText("Department")).toBeInTheDocument();
  expect(screen.getByText(/We do not keep the file/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Download a sample sheet" })).toBeInTheDocument();
});

test.each([
  ["list.pdf", "x", /Choose an Excel/],
  ["list.csv", "", /empty/],
])("refuses %s before sending it", async (name, body, message) => {
  const { calls } = open("/hr/candidates/sheet", routes());
  const input = await screen.findByLabelText("Choose an Excel or CSV file");
  fireEvent.change(input, { target: { files: [file(name, body)] } });
  expect(await screen.findByRole("alert")).toHaveTextContent(message);
  expect(sent(calls, `${BASE}/read`)).toHaveLength(0);
});

test("shows the reason when a file cannot be used or holds nobody", async () => {
  await upload({ [`POST ${BASE}/read`]: () => reply("It has a password.", 422) });
  expect(await screen.findByRole("alert")).toHaveTextContent("It has a password.");
});

test("an empty list is not a next step", async () => {
  await upload({ [`POST ${BASE}/read`]: { ...sheet, rows: [] } });
  expect(await screen.findByRole("alert")).toHaveTextContent("no candidates");
});

test("only the selected people are sent on, however the status is written", async () => {
  const { calls } = await toList();
  const body = JSON.parse(sent(calls, `${BASE}/check`)[0]![1].body as string);
  expect(body.people.map((p: { row: number }) => p.row)).toEqual([2, 4, 5]);
  expect(JSON.stringify(body)).not.toContain("aman");
});

test("nobody is chosen until HR says what means selected", async () => {
  const { user } = await upload();
  await user.click(await screen.findByRole("checkbox", { name: /Selected/ }));
  expect(screen.getByRole("button", { name: "Choose who was selected" })).toBeDisabled();
  expect(screen.getByText(/1 row is empty here/)).toBeInTheDocument();
  await user.selectOptions(screen.getByLabelText(/Which column shows it/), "everyone");
  expect(screen.getByRole("button", { name: "Check 5 selected candidates" })).toBeEnabled();
});

test("the same column cannot be used twice", async () => {
  const { user } = await upload();
  await user.selectOptions(await screen.findByLabelText(/^Role/), "1");
  expect(screen.getByRole("alert")).toHaveTextContent("chosen twice");
  expect(screen.getByRole("button", { name: /Check 3/ })).toBeDisabled();
});

test("a column with too many values is not a status", async () => {
  const rows = Array.from({ length: 40 }, (_, n) => ({
    row: n + 2,
    cells: [`P ${n}`, `p${n}@example.com`, "", "", `note ${n}`],
  }));
  await upload({ [`POST ${BASE}/read`]: { ...sheet, rows } });
  expect(await screen.findByRole("alert")).toHaveTextContent("40 different values");
});

test("nobody can be added while one person needs help", async () => {
  await toList();
  const rows = screen.getAllByRole("row").slice(1);
  // Those who need help come first.
  expect(rows.map((r) => within(r).getByRole("rowheader").textContent)).toEqual([
    expect.stringContaining("Karan Rao"),
    expect.stringContaining("Simran Kaur"),
    expect.stringContaining("Riya Sharma"),
  ]);
  expect(screen.getAllByText("There is no template for “Chef”.")).toHaveLength(2);
  expect(screen.getByRole("button", { name: "Add 3 candidates" })).toBeDisabled();
  expect(await screen.findByText(/For security reasons, up to 30 emails/)).toBeInTheDocument();
});

test("one choice can be used for everyone with the same role, then all are added", async () => {
  const { user, calls } = await toList({
    [`POST ${BASE}/add`]: { id: "i1", status: "added" },
    [`GET ${BASE}/waiting-emails`]: waiting(["riya@example.com", "someone@example.com"]),
    "POST /hr/joiners/riya@example.com/invite-email": { status: "sent", message: "On its way." },
  });
  await user.selectOptions(screen.getByLabelText("Template for Karan Rao"), "analyst");
  await user.click(screen.getByRole("button", { name: "Leave out Riya Sharma" }));
  await user.click(screen.getByRole("button", { name: "Put back Riya Sharma" }));
  await user.click(screen.getByRole("button", { name: /Use this template for 1 more with “Chef”/ }));
  expect(screen.getByLabelText("Template for Simran Kaur")).toHaveValue("analyst");
  await user.selectOptions(screen.getByLabelText("Manager for Simran Kaur"), "m3");
  fireEvent.change(screen.getByLabelText("Joining date for Riya Sharma"), {
    target: { value: firstDay() },
  });
  await user.click(screen.getByRole("button", { name: "Add 3 candidates" }));

  expect(await screen.findByText("3 candidates were added", { selector: "h2" })).toBeInTheDocument();
  const { people } = JSON.parse(sent(calls, `${BASE}/add`)[0]![1].body as string);
  const find = (email: string) => people.find((p: { email: string }) => p.email === email);
  expect(find("riya@example.com").joining_date).toBe(firstDay());
  expect(find("simran@example.com")).toMatchObject({ template_key: "analyst", manager_id: "m3" });
  // Only the people just added get an email, not others who still wait for one.
  expect(await screen.findByText(/1 welcome email sent/)).toBeInTheDocument();
  expect(calls("POST").filter(([url]) => url.includes("invite-email"))).toHaveLength(1);
});

test("HR can leave people out and put them back", async () => {
  const { user } = await toList();
  await user.click(screen.getByRole("button", { name: "Leave out Karan Rao" }));
  await user.click(screen.getByRole("button", { name: "Leave out Simran Kaur" }));
  expect(screen.getByRole("button", { name: "Add 1 candidate" })).toBeEnabled();
  await user.click(screen.getByRole("button", { name: "Put back Karan Rao" }));
  expect(screen.getByRole("button", { name: "Add 2 candidates" })).toBeDisabled();
});

test("a refused list stays on screen and is checked again", async () => {
  const { user, calls } = await toList({
    [`POST ${BASE}/check`]: { people: [checked[0]], most_at_once: 100 },
    [`POST ${BASE}/add`]: () => reply("Nobody was added. Riya Sharma: already exists.", 422),
  });
  await user.click(screen.getByRole("button", { name: "Add 1 candidate" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Nobody was added");
  await waitFor(() => expect(sent(calls, `${BASE}/check`)).toHaveLength(2));
  expect(screen.getByLabelText("Template for Riya Sharma")).toBeInTheDocument();
});

test("people already in the system are skipped", async () => {
  await toList({
    [`POST ${BASE}/check`]: {
      people: checked.map((p) => ({ ...p, already_added: true })),
      most_at_once: 100,
    },
  }).catch(() => undefined);
  expect(await screen.findByText(/already in the system, so there is nobody/)).toBeInTheDocument();
});

test("a list over the limit can be cut in one click", async () => {
  const people = Array.from({ length: 23 }, (_, n) => person(n + 2));
  const { user } = await toList({ [`POST ${BASE}/check`]: { people, most_at_once: 20 } });
  expect(screen.getByRole("button", { name: "Add 23 candidates" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Leave out the last 3 for now" }));
  expect(screen.getByRole("button", { name: "Add 20 candidates" })).toBeEnabled();
});

test("sending stops at the hourly limit and says so", async () => {
  let asked = 0;
  const { user } = open("/hr/candidates", {
    ...routes(),
    "GET /hr/joiners?limit=20&offset=0": [],
    [`GET ${BASE}/waiting-emails`]: waiting(["a", "b", "c"]),
    "POST /hr/joiners/a/invite-email": () => {
      asked += 1;
      return reply({ status: "sent", message: "" });
    },
    "POST /hr/joiners/b/invite-email": () => {
      asked += 1;
      return reply("Too many attempts.", 429);
    },
  });
  await user.click(await screen.findByRole("button", { name: "Send 3 welcome emails" }));
  expect(await screen.findByText(/1 welcome email sent. The limit for this hour/)).toBeInTheDocument();
  expect(asked).toBe(2);
});

// The rules on their own

const row = (n: number, changes: Partial<CheckedPerson> = {}) =>
  merge([], [person(n, changes)], today())[0]!;

test("says what each person still needs", () => {
  const need = (r: ReturnType<typeof row>, all = [r]) => needOf(r, all, options)?.text;
  expect(need(row(2))).toBeUndefined();
  expect(need(row(2, { problem: "The email is missing." }))).toMatch(/Correct your sheet/);
  expect(need(row(2, { template_key: "gone" }))).toMatch(/no template/);
  expect(need(row(2, { manager_id: "gone" }))).toBe("Choose a manager.");
  const finance = { department: "Finance", department_id: "d3", manager_id: null };
  expect(need(row(2, finance))).toMatch(/Finance has no manager/);
  const space = { department: "Space", department_id: null, manager_id: null };
  expect(need(row(2, { ...space, department_match: "none" }))).toMatch(/no department “Space”/);
  expect(need({ ...row(2), joining_date: "" })).toMatch(/date/);
  expect(need({ ...row(2), joining_date: "2999-01-01" })).toMatch(/date/);
});

test("the same email twice stops both until one is left out", () => {
  const [a, b] = [row(2, { email: "x@example.com" }), row(3, { email: "x@example.com" })];
  expect(needOf(a, [a, b], options)?.text).toMatch(/Row 3 has the same email/);
  expect(needOf(b, [a, b], options)?.text).toMatch(/Row 2 has the same email/);
  expect(needOf(a, [a, { ...b, out: true }], options)).toBeUndefined();
});

test("checking again keeps HR's choices and fills only what was empty", () => {
  const before = [{ ...row(2), manager_id: "m2", out: true, joining_date: "2026-01-05" }, row(3, none)];
  const after = merge(before, [person(2), person(3)], today());
  expect(after[0]).toMatchObject({ manager_id: "m2", out: true, joining_date: "2026-01-05" });
  expect(after[1]!.template_key).toBe("sde_2");
});

test("first and last names are joined and missing columns stay empty", () => {
  const columns = { name: "0", last_name: "2", email: "1", role: "", department: "" };
  expect(selectedPeople(sheet, columns, "4", ["rejected"])).toEqual([
    { row: 3, full_name: "Aman Jain SDE 2", email: "aman@example.com", role: "", department: "" },
  ]);
  expect(valuesOf(sheet, "4").map((v) => [v.key, v.count])).toEqual([
    ["selected", 3],
    ["rejected", 1],
    ["", 1],
  ]);
});

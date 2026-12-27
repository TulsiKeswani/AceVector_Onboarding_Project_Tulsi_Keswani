import { act, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";

import type { Me } from "../api/types";
import { open, reply } from "./open";

const signedOut = { "GET /auth/me": () => reply("Please sign in.", 401) };
const person: Me = {
  id: "u1",
  full_name: "Divya Rao",
  role: "employee",
  designation: "People Partner",
  has_onboarding: false,
  is_buddy: true,
  demo_controls: false,
  is_sample: false,
};

const samples = [
  { key: "joiner", title: "New joiner", about: "See a plan.", full_name: "Sneha Iyer" },
  { key: "hr", title: "HR team", about: "See the company.", full_name: "Meera Nair" },
  { key: "buddy", title: "Buddy", about: "Answer questions.", full_name: "Divya Rao" },
];

test.each([
  ["Visit HR Dashboard", "HR Dashboard", ["Meera Nair"]],
  ["Visit Hiring Manager Dashboard", "Hiring Manager Dashboard", []],
  ["Visit Employee Dashboard", "Employee Dashboard", ["Sneha Iyer", "Divya Rao"]],
])("%s leads to sign-in with the right sample accounts", async (link, title, people) => {
  const { user } = open("/", { ...signedOut, "GET /auth/samples": samples });
  await user.click(screen.getAllByRole("link", { name: new RegExp(link) })[0]!);
  expect(screen.getByRole("heading", { level: 1, name: title })).toBeVisible();
  await waitFor(() => expect(screen.queryByText(/Getting the sample accounts/)).toBeNull());
  expect(screen.queryAllByRole("button", { name: /Continue as/ }).map((b) => b.textContent)).toEqual(
    people.map((name) => expect.stringContaining(name)),
  );
});

test("a first-time visitor opens a role in one click and sees which dashboard it is", async () => {
  const { user, calls } = open("/sign-in/employee", {
    ...signedOut,
    "GET /auth/samples": samples,
    "POST /auth/sample": person,
    "GET /mentoring": { joiners: [], slots: [] },
  });
  await user.click(await screen.findByRole("button", { name: /Continue as Divya Rao/ }));
  expect(await screen.findByText("Buddy dashboard")).toBeVisible();
  expect(document.title).toBe("Buddy dashboard | AceVector Onboarding");
  expect(JSON.parse(calls("POST")[0]![1].body as string)).toEqual({ key: "buddy" });
});

test("only the normal sign-in is shown when there are no sample accounts", async () => {
  open("/sign-in", { ...signedOut, "GET /auth/samples": [] });
  await waitFor(() => expect(screen.queryByText(/Getting the sample/)).toBeNull());
  expect(screen.getByLabelText("Work email")).toBeVisible();
  expect(screen.queryByText(/Use a sample account/)).toBeNull();
});

test.each([
  ["hr", false, "HR dashboard"],
  ["manager", false, "Hiring manager dashboard"],
  ["employee", true, "New joiner dashboard"],
] as const)("the header names the dashboard for %s", async (role, has_onboarding, name) => {
  open("/", { "GET /auth/me": { ...person, role, has_onboarding } });
  await waitFor(() => expect(screen.getByText(name)).toBeVisible());
});

test("the HR sign-in page explains the dashboard in order, and the other pages do not", async () => {
  const { user } = open("/sign-in/hr", { ...signedOut, "GET /auth/samples": samples });
  const guide = screen.getByRole("region", { name: "How to use the HR dashboard" });
  expect(within(guide).getAllByRole("listitem")).toHaveLength(8);
  const add = within(guide).getByRole("button", { name: /Add a candidate/ });
  // Only headings show until someone points at a step, or reaches it with the keyboard.
  expect(screen.queryByRole("tooltip")).toBeNull();
  await user.hover(add);
  expect(screen.getByRole("tooltip")).toHaveTextContent("90-day plan is ready");
  await user.unhover(add);
  expect(screen.queryByRole("tooltip")).toBeNull();
  act(() => add.focus());
  expect(add).toHaveAccessibleDescription(/90-day plan is ready/);
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("tooltip")).toBeNull();
  await user.click(screen.getByRole("link", { name: "Hiring Manager" }));
  expect(screen.queryByText("How to use the HR dashboard")).toBeNull();
});

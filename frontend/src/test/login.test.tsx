import { screen, waitFor } from "@testing-library/react";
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
};

test("a first-time visitor opens a role in one click and sees which dashboard it is", async () => {
  const { user, calls } = open("/", {
    ...signedOut,
    "GET /auth/samples": [
      { key: "buddy", title: "Buddy", about: "Answer questions.", full_name: "Divya Rao" },
    ],
    "POST /auth/sample": person,
    "GET /mentoring": { joiners: [], slots: [] },
  });
  await user.click(await screen.findByRole("button", { name: /Buddy.*as Divya Rao/ }));
  expect(await screen.findByText("Buddy dashboard")).toBeVisible();
  expect(document.title).toBe("Buddy dashboard | AceVector Onboarding");
  expect(JSON.parse(calls("POST")[0]![1].body as string)).toEqual({ key: "buddy" });
});

test("only the normal sign-in is shown when there are no sample accounts", async () => {
  open("/", { ...signedOut, "GET /auth/samples": [] });
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeVisible();
  expect(screen.queryByText(/Try it with sample data/)).toBeNull();
});

test.each([
  ["hr", false, "HR dashboard"],
  ["manager", false, "Hiring manager dashboard"],
  ["employee", true, "New joiner dashboard"],
] as const)("the header names the dashboard for %s", async (role, has_onboarding, name) => {
  open("/", { "GET /auth/me": { ...person, role, has_onboarding } });
  await waitFor(() => expect(screen.getByText(name)).toBeVisible());
});

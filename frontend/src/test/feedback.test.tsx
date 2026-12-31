import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";

import type { FeedbackInsights, Me } from "../api/types";
import { open } from "./open";

const me = (role: "hr" | "manager"): Me => ({
  id: "u1",
  full_name: "Meera Nair",
  role,
  designation: "HR",
  has_onboarding: false,
  is_buddy: false,
  demo_controls: false,
  is_sample: false,
});

const insights: FeedbackInsights = {
  joiners: 5,
  responses: 4,
  min_responses: 3,
  average: 3.5,
  reasons: [
    { theme: "access_delay", named: true, shared: 0, joiners: 2 },
    { theme: "unclear_expectations", named: false, shared: 1, joiners: 0 },
  ],
  comments: ["Training was useful.", "I waited for access."],
};

const show = (side: "hr" | "manager", data: FeedbackInsights) =>
  open(`/${side}/feedback`, { "GET /auth/me": me(side), [`GET /${side}/feedback-insights`]: data });

test("HR sees each problem, why we say so, what to do now and how to avoid it", async () => {
  show("hr", insights);
  expect(await screen.findByText("3.5")).toBeVisible();
  expect(screen.getByText("4 of 5 joiners have sent a check-in")).toBeVisible();
  const problem = within(screen.getByRole("heading", { name: "Waiting for access or equipment" }).closest("li")!);
  expect(problem.getByText("Several joiners chose this in a check-in")).toBeVisible();
  expect(problem.getByText("2 of 5 joiners are waiting on IT support")).toBeVisible();
  expect(problem.getByRole("link")).toHaveAttribute("href", "/hr/steps?due=overdue&owner=it");
  expect(problem.getByText("Have accounts and equipment ready before the first day.")).toBeVisible();
  expect(screen.getByText("1 joiner shared this with you in a check-in")).toBeVisible();
  expect(screen.getByText("“I waited for access.”")).toBeVisible();
});

test("a manager gets their own next steps, and no unnamed comments", async () => {
  const late = { theme: "unclear_expectations" as const, named: false, shared: 0, joiners: 1 };
  const reasons = [insights.reasons[0]!, late];
  show("manager", { ...insights, reasons, joiners: 2, responses: 1, average: null, comments: null });
  expect(await screen.findByText(/nobody can be singled out/)).toBeVisible();
  expect(screen.getByText("1 of 2 joiners has sent a check-in")).toBeVisible();
  expect(screen.getByText(/Remind HR about the late step/)).toBeVisible();
  expect(screen.getByText("1 of 2 joiners has had no feedback from you")).toBeVisible();
  expect(screen.getByText(/go to HR only/)).toBeVisible();
  expect(screen.queryByRole("heading", { name: /without their names/ })).toBeNull();
});

test("a page without problems or comments still explains itself", async () => {
  show("hr", { ...insights, reasons: [], comments: [] });
  expect(await screen.findByText("No common problem stands out right now.")).toBeVisible();
  expect(screen.getByText(/once at least 3 people have written one/)).toBeVisible();
});

import { act, fireEvent, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { open } from "./open";

const neverAnswers = { "GET /auth/me": () => new Promise<Response>(() => undefined) };

afterEach(() => vi.useRealTimers());

test("the landing page shows at once, even while the API is still waking up", () => {
  open("/", neverAnswers);
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("The first 90 days");
  expect(screen.getAllByText("Sample preview").length).toBeGreaterThan(0);
});

test("the role tabs switch by mouse and by keyboard", async () => {
  const { user } = open("/", neverAnswers);
  await user.click(screen.getByRole("tab", { name: "Hiring Manager" }));
  expect(screen.getByRole("tabpanel", { name: "Hiring Manager" })).toHaveTextContent("Ria Verma");
  await user.keyboard("{ArrowRight}");
  expect(screen.getByRole("tab", { name: "Employee" })).toHaveFocus();
  expect(screen.getByRole("tabpanel", { name: "Employee" })).toBeVisible();
});

test("the walkthrough plays every day in 60 seconds, then stops", () => {
  Element.prototype.scrollIntoView = vi.fn();
  vi.useFakeTimers();
  open("/", neverAnswers);
  fireEvent.click(screen.getByRole("button", { name: /60-second walkthrough/ }));
  const now = () => document.querySelector('[aria-current="step"]')?.textContent;
  for (const day of ["Day 0", "Day 1", "Day 7", "Day 15", "Day 30", "Day 90"]) {
    expect(now()).toContain(day);
    act(() => vi.advanceTimersByTime(10_000));
  }
  expect(screen.getByRole("button", { name: "Play again" })).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: /Day 7/ }));
  act(() => vi.advanceTimersByTime(30_000));
  expect(now()).toContain("Day 7");
});

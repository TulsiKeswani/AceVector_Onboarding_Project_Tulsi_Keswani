import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { expect, test } from "vitest";

import type { PersonProgress } from "../api/types";
import { PeopleProgress } from "../features/hr/PeopleProgress";

const person = (name: string, score: number | null, more: Partial<PersonProgress> = {}) => ({
  assignment_id: name,
  full_name: name,
  photo_id: null,
  role: "Software Engineer",
  current_day: 30,
  joining_date: "2026-01-12",
  steps: 9,
  done: 6,
  due: 0,
  late: 0,
  score,
  ...more,
});

const show = (people: PersonProgress[]) =>
  render(
    <MemoryRouter>
      <PeopleProgress people={people} />
    </MemoryRouter>,
  );

test("a role shows who needs most help and who does best, and links to the rest", () => {
  show([
    person("Asha", 20, { due: 3, late: 2 }),
    person("Bina", 40),
    person("Chirag", 60),
    person("Dev", 90),
    person("Esha", null, { current_day: 2 }),
  ]);
  const names = screen.getAllByRole("listitem").map((li) => li.textContent);
  expect(names.filter((n) => /Asha|Bina|Dev/.test(n!))).toHaveLength(3);
  expect(screen.queryByText("Chirag")).toBeNull();
  expect(screen.getByRole("link", { name: "View all 5" })).toHaveAttribute(
    "href",
    "/hr/candidates/progress?list=team&only=Software%20Engineer",
  );
  expect(screen.getByText("3 due")).toHaveClass("text-bad");
});

test("people who have just started or not joined yet have no score", () => {
  show([
    person("Asha", null, { current_day: 2 }),
    person("Bina", null, { current_day: -3, role: "Designer", steps: 0, done: 0 }),
  ]);
  expect(screen.getByText("Just started")).toBeVisible();
  expect(screen.getByText("Not started")).toBeVisible();
  expect(screen.queryByText("/100")).toBeNull();
  expect(within(screen.getByRole("link", { name: /Bina/ })).getByText(/Joins 12 Jan/)).toBeVisible();
});

test("a photo is shown, and HR can read how the score is worked out", async () => {
  const { container } = show([person("Asha", 80, { photo_id: "ph1" })]);
  expect(container.querySelector("img")?.getAttribute("src")).toMatch(/\/hr\/photos\/ph1$/);
  await userEvent.click(screen.getByText("How is the score worked out?"));
  expect(screen.getByText(/A step finished late counts for half/)).toBeVisible();
});

import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";

import type { CompanyDocument, HrCompanyDocuments, Me } from "../api/types";
import { open, reply } from "./open";

const me = (role: Me["role"]): Me => ({
  id: "p1",
  full_name: role === "hr" ? "Meera Nair" : "Sneha Iyer",
  role,
  designation: "Lead",
  has_onboarding: role === "employee",
  is_buddy: false,
  demo_controls: false,
  is_sample: false,
});

const posh = {
  id: "d1",
  title: "POSH policy",
  url: null,
  file_name: "POSH.pdf",
  size_bytes: 2048,
  changed_at: "2026-01-20T10:00:00Z",
  step_title: "POSH & PII Training",
};
const listed = (more: Partial<HrCompanyDocuments> = {}): HrCompanyDocuments => ({
  documents: [{ ...posh, changed_by: "Meera Nair" }],
  steps: [{ key: "posh_pii_training", title: "POSH & PII Training" }],
  can_add_files: true,
  ...more,
});
const HOME = "/hr/company-documents";

async function openAsHr(routes: Parameters<typeof open>[1]) {
  const page = open("/hr/templates", {
    "GET /auth/me": me("hr"),
    "GET /hr/templates": [],
    [`GET ${HOME}`]: listed(),
    ...routes,
  });
  await page.user.click(await screen.findByRole("button", { name: "Company documents" }));
  const panel = within(screen.getByRole("dialog"));
  await panel.findByText(/Every joiner|Add a document here once/);
  return { ...page, panel };
}
const sent = (call: unknown[]) => JSON.parse((call[1] as RequestInit).body as string);

test("HR adds a link once for every role", async () => {
  const { user, calls, panel } = await openAsHr({
    [`GET ${HOME}`]: listed({ documents: [] }),
    [`POST ${HOME}/link`]: { id: "d2", status: "added" },
  });
  expect(await panel.findByText("No documents yet. Start with your policies.")).toBeVisible();
  await user.click(panel.getByRole("button", { name: "Add a document" }));
  // Nothing can be sent without a name.
  expect(panel.queryByLabelText(/^Choose a file/)).not.toBeInTheDocument();
  await user.type(panel.getByLabelText("Name"), "Code of Conduct");
  await user.selectOptions(panel.getByLabelText(/^Show it on a step/), "posh_pii_training");
  await user.type(panel.getByLabelText("Link for Code of Conduct"), "https://example.com/code");
  await user.click(panel.getByRole("button", { name: "Save link" }));
  expect(await screen.findByText("“Code of Conduct” added for every role")).toBeInTheDocument();
  expect(sent(calls("POST")[0]!)).toEqual({
    title: "Code of Conduct",
    step_key: "posh_pii_training",
    url: "https://example.com/code",
  });
  expect(panel.queryByLabelText("Name")).not.toBeInTheDocument();
});

test("HR adds a file under the name they gave it", async () => {
  const { user, calls, panel } = await openAsHr({
    [`POST ${HOME}/file?step_key=posh_pii_training`]: { id: "d2", status: "added" },
  });
  await user.click(await panel.findByRole("button", { name: "Add a document" }));
  await user.type(panel.getByLabelText("Name"), "Leave policy");
  await user.selectOptions(panel.getByLabelText(/^Show it on a step/), "posh_pii_training");
  const file = new File(["%PDF-1.7"], "final v2.pdf", { type: "application/pdf" });
  await user.upload(panel.getByLabelText("Choose a file for Leave policy"), file);
  expect(await screen.findByText("“Leave policy” added for every role")).toBeInTheDocument();
  const headers = calls("POST")[0]![1].headers as Record<string, string>;
  expect(headers["X-Document-Name"]).toBe("Leave%20policy");
});

test("HR replaces a document and is asked before removing one", async () => {
  const { user, calls, panel } = await openAsHr({
    [`POST ${HOME}/d1/file`]: { id: "d1", status: "replaced" },
    [`DELETE ${HOME}/d1`]: { id: "d1", status: "removed" },
  });
  expect(await panel.findByText("On POSH & PII Training")).toBeVisible();
  await user.click(panel.getByRole("button", { name: "Replace POSH policy" }));
  const file = new File(["%PDF-1.7"], "new.pdf", { type: "application/pdf" });
  await user.upload(panel.getByLabelText("Choose a file for POSH policy"), file);
  expect(await screen.findByText("“POSH policy” replaced for every role")).toBeInTheDocument();
  await user.click(await panel.findByRole("button", { name: "Remove POSH policy" }));
  expect(calls("DELETE")).toHaveLength(0);
  await user.click(panel.getByRole("button", { name: "Yes, remove it" }));
  await waitFor(() => expect(calls("DELETE")).toHaveLength(1));
});

test("HR sees why a document was refused and keeps what they typed", async () => {
  const { user, panel } = await openAsHr({
    [`GET ${HOME}`]: listed({ can_add_files: false }),
    [`POST ${HOME}/link`]: () => reply("There is already a document called “POSH policy”.", 409),
  });
  await user.click(await panel.findByRole("button", { name: "Add a document" }));
  await user.type(panel.getByLabelText("Name"), "POSH policy");
  // Without file storage, only links can be added.
  expect(panel.queryByLabelText(/^Choose a file/)).not.toBeInTheDocument();
  await user.type(panel.getByLabelText("Link for POSH policy"), "https://example.com/posh");
  await user.click(panel.getByRole("button", { name: "Save link" }));
  expect(await screen.findByText(/There is already a document/)).toBeInTheDocument();
  expect(panel.getByLabelText("Name")).toHaveValue("POSH policy");
});

const asJoiner = (documents: CompanyDocument[]) => ({
  "GET /auth/me": me("employee"),
  "GET /me/shared": [],
  "GET /me/new": [],
  "GET /me/resources?limit=20&offset=0": [],
  "GET /company-documents": documents,
});

test("a joiner finds company documents under Resources", async () => {
  open("/documents", asJoiner([{ ...posh, task_id: null }]));
  expect(await screen.findByRole("heading", { name: "Company documents" })).toBeVisible();
  expect(await screen.findByRole("button", { name: "POSH policy" })).toBeVisible();
  expect(screen.getByText(/^For POSH & PII Training · Updated/)).toBeVisible();
});

test("a joiner sees no empty box when there are none", async () => {
  open("/documents", asJoiner([]));
  expect(await screen.findByRole("heading", { name: "Given to you" })).toBeVisible();
  await waitFor(() =>
    expect(screen.queryByRole("heading", { name: "Company documents" })).not.toBeInTheDocument(),
  );
});

import { Download, LoaderCircle, Upload } from "lucide-react";
import { useState } from "react";

import { api } from "../../../api/client";
import { useHrOptions, useWaitingEmails } from "../../../api/hooks";
import type { Sheet } from "../../../api/types";
import { Button, Card } from "../../../components/ui";
import { sampleSheet } from "./columns";

const ENDINGS = [".xlsx", ".csv"];
const MAX_BYTES = 2 * 1024 * 1024;

export const readSheet = (file: File, sheet?: string) =>
  api.upload<Sheet>(
    `/hr/candidate-sheets/read${sheet ? `?${new URLSearchParams({ sheet })}` : ""}`,
    crypto.randomUUID(),
    file,
  );

function refuse(file: File): string | undefined {
  if (!ENDINGS.some((ending) => file.name.toLowerCase().endsWith(ending)))
    return "Choose an Excel (.xlsx) or CSV file. In Google Sheets, use File, then Download.";
  if (file.size === 0) return "This file is empty.";
  if (file.size > MAX_BYTES) return "Sheets can be up to 2 MB. Keep only the candidate list.";
}

const needed = [
  ["Name and email", "for every candidate"],
  ["Status", "for example Selected or Rejected"],
  ["Role", "to choose their 90-day plan"],
  ["Department", "to choose their manager"],
];

export function UploadSheet({ onRead }: { onRead: (sheet: Sheet, file: File) => void }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();
  const options = useHrOptions().data;
  const perHour = useWaitingEmails().data?.emails_per_hour;
  const send = async (file: File) => {
    const refused = refuse(file);
    setProblem(refused);
    if (refused) return;
    setBusy(true);
    try {
      const sheet = await readSheet(file);
      if (sheet.rows.length === 0) setProblem("We found no candidates in this file.");
      else onRead(sheet, file);
    } catch (error) {
      setProblem((error as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const download = () => {
    const text = sampleSheet(
      options?.templates[0]?.designation ?? "",
      options?.departments.find((d) => options.managers.some((m) => m.department_id === d.id))
        ?.name ?? "",
    );
    const address = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
    const link = document.createElement("a");
    link.href = address;
    link.download = "sample-candidates.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(address), 10_000);
  };
  return (
    <Card title="Upload your sheet" className="max-w-2xl">
      <p>Your sheet should have these columns. Their names can be different.</p>
      <ul className="my-4 list-disc space-y-1 pl-5">
        {needed.map(([name, why]) => (
          <li key={name}>
            <span className="font-medium">{name}</span>, {why}
          </li>
        ))}
      </ul>
      <label
        className={`flex cursor-pointer items-center justify-center gap-2 rounded-lg border-2 border-dashed border-line px-4 py-8 font-semibold text-brand hover:border-brand has-focus-visible:outline-2 has-focus-visible:outline-brand ${busy ? "pointer-events-none opacity-60" : ""}`}
      >
        {busy ? (
          <LoaderCircle size={18} aria-hidden className="animate-spin" />
        ) : (
          <Upload size={18} aria-hidden />
        )}
        {busy ? "Reading your sheet" : "Choose an Excel or CSV file"}
        <input
          type="file"
          className="sr-only"
          accept={ENDINGS.join(",")}
          disabled={busy}
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = ""; // The same file can be chosen again.
            if (file) void send(file);
          }}
        />
      </label>
      {problem && (
        <p role="alert" className="mt-2 text-sm text-bad">
          {problem}
        </p>
      )}
      <p className="mt-3 text-sm text-muted">
        We do not keep the file. Nobody is added until you have checked the list.
      </p>
      {perHour && (
        <p className="mt-1 text-sm text-muted">
          For security reasons, up to {perHour} welcome emails can be sent in an hour. The rest wait
          and can be sent later.
        </p>
      )}
      <Button look="quiet" className="mt-2 -ml-4" onClick={download}>
        <Download size={16} aria-hidden /> Download a sample sheet
      </Button>
    </Card>
  );
}

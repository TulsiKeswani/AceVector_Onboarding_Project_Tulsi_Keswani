import { useQueryClient } from "@tanstack/react-query";
import { Check, LoaderCircle, Lock, Upload } from "lucide-react";
import { useRef, useState } from "react";

import { api } from "../../api/client";
import type { Task } from "../../api/types";
import { useToast } from "../../components/Toast";
import { Section } from "../../components/ui";
import { SentFiles } from "../sharing/SentFiles";
import { ENDINGS, problemWith } from "../sharing/files";

/** Papers this step still needs, by name. */
export const missingPapers = (task: Task) =>
  task.documents_needed.filter((name) => !task.documents.some((file) => file.name === name));

function PickFile({ taskId, name, again }: { taskId: string; name: string | null; again: boolean }) {
  const queries = useQueryClient();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();
  // The same file keeps its key when it is sent again, so it is never saved twice.
  const last = useRef<{ file: string; key: string }>(null);
  const send = async (file: File) => {
    const refused = problemWith(file, "Take a smaller photo or scan.");
    setProblem(refused);
    if (refused) return;
    const id = `${file.name}:${file.size}:${file.lastModified}`;
    if (last.current?.file !== id) last.current = { file: id, key: crypto.randomUUID() };
    setBusy(true);
    try {
      await api.upload(`/me/tasks/${taskId}/files`, last.current.key, file, name ?? "");
      last.current = null;
      toast("Uploaded");
      await queries.invalidateQueries({ queryKey: ["/me/journey"] });
    } catch (error) {
      setProblem((error as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div>
      <label
        className={`inline-flex min-h-10 cursor-pointer items-center gap-2 rounded-button border border-line bg-white px-4 text-sm font-semibold hover:bg-canvas has-focus-visible:outline-2 has-focus-visible:outline-brand ${busy ? "pointer-events-none opacity-60" : ""}`}
      >
        {busy ? (
          <LoaderCircle size={16} aria-hidden className="animate-spin" />
        ) : (
          <Upload size={16} aria-hidden />
        )}
        {busy ? "Uploading" : again ? "Add another page" : "Choose file"}
        <input
          type="file"
          className="sr-only"
          accept={ENDINGS.join(",")}
          disabled={busy}
          aria-label={name ? `Choose a file for ${name}` : "Choose a file of your work"}
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (file) void send(file);
          }}
        />
      </label>
      {problem && (
        <p role="alert" className="mt-1 text-sm text-bad">
          {problem}
        </p>
      )}
    </div>
  );
}

/** What the joiner has to upload for this step, or may add to it. */
export function Uploads({ task, sample }: { task: Task; sample: boolean }) {
  const { documents_needed: needed, documents: files, can_add_files: open } = task;
  if (!open && files.length === 0) {
    return needed.length === 0 || task.status === "completed" ? null : (
      <Section title="Documents you need to send">
        <p>{needed.join(", ")}</p>
        <p className="mt-1 text-sm text-muted">
          Files cannot be uploaded here right now. Ask HR how to send them.
        </p>
      </Section>
    );
  }
  if (needed.length === 0) {
    return (
      <Section title={open ? "Your files (optional)" : "Your files"}>
        <SentFiles items={files} canRemove={open} />
        {open && (
          <div className="mt-2">
            <PickFile taskId={task.id} name={null} again={files.length > 0} />
          </div>
        )}
      </Section>
    );
  }
  const checker = task.contacts.some((c) => c.relation === "hr") ? "HR" : "your manager";
  return (
    <Section title={open ? "Documents you need to send" : "Documents you sent"}>
      <p className="mb-3 flex items-start gap-2 text-sm text-muted">
        <Lock size={16} aria-hidden className="mt-0.5 shrink-0" />
        {sample
          ? "This is a shared sample account that anyone can open. Do not upload real documents here."
          : `Only you and ${checker} can open these. A PDF or a clear photo is fine, up to 10 MB each.`}
      </p>
      <ul className="divide-y divide-line rounded-lg border border-line">
        {needed.map((name) => {
          const own = files.filter((file) => file.name === name);
          return (
            <li key={name} className="flex flex-wrap items-start justify-between gap-3 p-3">
              <div className="min-w-0 flex-1 basis-52">
                <p className="flex items-center gap-2 font-semibold">
                  {own.length > 0 && <Check size={16} strokeWidth={3} aria-hidden className="text-good" />}
                  {name}
                </p>
                {own.length > 0 ? (
                  <SentFiles items={own} canRemove={open} />
                ) : (
                  <p className="text-sm text-muted">Not uploaded yet</p>
                )}
              </div>
              {open && <PickFile taskId={task.id} name={name} again={own.length > 0} />}
            </li>
          );
        })}
      </ul>
    </Section>
  );
}

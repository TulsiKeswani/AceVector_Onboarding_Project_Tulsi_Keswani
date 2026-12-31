import { useQueryClient } from "@tanstack/react-query";
import { Check, Lock } from "lucide-react";

import { useJourney } from "../../api/hooks";
import type { Task } from "../../api/types";
import { useToast } from "../../components/Toast";
import { Section } from "../../components/ui";
import { PickFile } from "../sharing/PickFile";
import { SentFiles } from "../sharing/SentFiles";
import { PapersNotice } from "./PapersNotice";

/** Papers this step still needs, by name. */
export const missingPapers = (task: Task) =>
  task.documents_needed.filter((name) => !task.documents.some((file) => file.name === name && !file.deleted_at));

function AddPaper({ taskId, name, again }: { taskId: string; name: string | null; again: boolean }) {
  const queries = useQueryClient();
  const toast = useToast();
  return (
    <PickFile
      path={`/me/tasks/${taskId}/files`}
      paper={name ?? undefined}
      label={again ? "Add another page" : "Choose file"}
      about={name ? `Choose a file for ${name}` : "Choose a file of your work"}
      tooBig="Take a smaller photo or scan."
      onSent={() => {
        toast("Uploaded");
        return queries.invalidateQueries({ queryKey: ["/me/journey"] });
      }}
    />
  );
}

/** What the joiner has to upload for this step, or may add to it. */
export function Uploads({ task, sample }: { task: Task; sample: boolean }) {
  const notice = useJourney().data?.papers;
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
            <AddPaper taskId={task.id} name={null} again={files.length > 0} />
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
      {open && !sample && (
        <p className="mb-3 text-sm text-muted">Any ID works. For Aadhaar, upload the masked version.</p>
      )}
      {open && notice && !notice.read && (
        <div className="mb-3">
          <PapersNotice keepDays={notice.keep_days} checker={checker} />
        </div>
      )}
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
              {open && notice?.read && <AddPaper taskId={task.id} name={name} again={own.length > 0} />}
            </li>
          );
        })}
      </ul>
    </Section>
  );
}

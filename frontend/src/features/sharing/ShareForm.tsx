import { useQueryClient } from "@tanstack/react-query";
import { Plus, Upload, X } from "lucide-react";
import { useState } from "react";

import { api } from "../../api/client";
import { fileSize } from "../../components/format";
import { useToast } from "../../components/Toast";
import { Button, inputStyle } from "../../components/ui";

const ENDINGS = [".pdf", ".docx", ".pptx", ".xlsx", ".png", ".jpg", ".jpeg"];
const MAX_BYTES = 10 * 1024 * 1024;
const MAX_LINKS = 10;

interface Picked {
  file: File;
  /** Stays the same when sending is tried again, so a file is never saved twice. */
  key: string;
  /** Why it cannot be sent at all. */
  refused?: string;
  /** Why the last try failed. It can be sent again. */
  problem?: string;
}
interface LinkRow {
  id: string;
  title: string;
  url: string;
}
const newLink = (): LinkRow => ({ id: crypto.randomUUID(), title: "", url: "" });

function problemWith(file: File): string | undefined {
  if (!ENDINGS.some((ending) => file.name.toLowerCase().endsWith(ending))) {
    return "Only PDF, Word, PowerPoint, Excel, PNG and JPG files.";
  }
  if (file.size > MAX_BYTES) return "Over 10 MB. Share a link to it instead.";
  return file.size === 0 ? "This file is empty." : undefined;
}

/** Several files and links at once, for one step or for the whole plan. */
export function ShareForm({ assignmentId, taskId, name, canShareFiles, onDone }: {
  assignmentId: string;
  taskId?: string;
  /** The joiner's first name. */
  name: string;
  canShareFiles: boolean;
  onDone: () => void;
}) {
  const queries = useQueryClient();
  const toast = useToast();
  const [files, setFiles] = useState<Picked[]>([]);
  const [links, setLinks] = useState<LinkRow[]>([newLink()]);
  const [linksKey, setLinksKey] = useState(() => crypto.randomUUID());
  const [sending, setSending] = useState<string | null>(null);

  const filled = links.filter((link) => link.url.trim());
  const ready = files.filter((picked) => !picked.refused);
  const total = ready.length + filled.length;

  const setLink = (id: string, part: Partial<LinkRow>) => {
    setLinks(links.map((link) => (link.id === id ? { ...link, ...part } : link)));
    setLinksKey(crypto.randomUUID());
  };

  /** Each file is sent on its own, so one problem does not lose the rest. */
  const send = async () => {
    const failed: Picked[] = files.filter((picked) => picked.refused);
    for (const [index, picked] of ready.entries()) {
      setSending(`Sending ${index + 1} of ${total}`);
      try {
        await api.upload(
          `/manager/joiners/${assignmentId}/files${taskId ? `?task_id=${taskId}` : ""}`,
          picked.key,
          picked.file,
        );
      } catch (error) {
        failed.push({ ...picked, problem: (error as Error).message });
      }
    }
    let linksLeft = links;
    let linkProblem: string | null = null;
    if (filled.length > 0) {
      try {
        await api.change("POST", `/manager/joiners/${assignmentId}/links`, linksKey, {
          task_id: taskId ?? null,
          links: filled.map(({ title, url }) => ({ title: title.trim(), url: url.trim() })),
        });
        linksLeft = [newLink()];
      } catch (error) {
        linkProblem = (error as Error).message;
      }
    }
    setSending(null);
    void queries.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "me" });
    if (failed.length === 0 && !linkProblem) {
      toast(`Shared with ${name}`);
      onDone();
      return;
    }
    setFiles(failed);
    setLinks(linksLeft);
    toast(linkProblem ?? "Some files were not shared. See the reason next to each.", "error");
  };

  return (
    <form
      aria-label={`Share with ${name}`}
      className="mt-3 space-y-4 rounded-lg bg-canvas p-4"
      onSubmit={(event) => {
        event.preventDefault();
        void send();
      }}
    >
      {canShareFiles && (
        <div>
          <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border-2 border-dashed border-line bg-white px-4 py-4 font-medium text-brand hover:border-brand has-focus-visible:outline-2 has-focus-visible:outline-brand">
            <Upload size={18} aria-hidden /> Choose files
            <input
              type="file"
              multiple
              accept={ENDINGS.join(",")}
              className="sr-only"
              onChange={(event) => {
                const added = [...(event.target.files ?? [])].map((file) => ({
                  file,
                  key: crypto.randomUUID(),
                  refused: problemWith(file),
                }));
                setFiles([...files, ...added]);
                event.target.value = "";
              }}
            />
          </label>
          <p className="mt-1 text-sm text-muted">
            PDF, Word, PowerPoint, Excel or images, up to 10 MB each.
          </p>
          <ul className="mt-2 space-y-1">
            {files.map((picked) => (
              <li key={picked.key} className="flex items-center gap-2">
                <span className="min-w-0 flex-1">
                  <span className="break-words">{picked.file.name}</span>{" "}
                  <span className="text-sm text-muted">{fileSize(picked.file.size)}</span>
                  {(picked.refused ?? picked.problem) && (
                    <span className="block text-sm text-bad">
                      {picked.refused ?? picked.problem}
                    </span>
                  )}
                </span>
                <button
                  type="button"
                  aria-label={`Leave out ${picked.file.name}`}
                  disabled={sending !== null}
                  onClick={() => setFiles(files.filter((f) => f !== picked))}
                  className="rounded-lg p-2 text-muted hover:bg-white"
                >
                  <X size={16} aria-hidden />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="space-y-2">
        <p className="text-sm font-medium">Links</p>
        {links.map((link, index) => (
          <div key={link.id} className="flex flex-wrap items-center gap-2 sm:flex-nowrap">
            <input
              type="url"
              aria-label={`Link ${index + 1}`}
              placeholder="https://"
              maxLength={2048}
              value={link.url}
              onChange={(event) => setLink(link.id, { url: event.target.value })}
              className={inputStyle}
            />
            <input
              aria-label={`Name of link ${index + 1}`}
              placeholder="Name (optional)"
              maxLength={200}
              value={link.title}
              onChange={(event) => setLink(link.id, { title: event.target.value })}
              className={inputStyle}
            />
            {links.length > 1 && (
              <button
                type="button"
                aria-label={`Leave out link ${index + 1}`}
                onClick={() => {
                  setLinks(links.filter((l) => l !== link));
                  setLinksKey(crypto.randomUUID());
                }}
                className="rounded-lg p-2 text-muted hover:bg-white"
              >
                <X size={16} aria-hidden />
              </button>
            )}
          </div>
        ))}
        {links.length < MAX_LINKS && (
          <Button look="quiet" className="-ml-3" onClick={() => setLinks([...links, newLink()])}>
            <Plus size={16} aria-hidden /> Add another link
          </Button>
        )}
      </div>
      <div className="flex gap-2">
        <Button type="submit" busy={sending !== null} disabled={total === 0}>
          {sending ?? `Share with ${name}`}
        </Button>
        <Button look="quiet" disabled={sending !== null} onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

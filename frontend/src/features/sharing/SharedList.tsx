import { ExternalLink, FileText, LoaderCircle, X } from "lucide-react";
import { useState } from "react";

import { api } from "../../api/client";
import { useChange } from "../../api/hooks";
import type { SharedItem } from "../../api/types";
import { fileSize } from "../../components/format";
import { useToast } from "../../components/Toast";

function OpenItem({ item }: { item: SharedItem }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const look = "flex min-w-0 items-start gap-2 text-left font-medium text-brand underline";
  if (item.kind === "link") {
    return (
      <a href={item.url!} target="_blank" rel="noopener noreferrer" className={look}>
        <ExternalLink size={16} aria-hidden className="mt-1 shrink-0" />
        <span className="min-w-0 break-words">{item.title}</span>
      </a>
    );
  }
  const download = async () => {
    setBusy(true);
    try {
      await api.download(`/shared/${item.id}/file`, item.file_name!);
    } catch (error) {
      toast((error as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <button type="button" onClick={download} disabled={busy} className={look}>
      {busy ? (
        <LoaderCircle size={16} aria-hidden className="mt-1 shrink-0 animate-spin" />
      ) : (
        <FileText size={16} aria-hidden className="mt-1 shrink-0" />
      )}
      <span className="min-w-0 break-words">{item.title}</span>
    </button>
  );
}

/** Files and links from the manager. Only the manager gets `removeFrom`, to take one back. */
export function SharedList({ items, removeFrom, showStep }: {
  items: SharedItem[];
  removeFrom?: string;
  showStep?: boolean;
}) {
  const change = useChange();
  return (
    <ul className="space-y-2">
      {items.map((item) => (
        <li key={item.id} className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <OpenItem item={item} />
            <p className="pl-6 text-sm text-muted">
              {item.kind === "file" ? `File, ${fileSize(item.size_bytes!)}` : "Link"}
              {showStep && item.task_title && ` · For ${item.task_title}`}
            </p>
          </div>
          {removeFrom && (
            <button
              type="button"
              aria-label={`Remove ${item.title}`}
              title="Remove"
              disabled={change.isPending}
              onClick={() =>
                change.save({
                  method: "DELETE",
                  path: `/manager/joiners/${removeFrom}/shared/${item.id}`,
                  success: "Removed",
                })
              }
              className="rounded-lg p-2 text-muted hover:bg-canvas hover:text-ink"
            >
              <X size={16} aria-hidden />
            </button>
          )}
        </li>
      ))}
    </ul>
  );
}

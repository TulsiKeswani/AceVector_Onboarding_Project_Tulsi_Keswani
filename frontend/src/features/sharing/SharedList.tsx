import { ExternalLink, FileText, LoaderCircle, X } from "lucide-react";
import { useState } from "react";

import { api } from "../../api/client";
import { useChange } from "../../api/hooks";
import type { SharedItem } from "../../api/types";
import { fileSize } from "../../components/format";
import { useToast } from "../../components/Toast";
import { Badge } from "../../components/ui";

/** Opens a link in a new tab, or saves a file. `onOpened` hears about it once it worked. */
export function OpenItem({ item, path = `/shared/${item.id}/file`, onOpened }: {
  item: Pick<SharedItem, "id" | "kind" | "title" | "url" | "file_name">;
  path?: string;
  onOpened?: (id: string) => void;
}) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const look = "flex min-w-0 items-start gap-2 text-left font-medium text-brand underline";
  if (item.kind === "link") {
    return (
      <a
        href={item.url!}
        target="_blank"
        rel="noopener noreferrer"
        onClick={() => onOpened?.(item.id)}
        className={look}
      >
        <ExternalLink size={16} aria-hidden className="mt-1 shrink-0" />
        <span className="min-w-0 break-words">{item.title}</span>
      </a>
    );
  }
  const download = async () => {
    setBusy(true);
    try {
      await api.download(path, item.file_name!);
      onOpened?.(item.id);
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

/** Files and links given to a joiner. */
export function SharedList({ items, removePath, showStep, unopened, onOpened }: {
  items: SharedItem[];
  /** Where to take one back, or null for one that this person cannot. */
  removePath?: (id: string) => string | null;
  showStep?: boolean;
  /** Only for the joiner: what they have not opened yet, and what to do when they open one. */
  unopened?: ReadonlySet<string>;
  onOpened?: (id: string) => void;
}) {
  const change = useChange();
  return (
    <ul className="space-y-2">
      {items.map((item) => ({ item, remove: removePath?.(item.id) })).map(({ item, remove }) => (
        <li key={item.id} className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <OpenItem item={item} onOpened={onOpened} />
            <p className="pl-6 text-sm text-muted">
              {item.kind === "file" ? `File, ${fileSize(item.size_bytes!)}` : "Link"}
              {showStep && item.task_title && ` · For ${item.task_title}`}
            </p>
          </div>
          {unopened?.has(item.id) && <Badge tone="brand">New</Badge>}
          {remove && (
            <button
              type="button"
              aria-label={`Remove ${item.title}`}
              title="Remove"
              disabled={change.isPending}
              onClick={() =>
                change.save({
                  method: "DELETE",
                  path: remove,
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

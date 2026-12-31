import { FileText, LoaderCircle, Trash2 } from "lucide-react";
import { useState } from "react";

import { api } from "../../api/client";
import { useChange } from "../../api/hooks";
import type { SentFile } from "../../api/types";
import { dayOf, fileSize } from "../../components/format";
import { useToast } from "../../components/Toast";

function OpenFile({ item }: { item: SentFile }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const open = async () => {
    setBusy(true);
    try {
      await api.download(`/files/${item.id}`, item.file_name);
    } catch (error) {
      toast((error as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };
  const Icon = busy ? LoaderCircle : FileText;
  return (
    <button
      type="button"
      onClick={open}
      disabled={busy}
      className="flex min-w-0 items-start gap-2 text-left font-medium text-brand underline"
    >
      <Icon size={16} aria-hidden className={`mt-1 shrink-0 ${busy ? "animate-spin" : ""}`} />
      <span className="min-w-0 break-words">{item.file_name}</span>
    </button>
  );
}

/** Files the joiner uploaded. Only they get `canRemove`, until the step is sent. */
export function SentFiles({ items, canRemove, showName }: {
  items: SentFile[];
  canRemove?: boolean;
  /** Says which paper each file is. */
  showName?: boolean;
}) {
  const change = useChange();
  return (
    <ul className="space-y-1">
      {items.map((item) => (
        <li key={item.id} className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            {showName && item.name && <p className="text-sm font-medium">{item.name}</p>}
            {item.deleted_at ? (
              <p className="text-sm text-muted">Received. File deleted on {dayOf(item.deleted_at)}.</p>
            ) : (
              <>
                <OpenFile item={item} />
                <p className="pl-6 text-sm text-muted">{fileSize(item.size_bytes)}</p>
              </>
            )}
          </div>
          {canRemove && !item.deleted_at && (
            <button
              type="button"
              aria-label={`Remove ${item.file_name}`}
              title="Remove"
              disabled={change.isPending}
              onClick={() =>
                change.save({ method: "DELETE", path: `/me/files/${item.id}`, success: "Removed" })
              }
              className="rounded-lg p-2 text-muted hover:bg-canvas hover:text-ink"
            >
              <Trash2 size={16} aria-hidden />
            </button>
          )}
        </li>
      ))}
    </ul>
  );
}

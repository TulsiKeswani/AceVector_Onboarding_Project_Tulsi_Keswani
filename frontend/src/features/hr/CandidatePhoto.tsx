import { Camera } from "lucide-react";
import { useRef, useState } from "react";

import { useChange } from "../../api/hooks";
import type { HrJoinerDetail } from "../../api/types";
import { smallPhoto } from "../../components/photo";
import { Avatar } from "../../components/ui";
import { useToast } from "../../components/Toast";

const link =
  "min-h-8 text-sm font-semibold text-white underline-offset-4 hover:underline focus-visible:outline-white disabled:opacity-70";

/** The candidate's photo, with a way for HR to add, change or remove it. */
export function CandidatePhoto({ joiner }: { joiner: HrJoinerDetail }) {
  const change = useChange();
  const toast = useToast();
  const picker = useRef<HTMLInputElement>(null);
  const [reading, setReading] = useState(false);
  const path = `/hr/joiners/${joiner.assignment_id}/photo`;
  const busy = reading || change.isPending;
  const add = async (file: File | undefined) => {
    if (!file) return;
    setReading(true);
    try {
      change.save({ path, body: { image: await smallPhoto(file) }, success: "Photo saved" });
    } catch (problem) {
      toast((problem as Error).message, "error");
    } finally {
      setReading(false);
    }
  };
  return (
    <div className="flex flex-col items-center gap-1">
      <Avatar name={joiner.full_name} photoId={joiner.photo_id} large />
      <input
        ref={picker}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        aria-label={`Photo of ${joiner.full_name}`}
        className="hidden"
        onChange={(event) => {
          void add(event.target.files?.[0]);
          event.target.value = ""; // The same file can be chosen again.
        }}
      />
      <span className="flex gap-3">
        <button
          type="button"
          disabled={busy}
          className={`flex items-center gap-1 ${link}`}
          onClick={() => picker.current?.click()}
        >
          <Camera size={14} aria-hidden /> {joiner.photo_id ? "Change" : "Add photo"}
        </button>
        {joiner.photo_id && (
          <button
            type="button"
            disabled={busy}
            className={link}
            onClick={() => change.save({ method: "DELETE", path, success: "Photo removed" })}
          >
            Remove
          </button>
        )}
      </span>
    </div>
  );
}

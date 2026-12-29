import { LoaderCircle, Upload } from "lucide-react";
import { useRef, useState } from "react";

import { api } from "../../api/client";
import { ENDINGS, problemWith } from "./files";

/** One button that sends a file as soon as it is chosen. */
export function PickFile({ path, paper, label, about, tooBig, onSent }: {
  path: string;
  /** Which of the things asked for this is, by name. It may depend on the file. */
  paper?: string | ((file: File) => string);
  label: string;
  /** The button in full, for someone who only hears it. */
  about: string;
  /** What to do about a file that is too big. */
  tooBig: string;
  onSent: (saved: { id: string }, file: File) => unknown;
}) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();
  // The same file keeps its key when it is sent again, so it is never saved twice.
  const last = useRef<{ file: string; key: string }>(null);
  const send = async (file: File) => {
    const refused = problemWith(file, tooBig);
    setProblem(refused);
    if (refused) return;
    const id = `${file.name}:${file.size}:${file.lastModified}`;
    if (last.current?.file !== id) last.current = { file: id, key: crypto.randomUUID() };
    const name = typeof paper === "function" ? paper(file) : paper;
    setBusy(true);
    try {
      const saved = await api.upload<{ id: string }>(path, last.current.key, file, name);
      last.current = null;
      await onSent(saved, file);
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
        {busy ? "Uploading" : label}
        <input
          type="file"
          className="sr-only"
          accept={ENDINGS.join(",")}
          disabled={busy}
          aria-label={about}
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

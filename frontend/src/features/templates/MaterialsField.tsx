import { FileText, Plus, X } from "lucide-react";

import type { GivenBy, Material } from "../../api/types";
import { Button, inputStyle } from "../../components/ui";
import { PickFile } from "../sharing/PickFile";

export interface MaterialRow extends Omit<Material, "url" | "size_bytes"> {
  id: string;
  url: string;
}
export const MOST_MATERIALS = 10;
export const toRow = (item: Material): MaterialRow => ({
  id: crypto.randomUUID(),
  title: item.title,
  given_by: item.given_by,
  url: item.url ?? "",
  file_id: item.file_id,
  file_name: item.file_name,
});
const newRow = (): MaterialRow =>
  toRow({ title: "", given_by: "company", url: null, file_id: null, file_name: null, size_bytes: null });

/** What is sent for a row. Only the company's own things have a link or file. */
export const fromRow = ({ title, given_by, url, file_id }: MaterialRow) => ({
  title: title.trim(),
  given_by,
  ...(given_by === "company" && (file_id ? { file_id } : { url: url.trim() })),
});

/** Why the list cannot be saved yet. */
export function materialProblem(rows: MaterialRow[]): string | null {
  const names = rows.map((row) => row.title.trim().toLowerCase());
  if (names.some((name) => name.length < 2)) return "Name each thing they get.";
  if (new Set(names).size < names.length) return "Two things they get have the same name.";
  const empty = rows.find((row) => row.given_by === "company" && !row.file_id && !row.url.trim());
  return empty ? `Add the link or file for “${empty.title.trim()}”, or choose who gives it.` : null;
}

const givers: Record<GivenBy, string> = {
  company: "Same for everyone in this role, add it now",
  hr: "HR gives each joiner theirs",
  manager: "Manager gives each joiner theirs",
};

/** What the joiner gets for a step, and who gives it. */
export function MaterialsField({ rows, onChange, uploadPath }: {
  rows: MaterialRow[];
  onChange: (rows: MaterialRow[]) => void;
  /** Where a file for everyone is sent. Empty when files cannot be stored. */
  uploadPath: string | null;
}) {
  const set = (id: string, part: Partial<MaterialRow>) =>
    onChange(rows.map((row) => (row.id === id ? { ...row, ...part } : row)));
  return (
    <div className="space-y-3">
      {rows.map((row, index) => {
        const nth = `thing ${index + 1}`;
        return (
          <div key={row.id} className="space-y-2 rounded-lg border border-line p-3">
            <div className="flex items-center gap-2">
              <input
                aria-label={`Name of ${nth}`}
                placeholder="Such as Appointment letter"
                maxLength={100}
                value={row.title}
                onChange={(event) => set(row.id, { title: event.target.value })}
                className={inputStyle}
              />
              <button
                type="button"
                aria-label={`Remove ${row.title || nth}`}
                onClick={() => onChange(rows.filter((r) => r !== row))}
                className="rounded-lg p-2 text-muted hover:bg-canvas hover:text-ink"
              >
                <X size={16} aria-hidden />
              </button>
            </div>
            <select
              aria-label={`Who gives ${row.title || nth}`}
              value={row.given_by}
              onChange={(event) => set(row.id, { given_by: event.target.value as GivenBy })}
              className={inputStyle}
            >
              {(Object.keys(givers) as GivenBy[]).map((who) => (
                <option key={who} value={who}>
                  {givers[who]}
                </option>
              ))}
            </select>
            {row.given_by === "company" &&
              (row.file_id ? (
                <p className="flex items-center gap-2 text-sm">
                  <FileText size={16} aria-hidden className="shrink-0 text-brand" />
                  <span className="min-w-0 flex-1 break-words">{row.file_name}</span>
                  <Button look="quiet" onClick={() => set(row.id, { file_id: null, file_name: null })}>
                    Change
                  </Button>
                </p>
              ) : (
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="url"
                    aria-label={`Link for ${row.title || nth}`}
                    placeholder="Paste a link, https://"
                    maxLength={2048}
                    value={row.url}
                    onChange={(event) => set(row.id, { url: event.target.value })}
                    className={`${inputStyle} min-w-40 flex-1 basis-52`}
                  />
                  {uploadPath && (
                    <PickFile
                      path={uploadPath}
                      label="Or choose a file"
                      about={`Choose a file for ${row.title || nth}`}
                      tooBig="Add a link to it instead."
                      onSent={(saved, file) =>
                        set(row.id, {
                          file_id: saved.id,
                          file_name: file.name,
                          title: row.title || file.name.replace(/\.[^.]+$/, "").slice(0, 100),
                        })
                      }
                    />
                  )}
                </div>
              ))}
          </div>
        );
      })}
      {rows.length < MOST_MATERIALS && (
        <Button look="quiet" className="-ml-3" onClick={() => onChange([...rows, newRow()])}>
          <Plus size={16} aria-hidden /> Add a file, link or document
        </Button>
      )}
    </div>
  );
}

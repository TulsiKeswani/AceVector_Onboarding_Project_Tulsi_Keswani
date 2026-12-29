import { Search } from "lucide-react";
import type { ReactNode } from "react";

import { Button, Empty, Pager, Popup, inputStyle } from "./ui";

const SIZES = [7, 10, 12, 25, 50];

/** A complete list in a window over the page, with search and as many rows at a time as the reader likes. */
export function FullList<T>({ title, items, head, row, words, choices, values, offset, set, setOffset, onClose }: {
  title: string;
  items: T[];
  /** Column names, when the rows are lined up like a table. */
  head?: ReactNode;
  row: (item: T) => ReactNode;
  /** The text of one item that a search looks through. */
  words: (item: T) => string;
  /** Narrower versions of the same list, as value and label. */
  choices?: [string, string][];
  values: { only: string; search: string; rows: string };
  offset: number;
  set: (name: "only" | "search" | "rows", value: string) => void;
  setOffset: (offset: number) => void;
  onClose: () => void;
}) {
  const size = SIZES.find((s) => String(s) === values.rows) ?? SIZES[0]!;
  const wanted = values.search.trim().toLowerCase();
  const found = wanted ? items.filter((i) => words(i).toLowerCase().includes(wanted)) : items;
  // The list can get shorter while it is open, so stay on a page that exists.
  const last = Math.max(0, Math.ceil(found.length / size) - 1);
  const start = Math.min(Math.floor(offset / size), last) * size;
  return (
    <Popup
      title={title}
      onClose={onClose}
      footer={
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <label className="flex items-center gap-2 text-sm whitespace-nowrap text-muted">
            Rows at a time
            <select
              className={`${inputStyle} w-auto!`}
              value={size}
              onChange={(event) => set("rows", event.target.value)}
            >
              {SIZES.map((option) => (
                <option key={option}>{option}</option>
              ))}
            </select>
          </label>
          <div className="flex-1">
            <Pager total={found.length} size={size} offset={start} onChange={setOffset} />
          </div>
          <span role="status" className="sr-only">
            {found.length === 1 ? "1 result" : `${found.length} results`}
          </span>
        </div>
      }
    >
      <div className="space-y-3">
        <div className="flex flex-wrap gap-2">
          <label className="relative min-w-48 flex-1">
            <Search size={16} aria-hidden className="absolute top-1/2 left-3 -translate-y-1/2 text-muted" />
            <input
              type="search"
              aria-label={`Search ${title}`}
              placeholder="Search this list"
              className={`${inputStyle} pl-9`}
              value={values.search}
              onChange={(event) => set("search", event.target.value)}
            />
          </label>
          {choices && (
            <select
              aria-label="Show"
              className={`${inputStyle} w-auto!`}
              value={values.only}
              onChange={(event) => set("only", event.target.value)}
            >
              <option value="">Everyone</option>
              {choices.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </div>
        {found.length === 0 ? (
          <div className="space-y-2">
            <Empty>{wanted ? "Nothing matches your search." : "Nothing here right now."}</Empty>
            {wanted && (
              <Button look="quiet" onClick={() => set("search", "")}>
                Clear search
              </Button>
            )}
          </div>
        ) : (
          <div className="-mx-2">
            {head}
            <ul className="divide-y divide-line">{found.slice(start, start + size).map(row)}</ul>
          </div>
        )}
      </div>
    </Popup>
  );
}

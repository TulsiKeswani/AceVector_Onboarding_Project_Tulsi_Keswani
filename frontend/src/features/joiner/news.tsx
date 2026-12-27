import { useQueryClient } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { api } from "../../api/client";
import { useNews } from "../../api/hooks";
import type { NewItem, SharedItem } from "../../api/types";
import { Badge, Card } from "../../components/ui";
import { OpenItem, SharedList } from "../sharing/SharedList";

const SHOWN = 4;

/** Where each kind of news is kept. */
export const newsPage: Record<NewItem["section"], string> = {
  files: "/documents",
  manager: "/my-manager",
  buddy: "/my-buddy",
  hr: "/my-hr",
};

/** Clears the number on this tab, and remembers what was new so the page can point it out. */
export function useSeen(section: "manager" | "buddy" | "hr"): ReadonlySet<string> {
  const queries = useQueryClient();
  const ids = (useNews().data ?? [])
    .filter((item) => item.section === section)
    .map((item) => item.id)
    .join();
  const [fresh, setFresh] = useState<ReadonlySet<string>>(new Set());
  useEffect(() => {
    if (!ids) return;
    setFresh((before) => new Set([...before, ...ids.split(",")]));
    api
      .post(`/me/seen/${section}`)
      .then(() => queries.invalidateQueries({ queryKey: ["/me/new"] }))
      .catch(() => undefined); // The number simply stays until the next visit.
  }, [ids, section, queries]);
  return fresh;
}

/** Called when the joiner opens a file or link, so it stops being new. */
export function useOpened() {
  const queries = useQueryClient();
  return (id: string) => {
    api
      .post(`/me/shared/${id}/opened`)
      .then(() => queries.invalidateQueries({ queryKey: ["/me/new"] }))
      .catch(() => undefined);
  };
}

/** Files and links from the manager, with the unopened ones marked. */
export function MyFiles({ items, showStep }: { items: SharedItem[]; showStep?: boolean }) {
  const unopened = new Set((useNews().data ?? []).map((item) => item.id));
  return (
    <SharedList items={items} showStep={showStep} unopened={unopened} onOpened={useOpened()} />
  );
}

/** Words prepared on another page for a message here. The person reads them before sending. */
export function useDraft(): string {
  const state: unknown = useLocation().state;
  const draft = state && typeof state === "object" && "draft" in state ? state.draft : "";
  return typeof draft === "string" ? draft : "";
}

export const NewBadge = () => <Badge tone="brand">New</Badge>;

/** What arrived since they last looked, numbered so it can be worked through from the top. */
export function NewForYou() {
  const news = useNews().data ?? [];
  const opened = useOpened();
  if (news.length === 0) return null;
  return (
    <Card title={`New for you (${news.length})`}>
      <ol className="divide-y divide-line">
        {news.slice(0, SHOWN).map((item, index) => (
          <li key={item.id} className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
            <span
              aria-hidden
              className="grid size-7 shrink-0 place-items-center rounded-full bg-ace-red-dark text-sm font-bold text-white"
            >
              {index + 1}
            </span>
            <div className="min-w-0 flex-1">
              {item.shared ? (
                <OpenItem item={item.shared} onOpened={opened} />
              ) : (
                <Link
                  to={newsPage[item.section]}
                  className="inline-flex items-center gap-1 font-medium text-brand underline"
                >
                  {item.title} <ArrowRight size={15} aria-hidden />
                </Link>
              )}
              {item.detail && <p className="line-clamp-2 text-sm text-muted">{item.detail}</p>}
            </div>
          </li>
        ))}
      </ol>
      {news.length > SHOWN && (
        <p className="mt-3 text-sm text-muted">
          {news.length - SHOWN} more. Look for the red numbers at the top of the page.
        </p>
      )}
    </Card>
  );
}

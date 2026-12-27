import { ExternalLink } from "lucide-react";

import { useChange, useSupport } from "../../api/hooks";
import type { Feedback, Intervention } from "../../api/types";
import { dateAndTime, dayOf } from "../../components/format";
import { Button, Card, Empty, Loaded } from "../../components/ui";
import { PersonHeader } from "./PersonHeader";
import { NewBadge, useSeen } from "./news";

const supportName: Record<Intervention["type"], string> = {
  one_on_one: "One-to-one meeting",
  resource: "Something to read",
  buddy_pairing: "Time with your buddy",
  escalation: "Being raised for you",
};

function Plans({ items, fresh }: { items: Intervention[]; fresh: ReadonlySet<string> }) {
  const change = useChange();
  return (
    <ul className="divide-y divide-line">
      {items.map((item) => (
        <li key={item.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
          <div className="min-w-0 flex-1">
            <p className="font-semibold">
              {supportName[item.type]} {fresh.has(item.id) && <NewBadge />}
            </p>
            <p className="break-words">{item.message}</p>
            {item.scheduled_at && <p className="font-medium">{dateAndTime(item.scheduled_at)}</p>}
            {item.resource_url && (
              <a
                href={item.resource_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 font-medium text-brand underline"
              >
                Open link <ExternalLink size={14} aria-hidden />
              </a>
            )}
            <p className="text-sm text-muted">{dayOf(item.created_at)}</p>
          </div>
          {item.status === "open" ? (
            <Button
              look="secondary"
              busy={change.isPending}
              onClick={() =>
                change.save({
                  path: `/me/interventions/${item.id}/acknowledge`,
                  success: "Thanks, we have let them know",
                })
              }
            >
              Got it
            </Button>
          ) : (
            <span className="text-sm font-semibold text-muted">
              {item.status === "completed" ? "Done" : item.scheduled_at ? "Planned" : "Seen"}
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}

function FeedbackList({ items, fresh }: { items: Feedback[]; fresh: ReadonlySet<string> }) {
  return (
    <ul className="divide-y divide-line">
      {items.map((item) => (
        <li key={item.id} className="py-3">
          <p className="break-words">
            {item.body} {fresh.has(item.id) && <NewBadge />}
          </p>
          <p className="text-sm text-muted">
            {item.author_name}, {dayOf(item.created_at)}
            {item.rating && ` · ${item.rating} out of 5`}
          </p>
        </li>
      ))}
    </ul>
  );
}

/** Meetings, help and feedback from the manager. Their files are under Files. */
export function ManagerView() {
  const fresh = useSeen("manager");
  return (
    <Loaded query={useSupport()}>
      {({ manager, interventions, feedback }) => (
        <div className="space-y-5">
          <PersonHeader title="My manager" person={manager} />
          <Card title="Meetings and help">
            {interventions.length > 0 ? (
              <Plans items={interventions} fresh={fresh} />
            ) : (
              <Empty>Nothing yet. One-to-ones and other help from your manager appear here.</Empty>
            )}
          </Card>
          {feedback.length > 0 && (
            <Card title="Feedback for you">
              <FeedbackList items={feedback} fresh={fresh} />
            </Card>
          )}
        </div>
      )}
    </Loaded>
  );
}

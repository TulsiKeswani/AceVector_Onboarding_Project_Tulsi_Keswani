import { ExternalLink } from "lucide-react";

import { useChange, useJourney, useSupport } from "../../api/hooks";
import type { Feedback, Intervention, Task } from "../../api/types";
import { dateAndTime, dayOf } from "../../components/format";
import { Button, ButtonLink, Card, Empty, Loaded } from "../../components/ui";
import { PersonHeader } from "./PersonHeader";
import { MyFiles, NewBadge, useSeen } from "./news";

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

/** What the feedback is about: the task, what was sent for it, and what the manager gave for it. */
function AboutTask({ task }: { task: Task }) {
  const { submission: sent, shared } = task;
  return (
    <div className="mt-3 space-y-3 rounded-lg bg-canvas p-4">
      {(sent?.note || sent?.link) && (
        <div>
          <p className="text-sm font-semibold">What you sent</p>
          {sent.note && <p className="line-clamp-3 break-words text-muted">{sent.note}</p>}
          {sent.link && (
            <a
              href={sent.link}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 font-medium text-brand underline"
            >
              Open your work <ExternalLink size={14} aria-hidden />
            </a>
          )}
        </div>
      )}
      {shared.length > 0 && (
        <div>
          <p className="mb-1 text-sm font-semibold">Resources for this task</p>
          <MyFiles items={shared} />
        </div>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <ButtonLink to={`?task=${task.id}`} look="secondary">
          Open this task
        </ButtonLink>
        <span className="text-sm text-muted">
          {task.status === "in_progress"
            ? "Make the changes, then send it again."
            : task.status === "submitted"
              ? "You have sent it again. Nothing to do now."
              : task.status === "completed" && "This task is done. Keep it in mind for next time."}
        </span>
      </div>
    </div>
  );
}

function FeedbackList({ items, fresh }: { items: Feedback[]; fresh: ReadonlySet<string> }) {
  const tasks = useJourney().data?.tasks;
  return (
    <ul className="divide-y divide-line">
      {items.map((item) => {
        const task = tasks?.find((t) => t.id === item.task_id);
        return (
          <li key={item.id} className="py-4 first:pt-0 last:pb-0">
            <h3 className="font-semibold">
              {task ? `About “${task.title}”` : "About your work in general"}{" "}
              {fresh.has(item.id) && <NewBadge />}
            </h3>
            <p className="text-sm text-muted">
              {item.author_name}, {dayOf(item.created_at)}
              {item.rating && ` · ${item.rating} out of 5`}
            </p>
            <p className="mt-1 break-words">{item.body}</p>
            {task && <AboutTask task={task} />}
          </li>
        );
      })}
    </ul>
  );
}

/** Meetings, help and feedback from the manager. Their files are under Resources. */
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

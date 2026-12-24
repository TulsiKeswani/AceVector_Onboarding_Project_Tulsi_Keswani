import { ArrowRight, FileCheck2, Link2, ListTodo, UserPlus } from "lucide-react";

import { useActions, useTeam } from "../../api/hooks";
import type { ActionItem, JoinerCard } from "../../api/types";
import { bandName, bandTone, shortDate } from "../../components/format";
import { Badge, Button, Card, Empty, Loaded } from "../../components/ui";
import type { OpenJoiner } from "../../pages/ManagerDashboard";

const actionText: Record<ActionItem["kind"], { label: string; icon: typeof Link2 }> = {
  review: { label: "Review work", icon: FileCheck2 },
  link: { label: "Add a link", icon: Link2 },
  task: { label: "Your task", icon: ListTodo },
  assign_buddy: { label: "No buddy yet", icon: UserPlus },
};

function Actions({ onOpen }: { onOpen: OpenJoiner }) {
  return (
    <Card title="Waiting on you">
      <Loaded query={useActions()}>
        {(items) =>
          items.length === 0 ? (
            <Empty>Nothing is waiting on you. Reviews and link requests appear here.</Empty>
          ) : (
            <ul className="-mx-2 divide-y divide-line">
              {items.map((item) => {
                const { label, icon: Icon } = actionText[item.kind];
                return (
                  <li key={`${item.kind}-${item.task_id ?? item.assignment_id}`}>
                    <button
                      type="button"
                      onClick={() => onOpen(item.assignment_id, item.task_id)}
                      className="flex w-full items-center gap-3 rounded-lg px-2 py-3 text-left hover:bg-canvas"
                    >
                      <Icon size={20} aria-hidden className="shrink-0 text-brand" />
                      <span className="min-w-0 flex-1">
                        <span className="block font-medium">{item.title}</span>
                        <span className="block text-sm text-muted">
                          {label} · {item.joiner_name}
                          {item.due_date && ` · Due ${shortDate(item.due_date)}`}
                        </span>
                      </span>
                      {item.is_overdue && <Badge tone="bad">Overdue</Badge>}
                    </button>
                  </li>
                );
              })}
            </ul>
          )
        }
      </Loaded>
    </Card>
  );
}

/** Late tasks, saying plainly whose side they are on. */
function lateText({ overdue_joiner: joiner, overdue_others: others }: JoinerCard): string {
  const parts = [];
  if (joiner) parts.push(`${joiner} late on their side`);
  if (others) parts.push(`${others} late with others`);
  return parts.join(", ") || "Nothing late";
}

function JoinerRow({ joiner, onOpen }: { joiner: JoinerCard; onOpen: OpenJoiner }) {
  const day = joiner.current_day;
  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-lg font-semibold">{joiner.full_name}</h3>
          <p className="text-sm text-muted">
            {joiner.designation} ·{" "}
            {day < 1 ? `Joins ${shortDate(joiner.joining_date)}` : `Day ${Math.min(day, 90)} of 90`}
          </p>
        </div>
        <Badge tone={bandTone[joiner.band]}>{bandName[joiner.band]}</Badge>
      </div>
      <div className="relative mt-4 h-2.5 rounded-full bg-line">
        <div
          role="progressbar"
          aria-label={`${joiner.full_name}'s progress`}
          aria-valuenow={joiner.completion_percent}
          aria-valuemin={0}
          aria-valuemax={100}
          className="h-full rounded-full bg-brand"
          style={{ width: `${joiner.completion_percent}%` }}
        />
        <span
          aria-hidden
          className="absolute -top-1 h-4.5 w-0.5 bg-ink"
          style={{ left: `${joiner.expected_percent}%` }}
        />
      </div>
      <p className="mt-2 text-sm">
        <span className="font-semibold">{joiner.completion_percent}% complete</span>
        <span className="text-muted"> · {joiner.expected_percent}% planned by today</span>
      </p>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">
          {lateText(joiner)} · Buddy: {joiner.buddy_name ?? "not chosen yet"}
        </p>
        <Button
          look="secondary"
          aria-label={`Open ${joiner.full_name}`}
          onClick={() => onOpen(joiner.assignment_id)}
        >
          Open <ArrowRight size={16} aria-hidden />
        </Button>
      </div>
    </Card>
  );
}

export function TeamView({ onOpen }: { onOpen: OpenJoiner }) {
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">My team</h1>
      <Actions onOpen={onOpen} />
      <h2 className="text-lg font-semibold">New joiners</h2>
      <Loaded query={useTeam()}>
        {(joiners) =>
          joiners.length === 0 ? (
            <Empty>You have no new joiners right now. HR adds them, and they appear here.</Empty>
          ) : (
            <div className="grid gap-5 md:grid-cols-2">
              {joiners.map((joiner) => (
                <JoinerRow key={joiner.assignment_id} joiner={joiner} onOpen={onOpen} />
              ))}
            </div>
          )
        }
      </Loaded>
    </div>
  );
}

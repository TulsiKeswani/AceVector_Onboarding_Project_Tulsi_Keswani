import { type ReactNode, useState } from "react";

import { useBuddyOptions, useChange, useJoiner } from "../../api/hooks";
import type { JoinerDetail, Task } from "../../api/types";
import {
  bandName,
  bandTone,
  blockerName,
  dateAndTime,
  dayOf,
  firstName,
  ratingName,
  statusName,
  supportName,
} from "../../components/format";
import { Badge, Button, Drawer, Empty, Loaded, inputStyle } from "../../components/ui";
import { ManagerTask } from "./ManagerTask";
import { Signals } from "./Signals";
import { SupportForm } from "./SupportForm";

const tabs = { overview: "Overview", tasks: "Tasks", feedback: "Check-ins & feedback", history: "History" };
type Tab = keyof typeof tabs;

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h3 className="mb-2 font-semibold">{title}</h3>
      {children}
    </section>
  );
}

function ResolveAlert({ alertId }: { alertId: string }) {
  const change = useChange();
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  if (!open) {
    return (
      <Button look="secondary" onClick={() => setOpen(true)}>
        Resolve alert
      </Button>
    );
  }
  return (
    <form
      className="w-full space-y-2"
      onSubmit={(event) => {
        event.preventDefault();
        const path = `/manager/alerts/${alertId}/resolve`;
        change.save({ path, body: { note }, success: "Alert resolved" });
      }}
    >
      <label className="block">
        <span className="mb-1 block text-sm font-medium">What was done?</span>
        <textarea
          rows={2}
          required
          maxLength={2000}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          className={inputStyle}
        />
      </label>
      <Button type="submit" busy={change.isPending} disabled={!note.trim()}>
        Resolve alert
      </Button>
    </form>
  );
}

function ChooseBuddy({ joiner, onDone }: { joiner: JoinerDetail; onDone: () => void }) {
  const change = useChange();
  const [buddy, setBuddy] = useState("");
  return (
    <Loaded query={useBuddyOptions(joiner.assignment_id)}>
      {(options) => {
        const others = options.filter((o) => o.full_name !== joiner.buddy_name);
        if (others.length === 0) return <Empty>Nobody is available to be a buddy.</Empty>;
        return (
          <form
            className="space-y-3"
            onSubmit={(event) => {
              event.preventDefault();
              const path = `/manager/joiners/${joiner.assignment_id}/buddy`;
              change.save({ path, body: { buddy_id: buddy }, success: "Buddy saved" }, onDone);
            }}
          >
            <select
              required
              aria-label="Buddy"
              value={buddy}
              onChange={(event) => setBuddy(event.target.value)}
              className={inputStyle}
            >
              <option value="">Choose a person</option>
              {others.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.full_name}, {o.designation} ({o.department}
                  {o.supporting > 0 && `, already supports ${o.supporting}`})
                </option>
              ))}
            </select>
            {joiner.buddy_name && (
              <p className="text-sm text-muted">
                Calls booked with {joiner.buddy_name} will need a new time. Earlier questions stay
                private between them.
              </p>
            )}
            <div className="flex gap-2">
              <Button type="submit" busy={change.isPending} disabled={!buddy}>
                Save buddy
              </Button>
              <Button look="quiet" onClick={onDone}>
                Cancel
              </Button>
            </div>
          </form>
        );
      }}
    </Loaded>
  );
}

function Overview({ joiner }: { joiner: JoinerDetail }) {
  const change = useChange();
  const [supporting, setSupporting] = useState(false);
  const [choosing, setChoosing] = useState(false);
  const { alert } = joiner;
  return (
    <>
      <p>
        <span className="font-semibold">{joiner.completion_percent}% complete.</span>{" "}
        {joiner.expected_percent}% was planned by today.
      </p>
      {joiner.signals.length > 0 ? (
        <Section title="Why they may need help">
          <Signals signals={joiner.signals} />
        </Section>
      ) : (
        <Empty>Everything looks fine. Nothing needs your attention.</Empty>
      )}
      {supporting ? (
        <SupportForm joiner={joiner} onDone={() => setSupporting(false)} />
      ) : (
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => setSupporting(true)}>Offer support</Button>
          {alert && <ResolveAlert alertId={alert.id} />}
        </div>
      )}
      <Section title="Buddy">
        {choosing ? (
          <ChooseBuddy joiner={joiner} onDone={() => setChoosing(false)} />
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p>{joiner.buddy_name ?? "No buddy chosen yet"}</p>
            <Button look="secondary" onClick={() => setChoosing(true)}>
              {joiner.buddy_name ? "Change buddy" : "Choose a buddy"}
            </Button>
          </div>
        )}
      </Section>
      {joiner.interventions.length > 0 && (
        <Section title="Support you have offered">
          <ul className="divide-y divide-line">
            {joiner.interventions.map((item) => (
              <li key={item.id} className="flex flex-wrap items-start justify-between gap-2 py-3">
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{supportName[item.type]}</p>
                  <p className="break-words">{item.message}</p>
                  <p className="text-sm text-muted">
                    Sent {dayOf(item.created_at)}
                    {item.scheduled_at && ` · Meeting ${dateAndTime(item.scheduled_at)}`}
                    {item.status === "acknowledged" && " · Seen"}
                  </p>
                </div>
                {item.status === "completed" ? (
                  <Badge tone="good">Done</Badge>
                ) : (
                  <Button
                    look="quiet"
                    busy={change.isPending}
                    onClick={() =>
                      change.save({
                        path: `/manager/support/${item.id}/complete`,
                        success: "Marked as done",
                      })
                    }
                  >
                    Mark as done
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </Section>
      )}
    </>
  );
}

function Tasks({ joiner, taskId }: { joiner: JoinerDetail; taskId: string | null }) {
  const isYours = (t: Task) => t.waiting_on === "manager";
  const groups = [
    { title: "Waiting on you", tasks: joiner.tasks.filter(isYours) },
    { title: "Overdue", tasks: joiner.tasks.filter((t) => t.is_overdue && !isYours(t)) },
    {
      title: "Coming up",
      tasks: joiner.tasks.filter((t) => t.status !== "completed" && !t.is_overdue && !isYours(t)),
    },
    { title: "Completed", tasks: joiner.tasks.filter((t) => t.status === "completed") },
  ];
  return groups.map(
    ({ title, tasks }) =>
      tasks.length > 0 && (
        <Section key={title} title={`${title} (${tasks.length})`}>
          <div className="divide-y divide-line">
            {tasks.map((task) => (
              <ManagerTask
                key={task.id}
                task={task}
                joinerName={firstName(joiner.full_name)}
                open={task.id === taskId}
              />
            ))}
          </div>
        </Section>
      ),
  );
}

function FeedbackForm({ joiner }: { joiner: JoinerDetail }) {
  const change = useChange();
  const [body, setBody] = useState("");
  const [rating, setRating] = useState("");
  const [shared, setShared] = useState(true);
  const name = firstName(joiner.full_name);
  return (
    <form
      className="space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        change.save(
          {
            path: `/manager/joiners/${joiner.assignment_id}/feedback`,
            body: { body, rating: rating ? Number(rating) : null, shared_with_joiner: shared },
            success: shared ? `Feedback shared with ${name}` : "Private note saved",
          },
          () => {
            setBody("");
            setRating("");
          },
        );
      }}
    >
      <label className="block">
        <span className="mb-1 block text-sm font-medium">Your feedback</span>
        <textarea
          rows={3}
          required
          maxLength={2000}
          value={body}
          onChange={(event) => setBody(event.target.value)}
          className={inputStyle}
        />
      </label>
      <label className="block">
        <span className="mb-1 block text-sm font-medium">Rating (optional)</span>
        <select
          value={rating}
          onChange={(event) => setRating(event.target.value)}
          className={inputStyle}
        >
          <option value="">No rating</option>
          {[5, 4, 3, 2, 1].map((value) => (
            <option key={value} value={value}>
              {value} out of 5
            </option>
          ))}
        </select>
      </label>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={shared}
          onChange={(event) => setShared(event.target.checked)}
          className="size-4"
        />
        Share this with {name}
      </label>
      <Button type="submit" busy={change.isPending} disabled={!body.trim()}>
        {shared ? "Share feedback" : "Save private note"}
      </Button>
    </form>
  );
}

function CheckInsAndFeedback({ joiner }: { joiner: JoinerDetail }) {
  return (
    <>
      <Section title="Check-ins">
        {joiner.surveys.length === 0 ? (
          <Empty>No check-ins yet. The first one opens on Day 7.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {joiner.surveys.map((survey) => (
              <li key={survey.checkpoint_day} className="py-3">
                <p className="font-medium">
                  Day {survey.checkpoint_day}: {ratingName[survey.rating - 1]} ({survey.rating} out
                  of 5)
                </p>
                {survey.blocker_tag !== "none" && <p>{blockerName[survey.blocker_tag]}</p>}
                {survey.comment && <p className="break-words text-muted">“{survey.comment}”</p>}
              </li>
            ))}
          </ul>
        )}
      </Section>
      <Section title="Give feedback">
        <FeedbackForm joiner={joiner} />
      </Section>
      {joiner.feedback.length > 0 && (
        <Section title="Earlier feedback">
          <ul className="divide-y divide-line">
            {joiner.feedback.map((item) => (
              <li key={item.id} className="py-3">
                <p className="break-words">{item.body}</p>
                <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted">
                  {item.author_name}, {dayOf(item.created_at)}
                  {item.rating && ` · ${item.rating} out of 5`}
                  <Badge tone={item.shared_with_joiner ? "brand" : "neutral"}>
                    {item.shared_with_joiner ? "Shared" : "Private"}
                  </Badge>
                </p>
              </li>
            ))}
          </ul>
        </Section>
      )}
    </>
  );
}

const eventText: Record<JoinerDetail["history"][number]["action"], string> = {
  start: "started",
  complete: "completed",
  submit: "sent for review",
  approve: "approved",
  request_changes: "asked for changes to",
  request_link: "asked for a link for",
  attach_link: "added a link to",
  extend: "moved the due date of",
  override: "corrected the status of",
  survey: "sent the check-in for",
};

function History({ joiner }: { joiner: JoinerDetail }) {
  if (joiner.history.length === 0) {
    return <Empty>No changes yet. Every task change will be listed here.</Empty>;
  }
  return (
    <ul className="divide-y divide-line">
      {joiner.history.map((event) => (
        <li key={event.id} className="py-3">
          <p>
            <span className="font-medium">{event.who}</span> {eventText[event.action]}{" "}
            <span className="font-medium">{event.task_title}</span>
          </p>
          <p className="text-sm text-muted">
            {dateAndTime(event.at)}
            {event.status_before !== event.status_after &&
              event.status_before &&
              event.status_after &&
              ` · ${statusName[event.status_before]} to ${statusName[event.status_after]}`}
          </p>
          {event.reason && <p className="text-sm">Reason: {event.reason}</p>}
        </li>
      ))}
    </ul>
  );
}

export function JoinerDrawer({ assignmentId, taskId, onClose }: {
  assignmentId: string;
  taskId: string | null;
  onClose: () => void;
}) {
  const query = useJoiner(assignmentId);
  const [tab, setTab] = useState<Tab>(taskId ? "tasks" : "overview");
  return (
    <Drawer wide title={query.data?.full_name ?? "New joiner"} onClose={onClose}>
      <Loaded query={query}>
        {(joiner) => (
          <>
            <div className="flex flex-wrap items-center gap-2 text-sm text-muted">
              <Badge tone={bandTone[joiner.band]}>{bandName[joiner.band]}</Badge>
              {joiner.designation}, {joiner.department} ·{" "}
              <a href={`mailto:${joiner.email}`} className="font-medium text-brand underline">
                Send an email
              </a>
            </div>
            <div role="tablist" aria-label="Joiner details" className="flex flex-wrap gap-1 border-b border-line">
              {(Object.keys(tabs) as Tab[]).map((name) => (
                <button
                  key={name}
                  type="button"
                  role="tab"
                  aria-selected={tab === name}
                  onClick={() => setTab(name)}
                  className={`border-b-2 px-2 py-2 text-sm font-semibold sm:px-3 ${tab === name ? "border-brand text-brand" : "border-transparent text-muted hover:text-ink"}`}
                >
                  {tabs[name]}
                </button>
              ))}
            </div>
            <div role="tabpanel" aria-label={tabs[tab]} className="space-y-6">
              {tab === "overview" && <Overview joiner={joiner} />}
              {tab === "tasks" && <Tasks joiner={joiner} taskId={taskId} />}
              {tab === "feedback" && <CheckInsAndFeedback joiner={joiner} />}
              {tab === "history" && <History joiner={joiner} />}
            </div>
          </>
        )}
      </Loaded>
    </Drawer>
  );
}

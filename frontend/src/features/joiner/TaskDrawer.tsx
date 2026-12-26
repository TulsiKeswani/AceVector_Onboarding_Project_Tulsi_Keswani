import { useMutation } from "@tanstack/react-query";
import { ExternalLink, Sparkles } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../../api/client";
import { useChange, useJourney } from "../../api/hooks";
import type { Explanation, Task, TaskAction } from "../../api/types";
import { partyName, shortDate, statusName } from "../../components/format";
import { SourceNote } from "../../components/SourceNote";
import { SessionTime } from "../../components/Session";
import { Submission, SubmitForm } from "../../components/Submission";
import { Badge, Button, Drawer, Loaded } from "../../components/ui";

const relationName = { manager: "Your manager", buddy: "Your buddy", hr: "HR", it: "IT" };

const mainActions: Partial<Record<TaskAction, { label: string; success: string }>> = {
  start: { label: "Start task", success: "Task started" },
  complete: { label: "Mark as complete", success: "Task completed. Nice work!" },
  submit: { label: "Send for review", success: "Sent for review" },
};

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h3 className="mb-2 font-semibold">{title}</h3>
      {children}
    </section>
  );
}

function ExplainSteps({ task }: { task: Task }) {
  const explain = useMutation({
    mutationFn: () => api.post<Explanation>(`/assistant/tasks/${task.id}/explain`),
  });
  if (explain.data) {
    return (
      <div className="mt-3 rounded-lg bg-brand-soft p-4">
        <ol className="list-decimal space-y-2 pl-5">
          {explain.data.steps.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
        <SourceNote degraded={explain.data.degraded} />
      </div>
    );
  }
  return (
    <div className="mt-3">
      <Button look="secondary" busy={explain.isPending} onClick={() => explain.mutate()}>
        <Sparkles size={16} aria-hidden /> Explain the steps
      </Button>
      {explain.isError && (
        <p role="alert" className="mt-2 text-sm text-bad">
          {explain.error.message}
        </p>
      )}
    </div>
  );
}

function TaskDetails({ task }: { task: Task }) {
  const change = useChange();
  const askForLink = (label: string) =>
    task.actions.includes("request_link") && (
      <Button
        look={task.needs_link ? "secondary" : "quiet"}
        busy={change.isPending}
        onClick={() =>
          change.save({
            path: `/tasks/${task.id}/request_link`,
            success: "Your manager has been asked for the link",
          })
        }
      >
        {label}
      </Button>
    );
  const waitingOnOthers = task.waiting_on !== null && task.waiting_on !== "joiner";
  return (
    <>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge tone={task.status === "completed" ? "good" : "brand"}>
          {statusName[task.status]}
        </Badge>
        {task.is_overdue && <Badge tone={waitingOnOthers ? "neutral" : "bad"}>Overdue</Badge>}
        {task.is_compliance && <Badge tone="warn">Mandatory</Badge>}
        <span className="text-muted">Due {shortDate(task.due_date)}</span>
      </div>

      {waitingOnOthers && (
        <p className="rounded-lg bg-brand-soft px-4 py-3">
          Waiting on {partyName[task.waiting_on!]}.
          {task.responsible !== "joiner"
            ? " You do not need to do anything."
            : task.needs_session &&
              task.status === "not_started" &&
              (task.session
                ? " The session is after the due date, so this delay does not count against you."
                : " No time has been set for this session yet, so this delay does not count against you.")}
        </p>
      )}

      {task.needs_session && task.status !== "completed" && task.status !== "submitted" && (
        <Section title="When and where">
          {task.session ? (
            <SessionTime session={task.session} />
          ) : (
            <p className="text-muted">The time will appear here once it is set.</p>
          )}
        </Section>
      )}

      {task.feedback.length > 0 && (
        <Section title="Feedback">
          <ul className="space-y-2">
            {task.feedback.map((item) => (
              <li key={item.id} className="rounded-lg bg-warn-soft px-4 py-3">
                {item.body}
                <span className="mt-1 block text-sm text-muted">{item.author_name}</span>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {task.submission && (
        <Section title="What you sent">
          <Submission sent={task.submission} />
        </Section>
      )}

      <Section title="What to do">
        <p>{task.summary}</p>
        {task.steps.length > 0 && (
          <ol className="mt-3 list-decimal space-y-1 pl-5">
            {task.steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        )}
        <ExplainSteps task={task} />
        {!task.needs_link && askForLink("I need a link for this step")}
      </Section>

      {(task.needs_link || task.external_link || task.link_requested) && (
        <Section title="Link you need">
          {task.external_link ? (
            <a
              href={task.external_link}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 font-semibold break-all text-brand underline"
            >
              Open link <ExternalLink size={16} aria-hidden />
            </a>
          ) : task.link_requested ? (
            <p className="text-muted">Your manager has been asked for it. The link will appear here.</p>
          ) : (
            <>
              <p className="mb-3 text-muted">
                Your manager is asked for it 3 days before this step is due. You can also ask now.
              </p>
              {askForLink("Ask manager for the link")}
            </>
          )}
        </Section>
      )}

      {task.resource && (
        <Section title="Read this">
          <details className="rounded-lg border border-line px-4 py-3">
            <summary className="cursor-pointer font-medium">{task.resource.title}</summary>
            <p className="mt-2 text-muted">{task.resource.content}</p>
          </details>
        </Section>
      )}

      <Section title="Who can help">
        <ul className="space-y-1">
          {task.contacts.map((contact) => (
            <li key={contact.relation}>
              {contact.name}{" "}
              {contact.relation !== "hr" && contact.relation !== "it" && (
                <span className="text-muted">({relationName[contact.relation]})</span>
              )}
            </li>
          ))}
        </ul>
      </Section>
    </>
  );
}

function TaskFooter({ task }: { task: Task }) {
  const change = useChange();
  const [sending, setSending] = useState(false);
  if (task.survey_checkpoint && task.status !== "completed") {
    return (
      <Link to="/check-ins" className="font-semibold text-brand underline">
        Go to the Day {task.survey_checkpoint} check-in
      </Link>
    );
  }
  const action = task.actions.find((name) => mainActions[name]);
  if (!action) return null;
  const { label, success } = mainActions[action]!;
  if (action === "submit" && sending) {
    return <SubmitForm task={task} onDone={() => setSending(false)} />;
  }
  return (
    <Button
      className="w-full"
      busy={change.isPending}
      onClick={() =>
        action === "submit"
          ? setSending(true)
          : change.save({ path: `/tasks/${task.id}/${action}`, success })
      }
    >
      {label}
    </Button>
  );
}

export function TaskDrawer({ taskId, onClose }: { taskId: string; onClose: () => void }) {
  const journey = useJourney();
  const task = journey.data?.tasks.find((t) => t.id === taskId);
  return (
    <Drawer
      title={task?.title ?? "Task"}
      onClose={onClose}
      footer={task && <TaskFooter task={task} />}
    >
      <Loaded query={journey}>
        {() => (task ? <TaskDetails task={task} /> : <p>This task is not on your plan.</p>)}
      </Loaded>
    </Drawer>
  );
}

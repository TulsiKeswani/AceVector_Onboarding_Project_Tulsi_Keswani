import { Sparkles } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { useChange, useCompanyDocuments, useGuide, useJourney } from "../../api/hooks";
import type { Party, Task, TaskAction } from "../../api/types";
import { partyName, shortDate, statusName } from "../../components/format";
import { SessionTime } from "../../components/Session";
import { Submission, SubmitForm } from "../../components/Submission";
import { Badge, Button, Drawer, Loaded, Section } from "../../components/ui";
import { OpenCompanyDocument, OpenMaterial, stillToCome } from "../sharing/Materials";
import { TaskGuide } from "./TaskGuide";
import { Uploads, missingPapers } from "./Uploads";
import { MyFiles } from "./news";

const relationName = { manager: "Your manager", buddy: "Your buddy", hr: "HR", it: "IT" };

const mainActions: Partial<Record<TaskAction, { label: string; success: string }>> = {
  start: { label: "Start task", success: "Task started" },
  complete: { label: "Mark as complete", success: "Task completed. Nice work!" },
  submit: { label: "Send for review", success: "Sent for review" },
};

function TaskDetails({ task, onAsk, sample }: {
  task: Task;
  onAsk: () => void;
  sample: boolean;
}) {
  const change = useChange();
  const guide = useGuide(task.id);
  const toCome = stillToCome(task);
  const forEveryone = useCompanyDocuments().data?.filter((d) => d.task_id === task.id) ?? [];
  const askForLink = (label: string) =>
    task.actions.includes("request_link") && (
      <Button
        look={toCome.length > 0 ? "secondary" : "quiet"}
        busy={change.isPending}
        onClick={() =>
          change.save({
            path: `/tasks/${task.id}/request_link`,
            success: toCome.length > 0 ? "They have been asked" : "Your manager has been asked for the link",
          })
        }
      >
        {label}
      </Button>
    );
  // Shown even when the guide cannot be loaded.
  const beforeStarting = (
    <>
      {task.needs_session && task.status !== "completed" && task.status !== "submitted" && (
        <Section title="When and where">
          {task.session ? (
            <SessionTime session={task.session} />
          ) : (
            <p className="text-muted">The time will appear here once it is set.</p>
          )}
          {task.responsible === "joiner" && (
            <p className="mt-2 text-muted">
              {task.confirmed_by
                ? `After the session, ${partyName[task.confirmed_by]} marks this step as done. You do not need to press anything.`
                : !task.actions.some((name) => mainActions[name])
                  ? "You can start this step once the session has been held."
                  : null}
            </p>
          )}
        </Section>
      )}
      {(task.materials.length + task.shared.length + forEveryone.length > 0 || task.link_requested) && (
        <Section title="What you get">
          <div className="space-y-2">
            {task.materials
              .filter((item) => item.given_by === "company")
              .map((item) => (
                <OpenMaterial key={item.title} item={item} />
              ))}
            {forEveryone.map((item) => (
              <OpenCompanyDocument key={item.id} item={item} />
            ))}
            {task.shared.length > 0 && <MyFiles items={task.shared} />}
            {toCome.map((item) => (
              <p key={item.title} className="text-muted">
                {item.title}: {partyName[item.given_by as Party]}{" "}
                {task.link_requested
                  ? "has been asked for it. It will appear here."
                  : "is asked for it 3 days before this step is due."}
              </p>
            ))}
            {task.link_requested && task.materials.length + task.shared.length === 0 && (
              <p className="text-muted">
                Your manager has been asked for the link. It will appear here.
              </p>
            )}
            {toCome.length > 0 && !task.link_requested && askForLink("Ask for it now")}
          </div>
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
      <Uploads task={task} sample={sample} />
    </>
  );
  const waitingOnOthers = task.waiting_on !== null && task.waiting_on !== "joiner";
  return (
    <>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge tone={task.status === "completed" ? "good" : "brand"}>
          {statusName[task.status]}
        </Badge>
        {task.is_overdue && <Badge tone="bad">Overdue</Badge>}
        {task.is_compliance && <Badge tone="brand">Mandatory</Badge>}
        <span className="text-muted">Due {shortDate(task.due_date)}</span>
      </div>

      {waitingOnOthers && (
        <p className="rounded-lg bg-brand-soft px-4 py-3">
          Waiting on {partyName[task.waiting_on!]}.
          {task.responsible !== "joiner"
            ? " You do not need to do anything."
            : task.needs_session &&
              (task.status === "not_started" || task.status === "in_progress") &&
              (task.session && new Date(task.session.starts_at) <= new Date()
                ? " They will mark it as done if you came to the session."
                : task.session
                ? " The session is after the due date, so this delay does not count against you."
                : " No time has been set for this session yet, so this delay does not count against you.")}
        </p>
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

      {guide.data ? (
        <TaskGuide task={task} guide={guide.data}>
          {beforeStarting}
        </TaskGuide>
      ) : (
        <>
          <Section title="What this is">
            <p>{task.summary}</p>
          </Section>
          {beforeStarting}
          <Loaded query={guide}>{() => null}</Loaded>
        </>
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
        <div className="mt-3 flex flex-wrap gap-2">
          <Button look="secondary" onClick={onAsk}>
            <Sparkles size={16} aria-hidden /> Ask a question
          </Button>
          {toCome.length === 0 && askForLink("I need a link for this step")}
        </div>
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
  // Papers are the work here, so there is nothing to start or to write.
  if (task.documents_needed.length > 0 && task.can_add_files) {
    const missing = missingPapers(task).length;
    const checker = task.contacts.some((c) => c.relation === "hr") ? "HR" : "your manager";
    return (
      <>
        {missing > 0 && (
          <p className="mb-2 text-sm text-muted">
            Upload {missing} more {missing === 1 ? "document" : "documents"} first.
          </p>
        )}
        <Button
          className="w-full"
          busy={change.isPending}
          disabled={missing > 0}
          onClick={() =>
            change.save({ path: `/tasks/${task.id}/submit`, body: {}, success: `Sent to ${checker}` })
          }
        >
          Send to {checker}
        </Button>
      </>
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

export function TaskDrawer({ taskId, onClose, onAsk, sample }: {
  taskId: string;
  onClose: () => void;
  onAsk: () => void;
  sample: boolean;
}) {
  const journey = useJourney();
  const task = journey.data?.tasks.find((t) => t.id === taskId);
  return (
    <Drawer
      wide
      title={task?.title ?? "Task"}
      onClose={onClose}
      footer={task && <TaskFooter task={task} />}
    >
      <Loaded query={journey}>
        {() => (task ? <TaskDetails task={task} onAsk={onAsk} sample={sample} /> : <p>This task is not on your plan.</p>)}
      </Loaded>
    </Drawer>
  );
}

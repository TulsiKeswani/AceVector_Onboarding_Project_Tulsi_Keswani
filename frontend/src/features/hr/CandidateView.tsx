import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../../api/client";
import { useHrJoiner } from "../../api/hooks";
import type { HrJoinerDetail, Invite, Task } from "../../api/types";
import {
  bandName,
  bandTone,
  dateAndTime,
  dayOf,
  firstName,
  shortDate,
  stageName,
  supportName,
} from "../../components/format";
import { useToast } from "../../components/Toast";
import {
  Badge,
  Button,
  Drawer,
  Empty,
  Loaded,
  Section,
  Tabs,
  inputStyle,
} from "../../components/ui";
import { History } from "../staff/History";
import { Progress } from "../staff/Progress";
import { Signals } from "../staff/Signals";
import { StaffTask } from "../staff/StaffTask";
import { SentNotes } from "./HrNotesView";
import { NoteForm } from "./NoteForm";

const tabs = { overview: "Overview", tasks: "Tasks", notes: "Notes", history: "History" };
type Tab = keyof typeof tabs;

const supportStatus = { open: "Not seen yet", acknowledged: "Seen", completed: "Done" };

/** The link is shown once, because only a scrambled copy of it is stored. */
function SignUpLink({ joiner }: { joiner: HrJoinerDetail }) {
  const toast = useToast();
  const name = firstName(joiner.full_name);
  const invite = useMutation({
    mutationFn: () => api.post<Invite>(`/hr/joiners/${joiner.assignment_id}/invite`),
    onError: (error) => toast(error.message, "error"),
  });
  // The part after # is never sent to a server or saved in its logs.
  const link = invite.data && `${window.location.origin}/welcome#${invite.data.token}`;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link!);
      toast("Link copied");
    } catch {
      toast("Please select the link and copy it.", "error");
    }
  };
  return (
    <Section title="Sign-up link">
      {link ? (
        <div className="space-y-2">
          <input
            readOnly
            aria-label="Sign-up link"
            value={link}
            onFocus={(event) => event.target.select()}
            className={inputStyle}
          />
          <Button onClick={copy}>Copy link</Button>
          <p className="text-sm text-muted">
            Send this to {name} yourself. It works once, until {dateAndTime(invite.data!.expires_at)}.
            It is not shown again, and a new link replaces it.
          </p>
        </div>
      ) : (
        <div className="space-y-2">
          <p>{name} has not set a password yet, so they cannot sign in.</p>
          <Button busy={invite.isPending} onClick={() => invite.mutate()}>
            Create sign-up link
          </Button>
        </div>
      )}
    </Section>
  );
}

function OverviewTab({ joiner }: { joiner: HrJoinerDetail }) {
  return (
    <>
      {!joiner.can_sign_in && <SignUpLink joiner={joiner} />}
      <div>
        <Progress
          label={`${joiner.full_name}'s progress`}
          percent={joiner.completion_percent}
          expected={joiner.expected_percent}
        />
        <ul className="mt-2 flex flex-wrap gap-x-4 text-sm text-muted">
          {joiner.phases.map(({ phase, completed, total }) => (
            <li key={phase}>
              {stageName[phase]}: {completed} of {total}
            </li>
          ))}
        </ul>
      </div>
      {joiner.signals.length > 0 ? (
        <Section title="Why they may need help">
          <Signals signals={joiner.signals} />
        </Section>
      ) : (
        <Empty>Everything looks fine. Nothing needs attention.</Empty>
      )}
      <Section title="Their team">
        <p>Manager: {joiner.manager_name}</p>
        <p>Buddy: {joiner.buddy_name ?? "not chosen yet. The manager chooses one."}</p>
        <p>
          {joiner.current_day < 1 ? "Joins" : "Joined"} {shortDate(joiner.joining_date)}
        </p>
      </Section>
      <Section title="Support and feedback">
        {joiner.support.length === 0 ? (
          <p>No support has been offered yet.</p>
        ) : (
          <ul className="divide-y divide-line">
            {joiner.support.map((item) => (
              <li key={item.id} className="flex justify-between gap-3 py-2">
                <span>
                  {supportName[item.type]}, {dayOf(item.created_at)}
                </span>
                <Badge tone={item.status === "completed" ? "good" : "neutral"}>
                  {supportStatus[item.status]}
                </Badge>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-2">
          Feedback given: {joiner.feedback_count}{" "}
          {joiner.feedback_count === 1 ? "time" : "times"}
        </p>
        <p className="mt-1 text-sm text-muted">
          What was said, and check-in answers, stay between them and their manager.
        </p>
      </Section>
    </>
  );
}

function TasksTab({ joiner, taskId }: { joiner: HrJoinerDetail; taskId: string | null }) {
  const forHr = (t: Task) => t.waiting_on === "hr" || t.waiting_on === "it";
  const open = joiner.tasks.filter((t) => t.status !== "completed");
  const groups = [
    { title: "Waiting on you", tasks: open.filter(forHr) },
    { title: "Late with others", tasks: open.filter((t) => t.is_overdue && !forHr(t)) },
    { title: "Coming up", tasks: open.filter((t) => !t.is_overdue && !forHr(t)) },
    { title: "Completed", tasks: joiner.tasks.filter((t) => t.status === "completed") },
  ];
  return groups.map(
    ({ title, tasks }) =>
      tasks.length > 0 && (
        <Section key={title} title={`${title} (${tasks.length})`}>
          <div className="divide-y divide-line">
            {tasks.map((task) => (
              <StaffTask
                key={task.id}
                task={task}
                viewer="hr"
                joinerName={firstName(joiner.full_name)}
                open={task.id === taskId}
              />
            ))}
          </div>
        </Section>
      ),
  );
}

function NotesTab({ joiner }: { joiner: HrJoinerDetail }) {
  const [writing, setWriting] = useState(false);
  return (
    <>
      {writing ? (
        <NoteForm
          managerId={joiner.manager_id}
          managerName={joiner.manager_name}
          joiner={{ assignmentId: joiner.assignment_id, name: joiner.full_name }}
          onDone={() => setWriting(false)}
        />
      ) : (
        <Button onClick={() => setWriting(true)}>Write a note</Button>
      )}
      {joiner.notes.length === 0 ? (
        <Empty>No notes about {firstName(joiner.full_name)} yet.</Empty>
      ) : (
        <SentNotes notes={joiner.notes} />
      )}
    </>
  );
}

export function HrJoinerDrawer({ assignmentId, taskId, onClose }: {
  assignmentId: string;
  taskId: string | null;
  onClose: () => void;
}) {
  const query = useHrJoiner(assignmentId);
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
            <Tabs label="Joiner details" names={tabs} current={tab} onChange={setTab} />
            <div role="tabpanel" aria-label={tabs[tab]} className="space-y-6">
              {tab === "overview" && <OverviewTab joiner={joiner} />}
              {tab === "tasks" && <TasksTab joiner={joiner} taskId={taskId} />}
              {tab === "notes" && <NotesTab joiner={joiner} />}
              {tab === "history" && <History events={joiner.history} />}
            </div>
          </>
        )}
      </Loaded>
    </Drawer>
  );
}

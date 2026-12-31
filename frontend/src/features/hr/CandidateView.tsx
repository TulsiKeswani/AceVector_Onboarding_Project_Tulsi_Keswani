import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";

import { useChange, useHrJoiner } from "../../api/hooks";
import type { HrCheckIn, HrJoinerDetail } from "../../api/types";
import {
  bandName,
  bandTone,
  blockerName,
  byMilestone,
  dateAndTime,
  dayOf,
  dayText,
  firstName,
  ratingName,
  shortDate,
  supportName,
  visibilityName,
} from "../../components/format";
import { ChartCard, Columns, Donut, chartColor } from "../../components/charts";
import { Badge, Button, Card, Empty, Loaded, Tabs } from "../../components/ui";
import { History } from "../staff/History";
import { Progress } from "../staff/Progress";
import { Signals } from "../staff/Signals";
import { SharedList } from "../sharing/SharedList";
import { StaffTask } from "../staff/StaffTask";
import {
  DraftEscalation,
  NewPasswordLink,
  Reassign,
  RemoveJoiner,
  SwitchTemplate,
  WelcomeEmail,
} from "./CandidateActions";
import { CandidatePhoto } from "./CandidatePhoto";
import { ConfidentialAnswerButton } from "./ConfidentialAnswer";
import { EscalationItem } from "./EscalationItem";
import { PlannedCall, ScheduleCall } from "./HrCall";
import { SentNotes } from "./SentNotes";
import { LateSteps } from "./LateSteps";
import { MessageCard } from "./MessageCard";
import { NoteForm } from "./NoteForm";

const tabs = {
  timeline: "Day 1–90 timeline",
  alerts: "Overdue and compliance",
  feedback: "Feedback and support",
  audit: "Audit trail",
};
type Tab = keyof typeof tabs;

const inviteBadge = {
  not_sent: { tone: "neutral", text: "Invite not sent" },
  sent: { tone: "brand", text: "Invite sent" },
  failed: { tone: "bad", text: "Email failed" },
  activated: { tone: "good", text: "Activated" },
} as const;

const actions = {
  email: WelcomeEmail,
  escalate: DraftEscalation,
  reassign: Reassign,
  template: SwitchTemplate,
  password: NewPasswordLink,
  remove: RemoveJoiner,
};
type Action = keyof typeof actions;

function Header({ joiner }: { joiner: HrJoinerDetail }) {
  const [action, setAction] = useState<Action | null>(null);
  const Panel = action && actions[action];
  const invite = inviteBadge[joiner.invite_status];
  const call = {
    assignmentId: joiner.assignment_id,
    name: joiner.full_name,
    call: joiner.call,
    cannotSignIn: !joiner.can_sign_in,
  };
  const facts = [
    ["Role", joiner.designation],
    ["Department", joiner.department],
    ["Start date", shortDate(joiner.joining_date)],
    ["Hiring manager", joiner.manager_name],
    ["Buddy", joiner.buddy_name ?? "Not chosen yet"],
    ...(joiner.phone ? [["Phone", joiner.phone]] : []),
  ];
  return (
    <Card className="overflow-hidden">
      <div className="-mx-5 -mt-5 mb-5 flex flex-wrap items-center gap-4 bg-ace-petrol p-5 text-white">
        <CandidatePhoto joiner={joiner} />
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold">{joiner.full_name}</h1>
          <p className="text-white/85">
            {dayText(joiner)} ·{" "}
            <a href={`mailto:${joiner.email}`} className="break-all underline focus-visible:outline-white">
              {joiner.email}
            </a>
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Badge tone={bandTone[joiner.band]}>{bandName[joiner.band]}</Badge>
          <Badge tone={invite.tone}>{invite.text}</Badge>
        </div>
      </div>
      <dl className="my-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt className="text-sm text-muted">{name}</dt>
            <dd className="font-medium">{value}</dd>
          </div>
        ))}
      </dl>
      <Progress
        label={`${joiner.full_name}'s progress`}
        percent={joiner.completion_percent}
        expected={joiner.expected_percent}
      />
      {joiner.call && (
        <div className="mt-4">
          <PlannedCall {...call} />
        </div>
      )}
      <div className="mt-4 flex flex-wrap gap-2">
        {joiner.invite_status !== "activated" && (
          <Button onClick={() => setAction("email")}>
            {joiner.invite_status === "not_sent" ? "Send welcome email" : "Resend welcome email"}
          </Button>
        )}
        <ScheduleCall {...call} />
        <Button look="secondary" onClick={() => setAction("escalate")}>
          Draft escalation
        </Button>
        <Button look="secondary" onClick={() => setAction("reassign")}>
          Change manager or buddy
        </Button>
        <Button look="secondary" onClick={() => setAction("template")}>
          Switch role plan
        </Button>
        {joiner.invite_status === "activated" && (
          <Button look="secondary" onClick={() => setAction("password")}>
            Send new password link
          </Button>
        )}
        <Button look="quiet" onClick={() => setAction("remove")}>
          Remove
        </Button>
      </div>
      {Panel && <Panel joiner={joiner} onClose={() => setAction(null)} />}
    </Card>
  );
}

/** Every step is in exactly one of these groups. */
function stepGroups(tasks: HrJoinerDetail["tasks"]) {
  const done = tasks.filter((t) => t.status === "completed").length;
  const late = tasks.filter((t) => t.is_overdue).length;
  const review = tasks.filter((t) => t.status === "submitted" && !t.is_overdue).length;
  return [
    { label: "Done", value: done, color: chartColor.main },
    { label: "In review", value: review, color: "#7d5bd0" },
    { label: "Late", value: late, color: chartColor.late },
    { label: "Still to do", value: tasks.length - done - late - review, color: chartColor.soft },
  ];
}

function PlanCharts({ joiner }: { joiner: HrJoinerDetail }) {
  const groups = stepGroups(joiner.tasks);
  const parts = byMilestone(joiner.tasks).map(({ title, steps }) => {
    const done = steps.filter((s) => s.status === "completed").length;
    return { title, done, total: steps.length, percent: Math.round((done / steps.length) * 100) };
  });
  return (
    <div className="grid gap-5 lg:grid-cols-3">
      <ChartCard
        title="Progress through the plan"
        note="Share of steps done in each part"
        className="lg:col-span-2"
        table={{
          columns: ["Part", "Done", "Steps"],
          rows: parts.map((p) => [p.title, p.done, p.total]),
        }}
      >
        <Columns
          tall
          max={100}
          unit="%"
          items={parts.map(({ title, done, total, percent }) => ({
            label: title,
            values: [percent],
            tip: `${title}\n${done} of ${total} steps done`,
          }))}
        />
      </ChartCard>
      <ChartCard
        title="Steps by status"
        table={{ columns: ["Status", "Steps"], rows: groups.map((g) => [g.label, g.value]) }}
      >
        <Donut unit="steps" slices={groups} />
      </ChartCard>
    </div>
  );
}

function Timeline({ joiner, taskId }: { joiner: HrJoinerDetail; taskId: string | null }) {
  return byMilestone(joiner.tasks).map(({ title, steps }) => (
    <Card key={title}>
      <h2 className="mb-1 flex items-baseline justify-between gap-3 text-lg font-semibold">
        {title}
        <span className="text-sm font-normal text-muted">
          {steps.filter((s) => s.status === "completed").length} of {steps.length} done
        </span>
      </h2>
      <div className="divide-y divide-line">
        {steps.map((task) => (
          <StaffTask
            key={task.id}
            task={task}
            viewer="hr"
            canShareFiles={joiner.can_share_files}
            joinerName={firstName(joiner.full_name)}
            open={task.id === taskId}
          />
        ))}
      </div>
    </Card>
  ));
}

/** One message for each person, then what was sent. The table above writes about a single step. */
function Messages({ joiner }: { joiner: HrJoinerDetail }) {
  const name = firstName(joiner.full_name);
  const secret = joiner.escalations.filter((e) => e.status === "pending" && e.confidential);
  // One message can be about several things, such as late steps and a missing buddy.
  const sent = joiner.escalations.filter(
    (e, n, all) =>
      e.status === "sent" &&
      all.findIndex((o) => o.status === "sent" && o.sent_at === e.sent_at && o.send_to === e.send_to) === n,
  );
  const closed = joiner.escalations.filter((e) => !["pending", "sent"].includes(e.status));
  const list = (items: typeof sent) =>
    items.map((item) => <EscalationItem key={item.id} item={item} showName={false} />);
  return (
    <>
      <div>
        <h2 className="text-lg font-semibold">One message for everything</h2>
        <p className="text-muted">
          Each person gets one message with all that {name} needs from them. To write about a single
          step, use the table above.
        </p>
      </div>
      {secret.length + joiner.messages.length === 0 && <Empty>No message is waiting to be sent.</Empty>}
      {list(secret)}
      {joiner.messages.map((card) => (
        <MessageCard key={card.receiver_id ?? card.parts[0]!.item_ids[0]} card={card} showName={false} />
      ))}
      {sent.length > 0 && (
        <>
          <h2 className="text-lg font-semibold">Sent, waiting for a result</h2>
          {list(sent)}
        </>
      )}
      {closed.length > 0 && (
        <details>
          <summary className="cursor-pointer font-semibold text-brand">
            Closed messages ({closed.length})
          </summary>
          <div className="mt-4 space-y-5">{list(closed)}</div>
        </details>
      )}
    </>
  );
}

function Alerts({ joiner }: { joiner: HrJoinerDetail }) {
  // The table already explains late steps, so only other reasons are listed after it.
  const late = new Set(joiner.tasks.filter((t) => t.is_overdue).map((t) => t.title));
  const others = joiner.signals.filter(
    ({ tasks }) => tasks.length === 0 || tasks.some((title) => !late.has(title)),
  );
  return (
    <>
      <LateSteps joiner={joiner} />
      {others.length > 0 && (
        <Card title="Other reasons they may need help">
          <Signals signals={others} />
        </Card>
      )}
      <Messages joiner={joiner} />
    </>
  );
}

const supportStatus = { open: "Not seen yet", acknowledged: "Seen", completed: "Done" };

function CheckIn({ joiner, answer }: { joiner: HrJoinerDetail; answer: HrCheckIn }) {
  const { visibility, rating, blocker_tag: blocker, comment } = answer;
  const secret = visibility === "hr_confidential_skip_manager";
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-medium">Day {answer.checkpoint_day}</span>
        <span className="flex flex-wrap items-center gap-2">
          {answer.submitted_at && (
            <span className="text-sm text-muted">Submitted {dayOf(answer.submitted_at)}</span>
          )}
          <Badge tone={secret ? "bad" : visibility ? "good" : "neutral"}>
            {visibility
              ? visibilityName[visibility]
              : answer.state === "waiting"
                ? "Not answered yet"
                : "Coming up"}
          </Badge>
        </span>
      </div>
      {rating && (
        <p className="mt-1">
          <span className={rating <= 2 ? "font-semibold text-bad" : "font-semibold"}>
            {rating} out of 5
          </span>{" "}
          ({ratingName[rating - 1]}){blocker && blocker !== "none" && ` · ${blockerName[blocker]}`}
          {comment && <span className="block break-words text-muted">“{comment}”</span>}
        </p>
      )}
      {visibility === "private" && (
        <p className="mt-1 text-sm text-muted">They kept this answer private. Their manager cannot read it either.</p>
      )}
      {visibility === "anonymous" && (
        <p className="mt-1 text-sm text-muted">
          They sent this without their name, so their answer is not shown here. It counts in Feedback.
        </p>
      )}
      {secret && (
        <div className="mt-2 space-y-2">
          <p className="text-sm font-semibold text-bad">CONFIDENTIAL — DO NOT NOTIFY MANAGER</p>
          <ConfidentialAnswerButton
            assignmentId={joiner.assignment_id}
            surveyId={answer.id!}
            name={firstName(joiner.full_name)}
          />
        </div>
      )}
    </li>
  );
}

function FeedbackTab({ joiner }: { joiner: HrJoinerDetail }) {
  const change = useChange();
  const [writing, setWriting] = useState(false);
  const name = firstName(joiner.full_name);
  const support = joiner.support.filter((s) => s.type !== "one_on_one");
  const meetings = joiner.support.filter((s) => s.type === "one_on_one");
  const list = (items: typeof joiner.support) => (
    <ul className="divide-y divide-line">
      {items.map((item) => (
        <li key={item.id} className="flex flex-wrap justify-between gap-2 py-2">
          <span>
            {supportName[item.type]}
            <span className="block text-sm text-muted">
              {item.scheduled_at
                ? `Planned for ${dateAndTime(item.scheduled_at)}`
                : `Offered ${dayOf(item.created_at)}`}
            </span>
            {item.message && <span className="mt-1 block break-words">{item.message}</span>}
          </span>
          {item.message && item.status !== "completed" ? (
            <Button
              look="secondary"
              busy={change.isPending}
              onClick={() =>
                change.save({ path: `/hr/support/${item.id}/complete`, success: "Marked as done" })
              }
            >
              Mark as done
            </Button>
          ) : (
            <Badge tone={item.status === "completed" ? "good" : "neutral"}>
              {supportStatus[item.status]}
            </Badge>
          )}
        </li>
      ))}
    </ul>
  );
  return (
    <>
      <Card title="Check-ins">
        <ul className="divide-y divide-line">
          {joiner.check_ins.map((answer) => (
            <CheckIn key={answer.checkpoint_day} joiner={joiner} answer={answer} />
          ))}
        </ul>
      </Card>
      <div className="grid items-start gap-5 md:grid-cols-2">
        <Card title="Manager one-to-ones">
          {meetings.length === 0 ? <Empty>None planned yet.</Empty> : list(meetings)}
          <p className="mt-3 text-sm text-muted">
            You see the date and status. What was said stays between {name} and their manager.
          </p>
        </Card>
        <Card title="Other support">
          {support.length === 0 ? <Empty>None offered yet.</Empty> : list(support)}
          <p className="mt-3 text-sm text-muted">
            Feedback given by their manager: {joiner.feedback_count}{" "}
            {joiner.feedback_count === 1 ? "time" : "times"}
          </p>
        </Card>
      </div>
      {joiner.shared.length > 0 && (
        <Card title="Files and links given to them">
          <SharedList items={joiner.shared} showStep />
        </Card>
      )}
      <Card title="Notes to their manager">
        {writing ? (
          <NoteForm
            managerId={joiner.manager_id}
            managerName={joiner.manager_name}
            joiner={{ assignmentId: joiner.assignment_id, name: joiner.full_name }}
            onDone={() => setWriting(false)}
          />
        ) : (
          <Button look="secondary" onClick={() => setWriting(true)}>
            Write a note
          </Button>
        )}
        {joiner.notes.length > 0 && <SentNotes notes={joiner.notes} />}
      </Card>
    </>
  );
}

export function CandidateView() {
  const { id = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const wanted = params.get("tab") ?? "";
  const tab: Tab = wanted in tabs ? (wanted as Tab) : "timeline";
  return (
    <div className="space-y-5">
      <Link to="/hr/candidates" className="inline-flex items-center gap-1 font-medium text-brand">
        <ArrowLeft size={16} aria-hidden /> Candidates
      </Link>
      <Loaded query={useHrJoiner(id)}>
        {(joiner) => (
          <>
            <Header joiner={joiner} />
            <Tabs
              label="Candidate details"
              names={tabs}
              current={tab}
              onChange={(name) => setParams({ tab: name }, { replace: true })}
            />
            <div role="tabpanel" aria-label={tabs[tab]} className="space-y-5">
              {tab === "timeline" && (
                <>
                  <PlanCharts joiner={joiner} />
                  <Timeline joiner={joiner} taskId={params.get("task")} />
                </>
              )}
              {tab === "alerts" && <Alerts joiner={joiner} />}
              {tab === "feedback" && <FeedbackTab joiner={joiner} />}
              {tab === "audit" && (
                <Card>
                  <History events={joiner.history} />
                </Card>
              )}
            </div>
          </>
        )}
      </Loaded>
    </div>
  );
}

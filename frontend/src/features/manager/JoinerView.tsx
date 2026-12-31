import { ArrowLeft, ChevronDown } from "lucide-react";
import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";

import { useBuddyOptions, useChange, useJoiner } from "../../api/hooks";
import type { JoinerDetail } from "../../api/types";
import {
  bandName,
  bandTone,
  blockerName,
  byMilestone,
  dayOf,
  dayText,
  firstName,
  ratingName,
  supportName,
} from "../../components/format";
import { Avatar, Badge, Button, Card, Empty, Loaded, Tabs, inputStyle } from "../../components/ui";
import { ShareForm } from "../sharing/ShareForm";
import { SharedList } from "../sharing/SharedList";
import { History } from "../staff/History";
import { Progress } from "../staff/Progress";
import { Signals } from "../staff/Signals";
import { StaffTask } from "../staff/StaffTask";
import { CloseAlert } from "./CloseAlert";
import { OneOnOnes } from "./OneOnOnes";
import { SupportForm } from "./SupportForm";

const tabs = { plan: "Plan", feedback: "Check-ins and feedback", history: "History" };
type Tab = keyof typeof tabs;

function Header({ joiner }: { joiner: JoinerDetail }) {
  return (
    <Card className="overflow-hidden">
      <div className="-mx-5 -mt-5 mb-5 flex flex-wrap items-center gap-4 bg-ace-petrol p-5 text-white">
        <Avatar name={joiner.full_name} large />
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold">{joiner.full_name}</h1>
          <p className="text-white/85">
            {joiner.designation} · {dayText(joiner)} ·{" "}
            <a href={`mailto:${joiner.email}`} className="break-all underline focus-visible:outline-white">
              {joiner.email}
            </a>
          </p>
        </div>
        <Badge tone={bandTone[joiner.band]}>{bandName[joiner.band]}</Badge>
      </div>
      <Progress
        label={`${joiner.full_name}'s progress`}
        percent={joiner.completion_percent}
        expected={joiner.expected_percent}
      />
    </Card>
  );
}

/** Each part of the plan in order. Finished parts and later ones stay folded. */
function Plan({ joiner, taskId }: { joiner: JoinerDetail; taskId: string | null }) {
  const parts = byMilestone(joiner.tasks);
  const current = parts.find(({ steps }) => steps.some((s) => s.status !== "completed"));
  return parts.map(({ title, steps }) => {
    const done = steps.filter((s) => s.status === "completed").length;
    const late = steps.filter((s) => s.is_overdue).length;
    const wanted = steps.some((s) => s.id === taskId);
    // When one step was asked for, only its part opens, so it is easy to find.
    const open = taskId ? wanted : late > 0 || title === current?.title;
    return (
      <details key={title} open={open} className="group rounded-xl border border-line bg-white px-5">
        <summary className="flex cursor-pointer list-none items-center gap-3 py-4">
          <h2 className="mr-auto text-lg font-semibold">{title}</h2>
          {late > 0 && <span className="text-sm font-semibold text-bad">{late} overdue</span>}
          <span className="text-sm text-muted">
            {done} of {steps.length} done
          </span>
          <ChevronDown size={18} aria-hidden className="shrink-0 text-muted group-open:rotate-180" />
        </summary>
        <div className="divide-y divide-line pb-2">
          {steps.map((task) => (
            <StaffTask
              key={task.id}
              viewer="manager"
              task={task}
              joinerName={firstName(joiner.full_name)}
              open={task.id === taskId}
              assignmentId={joiner.assignment_id}
              canShareFiles={joiner.can_share_files}
            />
          ))}
        </div>
      </details>
    );
  });
}

function Help({ joiner }: { joiner: JoinerDetail }) {
  const change = useChange();
  const [writing, setWriting] = useState(false);
  const given = joiner.interventions.filter((i) => i.type !== "one_on_one");
  return (
    <Card title={joiner.signals.length > 0 ? "Why they may need help" : "Support"}>
      {joiner.signals.length > 0 ? (
        <Signals signals={joiner.signals} person={`/manager/joiners/${joiner.assignment_id}`} />
      ) : (
        <p className="text-muted">Everything looks fine.</p>
      )}
      <div className="mt-4 space-y-2">
        {writing ? (
          <SupportForm
            assignmentId={joiner.assignment_id}
            fullName={joiner.full_name}
            draftNow={joiner.signals.length > 0}
            onDone={() => setWriting(false)}
          />
        ) : (
          <Button
            look={joiner.signals.length > 0 ? "primary" : "secondary"}
            onClick={() => setWriting(true)}
          >
            Offer support
          </Button>
        )}
        {joiner.alert && <CloseAlert alertId={joiner.alert.id} />}
      </div>
      {given.length > 0 && (
        <ul className="mt-4 divide-y divide-line border-t border-line">
          {given.map((item) => (
            <li key={item.id} className="py-3">
              <p className="font-medium">{supportName[item.type]}</p>
              <p className="text-sm break-words text-muted">
                {item.message} ({dayOf(item.created_at)})
              </p>
              {item.status === "completed" ? (
                <p className="text-sm text-muted">Done</p>
              ) : (
                <Button
                  look="quiet"
                  className="-ml-4"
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
      )}
    </Card>
  );
}

/** Everything given so far. New ones here are for the whole plan; steps have their own button. */
function FilesAndLinks({ joiner }: { joiner: JoinerDetail }) {
  const [sharing, setSharing] = useState(false);
  const name = firstName(joiner.full_name);
  return (
    <Card title="Files and links">
      {joiner.shared.length > 0 ? (
        <SharedList items={joiner.shared} removePath={(id) => `/manager/joiners/${joiner.assignment_id}/shared/${id}`} showStep />
      ) : (
        !sharing && <p className="text-muted">Give {name} guides, slides or links to read.</p>
      )}
      {sharing ? (
        <ShareForm
          assignmentId={joiner.assignment_id}
          name={name}
          canShareFiles={joiner.can_share_files}
          onDone={() => setSharing(false)}
        />
      ) : (
        <Button look="secondary" className="mt-4" onClick={() => setSharing(true)}>
          Share files or links
        </Button>
      )}
    </Card>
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

function Buddy({ joiner, chooseNow }: { joiner: JoinerDetail; chooseNow: boolean }) {
  const [choosing, setChoosing] = useState(chooseNow);
  return (
    <Card title="Buddy">
      {choosing ? (
        <ChooseBuddy joiner={joiner} onDone={() => setChoosing(false)} />
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p>{joiner.buddy_name ?? "Not chosen yet"}</p>
          <Button look="secondary" onClick={() => setChoosing(true)}>
            {joiner.buddy_name ? "Change" : "Choose a buddy"}
          </Button>
        </div>
      )}
    </Card>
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
      <Card title="Check-ins">
        {joiner.surveys.length === 0 ? (
          <Empty>No check-ins to show yet. The first one opens on Day 7.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {joiner.surveys.map((survey) => (
              <li key={survey.checkpoint_day} className="py-3">
                <p className="font-medium">
                  Day {survey.checkpoint_day}
                  {survey.rating
                    ? `: ${ratingName[survey.rating - 1]} (${survey.rating} out of 5)`
                    : ": Submitted, answers not shared with you"}
                </p>
                {survey.blocker_tag && survey.blocker_tag !== "none" && (
                  <p>{blockerName[survey.blocker_tag]}</p>
                )}
                {survey.comment && <p className="break-words text-muted">“{survey.comment}”</p>}
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Card title="Give feedback">
        <FeedbackForm joiner={joiner} />
      </Card>
      {joiner.feedback.length > 0 && (
        <Card title="Earlier feedback">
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
        </Card>
      )}
    </>
  );
}

/** Brings the card that a reminder pointed to into view. */
const showCard = (card: HTMLElement | null) => card?.scrollIntoView?.({ block: "center" });

export function JoinerView() {
  const { id = "" } = useParams();
  const [params] = useSearchParams();
  const taskId = params.get("task");
  const wanted = params.get("do");
  const [tab, setTab] = useState<Tab>("plan");
  // Following a link to a step shows the plan, whichever tab was open.
  const [seenTask, setSeenTask] = useState(taskId);
  if (seenTask !== taskId) {
    setSeenTask(taskId);
    if (taskId) setTab("plan");
  }
  return (
    <div className="space-y-5">
      <Link to="/manager" className="inline-flex items-center gap-1 font-medium text-brand">
        <ArrowLeft size={16} aria-hidden /> My team
      </Link>
      <Loaded query={useJoiner(id)}>
        {(joiner) => (
          // A new person starts afresh, so nothing half-written follows from the last one.
          <div key={joiner.assignment_id} className="space-y-5">
            <Header joiner={joiner} />
            <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_22rem]">
              <div className="min-w-0 space-y-5">
                <Tabs label="Joiner details" names={tabs} current={tab} onChange={setTab} />
                <div role="tabpanel" aria-label={tabs[tab]} className="space-y-4">
                  {tab === "plan" && <Plan joiner={joiner} taskId={taskId} />}
                  {tab === "feedback" && <CheckInsAndFeedback joiner={joiner} />}
                  {tab === "history" && (
                    <Card>
                      <History events={joiner.history} />
                    </Card>
                  )}
                </div>
              </div>
              <div className={`min-w-0 space-y-5 ${taskId ? "" : "max-lg:order-first"}`}>
                <Help joiner={joiner} />
                <FilesAndLinks joiner={joiner} />
                <div ref={wanted === "one_on_one" ? showCard : undefined}>
                  <OneOnOnes joiner={joiner} planNow={wanted === "one_on_one"} />
                </div>
                <div ref={wanted === "buddy" ? showCard : undefined}>
                  <Buddy joiner={joiner} chooseNow={wanted === "buddy"} />
                </div>
              </div>
            </div>
          </div>
        )}
      </Loaded>
    </div>
  );
}

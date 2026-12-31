import { Link } from "react-router-dom";

import { useFeedbackInsights } from "../../api/hooks";
import type { FeedbackInsights, FeedbackReason } from "../../api/types";
import { Card, Empty, Loaded } from "../../components/ui";

type Side = "hr" | "manager";
interface Step {
  text: string;
  to?: string;
  /** The words of the link. */
  open?: string;
}

/** What each problem means, what to do about it today, and how to avoid it for the next joiner. */
const themes: Record<
  FeedbackReason["theme"],
  { title: string; sign: [one: string, many: string]; now: Record<Side, Step>; next: Record<Side, string> }
> = {
  missing_support: {
    title: "Not enough time with their manager or buddy",
    sign: ["has a late session", "have a late session"],
    now: {
      hr: {
        text: "Ask managers and buddies to set a time this week.",
        to: "/hr?list=help&only=sessions",
        open: "See who",
      },
      manager: { text: "Set a time this week.", to: "/manager", open: "Open your team" },
    },
    next: {
      hr: "Have session times set before the first day.",
      manager: "Set your session times before their first day.",
    },
  },
  unclear_expectations: {
    title: "Not sure what is expected",
    sign: ["has had no feedback from their manager", "have had no feedback from their manager"],
    now: {
      hr: { text: "Ask managers for a short first review.", to: "/hr/candidates", open: "Open candidates" },
      manager: { text: "Tell them what is going well and what to do next.", to: "/manager", open: "Open your team" },
    },
    next: {
      hr: "Ask managers to agree on clear goals in the first week.",
      manager: "Agree on clear goals in the first week.",
    },
  },
  access_delay: {
    title: "Waiting for access or equipment",
    sign: ["is waiting on IT support", "are waiting on IT support"],
    now: {
      hr: { text: "Clear these steps with IT first.", to: "/hr/steps?due=overdue&owner=it", open: "See the steps" },
      manager: { text: "Remind HR about the late step.", to: "/manager", open: "Open your team" },
    },
    next: {
      hr: "Have accounts and equipment ready before the first day.",
      manager: "Tell HR what access your team needs before the first day.",
    },
  },
  workload: {
    title: "Too much to do at once",
    sign: ["has 3 or more late steps of their own", "have 3 or more late steps of their own"],
    now: {
      hr: {
        text: "Ask the manager which step matters most.",
        to: "/hr/steps?due=overdue&owner=joiner",
        open: "See the steps",
      },
      manager: { text: "Tell them which step to do first.", to: "/manager", open: "Open your team" },
    },
    next: {
      hr: "Spread the steps of the role’s plan over more days.",
      manager: "Tell HR which steps of the plan come too close together.",
    },
  },
};

const people = (n: number) => `${n} ${n === 1 ? "joiner" : "joiners"}`;

/** Why we say so. The first two come from check-ins, the last one from work records. */
function evidence({ theme, named, shared, joiners }: FeedbackReason, all: number, side: Side) {
  const sign = themes[theme].sign[joiners === 1 ? 0 : 1];
  return [
    named && "Several joiners chose this in a check-in",
    shared > 0 && `${people(shared)} shared this with you in a check-in`,
    joiners > 0 && `${joiners} of ${people(all)} ${side === "manager" ? sign.replace("their manager", "you") : sign}`,
  ].filter((line) => line !== false);
}

function Score({ data, side }: { data: FeedbackInsights; side: Side }) {
  const { average, responses, joiners, min_responses: least } = data;
  return (
    <Card title={side === "hr" ? "Average score" : "Your team’s average score"}>
      {average === null ? (
        <p>
          The score shows once at least {least} people have answered, so nobody can be singled out.
        </p>
      ) : (
        <p>
          <span className="text-4xl font-bold">{average}</span>
          <span className="text-lg text-muted"> out of 5</span>
        </p>
      )}
      <p className="mt-1 text-sm text-muted">
        {responses} of {people(joiners)} {responses === 1 ? "has" : "have"} sent a check-in
      </p>
    </Card>
  );
}

function Improve({ data, side }: { data: FeedbackInsights; side: Side }) {
  if (data.reasons.length === 0) {
    return (
      <Card title="What to improve">
        <Empty>No common problem stands out right now.</Empty>
      </Card>
    );
  }
  return (
    <Card title="What to improve">
      <div className="hidden grid-cols-3 gap-6 border-b border-line pb-2 text-sm text-muted md:grid" aria-hidden>
        <span>Problem</span>
        <span>What to do now</span>
        <span>How to avoid it next time</span>
      </div>
      <ul className="divide-y divide-line">
        {data.reasons.map((reason) => {
          const { title, now, next } = themes[reason.theme];
          const { text, to, open } = now[side];
          return (
            <li key={reason.theme} className="grid gap-x-6 gap-y-3 py-4 md:grid-cols-3">
              <div>
                <h3 className="font-semibold">{title}</h3>
                {evidence(reason, data.joiners, side).map((line) => (
                  <p key={line} className="text-sm text-muted">{line}</p>
                ))}
              </div>
              <p>
                <span className="block text-sm text-muted md:sr-only">What to do now</span>
                {text}{" "}
                {to && (
                  <Link to={to} aria-label={`${open}: ${title}`} className="font-semibold whitespace-nowrap text-brand hover:underline">
                    {open}
                  </Link>
                )}
              </p>
              <p>
                <span className="block text-sm text-muted md:sr-only">How to avoid it next time</span>
                {next[side]}
              </p>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

function Comments({ comments, least }: { comments: string[]; least: number }) {
  return (
    <Card title="What joiners wrote, without their names">
      {comments.length > 0 && (
        <ul className="mb-4 divide-y divide-line">
          {/* Two people can write the same words, so the place in the list is part of the key. */}
          {comments.map((comment, i) => (
            <li key={`${i}-${comment}`} className="py-3 break-words whitespace-pre-line">“{comment}”</li>
          ))}
        </ul>
      )}
      <p className="text-sm text-muted">
        New comments appear together once at least {least} people have written one, so nobody can tell
        whose is whose.
      </p>
    </Card>
  );
}

/** What check-ins teach, and what to do about it. It never says who said what. */
export function FeedbackView({ side }: { side: Side }) {
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Feedback</h1>
        <p className="text-muted">
          What {side === "hr" ? "joiners" : "your joiners"} find hard, and what to do about it.
        </p>
      </div>
      <Loaded query={useFeedbackInsights(side)}>
        {(data) =>
          data.joiners === 0 ? (
            <Empty>Nobody is being onboarded right now.</Empty>
          ) : (
            <>
              <Score data={data} side={side} />
              <Improve data={data} side={side} />
              {data.comments ? (
                <Comments comments={data.comments} least={data.min_responses} />
              ) : (
                <p className="text-sm text-muted">
                  Answers that joiners shared with you are on each joiner’s page. Comments without a
                  name go to HR only, because a team is small enough to guess who wrote them.
                </p>
              )}
            </>
          )
        }
      </Loaded>
    </div>
  );
}

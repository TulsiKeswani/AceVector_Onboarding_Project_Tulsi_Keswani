import { useState } from "react";

import { useChange, useSurveys } from "../../api/hooks";
import type { Blocker, Survey } from "../../api/types";
import { blockerName, shortDate } from "../../components/format";
import { Badge, Button, Card, Loaded, inputStyle } from "../../components/ui";

const ratings = [
  { value: 1, label: "Very hard" },
  { value: 2, label: "Hard" },
  { value: 3, label: "Okay" },
  { value: 4, label: "Good" },
  { value: 5, label: "Great" },
];

function CheckInForm({ day }: { day: number }) {
  const change = useChange();
  const [rating, setRating] = useState<number | null>(null);
  const [blocker, setBlocker] = useState<Blocker>("none");
  const [comment, setComment] = useState("");
  return (
    <Card title={`Day ${day} check-in`}>
      <form
        className="space-y-5"
        onSubmit={(event) => {
          event.preventDefault();
          change.save({
            path: "/me/surveys",
            body: {
              checkpoint_day: day,
              rating,
              blocker_tag: blocker,
              comment: comment.trim() || null,
            },
            success: "Thank you. Your check-in has been sent.",
          });
        }}
      >
        <fieldset>
          <legend className="mb-2 font-medium">How is your onboarding going?</legend>
          <div className="flex flex-wrap gap-2">
            {ratings.map(({ value, label }) => (
              <label
                key={value}
                className="cursor-pointer rounded-lg border border-line px-4 py-2 font-medium has-checked:border-brand has-checked:bg-brand-soft has-checked:text-brand-dark has-focus-visible:outline-2 has-focus-visible:outline-brand"
              >
                <input
                  type="radio"
                  name={`rating-${day}`}
                  required
                  checked={rating === value}
                  onChange={() => setRating(value)}
                  className="sr-only"
                />
                {label}
              </label>
            ))}
          </div>
        </fieldset>
        <label className="block">
          <span className="mb-1 block font-medium">Is anything in your way?</span>
          <select
            value={blocker}
            onChange={(event) => setBlocker(event.target.value as Blocker)}
            className={inputStyle}
          >
            {Object.entries(blockerName).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="mb-1 block font-medium">Anything else? (optional)</span>
          <textarea
            rows={3}
            maxLength={2000}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            className={inputStyle}
          />
        </label>
        <p className="rounded-lg bg-canvas px-4 py-3 text-sm text-muted">
          Your manager can see your answers. HR sees group averages, not your rating or comment. If
          your answers suggest you need help, HR may see that a check-in is suggested. You cannot
          change this after sending.
        </p>
        <Button type="submit" busy={change.isPending} disabled={rating === null}>
          Send check-in
        </Button>
      </form>
    </Card>
  );
}

function SurveyRow({ survey }: { survey: Survey }) {
  const { rating, blocker_tag: blocker, comment } = survey;
  return (
    <li className="py-3">
      <div className="flex items-center justify-between gap-3">
        <span className="font-medium">Day {survey.checkpoint_day}</span>
        {survey.state === "submitted" ? (
          <Badge tone="good">Sent</Badge>
        ) : (
          <span className="text-sm text-muted">Opens {shortDate(survey.opens_on)}</span>
        )}
      </div>
      {rating && (
        <p className="text-muted">
          {ratings[rating - 1]?.label}
          {blocker && blocker !== "none" && ` · ${blockerName[blocker]}`}
          {comment && <span className="block break-words">“{comment}”</span>}
        </p>
      )}
    </li>
  );
}

export function CheckIns() {
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">Check-ins</h1>
      <Loaded query={useSurveys()}>
        {(surveys) => {
          const open = surveys.filter((s) => s.state === "open");
          const rest = surveys.filter((s) => s.state !== "open");
          return (
            <>
              {/* Newest first: it matters most to how things are going now. */}
              {open.toReversed().map((s) => (
                <CheckInForm key={s.checkpoint_day} day={s.checkpoint_day} />
              ))}
              {rest.length > 0 && (
                <Card title={open.length ? "Sent and upcoming" : "Your check-ins"}>
                  <ul className="divide-y divide-line">
                    {rest.map((s) => (
                      <SurveyRow key={s.checkpoint_day} survey={s} />
                    ))}
                  </ul>
                </Card>
              )}
            </>
          );
        }}
      </Loaded>
    </div>
  );
}

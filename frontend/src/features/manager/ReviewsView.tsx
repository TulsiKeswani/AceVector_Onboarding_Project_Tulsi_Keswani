import { useState } from "react";
import { Link } from "react-router-dom";

import { useChange, useReviews } from "../../api/hooks";
import type { ReviewRating, ReviewRow } from "../../api/types";
import { facts, ratingName } from "../../components/ReviewFacts";
import { shortDate } from "../../components/format";
import { Button, Empty, Field, Loaded, Popup, inputStyle } from "../../components/ui";

function WriteReview({ person, onClose }: { person: ReviewRow; onClose: () => void }) {
  const change = useChange();
  const [rating, setRating] = useState<ReviewRating | null>(person.rating);
  const [summary, setSummary] = useState(person.summary ?? "");
  return (
    <Popup short title={`90-day review: ${person.full_name}`} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          change.save(
            {
              path: `/manager/joiners/${person.assignment_id}/review`,
              body: { rating, summary },
              success: "Review saved. HR can read it.",
            },
            onClose,
          );
        }}
      >
        <fieldset>
          <legend className="mb-2 text-sm font-medium">How did their 90 days go?</legend>
          <div className="flex flex-wrap gap-2">
            {(Object.keys(ratingName) as ReviewRating[]).map((option) => (
              <label
                key={option}
                className="flex min-h-10 cursor-pointer items-center gap-2 rounded-lg border border-line px-3 has-checked:border-brand has-checked:bg-canvas has-checked:font-semibold"
              >
                <input
                  type="radio"
                  name="rating"
                  required
                  checked={rating === option}
                  onChange={() => setRating(option)}
                />
                {ratingName[option]}
              </label>
            ))}
          </div>
        </fieldset>
        <Field
          label="Why, in one or two lines"
          hint="HR reads this. The new joiner does not. Leave out private feedback and anything they told you in confidence."
        >
          <textarea
            required
            rows={3}
            maxLength={500}
            className={inputStyle}
            value={summary}
            onChange={(event) => setSummary(event.target.value)}
          />
        </Field>
        <Button type="submit" busy={change.isPending}>
          Save review
        </Button>
      </form>
    </Popup>
  );
}

/** Everyone whose 90 days are over: what the plan shows, and the manager's own view. */
export function ReviewsView() {
  const [writing, setWriting] = useState<ReviewRow | null>(null);
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">90-day reviews</h1>
        <p className="text-muted">What each person did, and your view of how it went. HR reads your view.</p>
      </div>
      <Loaded query={useReviews()}>
        {({ people, next }) => (
          <>
            {people.length > 0 && (
              <div className="overflow-x-auto rounded-xl border border-line bg-white">
                <table className="w-full min-w-4xl text-left text-sm">
                  <thead className="border-b border-line text-muted">
                    <tr>
                      <th scope="col" className="px-4 py-3 font-medium">Joiner</th>
                      {facts.map(({ name }) => (
                        <th key={name} scope="col" className="px-3 py-3 font-medium">{name}</th>
                      ))}
                      <th scope="col" className="px-3 py-3 font-medium">Your review</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line align-top">
                    {people.map((person) => (
                      <tr key={person.assignment_id}>
                        <th scope="row" className="px-4 py-4 font-normal">
                          <Link
                            to={`/manager/joiners/${person.assignment_id}`}
                            className="font-semibold hover:underline"
                          >
                            {person.full_name}
                          </Link>
                          <span className="block text-muted">{person.designation}</span>
                        </th>
                        {facts.map(({ name, value, note }) => (
                          <td key={name} className="px-3 py-4">
                            <span className="whitespace-nowrap">{value(person)}</span>
                            {note?.(person) && <span className="block text-muted">{note(person)}</span>}
                          </td>
                        ))}
                        <td className="max-w-64 px-3 py-4">
                          {person.rating && (
                            <>
                              <span className="font-semibold">{ratingName[person.rating]}</span>
                              <span className="mb-2 block break-words text-muted">{person.summary}</span>
                            </>
                          )}
                          <Button
                            look={person.rating ? "secondary" : "primary"}
                            aria-label={`${person.rating ? "Change" : "Write"} review for ${person.full_name}`}
                            onClick={() => setWriting(person)}
                          >
                            {person.rating ? "Change" : "Write review"}
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {people.length === 0 && !next && <Empty>You have no new joiners to review.</Empty>}
            {next && (
              <p className="text-muted">
                Next: {next.full_name}’s review opens on {shortDate(next.opens_on)}, their Day 90.
              </p>
            )}
          </>
        )}
      </Loaded>
      {writing && <WriteReview person={writing} onClose={() => setWriting(null)} />}
    </div>
  );
}

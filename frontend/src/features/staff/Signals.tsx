import { Link } from "react-router-dom";

import type { Signal } from "../../api/types";

/** Why someone needs attention, with the tasks behind each reason. */
export function Signals({ signals, person }: {
  signals: Signal[];
  /** The page of the person this is about. Each task then opens there. */
  person?: string;
}) {
  return (
    <ul className="list-disc space-y-1 pl-5">
      {signals.map((signal) => (
        <li key={signal.code}>
          {signal.detail}
          {signal.tasks.length > 0 && (
            <span className="block text-sm text-muted">
              {person
                ? signal.tasks.map((title, i) => (
                    <span key={signal.task_ids[i]}>
                      {i > 0 && ", "}
                      <Link
                        to={`${person}?task=${signal.task_ids[i]}`}
                        className="underline underline-offset-2 hover:text-brand"
                      >
                        {title}
                      </Link>
                    </span>
                  ))
                : signal.tasks.join(", ")}
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}

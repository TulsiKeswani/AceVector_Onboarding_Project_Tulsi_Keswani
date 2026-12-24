import type { Signal } from "../../api/types";

/** Why someone needs attention, with the tasks behind each reason. */
export function Signals({ signals }: { signals: Signal[] }) {
  return (
    <ul className="list-disc space-y-1 pl-5">
      {signals.map((signal) => (
        <li key={signal.code}>
          {signal.detail}
          {signal.tasks.length > 0 && (
            <span className="block text-sm text-muted">{signal.tasks.join(", ")}</span>
          )}
        </li>
      ))}
    </ul>
  );
}

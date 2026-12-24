/** Progress so far, with a line at the point planned for today. */
export function Progress({ label, percent, expected }: {
  label: string;
  percent: number;
  expected: number;
}) {
  return (
    <>
      <div className="relative h-2.5 rounded-full bg-line">
        <div
          role="progressbar"
          aria-label={label}
          aria-valuenow={percent}
          aria-valuemin={0}
          aria-valuemax={100}
          className="h-full rounded-full bg-brand"
          style={{ width: `${percent}%` }}
        />
        <span
          aria-hidden
          className="absolute -top-1 h-4.5 w-0.5 bg-ink"
          style={{ left: `${expected}%` }}
        />
      </div>
      <p className="mt-2 text-sm">
        <span className="font-semibold">{percent}% complete</span>
        <span className="text-muted"> · {expected}% planned by today</span>
      </p>
    </>
  );
}

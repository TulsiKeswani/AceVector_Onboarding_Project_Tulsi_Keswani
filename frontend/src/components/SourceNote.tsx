/** Says plainly where an answer came from. */
export function SourceNote({ degraded, from = "your plan and company documents" }: {
  degraded: boolean;
  from?: string;
}) {
  return (
    <p className="mt-3 text-sm text-muted">
      {degraded
        ? `Basic answer from ${from}. The AI assistant is not available right now.`
        : `Written by AI from ${from}. Check anything important before you act on it.`}
    </p>
  );
}

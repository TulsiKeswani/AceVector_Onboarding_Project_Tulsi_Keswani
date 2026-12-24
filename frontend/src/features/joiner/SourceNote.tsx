/** Says plainly where an answer came from. */
export function SourceNote({ degraded }: { degraded: boolean }) {
  return (
    <p className="mt-3 text-sm text-muted">
      {degraded
        ? "Basic answer from your plan. The AI assistant is not available right now."
        : "Written by AI from your plan and company documents. Check anything important with a person."}
    </p>
  );
}

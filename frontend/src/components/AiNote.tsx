/** One quiet line under a message that AI can write. */
export function AiNote({ basic, from }: { basic?: boolean; from?: string }) {
  return (
    <p className="text-sm text-muted">
      {from && `From ${from}. `}
      {basic
        ? "AI is not available right now, so this is a basic draft from the records."
        : "AI can make mistakes. Please read before sending."}
    </p>
  );
}

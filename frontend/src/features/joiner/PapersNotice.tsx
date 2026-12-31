import { useChange } from "../../api/hooks";

/** Read once, before the first upload. It informs, so it asks for no agreement. */
export function PapersNotice({ keepDays, checker }: { keepDays: number; checker: string }) {
  const change = useChange();
  return (
    <section aria-label="Before you upload" className="space-y-3 rounded-lg border border-line bg-canvas p-4">
      <h4 className="font-semibold">Before you upload</h4>
      <ul className="list-disc space-y-1 pl-5">
        <li>
          <b>Why:</b> {checker} needs these papers to complete your joining.
        </li>
        <li>
          <b>Who can see them:</b> only you and {checker}. Each time someone else opens one, it is
          recorded.
        </li>
        <li>
          <b>How long:</b> the files are deleted {keepDays} days after your onboarding ends, unless
          HR has a reason to keep them longer.
        </li>
        <li>
          <b>Questions, or want one deleted earlier?</b> Ask HR.
        </li>
      </ul>
      <label className="flex min-h-10 cursor-pointer items-center gap-2 font-semibold">
        <input
          type="checkbox"
          className="size-4"
          checked={change.isPending}
          disabled={change.isPending}
          onChange={() =>
            change.save({
              path: "/me/papers-notice",
              body: { keep_days: keepDays },
              success: "Thank you. You can upload now.",
            })
          }
        />
        I have read this.
      </label>
    </section>
  );
}

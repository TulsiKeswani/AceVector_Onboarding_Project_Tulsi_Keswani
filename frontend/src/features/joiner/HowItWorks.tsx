import { useState } from "react";

import { Button } from "../../components/ui";

const tips = [
  ["Do one step at a time", "Open “Do this next”. It explains the step in simple words, with an example to copy."],
  ["Look for the red numbers", "They show that your manager, buddy or HR sent you something new."],
  ["Stuck? Just ask", "Press “Ask a question” any time, or write to your buddy on the Buddy tab."],
] as const;

/** Remembers on this computer that the tips were read. Without storage they simply show again. */
export function useTips(person: string) {
  const name = `tips-read:${person}`;
  const [open, setOpen] = useState(() => {
    try {
      return localStorage.getItem(name) === null;
    } catch {
      return true;
    }
  });
  const change = (next: boolean) => {
    setOpen(next);
    try {
      if (!next) localStorage.setItem(name, "yes");
    } catch {
      // Nothing to do: the tips will show next time.
    }
  };
  return [open, change] as const;
}

/** Shown on the first visit, so nobody has to be taught how to use this. */
export function HowItWorks({ onClose }: { onClose: () => void }) {
  return (
    <section aria-label="How this works" className="rounded-xl bg-brand-soft p-5">
      <h2 className="text-lg font-semibold">New here? Three things to know</h2>
      <ol className="mt-3 grid gap-4 md:grid-cols-3">
        {tips.map(([title, text], index) => (
          <li key={title} className="flex gap-3">
            <span
              aria-hidden
              className="grid size-7 shrink-0 place-items-center rounded-full bg-brand text-sm font-bold text-white"
            >
              {index + 1}
            </span>
            <span>
              <span className="block font-semibold">{title}</span>
              <span className="block text-muted">{text}</span>
            </span>
          </li>
        ))}
      </ol>
      <Button className="mt-4" onClick={onClose}>
        Got it
      </Button>
    </section>
  );
}

import { X } from "lucide-react";
import { type CSSProperties, useEffect, useLayoutEffect, useRef, useState } from "react";

import { Button } from "../../components/ui";

interface Stop {
  /** The part of the page it points at. Left out for the first and last words. */
  at?: string;
  title: string;
  text: string;
}

const stops: Stop[] = [
  {
    title: "Welcome! Let us show you around",
    text: "This is your place for your first 90 days. It takes one minute, and you can stop any time.",
  },
  {
    at: "plan",
    title: "Your full plan is here",
    text: "Every step until Day 90, and which ones are not started, in progress or completed. You do not need to read it all now.",
  },
  {
    at: "today",
    title: "Start here every day",
    text: "These are your tasks for today. Open one, and it tells you what to do in simple steps.",
  },
  {
    at: "meetings",
    title: "Your meetings",
    text: "Each one says when it is, where to go, what it is about and who planned it.",
  },
  {
    at: "overdue",
    title: "Then look at what is late",
    text: "Each late task says how to finish it. If someone else is holding it up, one button writes to them for you.",
  },
  {
    at: "tab:/documents",
    title: "Resources",
    text: "Files, links and company guides that help you do your work. A red number means something new came.",
  },
  {
    at: "tab:/my-manager",
    title: "Your manager",
    text: "The person you report to. They give you work, check it and tell you how you are doing.",
  },
  {
    at: "tab:/my-buddy",
    title: "Your buddy",
    text: "A friendly colleague. Ask them the small things you do not want to ask your manager.",
  },
  {
    at: "tab:/my-hr",
    title: "HR",
    text: "The team that looks after people: salary, leave, documents and company rules. You can write to them in private.",
  },
  {
    at: "tab:/check-ins",
    title: "Check-ins",
    text: "A few short questions about how you feel. You answer them on days 7, 14, 30, 60 and 90.",
  },
  {
    at: "ask",
    title: "Stuck? Ask here",
    text: "Type your question in your own words. You get an answer from your plan and the company guides.",
  },
  {
    title: "That is all you need",
    text: "Begin with the first task under Today. To see this again, press “Show me around”.",
  },
];

/** Remembers on this computer that the tour was seen. Without storage it simply shows again. */
export function useTour(person: string) {
  const name = `tour-seen:${person}`;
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
      // Nothing to do: the tour will show next time.
    }
  };
  return [open, change] as const;
}

const target = (at?: string) =>
  at ? document.querySelector<HTMLElement>(`[data-tour="${at}"]`) : null;

const GAP = 12;

/** Puts the words under the part they are about, or above it when there is no room. */
function place(box: DOMRect | null, height: number): CSSProperties {
  const width = Math.min(360, window.innerWidth - 2 * GAP);
  if (!box) {
    return { width, left: (window.innerWidth - width) / 2, top: Math.max(GAP, (window.innerHeight - height) / 2) };
  }
  const middle = box.left + box.width / 2 - width / 2;
  const left = Math.min(Math.max(GAP, middle), window.innerWidth - width - GAP);
  const below = box.bottom + 2 * GAP;
  const room = window.innerHeight - height - GAP;
  const above = box.top - height - 2 * GAP;
  // A part too tall to leave room gets the words over its end, so its title stays readable.
  const top = below <= room ? below : above >= GAP ? above : room;
  return { width, left, top };
}

/** A walk through the real page, one part at a time. Shown on the first visit. */
export function Tour({ onClose }: { onClose: () => void }) {
  const [shown, setShown] = useState<Stop[]>([]);
  // Once the page is there. Parts that are not on this person's page are left out.
  useEffect(() => setShown(stops.filter(({ at }) => !at || target(at))), []);
  return shown.length > 0 ? <Walk shown={shown} onClose={onClose} /> : null;
}

function Walk({ shown, onClose }: { shown: Stop[]; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const card = useRef<HTMLDivElement>(null);
  const [index, setIndex] = useState(0);
  const [box, setBox] = useState<DOMRect | null>(null);
  const [height, setHeight] = useState(0);
  const stop = shown[index]!;
  const last = index === shown.length - 1;

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    // The browser starts on the close button, where Enter would end the tour.
    element?.querySelector<HTMLElement>("[data-next]")?.focus();
    return () => element?.close();
  }, []);

  useLayoutEffect(() => {
    const part = target(stop.at);
    const tall = part && part.offsetHeight > window.innerHeight / 2;
    part?.scrollIntoView?.({ block: tall ? "start" : "center" });
    const measure = () => {
      setBox(part?.getBoundingClientRect() ?? null);
      setHeight(card.current?.offsetHeight ?? 0);
    };
    measure();
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => {
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
    };
  }, [stop]);

  return (
    <dialog
      ref={dialog}
      aria-labelledby="tour-title"
      aria-describedby="tour-text"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      className="fixed inset-0 m-0 h-dvh max-h-none w-screen max-w-none overflow-hidden bg-transparent backdrop:bg-transparent"
    >
      <div
        aria-hidden
        className="fixed rounded-xl shadow-[0_0_0_200vmax_rgb(4_30_46/0.65)] transition-all duration-300 motion-reduce:transition-none"
        style={
          box
            ? { left: box.left - 6, top: box.top - 6, width: box.width + 12, height: box.height + 12 }
            : { left: "50%", top: "50%", width: 0, height: 0 }
        }
      />
      <div
        ref={card}
        className="fixed rounded-xl bg-white p-5 text-ink shadow-xl transition-all duration-300 motion-reduce:transition-none"
        style={place(box, height)}
      >
        <div className="flex items-start justify-between gap-3">
          <h2 id="tour-title" className="text-lg font-semibold">
            {stop.title}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close the tour"
            className="-m-1 rounded-lg p-1 text-muted hover:bg-canvas"
          >
            <X size={18} aria-hidden />
          </button>
        </div>
        <p id="tour-text" aria-live="polite" className="mt-1">
          {stop.text}
        </p>
        <div className="mt-4 flex items-center justify-between gap-2">
          <span className="text-sm text-muted">
            {index + 1} of {shown.length}
          </span>
          <span className="flex gap-2">
            {index > 0 && (
              <Button look="secondary" onClick={() => setIndex(index - 1)}>
                Back
              </Button>
            )}
            <Button data-next onClick={() => (last ? onClose() : setIndex(index + 1))}>
              {last ? "Start" : "Next"}
            </Button>
          </span>
        </div>
      </div>
    </dialog>
  );
}

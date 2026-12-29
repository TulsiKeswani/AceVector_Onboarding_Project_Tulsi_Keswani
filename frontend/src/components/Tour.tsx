import { Sparkles, X } from "lucide-react";
import { type CSSProperties, useEffect, useLayoutEffect, useRef, useState } from "react";

import { Button } from "./ui";

export interface Stop {
  /** The part of the page it points at. Left out for the first and last words. */
  at?: string;
  title: string;
  text: string;
  /** What AI does here and how to use it. Only where AI really does it. */
  ai?: string;
}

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
export function Tour({ stops, onClose }: { stops: Stop[]; onClose: () => void }) {
  const [shown, setShown] = useState<Stop[]>([]);
  // Once the page is there. Parts that are not on this person's page are left out.
  useEffect(() => setShown(stops.filter(({ at }) => !at || target(at))), [stops]);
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
    // Parts of the page can still grow, such as a list that arrives late.
    const watch = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
    watch?.observe(document.body);
    if (part) watch?.observe(part);
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => {
      watch?.disconnect();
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
        <div id="tour-text" aria-live="polite" className="mt-1 space-y-3">
          <p>{stop.text}</p>
          {stop.ai && (
            <div className="rounded-lg bg-brand-soft p-3">
              <p className="flex items-center gap-1.5 font-semibold text-brand">
                <Sparkles size={16} aria-hidden /> AI helps you here
              </p>
              <p className="mt-1">{stop.ai}</p>
            </div>
          )}
        </div>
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

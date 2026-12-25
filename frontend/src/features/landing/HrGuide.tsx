import {
  Flag,
  KeyRound,
  ListChecks,
  type LucideIcon,
  MessageSquareText,
  RotateCcw,
  Send,
  Sparkles,
  TrendingUp,
  UserPlus,
} from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

const STEP_MS = 600;

interface Step {
  icon: LucideIcon;
  title: string;
  /** Kept to about two lines, because it opens in a small box. */
  text: string;
}

const steps: Step[] = [
  {
    icon: KeyRound,
    title: "Sign in",
    text: "Use your own account, or try the sample HR account.",
  },
  {
    icon: UserPlus,
    title: "Add a new joiner",
    text: "Enter their role, manager and joining date. Their 90-day plan is ready at once.",
  },
  {
    icon: Send,
    title: "Send their sign-up link",
    text: "Open the joiner, create a private link and send it, so they can set a password.",
  },
  {
    icon: ListChecks,
    title: "Finish HR and IT steps",
    text: "Under Work, complete the steps waiting on you and approve mandatory training.",
  },
  {
    icon: TrendingUp,
    title: "Follow everyone's progress",
    text: "See who is on track, what is late and who it is waiting on.",
  },
  {
    icon: Sparkles,
    title: "Ask what is stuck",
    text: "Get a short AI summary, or ask where the bottlenecks are.",
  },
  {
    icon: MessageSquareText,
    title: "Remind a manager",
    text: "Under Notes, review a suggested note, change it if you like, and send it.",
  },
  {
    icon: Flag,
    title: "Close the 90 days",
    text: "Review progress with the joiner and complete their 90-Day Milestone Check.",
  },
];

const still = () =>
  typeof IntersectionObserver === "undefined" ||
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * Shows how HR uses the dashboard, one step after another. The line runs on by itself, but waits
 * until the next step is on screen. Pointing at a step, or choosing it, explains it.
 */
export function HrGuide() {
  const [reached, setReached] = useState(() => (still() ? steps.length : 0));
  const [open, setOpen] = useState<number | null>(null);
  const list = useRef<HTMLOListElement>(null);
  const id = useId();

  useEffect(() => {
    const next = list.current?.children[reached];
    if (!next) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const observer = new IntersectionObserver(
      ([entry]) => {
        clearTimeout(timer);
        if (entry?.isIntersecting) timer = setTimeout(() => setReached(reached + 1), STEP_MS);
      },
      { threshold: 0.6 },
    );
    observer.observe(next);
    return () => {
      clearTimeout(timer);
      observer.disconnect();
    };
  }, [reached]);

  useEffect(() => {
    if (open === null) return;
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && setOpen(null);
    // On a phone there is no pointer to move away, so a tap elsewhere closes the box.
    const onTap = (event: PointerEvent) =>
      !list.current?.children[open]?.contains(event.target as Node) && setOpen(null);
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onTap);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onTap);
    };
  }, [open]);

  return (
    <section id="guide" aria-labelledby={`${id}-title`}>
      <div className="mb-3 flex min-h-11 flex-wrap items-center justify-between gap-x-4">
        <div>
          <h2 id={`${id}-title`} className="text-xl font-bold">
            How to use the HR dashboard
          </h2>
          <p className="text-sm text-ace-text">Point at a step, or tap it, to learn more.</p>
        </div>
        {!still() && (
          <button
            type="button"
            onClick={() => setReached(0)}
            className="inline-flex min-h-11 items-center gap-2 rounded-full px-3 text-sm font-semibold text-ace-petrol transition-colors duration-200 hover:bg-ace-soft"
          >
            <RotateCcw size={16} aria-hidden /> Play again
          </button>
        )}
      </div>
      <ol ref={list} className="grid auto-rows-fr">
        {steps.map(({ icon: Icon, title, text }, i) => {
          const on = i < reached;
          const current = i === reached - 1 && reached < steps.length;
          const left = i % 2 === 0;
          const shown = open === i;
          const below = i < steps.length - 2;
          return (
            <li
              key={title}
              onPointerEnter={(event) => event.pointerType === "mouse" && setOpen(i)}
              onPointerLeave={(event) => event.pointerType === "mouse" && setOpen(null)}
              className="relative min-h-16"
            >
              {i < steps.length - 1 && (
                <span
                  aria-hidden
                  className="absolute top-1/2 left-1/2 h-full w-1 -translate-x-1/2 bg-ace-line"
                >
                  <span
                    className={`block h-full origin-top bg-ace-red transition-transform ease-linear ${i < reached - 1 ? "scale-y-100 duration-0" : current ? "scale-y-100 duration-[600ms]" : "scale-y-0 duration-0"}`}
                  />
                </span>
              )}
              <button
                type="button"
                aria-describedby={shown ? `${id}-${i}` : undefined}
                onFocus={() => setOpen(i)}
                onBlur={() => setOpen(null)}
                onClick={() => setOpen(i)}
                className="grid h-full w-full grid-cols-[1fr_3rem_1fr] items-center gap-3 rounded-xl"
              >
                <span
                  aria-hidden
                  className={`relative z-10 col-start-2 row-start-1 grid size-12 place-items-center rounded-full border-4 transition duration-[260ms] ${on ? "border-ace-red bg-ace-petrol text-white" : "border-ace-line bg-white text-ace-text"} ${current ? "ace-pulse" : ""} ${shown ? "scale-110" : ""}`}
                >
                  <Icon size={20} />
                </span>
                <span
                  className={`row-start-1 flex items-center gap-2 leading-tight font-bold transition-colors duration-[260ms] ${left ? "col-start-1 justify-end text-right" : "col-start-3 text-left"} ${shown ? "text-ace-red-dark" : on ? "text-ace-navy" : "text-ace-text"}`}
                >
                  <span aria-hidden className={`font-display text-2xl font-semibold text-ace-red-dark ${left ? "order-2" : ""}`}>
                    {String(i + 1).padStart(2, "0")}
                  </span>
                  {title}
                </span>
              </button>
              {shown && (
                <div
                  className={`absolute z-20 w-76 max-w-full ${left ? "left-0" : "right-0"} ${below ? "top-full -mt-1 pt-2" : "bottom-full -mb-1 pb-2"}`}
                >
                  <p
                    id={`${id}-${i}`}
                    role="tooltip"
                    className="ace-enter relative rounded-xl bg-ace-navy px-4 py-3 text-sm text-white shadow-xl"
                  >
                    <span
                      aria-hidden
                      className={`absolute size-3 rotate-45 bg-ace-navy ${left ? "left-1/4" : "right-1/4"} ${below ? "-top-1.5" : "-bottom-1.5"}`}
                    />
                    {text}
                  </p>
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

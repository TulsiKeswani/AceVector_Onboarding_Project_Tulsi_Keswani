import {
  Flag,
  KeyRound,
  ListChecks,
  type LucideIcon,
  Send,
  ShieldAlert,
  Sparkles,
  TrendingUp,
  UserPlus,
} from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

/** Each step rests for a moment, then the line runs on to the next one. */
const REST_MS = 800;
const DRAW_MS = 1200;
const FIRST_MS = 500;
/** At the end everything stays lit for a while, then fades before the next round. */
const END_MS = 3000;
const FADE_MS = 700;
const FADING = -1;
const WAIT_MS: Record<number, number> = { [FADING]: FADE_MS, 0: FIRST_MS };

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
    title: "Add a candidate",
    text: "Choose their role, manager and start date. Their 90-day plan is ready at once.",
  },
  {
    icon: Send,
    title: "Welcome email goes out",
    text: "They get a private link by email to set a password. You can send it again if needed.",
  },
  {
    icon: ListChecks,
    title: "Finish HR and IT steps",
    text: "Under To do, complete the steps waiting on you and approve mandatory training.",
  },
  {
    icon: TrendingUp,
    title: "Follow everyone's progress",
    text: "See who is on track, what is late and who it is waiting on.",
  },
  {
    icon: Sparkles,
    title: "Read the AI brief",
    text: "See top risks with their evidence, or ask where the bottlenecks are.",
  },
  {
    icon: ShieldAlert,
    title: "Approve escalations",
    text: "Review the ready draft, change it if you like, and approve it. Nothing goes out by itself.",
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
 * Shows how HR uses the dashboard, one step after another. The line runs on by itself, again and
 * again, while the guide is on screen. Pointing at a step, or choosing it, explains it.
 */
export function HrGuide() {
  const [reached, setReached] = useState(() => (still() ? steps.length : 0));
  const [open, setOpen] = useState<number | null>(null);
  const paused = open !== null;
  const list = useRef<HTMLOListElement>(null);
  const id = useId();

  useEffect(() => {
    // It stands still while someone reads a step, and always for people who prefer less motion.
    if (!list.current || paused || still()) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const observer = new IntersectionObserver(
      ([entry]) => {
        clearTimeout(timer);
        if (!entry?.isIntersecting) return;
        const done = reached === steps.length;
        const wait = done ? END_MS : WAIT_MS[reached] ?? REST_MS + DRAW_MS;
        timer = setTimeout(() => setReached(done ? FADING : reached + 1), wait);
      },
      { threshold: 0.4 },
    );
    observer.observe(list.current);
    return () => {
      clearTimeout(timer);
      observer.disconnect();
    };
  }, [reached, paused]);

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
    <section
      id="guide"
      aria-labelledby={`${id}-title`}
      className="flex h-full flex-col"
    >
      <h2 id={`${id}-title`} className="text-xl font-bold">
        How to use the HR dashboard
      </h2>
      <p className="mb-5 text-sm text-ace-text">Point at a step, or tap it, to learn more.</p>
      <ol ref={list} className="grid flex-1 grid-rows-[repeat(7,minmax(4rem,1fr))_3rem]">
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
              className="relative"
            >
              {i < steps.length - 1 && (
                <span
                  aria-hidden
                  className="absolute top-6 left-1/2 h-full w-1 -translate-x-1/2 overflow-hidden bg-ace-line"
                >
                  <span
                    className={`block h-full bg-ace-red ease-in-out ${on ? "translate-y-0 transition-transform" : reached === FADING ? "opacity-0 transition-opacity duration-500" : "invisible -translate-y-full"}`}
                    style={on ? { transitionDuration: `${DRAW_MS}ms`, transitionDelay: `${REST_MS}ms` } : undefined}
                  />
                </span>
              )}
              <button
                type="button"
                aria-describedby={shown ? `${id}-${i}` : undefined}
                onFocus={() => setOpen(i)}
                onBlur={() => setOpen(null)}
                onClick={() => setOpen(i)}
                className="grid w-full grid-cols-[minmax(0,1fr)_3rem_minmax(0,1fr)] grid-rows-[3rem] items-center gap-2 sm:gap-3 rounded-xl"
              >
                <span
                  aria-hidden
                  className={`relative z-10 col-start-2 row-start-1 grid size-12 place-items-center rounded-full border-4 transition duration-500 ease-out ${on ? "border-ace-red bg-ace-petrol text-white" : "border-ace-line bg-white text-ace-text"} ${current ? "ace-pulse" : ""} ${shown ? "scale-110" : ""}`}
                >
                  <Icon size={20} />
                </span>
                <span
                  className={`row-start-1 flex items-center gap-2 text-sm leading-tight font-bold sm:text-base transition-colors duration-500 ease-out ${left ? "col-start-1 justify-end text-right" : "col-start-3 text-left"} ${shown ? "text-ace-red-dark" : on ? "text-ace-navy" : "text-ace-text"}`}
                >
                  <span aria-hidden className={`font-display text-xl sm:text-2xl font-semibold text-ace-red-dark ${left ? "order-2" : ""}`}>
                    {String(i + 1).padStart(2, "0")}
                  </span>
                  {title}
                </span>
              </button>
              {shown && (
                <div
                  className={`absolute z-20 w-76 max-w-full ${left ? "left-0" : "right-0"} ${below ? "top-12 pt-2" : "bottom-full -mb-1 pb-2"}`}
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

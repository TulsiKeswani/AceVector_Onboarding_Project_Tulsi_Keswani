import {
  Flag,
  KeyRound,
  ListChecks,
  type LucideIcon,
  MapPin,
  MessageSquareText,
  RotateCcw,
  Send,
  Sparkles,
  TrendingUp,
  UserPlus,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Heading, redButton } from "./parts";

const STEP_MS = 1100;

interface Step {
  icon: LucideIcon;
  title: string;
  text: string;
  /** Where to find it, using the same words as the dashboard. */
  where: string;
}

const steps: Step[] = [
  {
    icon: KeyRound,
    title: "Sign in",
    text: "Continue with the sample HR account, or use your own.",
    where: "At the top of this page",
  },
  {
    icon: UserPlus,
    title: "Add a new joiner",
    text: "Enter their name, department, role, manager and joining date. The 90-day plan for that role is ready at once.",
    where: "Overview, then Add new joiner",
  },
  {
    icon: Send,
    title: "Send their sign-up link",
    text: "Create a private link and send it to them, so they can set a password. Their manager sees them right away and chooses a buddy.",
    where: "Open the joiner, then Create sign-up link",
  },
  {
    icon: ListChecks,
    title: "Finish HR and IT steps",
    text: "Open a step, choose Start, then Mark as complete. When mandatory training such as POSH comes in for review, approve it.",
    where: "Work, then Waiting on you",
  },
  {
    icon: TrendingUp,
    title: "Follow everyone's progress",
    text: "See who is on track, what is late and who it is waiting on. Filter by department, stage or status.",
    where: "Overview and Joiners",
  },
  {
    icon: Sparkles,
    title: "Ask what is stuck",
    text: "Get a short AI summary, or ask a question such as “Where are the bottlenecks?”",
    where: "Write a summary, or Ask a question",
  },
  {
    icon: MessageSquareText,
    title: "Remind a manager",
    text: "Review a suggested note, change it if you like, and send it. Nothing goes out until you send it.",
    where: "Notes, then Review note",
  },
  {
    icon: Flag,
    title: "Close the 90 days",
    text: "Talk through the progress with the joiner and complete the 90-Day Milestone Check. Every action stays in their history.",
    where: "Open the joiner, then Tasks",
  },
];

const still = () =>
  typeof IntersectionObserver === "undefined" ||
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * Shows how HR uses the dashboard, one step after another. The line runs on by itself, but waits
 * until the next step is on screen, so people never miss a part of it.
 */
export function HrGuide() {
  const [reached, setReached] = useState(() => (still() ? steps.length : 0));
  const list = useRef<HTMLOListElement>(null);

  useEffect(() => {
    const next = list.current?.children[reached];
    if (!next) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const observer = new IntersectionObserver(
      ([entry]) => {
        clearTimeout(timer);
        if (entry?.isIntersecting) {
          timer = setTimeout(() => setReached(reached + 1), reached === 0 ? 300 : STEP_MS);
        }
      },
      { threshold: 0.6 },
    );
    observer.observe(next);
    return () => {
      clearTimeout(timer);
      observer.disconnect();
    };
  }, [reached]);

  return (
    <section id="guide" className="bg-white">
      <div className="mx-auto max-w-4xl px-4 py-14 sm:px-6">
        <Heading intro="Follow these steps in order the first time. After that, use any part when you need it.">
          How to use the HR dashboard
        </Heading>
        <ol ref={list} className="relative">
          {steps.map(({ icon: Icon, title, text, where }, i) => {
            const on = i < reached;
            const current = i === reached - 1 && reached < steps.length;
            const left = i % 2 === 0;
            return (
              <li
                key={title}
                className="relative grid grid-cols-[3.5rem_1fr] pb-6 last:pb-0 md:-mb-9 md:grid-cols-[1fr_5rem_1fr] md:pb-0 md:last:mb-0"
              >
                {i < steps.length - 1 && (
                  <span
                    aria-hidden
                    className="absolute top-7 -bottom-7 left-7 w-1 -translate-x-1/2 overflow-hidden rounded-full bg-ace-line md:bottom-2 md:left-1/2"
                  >
                    <span
                      className={`block h-full origin-top bg-ace-red transition-transform ease-linear ${i < reached - 1 ? "scale-y-100 duration-0" : current ? "scale-y-100 duration-[1100ms]" : "scale-y-0 duration-0"}`}
                    />
                  </span>
                )}
                <span
                  aria-hidden
                  className={`relative z-10 col-start-1 row-start-1 grid size-14 place-items-center justify-self-center rounded-full border-4 transition duration-[260ms] md:col-start-2 ${on ? "border-ace-red bg-ace-petrol text-white" : "border-ace-line bg-white text-ace-text"} ${current ? "ace-pulse" : ""}`}
                >
                  <Icon size={22} />
                </span>
                <div
                  className={`col-start-2 row-start-1 ml-3 rounded-2xl border bg-white p-5 transition duration-[260ms] md:ml-0 ${left ? "md:col-start-1" : "md:col-start-3"} ${on ? "border-ace-line shadow-md" : `border-ace-line opacity-60 ${left ? "md:-translate-x-2" : "md:translate-x-2"}`}`}
                >
                  <h3 className="flex items-baseline gap-3 text-xl font-bold">
                    <span aria-hidden className="font-display text-3xl font-semibold text-ace-red-dark">
                      {String(i + 1).padStart(2, "0")}
                    </span>
                    {title}
                  </h3>
                  <p className="mt-2">{text}</p>
                  <p className="mt-3 flex items-start gap-2 text-sm font-semibold text-ace-petrol">
                    <MapPin size={16} aria-hidden className="mt-0.5 shrink-0" />
                    <span>
                      <span className="sr-only">Where: </span>
                      {where}
                    </span>
                  </p>
                </div>
              </li>
            );
          })}
        </ol>
        <div className="mt-10 flex min-h-11 flex-wrap items-center justify-center gap-3">
          <a href="#sign-in" className={redButton}>
            Sign in and start
          </a>
          {!still() && (
            <button
              type="button"
              onClick={() => {
                setReached(0);
                list.current?.scrollIntoView();
              }}
              className="inline-flex min-h-11 items-center gap-2 rounded-full border border-ace-line px-5 font-semibold transition-colors duration-200 hover:bg-ace-soft"
            >
              <RotateCcw size={18} aria-hidden /> Play again
            </button>
          )}
        </div>
      </div>
    </section>
  );
}

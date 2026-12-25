import {
  CalendarCheck,
  CalendarClock,
  ClipboardCheck,
  Compass,
  LockKeyhole,
  PlayCircle,
  Route,
  ShieldCheck,
  Sparkles,
  UserPlus,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { Badge } from "../components/ui";
import { Bar, Brand, Heading, PrototypeNote, redButton, Reveal, RoleLinks, SampleFrame } from "../features/landing/parts";
import { RolePreview } from "../features/landing/RolePreview";
import { roleKeys, roles, signInPath } from "../features/landing/roles";
import { Walkthrough } from "../features/landing/Walkthrough";

const REPOSITORY = "https://github.com/TulsiKeswani/AceVector_Onboarding_Project_Tulsi_Keswani";

const links = [
  { href: "#how-it-works", label: "How It Works" },
  { href: "#roles", label: "Roles" },
  { href: "#guardrails", label: "Guardrails" },
];

const steps = [
  {
    icon: UserPlus,
    when: "Day 0",
    title: "Set up",
    text: "HR adds the new joiner and picks the manager. A fixed plan for that role is attached at once, with an owner and a due date for every step. The manager then chooses a buddy.",
  },
  {
    icon: Route,
    when: "Day 1 to 90",
    title: "Follow the plan",
    text: "The joiner sees what to do next and who can help, and books calls with their buddy. The manager sees only the people who need attention.",
  },
  {
    icon: ShieldCheck,
    when: "When something slips",
    title: "Step in safely",
    text: "Late mandatory training or a low check-in raises an alert with the reasons. AI can draft the message, but a person always decides and sends it.",
  },
];

const guardrails = [
  {
    icon: CalendarClock,
    title: "Dates never move silently",
    text: "A late step stays marked late. The rest of the plan carries on as agreed.",
  },
  {
    icon: ClipboardCheck,
    title: "One fixed plan per role",
    text: "Everyone in a role gets the same steps and owners. AI never rewrites the plan.",
  },
  {
    icon: Sparkles,
    title: "AI shows its reasons",
    text: "Answers point to the records they used. If AI is down, a rule-based answer takes over and says so.",
  },
  {
    icon: LockKeyhole,
    title: "Private by design",
    text: "No public rankings. Each role sees only what it needs, and important changes are recorded.",
  },
];

const starting = [
  "Choose your dashboard.",
  "Open a sample account in one click, or sign in with your own.",
  "Look around. Sign out any time to try another role.",
];

function Header() {
  return (
    <header className="sticky top-0 z-20 bg-ace-petrol text-white shadow-md">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <Brand />
        <nav aria-label="On this page" className="hidden gap-7 lg:flex">
          {links.map(({ href, label }) => (
            <a key={href} href={href} className="py-2 font-medium underline-offset-8 hover:underline">
              {label}
            </a>
          ))}
        </nav>
        <div className="flex items-center gap-2">
          <nav aria-label="Dashboards" className="hidden gap-1 xl:flex">
            {roleKeys.map((key) => (
              <Link
                key={key}
                to={signInPath(key)}
                className="rounded-full border border-white/30 px-3 py-1.5 text-sm font-medium transition-colors duration-200 hover:bg-white hover:text-ace-petrol"
              >
                {key === "manager" ? "Manager" : roles[key].name}
              </Link>
            ))}
          </nav>
          <Link to="/sign-in" className={`${redButton} whitespace-nowrap max-sm:hidden`}>
            Enter Workspace
          </Link>
          <Link to="/sign-in" className="rounded-full py-2 pl-2 font-semibold whitespace-nowrap sm:hidden">
            Sign in
          </Link>
        </div>
      </div>
    </header>
  );
}

function RiaCard() {
  return (
    <SampleFrame title="Ria's plan, Day 12" className="ace-enter">
      <p className="mb-2 flex justify-between">
        <span>10 of 20 steps done</span>
        <span className="font-bold">50%</span>
      </p>
      <Bar percent={50} />
      <ul className="mt-5 space-y-3">
        {[
          { icon: ShieldCheck, name: "POSH & PII Training", when: "Mandatory, was due on Day 7", tone: "bad", state: "Late" },
          { icon: CalendarCheck, name: "1:1 with your manager", when: "Day 15", tone: "brand", state: "Coming up" },
          { icon: Compass, name: "30-Day Experience Survey", when: "Day 31", tone: "neutral", state: "Later" },
        ].map(({ icon: Icon, name, when, tone, state }) => (
          <li key={name} className="flex items-center gap-3 rounded-xl border border-ace-line px-4 py-3">
            <Icon size={20} aria-hidden className="shrink-0 text-ace-petrol" />
            <span className="min-w-0 flex-1">
              <span className="block font-semibold">{name}</span>
              <span className="block text-sm text-ace-text">{when}</span>
            </span>
            <Badge tone={tone as "bad" | "brand" | "neutral"}>{state}</Badge>
          </li>
        ))}
      </ul>
    </SampleFrame>
  );
}

/** The first page a visitor sees. It explains the product and leads into the three dashboards. */
export function LandingPage() {
  const [playing, setPlaying] = useState(false);
  const story = useRef<HTMLElement>(null);
  useEffect(() => {
    document.title = "AceVector Onboarding | The first 90 days, made clear";
  }, []);

  return (
    <div className="landing min-h-dvh bg-white font-ace text-ace-navy">
      <a
        href="#main"
        className="sr-only z-30 rounded-full bg-white px-4 py-2 font-semibold focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Skip to content
      </a>
      <Header />
      <main id="main">
        <section className="bg-linear-to-br from-ace-navy to-ace-petrol text-white">
          <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-12 sm:px-6 lg:grid-cols-[1.1fr_1fr] lg:py-14">
            <div>
              <h1 className="font-display text-4xl leading-[1.12] font-semibold text-balance sm:text-[3.4rem]">
                The first 90 days, clear for everyone
              </h1>
              <p className="mt-4 text-lg text-white/90 sm:text-xl">
                One place where new joiners know what to do, managers know who needs help, and HR
                sees what is stuck.
              </p>
              <h2 className="mt-7 mb-3 font-bold">Start here: who are you?</h2>
              <RoleLinks className="max-w-xl" />
              <button
                type="button"
                onClick={() => {
                  setPlaying(true);
                  story.current?.scrollIntoView();
                }}
                className="mt-4 inline-flex min-h-11 items-center gap-2 rounded-full pr-3 text-left font-semibold underline-offset-4 hover:underline"
              >
                <PlayCircle size={24} aria-hidden className="shrink-0" /> New here? Watch the 60-second walkthrough
              </button>
            </div>
            <RiaCard />
          </div>
        </section>

        <section id="how-it-works" className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-20">
          <Heading intro="More than a checklist: every step has an owner, and help arrives before a small delay becomes a big one.">
            How it works in 3 steps
          </Heading>
          <ol className="grid gap-6 md:grid-cols-3">
            {steps.map(({ icon: Icon, when, title, text }, i) => (
              <li key={title}>
                <Reveal delay={i * 100} className="h-full rounded-2xl bg-ace-grey p-6">
                  <p className="flex items-center gap-3">
                    <span className="grid size-11 place-items-center rounded-full bg-ace-petrol text-white">
                      <Icon size={22} aria-hidden />
                    </span>
                    <span className="font-semibold text-ace-red-dark">{when}</span>
                  </p>
                  <h3 className="mt-4 font-display text-2xl font-semibold">
                    {i + 1}. {title}
                  </h3>
                  <p className="mt-2 text-ace-text">{text}</p>
                </Reveal>
              </li>
            ))}
          </ol>
        </section>

        <section id="roles" className="bg-ace-grey">
          <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-20">
            <Heading intro="Three dashboards share the same records. Choose one to see what it does.">
              What each person sees
            </Heading>
            <RolePreview />
          </div>
        </section>

        <section ref={story} id="walkthrough" className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-20">
          <Heading intro="Press play, or choose a day to see who did what.">Follow Ria from Day 0 to Day 90</Heading>
          <Walkthrough playing={playing} onPlaying={setPlaying} />
        </section>

        <section id="guardrails" className="bg-ace-navy text-white">
          <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-20">
            <Heading dark>
              Rules it <span className="text-ace-red">never breaks</span>
            </Heading>
            <ul className="grid gap-x-8 gap-y-10 sm:grid-cols-2 lg:grid-cols-4">
              {guardrails.map(({ icon: Icon, title, text }, i) => (
                <li key={title}>
                  <Reveal delay={i * 80}>
                    <Icon size={34} strokeWidth={1.5} aria-hidden />
                    <h3 className="mt-4 font-display text-xl font-semibold">{title}</h3>
                    <p className="mt-2 text-white/85">{text}</p>
                  </Reveal>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="bg-ace-soft">
          <div className="mx-auto grid max-w-6xl gap-10 px-4 py-16 sm:px-6 lg:grid-cols-2 lg:py-20">
            <div>
              <Heading>Ready to try it?</Heading>
              <ol className="space-y-4 text-lg">
                {starting.map((text, i) => (
                  <li key={text} className="flex gap-4">
                    <span aria-hidden className="grid size-8 shrink-0 place-items-center rounded-full bg-ace-petrol font-bold text-white">
                      {i + 1}
                    </span>
                    {text}
                  </li>
                ))}
              </ol>
              <p className="mt-6 text-ace-text">
                Joining the company? You do not need to sign up here. HR sends you a private link to
                set your password.
              </p>
            </div>
            <RoleLinks className="content-center" />
          </div>
        </section>
      </main>

      <footer className="bg-ace-navy text-white">
        <div className="mx-auto max-w-6xl space-y-6 px-4 py-10 sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-6">
            <Brand />
            <nav aria-label="More" className="flex flex-wrap gap-x-6 gap-y-2">
              {[
                ["AceVector website", "https://www.acevector.com/"],
                ["Setup guide", `${REPOSITORY}#readme`],
                ["Product brief", `${REPOSITORY}/blob/main/PRD.md`],
                ["Architecture", `${REPOSITORY}/blob/main/architecture.md`],
                ["Automated checks", `${REPOSITORY}/actions`],
              ].map(([name, href]) => (
                <a key={name} href={href} target="_blank" rel="noreferrer" className="underline-offset-4 hover:underline">
                  {name}
                </a>
              ))}
            </nav>
          </div>
          <p className="text-sm text-white/75">Built with React + Vite, FastAPI and Neon PostgreSQL.</p>
          <PrototypeNote className="text-white/75" />
        </div>
      </footer>
    </div>
  );
}

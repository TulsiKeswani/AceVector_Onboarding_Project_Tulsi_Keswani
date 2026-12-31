import { Pause, Play } from "lucide-react";
import { useEffect, useState } from "react";

const SCENE_MS = 10_000;

type Person = "HR" | "Ria" | "Manager" | "Buddy" | "IT" | "AI";

interface Scene {
  day: string;
  name: string;
  title: string;
  progress: number;
  did: [Person, string][];
}

/** Ria is a made-up joiner. Each scene follows the real plan and rules. */
const scenes: Scene[] = [
  {
    day: "Day 0",
    name: "Added by HR",
    title: "One form, and the full plan is ready",
    progress: 0,
    did: [
      ["HR", "Adds Ria with a role, a joining date and a manager. A fixed 20-step plan is attached."],
      ["Ria", "Gets a private link to set a password."],
      ["Manager", "Chooses a buddy for Ria."],
    ],
  },
  {
    day: "Day 1",
    name: "First day",
    title: "Ria knows exactly what to do",
    progress: 30,
    did: [
      ["Ria", "Opens the plan. Each step says what to do and who can help."],
      ["IT", "Has the laptop, tools and access as its own step."],
      ["AI", "Explains a step in simple words when Ria asks."],
    ],
  },
  {
    day: "Day 7",
    name: "Buddy call",
    title: "Small questions get answered early",
    progress: 40,
    did: [
      ["Ria", "Books a call from the times the buddy offered, and sends the first check-in."],
      ["Buddy", "Answers questions from the same Employee dashboard."],
      ["Ria", "Misses the mandatory training. It is marked late, and no other date moves."],
    ],
  },
  {
    day: "Day 15",
    name: "Risk check",
    title: "The manager hears about it in time",
    progress: 50,
    did: [
      ["Manager", "Gets one alert with the reasons: late training and a low Day 14 check-in."],
      ["AI", "Drafts an offer of support. It cannot send anything by itself."],
      ["Manager", "Edits the draft, sends it and meets Ria to agree goals."],
    ],
  },
  {
    day: "Day 30",
    name: "Check-in",
    title: "Back on track",
    progress: 80,
    did: [
      ["Ria", "Finishes the training and rates the month 4 out of 5."],
      ["Manager", "Gives feedback and confirms Ria can work independently."],
      ["HR", "Sees progress by department. Feedback says what to improve, never who said it without a name."],
    ],
  },
  {
    day: "Day 90",
    name: "Final review",
    title: "A clear finish, with a full record",
    progress: 100,
    did: [
      ["HR", "Reviews progress and next steps with Ria, then marks the review done."],
      ["Ria", "Shares feedback in the last survey."],
      ["HR", "Can look back at who did what, and when."],
    ],
  },
];

/** A guided story of one joiner. It plays like a short video, or people can click through it. */
export function Walkthrough({ playing, onPlaying }: {
  playing: boolean;
  onPlaying: (playing: boolean) => void;
}) {
  const [at, setAt] = useState(0);
  const scene = scenes[at]!;
  const last = at === scenes.length - 1;

  useEffect(() => {
    if (!playing) return;
    const timer = setTimeout(() => (last ? onPlaying(false) : setAt(at + 1)), SCENE_MS);
    return () => clearTimeout(timer);
  }, [playing, at, last, onPlaying]);

  const toggle = () => {
    if (!playing && last) setAt(0);
    onPlaying(!playing);
  };

  return (
    <div className="overflow-hidden rounded-3xl bg-ace-navy text-white shadow-xl">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/15 px-5 py-4 sm:px-8">
        <p className="font-semibold">
          Ria's first 90 days <span className="font-normal text-white/75">(a made-up example)</span>
        </p>
        <button
          type="button"
          onClick={toggle}
          className="inline-flex min-h-11 items-center gap-2 rounded-full bg-white px-5 font-semibold text-ace-navy transition-colors duration-200 hover:bg-ace-soft"
        >
          {playing ? <Pause size={18} aria-hidden /> : <Play size={18} aria-hidden />}
          {playing ? "Pause" : last ? "Play again" : "Play (60 seconds)"}
        </button>
      </div>

      <ol className="grid grid-cols-3 gap-x-2 gap-y-4 px-5 pt-6 sm:grid-cols-6 sm:px-8">
        {scenes.map(({ day, name }, i) => (
          <li key={day}>
            <button
              type="button"
              aria-current={i === at ? "step" : undefined}
              onClick={() => {
                onPlaying(false);
                setAt(i);
              }}
              className="w-full rounded-md pb-1 text-left"
            >
              <span aria-hidden className="mb-2 block h-1 overflow-hidden rounded-full bg-white/20">
                <span
                  key={`${at}-${playing}`}
                  className={`block h-full bg-ace-red ${i > at ? "w-0" : i === at && playing ? "ace-play" : "w-full"}`}
                />
              </span>
              <span className={`block font-bold ${i === at ? "" : "text-white/75"}`}>{day}</span>
              <span className={`block text-sm ${i === at ? "" : "text-white/75"}`}>{name}</span>
            </button>
          </li>
        ))}
      </ol>

      <div
        key={at}
        aria-live={playing ? "off" : "polite"}
        className="ace-enter grid gap-8 px-5 py-8 sm:px-8 lg:min-h-[21rem] lg:grid-cols-[1fr_1.5fr]"
      >
        <div>
          <p className="font-semibold text-white/75">{scene.day}</p>
          <h3 className="mt-1 font-display text-2xl font-semibold sm:text-3xl">{scene.title}</h3>
          <p className="mt-6 mb-2 flex max-w-xs justify-between text-sm">
            <span>Ria's plan</span>
            <span className="font-semibold">{scene.progress}% done</span>
          </p>
          <div aria-hidden className="h-2 max-w-xs overflow-hidden rounded-full bg-white/20">
            <div className="ace-grow h-full rounded-full bg-white" style={{ width: `${scene.progress}%` }} />
          </div>
        </div>
        <ul className="space-y-3">
          {scene.did.map(([who, what], i) => (
            <li
              key={what}
              className="ace-enter flex items-start gap-4 rounded-2xl bg-white/10 px-4 py-3.5"
              style={{ animationDelay: `${120 + i * 160}ms` }}
            >
              <span className="w-20 shrink-0 rounded-full bg-white px-2 py-0.5 text-center text-sm font-bold text-ace-petrol">
                {who}
              </span>
              <span>{what}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

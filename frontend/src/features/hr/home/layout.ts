import type { HomeLayout } from "../../../api/types";

/** Every card of the Home page, in its usual order. HR turns on the ones that are not usual. */
export const cards = {
  brief: { title: "Today's brief", about: "The few things that matter most, by AI", wide: true, usual: true },
  numbers: { title: "Numbers", about: "Four numbers you choose", wide: false, usual: true },
  needs: { title: "Needs you", about: "The 3 most urgent things in To do", wide: false, usual: true },
  behind: { title: "Why we are behind", about: "Departments with late steps", wide: false, usual: false },
  week: { title: "Next 7 days", about: "First days, reviews and check-ins", wide: false, usual: false },
  stages: { title: "Where people are", about: "How many people are in each stage", wide: false, usual: true },
  feelings: { title: "How joiners feel", about: "Also on the Departments page", wide: true, usual: false },
} as const;
export type CardName = keyof typeof cards;

export const numbers = {
  on_track: "On track",
  training: "Mandatory training",
  sessions: "Missed sessions",
  late_steps: "Late steps",
  finished_today: "Finished today",
  joiners: "Being onboarded",
} as const;
export type NumberName = keyof typeof numbers;

export interface Layout {
  cards: { name: CardName; shown: boolean }[];
  numbers: NumberName[];
}

export const usual: Layout = {
  cards: (Object.keys(cards) as CardName[]).map((name) => ({ name, shown: cards[name].usual })),
  numbers: ["on_track", "training", "sessions", "late_steps"],
};

/** Makes any saved layout fit the page of today: unknown parts go, and new cards join the end. */
export function fit(saved: HomeLayout | null | undefined): Layout {
  if (!Array.isArray(saved?.cards) || !Array.isArray(saved.numbers)) return usual;
  const seen = new Set<string>();
  const kept = saved.cards.filter(
    (card) => card && Object.hasOwn(cards, card.name) && !seen.has(card.name) && seen.add(card.name),
  ) as Layout["cards"];
  const chosen = [...new Set(saved.numbers)].filter((n) => Object.hasOwn(numbers, n)) as NumberName[];
  const rest = usual.numbers.filter((n) => !chosen.includes(n));
  const all = [
    ...kept.map(({ name, shown }) => ({ name, shown: shown === true })),
    ...usual.cards.filter(({ name }) => !seen.has(name)),
  ];
  return {
    cards: all.some((c) => c.shown) ? all : usual.cards,
    numbers: [...chosen, ...rest].slice(0, 4),
  };
}

export const same = (a: Layout, b: Layout) => JSON.stringify(a) === JSON.stringify(b);

/** Moves a card up or down by one place. */
export function move(layout: Layout, name: CardName, by: 1 | -1): Layout {
  const next = [...layout.cards];
  const at = next.findIndex((c) => c.name === name);
  const to = at + by;
  if (at < 0 || to < 0 || to >= next.length) return layout;
  [next[at], next[to]] = [next[to]!, next[at]!];
  return { ...layout, cards: next };
}

/** Puts a number in one of the four places. If it was in another place, the two swap. */
export function putNumber(layout: Layout, place: number, name: NumberName): Layout {
  const next = [...layout.numbers];
  const before = next.indexOf(name);
  if (before >= 0) next[before] = next[place]!;
  next[place] = name;
  return { ...layout, numbers: next };
}

/** Six columns, so one, two or three cards can always fill a row. */
export type Span = 2 | 3 | 4 | 6;

/** Much taller than the rest, so beside a short card they would leave it half empty. */
const tall = (name: CardName) => name === "stages" || name === "feelings";

/** The shown cards with the width of each. Every row is full, whatever is hidden or moved. */
export function arrange(layout: Layout): { name: CardName; span: Span }[] {
  const rows: CardName[][] = [];
  const size = (row: CardName[]) => row.reduce((sum, n) => sum + (cards[n].wide ? 2 : 1), 0);
  for (const { name, shown } of layout.cards) {
    if (!shown) continue;
    const row = rows.at(-1);
    if (row && tall(row[0]!) === tall(name) && size([...row, name]) <= 3) row.push(name);
    else rows.push([name]);
  }
  return rows.flatMap((row) =>
    row.map((name) => ({
      name,
      span: row.length === 1 ? 6 : size(row) === 2 ? 3 : cards[name].wide ? 4 : 2,
    })),
  );
}

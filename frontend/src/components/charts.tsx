import { ChartColumn, Table2 } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link } from "react-router-dom";

import type { Party } from "../api/types";
import { Card } from "./ui";

/** Finished work, late work, and the pale tone for what is still to come. */
export const chartColor = { main: "#0a6c9e", late: "#dc3c3d", soft: "#c3d5df" };

/** Each owner keeps one colour everywhere. Checked to be told apart with colour blindness. */
export const ownerColor: Record<Party, string> = {
  joiner: chartColor.main,
  manager: "#eb6834",
  buddy: "#1baa8a",
  hr: "#7d5bd0",
  it: "#d64c8c",
};

const groupColors = [chartColor.main, "#eb6834", "#1baa8a", "#7d5bd0", "#d64c8c"];

/** One colour for each group, in a fixed order. Any beyond the fifth share a grey. */
export const groupColor = (index: number) => groupColors[index] ?? "#8496a1";

/** The numbers behind a chart, also shown as a table for anyone who prefers one. */
export interface ChartTable {
  columns: string[];
  rows: (string | number)[][];
}

/** A chart with its title, legend, and a switch to the same numbers as a table. */
export function ChartCard({ title, note, legend, table, children, className = "" }: {
  title: string;
  note?: ReactNode;
  legend?: { label: string; color: string }[];
  table: ChartTable;
  children: ReactNode;
  className?: string;
}) {
  const [asTable, setAsTable] = useState(false);
  const Icon = asTable ? ChartColumn : Table2;
  return (
    <Card className={`flex flex-col ${className}`}>
      <div className="mb-4 flex items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold">{title}</h2>
          {note && <p className="text-sm text-muted">{note}</p>}
        </div>
        <button
          type="button"
          aria-pressed={asTable}
          aria-label={`Show ${title} as a table`}
          title={asTable ? "Show the chart" : "Show as a table"}
          onClick={() => setAsTable(!asTable)}
          className="-mt-1 -mr-1 shrink-0 rounded-full p-2.5 text-muted transition-colors hover:bg-canvas hover:text-ink"
        >
          <Icon size={18} aria-hidden />
        </button>
      </div>
      {asTable ? (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line text-left text-muted">
                {table.columns.map((name) => (
                  <th key={name} scope="col" className="py-2 pr-3 font-semibold">
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {table.rows.map(([name, ...values]) => (
                <tr key={name} className="border-b border-line last:border-b-0">
                  <th scope="row" className="py-2 pr-3 text-left font-semibold">
                    {name}
                  </th>
                  {values.map((value, i) => (
                    <td key={table.columns[i + 1]} className="py-2 pr-3 tabular-nums">
                      {value}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <>
          {legend && (
            <ul className="mb-3 flex flex-wrap gap-x-5 gap-y-1 text-sm">
              {legend.map(({ label, color }) => (
                <li key={label} className="flex items-center gap-2">
                  <span aria-hidden className="size-2.5 rounded-full" style={{ background: color }} />
                  {label}
                </li>
              ))}
            </ul>
          )}
          <div className="flex flex-1 flex-col justify-end">{children}</div>
        </>
      )}
    </Card>
  );
}

/** Extra detail beside a mark. Shown on hover and on keyboard focus of the mark around it. */
function Tip({ children, place }: { children: ReactNode; place: "start" | "middle" | "end" }) {
  const side = { start: "left-0", middle: "left-1/2 -translate-x-1/2", end: "right-0" }[place];
  return (
    <span
      className={`pointer-events-none absolute bottom-full z-10 mb-1 w-max max-w-52 rounded-lg bg-ace-navy px-3 py-2 text-left text-xs leading-relaxed whitespace-pre-line text-white opacity-0 shadow-lg transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100 ${side}`}
    >
      {children}
    </span>
  );
}

const placeOf = (index: number, count: number) =>
  index < count / 3 ? "start" : index >= (count * 2) / 3 ? "end" : "middle";

/** The smallest even number that fits, so the middle line is a whole number too. */
export const countScale = (values: number[]) => Math.max(2, Math.ceil(Math.max(0, ...values) / 2) * 2);

/** Faint lines with their values, behind the marks. */
function Grid({ max, unit = "" }: { max: number; unit?: string }) {
  return [max, max / 2, 0].map((tick, i) => (
    <span
      key={tick}
      aria-hidden
      className="absolute inset-x-0 flex -translate-y-1/2 items-center gap-2 text-xs text-muted"
      style={{ top: `${i * 50}%` }}
    >
      <span className="w-8 shrink-0 text-right tabular-nums">
        {tick}
        {unit}
      </span>
      <span className="h-px flex-1 bg-line" />
    </span>
  ));
}

export interface Column {
  label: string;
  /** One value per colour. */
  values: number[];
  tip: string;
  to?: string;
}

/** Upright bars on one shared scale. `stacked` piles the values of one column up. */
export function Columns({ items, max, unit = "", colors = [chartColor.main], stacked, tall }: {
  items: Column[];
  max: number;
  unit?: string;
  colors?: string[];
  stacked?: boolean;
  tall?: boolean;
}) {
  const height = tall ? "h-72" : "h-44";
  const number = (value: number) => (
    <span className="absolute inset-x-0 -top-5 flex justify-center text-sm font-bold">
      {value}
      {unit}
    </span>
  );
  const pile = (values: number[]) => {
    const total = values.reduce((sum, v) => sum + v, 0);
    return (
      <span
        className="relative flex w-3/5 max-w-9 flex-col-reverse gap-0.5"
        style={{ height: `${(total / max) * 100}%` }}
      >
        {total > 0 && number(total)}
        {values.map(
          (value, i) =>
            value > 0 && (
              <span
                key={colors[i]}
                aria-hidden
                className="ace-rise block min-h-0 rounded-sm transition-opacity group-hover:opacity-80"
                style={{ background: colors[i], flex: value }}
              />
            ),
        )}
      </span>
    );
  };
  const bars = ({ values }: Column) => (
    <span className={`flex ${height} items-end justify-center gap-0.5`}>
      {stacked
        ? pile(values)
        : values.map((value, i) => (
            <span
              key={colors[i]}
              className="relative block w-2/5 max-w-9"
              style={{ height: `${(value / max) * 100}%` }}
            >
              {number(value)}
              <span
                aria-hidden
                className="ace-rise block h-full rounded-t transition-opacity group-hover:opacity-80"
                style={{ background: colors[i] }}
              />
            </span>
          ))}
    </span>
  );
  return (
    <div className="relative pt-5">
      <div className={`absolute inset-x-0 top-5 ${height}`}>
        <Grid max={max} unit={unit} />
      </div>
      <ul className="relative ml-10 flex">
        {items.map((item, i) => {
          const content = (
            <>
              <Tip place={placeOf(i, items.length)}>{item.tip}</Tip>
              {bars(item)}
              <span className="mt-2 block px-0.5 text-center text-xs leading-tight font-semibold break-words">
                {item.label}
              </span>
            </>
          );
          const shape = "group relative block h-full rounded-lg";
          return (
            <li key={item.label} className="min-w-0 flex-1">
              {item.to ? (
                <Link to={item.to} className={`${shape} hover:bg-canvas/70`}>
                  {content}
                </Link>
              ) : (
                <span className={shape}>{content}</span>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** One measure over time. The latest point is marked, and each point explains itself on hover. */
export function AreaLine({ points, max, unit = "", describe }: {
  points: { label: string; value: number; tip: string }[];
  max: number;
  unit?: string;
  describe: string;
}) {
  // Each point sits in the middle of its own equal strip, so hovering lines up with it.
  const x = (i: number) => ((i + 0.5) / points.length) * 100;
  const y = (value: number) => 100 - (value / max) * 100;
  const line = points.map((p, i) => `${i ? "L" : "M"}${x(i)} ${y(p.value)}`).join(" ");
  const last = points.length - 1;
  // Only as many dates as fit, always keeping the latest. A phone shows every second one.
  const every = Math.ceil(points.length / 8);
  return (
    <div className="relative pt-5" role="img" aria-label={describe}>
      <div className="absolute inset-x-0 top-5 h-64">
        <Grid max={max} unit={unit} />
      </div>
      <div className="relative ml-10">
        <div className="relative h-64">
          <svg
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            aria-hidden
            className="ace-reveal absolute inset-0 h-full w-full overflow-visible"
          >
            <path
              d={`${line} L${x(last)} 100 L${x(0)} 100 Z`}
              fill={chartColor.main}
              fillOpacity={0.12}
            />
            <path
              d={line}
              fill="none"
              stroke={chartColor.main}
              strokeWidth={2.5}
              strokeLinejoin="round"
              strokeLinecap="round"
              vectorEffect="non-scaling-stroke"
            />
          </svg>
          <div className="absolute inset-0 flex">
            {points.map((point, i) => (
              <span key={point.label} className="group relative flex-1">
                <span
                  aria-hidden
                  className="absolute inset-y-0 left-1/2 w-px bg-muted opacity-0 group-hover:opacity-40"
                />
                <span className="absolute inset-x-0" style={{ top: `${y(point.value)}%` }}>
                  <span
                    aria-hidden
                    className={`absolute left-1/2 size-3 -translate-1/2 rounded-full border-2 border-white group-hover:opacity-100 ${i === last ? "" : "opacity-0"}`}
                    style={{ background: chartColor.main }}
                  />
                  {i === last && (
                    <span className="absolute -top-7 left-1/2 -translate-x-1/2 text-sm font-bold group-hover:opacity-0">
                      {point.value}
                      {unit}
                    </span>
                  )}
                  <span className="absolute inset-x-0 -top-2">
                    <Tip place={placeOf(i, points.length)}>{point.tip}</Tip>
                  </span>
                </span>
              </span>
            ))}
          </div>
        </div>
        <div aria-hidden className="mt-2 flex text-center text-xs font-semibold">
          {points.map(({ label }, i) => (
            <span
              key={label}
              className={`flex w-0 flex-1 justify-center whitespace-nowrap ${(last - i) % every ? "invisible" : (last - i) % (every * 2) ? "max-sm:invisible" : ""}`}
            >
              {label}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

export interface Slice {
  label: string;
  value: number;
  color: string;
  note?: string;
  to?: string;
}

const RADIUS = 42;
const ROUND = 2 * Math.PI * RADIUS;

/** Parts of one whole. The list beside it names every part, so colour is never the only clue. */
export function Donut({ slices, unit, dark }: {
  slices: Slice[];
  /** What is being counted, for example "joiners". */
  unit: string;
  dark?: boolean;
}) {
  const [active, setActive] = useState<string | null>(null);
  const total = slices.reduce((sum, s) => sum + s.value, 0);
  const drawn = slices.filter((s) => s.value > 0);
  const shown = drawn.find((s) => s.label === active);
  const gap = drawn.length > 1 ? 2.5 : 0;
  let before = 0;
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-5">
      <div className="relative size-44">
        <svg viewBox="0 0 100 100" aria-hidden className="ace-turn h-full w-full -rotate-90">
          {drawn.map(({ label, value, color }) => {
            const length = (value / total) * ROUND;
            const offset = -before;
            before += length;
            return (
              <circle
                key={label}
                cx={50}
                cy={50}
                r={RADIUS}
                fill="none"
                stroke={color}
                strokeWidth={active === label ? 15 : 12}
                strokeDasharray={`${Math.max(length - gap, 1)} ${ROUND}`}
                strokeDashoffset={offset - gap / 2}
                opacity={shown && active !== label ? 0.35 : 1}
                className="transition-all duration-200"
                onMouseEnter={() => setActive(label)}
                onMouseLeave={() => setActive(null)}
              />
            );
          })}
        </svg>
        <span className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="text-4xl leading-none font-bold">{shown ? shown.value : total}</span>
          <span className={`mt-1 max-w-24 text-sm ${dark ? "text-white/80" : "text-muted"}`}>
            {shown ? shown.label : unit}
          </span>
        </span>
      </div>
      <ul className="w-full space-y-0.5">
        {slices.map(({ label, value, color, note, to }) => {
          const row = (
            <>
              <span aria-hidden className="size-3 rounded-full" style={{ background: color }} />
              <span className="flex-1 text-sm">{label}</span>
              {note && (
                <span className={`text-sm ${dark ? "text-white/70" : "text-muted"}`}>{note}</span>
              )}
              <span className="min-w-6 text-right font-bold tabular-nums">{value}</span>
            </>
          );
          const shape = "flex items-center gap-2.5 rounded-lg px-2 py-1.5";
          const point = {
            onMouseEnter: () => setActive(label),
            onMouseLeave: () => setActive(null),
          };
          return (
            <li key={label}>
              {to ? (
                <Link
                  to={to}
                  {...point}
                  onFocus={point.onMouseEnter}
                  onBlur={point.onMouseLeave}
                  className={`${shape} ${dark ? "hover:bg-white/10 focus-visible:outline-white" : "hover:bg-canvas"}`}
                >
                  {row}
                </Link>
              ) : (
                <span {...point} className={shape}>
                  {row}
                </span>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** A small circle that fills with progress. The number stands beside it. */
export function Ring({ percent }: { percent: number }) {
  return (
    <svg viewBox="0 0 100 100" aria-hidden className="size-12 -rotate-90">
      <circle cx={50} cy={50} r={RADIUS} fill="none" strokeWidth={14} className="stroke-ace-soft" />
      <circle
        cx={50}
        cy={50}
        r={RADIUS}
        fill="none"
        stroke={chartColor.main}
        strokeWidth={14}
        strokeLinecap="round"
        strokeDasharray={`${(percent / 100) * ROUND} ${ROUND}`}
      />
    </svg>
  );
}

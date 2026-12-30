import { ArrowDown, ArrowUp } from "lucide-react";

import { Button, Drawer, Field, Section, inputStyle } from "../../../components/ui";
import {
  type CardName,
  type Layout,
  type NumberName,
  cards,
  move,
  numbers,
  putNumber,
  same,
  usual,
} from "./layout";

const places = ["Top left", "Top right", "Bottom left", "Bottom right"];
const arrow =
  "rounded-lg p-2 text-brand hover:bg-canvas disabled:cursor-not-allowed disabled:opacity-30";

/** What HR sees on Home, and where. The page behind changes at once, but only Save keeps it. */
export function Customize({ layout, saved, busy, onlyHere, onChange, onSave, onClose }: {
  layout: Layout;
  saved: Layout;
  busy: boolean;
  /** For the shared sample account. */
  onlyHere: boolean;
  onChange: (layout: Layout) => void;
  onSave: () => void;
  onClose: () => void;
}) {
  const shown = layout.cards.filter((c) => c.shown).length;
  const toggle = (name: CardName) =>
    onChange({
      ...layout,
      cards: layout.cards.map((c) => (c.name === name ? { ...c, shown: !c.shown } : c)),
    });
  return (
    <Drawer
      title="Customize your Home"
      onClose={onClose}
      footer={
        <div className="flex flex-wrap items-center gap-3">
          <Button busy={busy} disabled={same(layout, saved)} onClick={onSave}>
            Save
          </Button>
          <Button look="quiet" disabled={same(layout, usual)} onClick={() => onChange(usual)}>
            Use the usual layout
          </Button>
        </div>
      }
    >
      <p className="text-muted">
        Tick what you want to see. Use the arrows to move a card up or down.{" "}
        {onlyHere
          ? "This is a shared sample account, so your layout stays in this browser."
          : "Only your own Home page changes."}
      </p>
      <Section title="Cards">
        <ul className="divide-y divide-line">
          {layout.cards.map(({ name, shown: on }, n) => (
            <li key={name} className="flex items-center gap-2 py-2">
              <label className="flex min-w-0 flex-1 items-start gap-3">
                <input
                  type="checkbox"
                  checked={on}
                  disabled={on && shown === 1}
                  onChange={() => toggle(name)}
                  className="mt-1 size-4"
                />
                <span>
                  <span className="block font-medium">{cards[name].title}</span>
                  <span className="block text-sm text-muted">{cards[name].about}</span>
                </span>
              </label>
              <button
                type="button"
                aria-label={`Move ${cards[name].title} up`}
                disabled={n === 0}
                onClick={() => onChange(move(layout, name, -1))}
                className={arrow}
              >
                <ArrowUp size={18} aria-hidden />
              </button>
              <button
                type="button"
                aria-label={`Move ${cards[name].title} down`}
                disabled={n === layout.cards.length - 1}
                onClick={() => onChange(move(layout, name, 1))}
                className={arrow}
              >
                <ArrowDown size={18} aria-hidden />
              </button>
            </li>
          ))}
        </ul>
        {shown === 1 && <p className="mt-2 text-sm text-muted">At least one card stays.</p>}
      </Section>
      {layout.cards.some((c) => c.name === "numbers" && c.shown) && (
        <Section title="Your four numbers">
          <div className="grid grid-cols-2 gap-4">
            {places.map((place, n) => (
              <Field key={place} label={place}>
                <select
                  value={layout.numbers[n]}
                  onChange={(event) =>
                    onChange(putNumber(layout, n, event.target.value as NumberName))
                  }
                  className={inputStyle}
                >
                  {Object.entries(numbers).map(([name, title]) => (
                    <option key={name} value={name}>
                      {title}
                    </option>
                  ))}
                </select>
              </Field>
            ))}
          </div>
        </Section>
      )}
      <p className="text-sm text-muted">
        If you hide a card with something urgent, one line at the top of Home still tells you.
      </p>
    </Drawer>
  );
}

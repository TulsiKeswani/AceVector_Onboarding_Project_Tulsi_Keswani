import { Check, Copy } from "lucide-react";
import { type ReactNode, useState } from "react";

import type { Guide, Task } from "../../api/types";
import { SourceNote } from "../../components/SourceNote";
import { useToast } from "../../components/Toast";
import { Button, Section } from "../../components/ui";

/** Ticks are only a help for the person reading, so they stay on this device. */
function useTicks(taskId: string) {
  const name = `guide-ticks:${taskId}`;
  const [ticks, setTicks] = useState<number[]>(() => {
    try {
      const saved: unknown = JSON.parse(localStorage.getItem(name) ?? "[]");
      return Array.isArray(saved) ? saved.filter((n) => typeof n === "number") : [];
    } catch {
      return [];
    }
  });
  const toggle = (step: number) => {
    const next = ticks.includes(step) ? ticks.filter((n) => n !== step) : [...ticks, step];
    setTicks(next);
    try {
      localStorage.setItem(name, JSON.stringify(next));
    } catch {
      // Without storage the ticks last until the page is closed.
    }
  };
  return [ticks, toggle] as const;
}

function Steps({ task, guide }: { task: Task; guide: Guide }) {
  const [ticks, toggle] = useTicks(task.id);
  const own = task.responsible === "joiner" && task.status !== "completed";
  return (
    <ol className="space-y-3">
      {guide.steps.map((step, index) => {
        const ticked = own && ticks.includes(index);
        const number = (
          <span
            aria-hidden
            className={`grid size-8 shrink-0 place-items-center rounded-full text-sm font-bold ${ticked ? "bg-good text-white" : "bg-brand-soft text-brand"}`}
          >
            {ticked ? <Check size={16} strokeWidth={3} /> : index + 1}
          </span>
        );
        const text = (
          <span className="min-w-0">
            <span className="block font-semibold">{step.do}</span>
            {step.how && <span className="block text-muted">{step.how}</span>}
          </span>
        );
        return (
          <li key={step.do}>
            {own ? (
              <label className="flex cursor-pointer gap-3 rounded-lg border border-line p-3 hover:bg-canvas has-focus-visible:outline-2 has-focus-visible:outline-brand">
                <input
                  type="checkbox"
                  className="sr-only"
                  checked={ticked}
                  onChange={() => toggle(index)}
                  aria-label={step.do}
                />
                {number}
                {text}
              </label>
            ) : (
              <div className="flex gap-3 p-1">
                {number}
                {text}
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}

function Example({ title, text }: { title: string; text: string }) {
  const toast = useToast();
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      toast("Copied. Now fill in the parts in [brackets].");
    } catch {
      toast("We could not copy it. Please select the text and copy it.", "error");
    }
  };
  return (
    <Section title={title}>
      <div className="rounded-lg bg-canvas p-4">
        <p className="break-words whitespace-pre-line">{text}</p>
        <Button look="secondary" className="mt-3" onClick={copy}>
          <Copy size={16} aria-hidden /> Copy
        </Button>
      </div>
    </Section>
  );
}

/** Explains the whole task in simple words. `children` is what they need before they start. */
export function TaskGuide({ task, guide, children }: {
  task: Task;
  guide: Guide;
  children: ReactNode;
}) {
  const byAi = guide.source === "groq" || guide.source === "gemini";
  return (
    <>
      <Section title="What this is">
        <p>{guide.about}</p>
      </Section>
      {children}
      {byAi && task.steps.length > 0 && (
        <Section title="Parts of this task">
          <ul className="list-disc space-y-1 pl-5">
            {task.steps.map((part) => (
              <li key={part}>{part}</li>
            ))}
          </ul>
        </Section>
      )}
      <Section title={task.responsible === "joiner" ? "How to do it" : "What happens"}>
        <Steps task={task} guide={guide} />
      </Section>
      {guide.words.length > 0 && (
        <Section title="Words you may not know">
          <dl className="space-y-2">
            {guide.words.map(({ word, meaning }) => (
              <div key={word}>
                <dt className="inline font-semibold">{word}: </dt>
                <dd className="inline text-muted">{meaning}</dd>
              </div>
            ))}
          </dl>
        </Section>
      )}
      {guide.example_text && <Example title={guide.example_title} text={guide.example_text} />}
      <Section title="You are done when">
        <p>{guide.done}</p>
        {byAi && <SourceNote degraded={false} from="this task and general knowledge" />}
      </Section>
    </>
  );
}

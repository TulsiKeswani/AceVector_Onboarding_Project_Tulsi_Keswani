import { useMutation } from "@tanstack/react-query";
import { type FormEvent, type ReactNode, useState } from "react";

import { api } from "../api/client";
import { SourceNote } from "./SourceNote";
import { Button, Drawer, inputStyle } from "./ui";

/** Asks the assistant one question and shows where the answer came from. */
export function AskDrawer<T extends { answer: string; degraded: boolean }>({
  title,
  path,
  examples,
  from,
  onClose,
  children,
}: {
  title: string;
  path: string;
  examples: string[];
  /** What answers are based on, in plain words. */
  from: string;
  onClose: () => void;
  /** Sources and next steps under the answer. */
  children: (answer: T) => ReactNode;
}) {
  const [question, setQuestion] = useState("");
  const ask = useMutation({
    mutationFn: (text: string) => api.post<T>(path, { question: text }),
  });
  const send = (text: string) => {
    setQuestion(text);
    ask.mutate(text);
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (question.trim().length > 1) send(question.trim());
  };

  return (
    <Drawer title={title} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <label className="block">
          <span className="mb-1 block text-sm font-medium">Your question</span>
          <textarea
            rows={2}
            maxLength={500}
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            className={inputStyle}
          />
        </label>
        <Button type="submit" busy={ask.isPending} disabled={question.trim().length < 2}>
          Ask
        </Button>
        <p className="text-sm text-muted">Please do not include private or medical details.</p>
      </form>

      {!ask.data && !ask.isPending && (
        <div>
          <h3 className="mb-2 font-semibold">Try one of these</h3>
          <div className="flex flex-col items-start gap-2">
            {examples.map((example) => (
              <Button key={example} look="secondary" onClick={() => send(example)}>
                {example}
              </Button>
            ))}
          </div>
        </div>
      )}

      <div aria-live="polite">
        {ask.isPending && <p className="text-muted">Looking for the answer…</p>}
        {ask.isError && (
          <p role="alert" className="rounded-lg bg-bad-soft px-4 py-3 text-bad">
            {ask.error.message}
          </p>
        )}
        {ask.data && !ask.isPending && (
          <div className="space-y-4 rounded-lg bg-brand-soft p-4">
            <p className="break-words whitespace-pre-line">{ask.data.answer}</p>
            {children(ask.data)}
            <SourceNote degraded={ask.data.degraded} from={from} />
          </div>
        )}
      </div>
    </Drawer>
  );
}

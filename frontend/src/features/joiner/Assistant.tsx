import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api } from "../../api/client";
import type { Answer } from "../../api/types";
import { Button, Drawer, inputStyle } from "../../components/ui";
import { SourceNote } from "./SourceNote";

const examples = [
  "What should I complete this week?",
  "What is POSH training?",
  "Who do I contact about a laptop problem?",
];

export function Assistant({ onClose, onOpenTask }: {
  onClose: () => void;
  onOpenTask: (id: string) => void;
}) {
  const [question, setQuestion] = useState("");
  const ask = useMutation({
    mutationFn: (text: string) => api.post<Answer>("/assistant/ask", { question: text }),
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
    <Drawer title="Ask about your onboarding" onClose={onClose}>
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
        {ask.isPending && <p className="text-muted">Looking through your plan…</p>}
        {ask.isError && (
          <p role="alert" className="rounded-lg bg-bad-soft px-4 py-3 text-bad">
            {ask.error.message}
          </p>
        )}
        {ask.data && !ask.isPending && (
          <div className="space-y-4 rounded-lg bg-brand-soft p-4">
            <p>{ask.data.answer}</p>
            {ask.data.suggested_tasks.length > 0 && (
              <div className="flex flex-col items-start gap-2">
                {ask.data.suggested_tasks.map((task) => (
                  <Button key={task.id} look="secondary" onClick={() => onOpenTask(task.id)}>
                    Open {task.title}
                  </Button>
                ))}
              </div>
            )}
            {ask.data.citations.length > 0 && (
              <p className="text-sm text-muted">
                Based on: {ask.data.citations.map((c) => c.title).join(", ")}
              </p>
            )}
            <SourceNote degraded={ask.data.degraded} />
          </div>
        )}
      </div>
    </Drawer>
  );
}

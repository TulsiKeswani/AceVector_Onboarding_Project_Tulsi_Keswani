import { useMutation } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import { useEffect, useState } from "react";

import { api } from "../../api/client";
import { type TemplateHome, useChange } from "../../api/hooks";
import type { Idea, Ideas, Template } from "../../api/types";
import { partName, planDay } from "../../components/format";
import { Button, Drawer, Empty } from "../../components/ui";
import { inShort } from "./automatic";

const count = (n: number) => `${n} ${n === 1 ? "step" : "steps"}`;

/** Steps suggested for a role. The person chooses, and only those are added. */
export function IdeasDrawer({ home, template, onClose }: {
  home: TemplateHome;
  template: Template;
  onClose: () => void;
}) {
  const base = `${home}/${template.key}/ideas`;
  const change = useChange();
  const [seen, setSeen] = useState<string[]>([]);
  const [chosen, setChosen] = useState<string[]>([]);
  const { mutate, data, error, isPending } = useMutation({
    mutationFn: (skip: string[]) => api.post<Ideas>(base, { seen: skip }),
    onSuccess: ({ ideas }) => {
      setSeen((before) => [...before, ...ideas.map((i) => i.title)].slice(-40));
      setChosen([]);
    },
  });
  // Opening this window is the request for ideas.
  useEffect(() => mutate([]), [mutate]);

  const toggle = (title: string) =>
    setChosen((now) => (now.includes(title) ? now.filter((t) => t !== title) : [...now, title]));
  const add = (ideas: Idea[]) =>
    change.save(
      {
        path: `${base}/add`,
        body: {
          tasks: ideas
            .filter((i) => chosen.includes(i.title))
            // Left out when sent: where an idea came from is only shown here.
            .map((i) => ({ ...i, from_role: undefined })),
        },
        success: `${count(chosen.length)} added`,
      },
      onClose,
    );
  const ideas = data?.ideas ?? [];

  return (
    <Drawer
      wide
      title={`Step ideas for ${template.designation}`}
      onClose={onClose}
      footer={
        !isPending && ideas.length > 0 ? (
          <div className="flex flex-wrap items-center gap-3">
            <Button
              busy={change.isPending}
              disabled={chosen.length === 0}
              onClick={() => add(ideas)}
            >
              {chosen.length === 0 ? "Choose steps to add" : `Add ${count(chosen.length)}`}
            </Button>
            <Button look="quiet" onClick={() => mutate(seen)}>
              Show other ideas
            </Button>
          </div>
        ) : null
      }
    >
      <div aria-live="polite" className="space-y-5">
        {isPending && (
          <p role="status" className="flex items-center gap-2 text-muted">
            <Sparkles size={16} aria-hidden className="animate-pulse" /> Finding steps that suit
            this role…
          </p>
        )}
        {error && !isPending && (
          <div role="alert" className="space-y-3 rounded-lg bg-bad-soft px-4 py-3 text-bad">
            <p>{error.message}</p>
            <Button look="secondary" onClick={() => mutate(seen)}>
              Try again
            </Button>
          </div>
        )}
        {data && !isPending && !error && (
          <>
            {ideas.length === 0 ? (
              <Empty>There are no more ideas right now. You can still add your own step.</Empty>
            ) : (
              <>
                <p className="text-muted">
                  {data.degraded
                    ? "The AI assistant is not available right now, so these come from other roles’ plans in your company. Change the wording after you add them."
                    : "Written by AI from the role’s name and description, using what companies commonly do. It does not know your company, so read each one first."}
                </p>
                <ul className="space-y-3">
                  {ideas.map((idea) => (
                    <li key={idea.title}>
                      <label
                        className={`flex cursor-pointer gap-3 rounded-xl border p-4 ${chosen.includes(idea.title) ? "border-brand bg-brand-soft" : "border-line hover:border-brand"}`}
                      >
                        <input
                          type="checkbox"
                          className="mt-1 size-4 shrink-0"
                          checked={chosen.includes(idea.title)}
                          onChange={() => toggle(idea.title)}
                          aria-label={idea.title}
                        />
                        <span className="min-w-0">
                          <span className="block font-semibold">{idea.title}</span>
                          <span className="block text-sm text-muted">
                            {planDay(idea.due_day)} · {partName[idea.responsible]}
                            {idea.from_role && ` · From the ${idea.from_role} plan`}
                          </span>
                          <span className="mt-2 block">{idea.summary}</span>
                          {inShort(idea).map((line) => (
                            <span key={line} className="mt-1 block text-sm">
                              {line}
                            </span>
                          ))}
                          {idea.steps.length > 0 && (
                            <span className="mt-2 block space-y-1 text-sm">
                              {idea.steps.map((step, i) => (
                                <span key={step} className="block">
                                  {i + 1}. {step}
                                </span>
                              ))}
                            </span>
                          )}
                        </span>
                      </label>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </>
        )}
      </div>
    </Drawer>
  );
}

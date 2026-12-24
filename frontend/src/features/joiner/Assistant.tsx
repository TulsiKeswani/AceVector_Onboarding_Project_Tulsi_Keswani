import type { Answer } from "../../api/types";
import { AskDrawer } from "../../components/AskDrawer";
import { Button } from "../../components/ui";

const examples = [
  "What should I complete this week?",
  "What is POSH training?",
  "Who do I contact about a laptop problem?",
];

export function Assistant({ onClose, onOpenTask }: {
  onClose: () => void;
  onOpenTask: (id: string) => void;
}) {
  return (
    <AskDrawer<Answer>
      title="Ask about your onboarding"
      path="/assistant/ask"
      examples={examples}
      from="your plan and company documents"
      onClose={onClose}
    >
      {({ suggested_tasks: tasks, citations }) => (
        <>
          {tasks.length > 0 && (
            <div className="flex flex-col items-start gap-2">
              {tasks.map((task) => (
                <Button key={task.id} look="secondary" onClick={() => onOpenTask(task.id)}>
                  Open {task.title}
                </Button>
              ))}
            </div>
          )}
          {citations.length > 0 && (
            <p className="text-sm text-muted">
              Based on: {citations.map((c) => c.title).join(", ")}
            </p>
          )}
        </>
      )}
    </AskDrawer>
  );
}

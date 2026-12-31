import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../../api/client";
import { useChange, useDemoOptions } from "../../api/hooks";
import type { DemoOptions } from "../../api/types";
import { useToast } from "../../components/Toast";
import { Button, Drawer, Empty, Loaded, Section, inputStyle } from "../../components/ui";
import type { Suggested } from "./NewCandidate";

function TryOn({ title, help, button, path, people }: {
  title: string;
  help: string;
  button: string;
  path: string;
  people: DemoOptions["missed_training"];
}) {
  const change = useChange();
  const [chosen, setChosen] = useState("");
  return (
    <Section title={title}>
      <p className="mb-3 text-muted">{help}</p>
      {people.length === 0 ? (
        <Empty>Nobody fits this change right now.</Empty>
      ) : (
        <form
          className="flex flex-wrap gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            change.save({ path: `/hr/demo/${chosen}/${path}`, success: "Sample data changed" }, () =>
              setChosen(""),
            );
          }}
        >
          <select
            required
            aria-label={`Joiner for: ${title}`}
            value={chosen}
            onChange={(event) => setChosen(event.target.value)}
            className={`${inputStyle} sm:w-auto sm:flex-1`}
          >
            <option value="">Choose a joiner</option>
            {people.map((p) => (
              <option key={p.assignment_id} value={p.assignment_id}>
                {p.full_name}
              </option>
            ))}
          </select>
          <Button type="submit" busy={change.isPending}>
            {button}
          </Button>
        </form>
      )}
    </Section>
  );
}

/** Live changes for a walkthrough. Shown only when the server allows it. */
export function DemoDrawer({ onAdd, onClose }: {
  onAdd: (suggested: Suggested) => void;
  onClose: () => void;
}) {
  const queries = useQueryClient();
  const toast = useToast();
  const query = useDemoOptions();
  const switchAi = useMutation({
    mutationFn: (off: boolean) => api.post("/hr/demo/ai", { off }),
    onSuccess: (_, off) => toast(off ? "AI is off in this browser" : "AI is on again"),
    onError: (error) => toast(error.message, "error"),
    onSettled: () => queries.invalidateQueries({ queryKey: ["/hr/demo"] }),
  });
  return (
    <Drawer title="Demo controls" onClose={onClose}>
      <p className="rounded-lg bg-warn-soft px-4 py-3 text-warn">
        These change the sample data for everyone, and each change is recorded.
      </p>
      <Loaded query={query}>
        {(options) => (
          <>
            <TryOn
              title="A new joiner misses POSH training"
              help="Makes their mandatory training late. Their manager gets an alert, and a message is prepared under To do."
              button="Miss training"
              path="missed-training"
              people={options.missed_training}
            />
            <TryOn
              title="Negative Day 30 feedback"
              help="Gives their Day 30 check-in a low answer. They share it with their manager and HR, so a message is prepared under To do."
              button="Give a low answer"
              path="low-day-30"
              people={options.low_day_30}
            />
            <Section title="A new employee in Product">
              <p className="mb-3 text-muted">Opens the usual form with the Product role chosen.</p>
              <Button onClick={() => onAdd({ department: "Product", role: "Product Associate" })}>
                Add a Product joiner
              </Button>
            </Section>
            <Section title="AI is not available">
              <p className="mb-3 text-muted">
                Shows the basic answers people get when AI is down. Affects this browser only.
              </p>
              <Button
                look="secondary"
                busy={switchAi.isPending}
                onClick={() => switchAi.mutate(!options.ai_off)}
              >
                {options.ai_off ? "Turn AI back on" : "Turn AI off"}
              </Button>
            </Section>
          </>
        )}
      </Loaded>
    </Drawer>
  );
}

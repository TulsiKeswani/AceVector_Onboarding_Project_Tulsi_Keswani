import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../../api/client";
import type { ConfidentialAnswer } from "../../api/types";
import { blockerName, ratingName } from "../../components/format";
import { useToast } from "../../components/Toast";
import { Button } from "../../components/ui";

/** Opens a confidential answer after a warning, because every view is recorded. */
export function ConfidentialAnswerButton({ assignmentId, surveyId, name }: {
  assignmentId: string;
  surveyId: string;
  name: string;
}) {
  const toast = useToast();
  const queries = useQueryClient();
  const [asking, setAsking] = useState(false);
  // Kept only here, so the answer disappears as soon as this part of the page closes.
  const answer = useMutation({
    gcTime: 0,
    mutationFn: () =>
      api.post<ConfidentialAnswer>(`/hr/joiners/${assignmentId}/check-ins/${surveyId}/open`),
    onError: (error) => toast(error.message, "error"),
    onSettled: () => queries.invalidateQueries({ queryKey: [`/hr/joiners/${assignmentId}`] }),
  });
  if (answer.data) {
    const { rating, blocker_tag: blocker, comment } = answer.data;
    return (
      <div className="w-full rounded-lg border border-bad px-4 py-3">
        <p className="font-medium">
          {ratingName[rating - 1]} ({rating} out of 5)
          {blocker !== "none" && ` · ${blockerName[blocker]}`}
        </p>
        {comment && <p className="break-words">“{comment}”</p>}
        <p className="mt-1 text-sm text-muted">Please do not share this with their manager.</p>
        <Button look="quiet" className="mt-1 -ml-4" onClick={() => answer.reset()}>
          Hide answer
        </Button>
      </div>
    );
  }
  if (!asking) {
    return (
      <Button look="secondary" onClick={() => setAsking(true)}>
        Read their answer
      </Button>
    );
  }
  return (
    <div className="w-full rounded-lg bg-canvas px-4 py-3">
      <p>Your name and the time will be recorded. {name}'s manager will not be told.</p>
      <div className="mt-2 flex gap-2">
        <Button busy={answer.isPending} onClick={() => answer.mutate()}>
          Open answer
        </Button>
        <Button look="quiet" onClick={() => setAsking(false)}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { ReactNode } from "react";

import { api } from "../../api/client";
import type { ConfidentialAnswer } from "../../api/types";
import { blockerName, ratingName } from "../../components/format";
import { useToast } from "../../components/Toast";
import { Button } from "../../components/ui";

/** Shows something confidential after a warning, because every view is recorded. */
function OpenInConfidence<T>({ path, assignmentId, name, what, children }: {
  path: string;
  assignmentId: string;
  name: string;
  what: "answer" | "message";
  children: (found: T) => ReactNode;
}) {
  const toast = useToast();
  const queries = useQueryClient();
  const [asking, setAsking] = useState(false);
  // Kept only here, so the words disappear as soon as this part of the page closes.
  const found = useMutation({
    gcTime: 0,
    mutationFn: () => api.post<T>(path),
    onError: (error) => toast(error.message, "error"),
    onSettled: () => queries.invalidateQueries({ queryKey: [`/hr/joiners/${assignmentId}`] }),
  });
  if (found.data) {
    return (
      <div className="w-full rounded-lg border border-bad px-4 py-3">
        {children(found.data)}
        <p className="mt-1 text-sm text-muted">Please do not share this with their manager.</p>
        <Button look="quiet" className="mt-1 -ml-4" onClick={() => found.reset()}>
          Hide {what}
        </Button>
      </div>
    );
  }
  if (!asking) {
    return (
      <Button look="secondary" onClick={() => setAsking(true)}>
        Read their {what}
      </Button>
    );
  }
  return (
    <div className="w-full rounded-lg bg-canvas px-4 py-3">
      <p>Your name and the time will be recorded. {name}'s manager will not be told.</p>
      <div className="mt-2 flex gap-2">
        <Button busy={found.isPending} onClick={() => found.mutate()}>
          Open {what}
        </Button>
        <Button look="quiet" onClick={() => setAsking(false)}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

export function ConfidentialAnswerButton({ assignmentId, surveyId, name }: {
  assignmentId: string;
  surveyId: string;
  name: string;
}) {
  return (
    <OpenInConfidence<ConfidentialAnswer>
      path={`/hr/joiners/${assignmentId}/check-ins/${surveyId}/open`}
      assignmentId={assignmentId}
      name={name}
      what="answer"
    >
      {({ rating, blocker_tag: blocker, comment }) => (
        <>
          <p className="font-medium">
            {ratingName[rating - 1]} ({rating} out of 5)
            {blocker !== "none" && ` · ${blockerName[blocker]}`}
          </p>
          {comment && <p className="break-words">“{comment}”</p>}
        </>
      )}
    </OpenInConfidence>
  );
}

export function PrivateMessageButton({ itemId, assignmentId, name }: {
  itemId: string;
  assignmentId: string;
  name: string;
}) {
  return (
    <OpenInConfidence<{ body: string }>
      path={`/hr/escalations/${itemId}/open`}
      assignmentId={assignmentId}
      name={name}
      what="message"
    >
      {({ body }) => <p className="break-words whitespace-pre-line">{body}</p>}
    </OpenInConfidence>
  );
}

import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, api } from "../../../api/client";
import { useWaitingEmails } from "../../../api/hooks";
import type { InviteEmail } from "../../../api/types";
import { Button, Card } from "../../../components/ui";

/** After this many failures in a row the problem is not one address, so sending stops. */
const GIVE_UP = 3;
const emails = (n: number) => `${n} welcome ${n === 1 ? "email" : "emails"}`;

/**
 * Who still needs the email with their sign-up link, and a button to send them all.
 * Each email is its own request, so closing the page never loses anyone: they stay in this list.
 */
export function WelcomeEmails({ only, start = false }: {
  /** Just these addresses, for the people who were added a moment ago. */
  only?: string[];
  /** Starts sending without another click. */
  start?: boolean;
}) {
  const queries = useQueryClient();
  const waiting = useWaitingEmails();
  const people = waiting.data?.people.filter((p) => !only || only.includes(p.email)) ?? [];
  const [sending, setSending] = useState<{ done: number; total: number }>();
  const [result, setResult] = useState<string>();
  const open = useRef(true);
  const started = useRef(false);

  useEffect(() => {
    open.current = true;
    return () => {
      open.current = false;
    };
  }, []);

  const send = useCallback(
    async (list: { assignment_id: string }[]) => {
      let sent = 0;
      let failed = 0;
      let inARow = 0;
      let why = "";
      setResult(undefined);
      for (const [n, person] of list.entries()) {
        if (!open.current) return;
        setSending({ done: n, total: list.length });
        try {
          const reply = await api.post<InviteEmail>(
            `/hr/joiners/${person.assignment_id}/invite-email`,
          );
          if (reply.status === "sent") {
            sent += 1;
            inARow = 0;
            continue;
          }
          why = reply.message;
        } catch (error) {
          why = (error as Error).message;
          if (error instanceof ApiError && error.status === 429) {
            why = "The limit for this hour is reached. Send the rest in an hour.";
            break;
          }
        }
        failed += 1;
        inARow += 1;
        if (inARow === GIVE_UP) break;
      }
      if (!open.current) return;
      setSending(undefined);
      setResult(
        [sent > 0 && `${emails(sent)} sent.`, failed > 0 && `${failed} not sent.`, why]
          .filter(Boolean)
          .join(" "),
      );
      void queries.invalidateQueries({ queryKey: ["/hr/candidate-sheets/waiting-emails"] });
    },
    [queries],
  );

  useEffect(() => {
    if (!start || started.current || people.length === 0) return;
    started.current = true;
    void send(people);
  }, [start, people, send]);

  if (!sending && !result && people.length === 0) return null;
  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="status">
          {sending ? (
            <p>
              Sending email {sending.done + 1} of {sending.total}. Keep this page open.
            </p>
          ) : (
            <>
              {result && <p>{result}</p>}
              {people.length > 0 && (
                <p className="font-medium">{emails(people.length)} not sent yet</p>
              )}
            </>
          )}
        </div>
        {!sending && people.length > 0 && (
          <Button look="secondary" onClick={() => void send(people)}>
            Send {emails(people.length)}
          </Button>
        )}
      </div>
      {people.length > 0 && (
        <>
          <p className="mt-1 text-sm text-muted">
            For security reasons, up to {waiting.data!.emails_per_hour} can be sent in an hour.
          </p>
          <details className="mt-2 text-sm">
            <summary className="cursor-pointer">Show who is waiting</summary>
            <ul className="mt-1 space-y-1 text-muted">
              {people.map((p) => (
                <li key={p.assignment_id} className="break-words">
                  {p.full_name}, {p.email}
                  {p.failed && " (the last try failed)"}
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
    </Card>
  );
}

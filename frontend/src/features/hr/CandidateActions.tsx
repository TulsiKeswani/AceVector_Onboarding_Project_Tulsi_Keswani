import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { api } from "../../api/client";
import { useChange, useHrOptions } from "../../api/hooks";
import type { EscalationDraft, HrJoinerDetail, Invite, InviteEmail, Party } from "../../api/types";
import { dateAndTime, firstName } from "../../components/format";
import { SourceNote } from "../../components/SourceNote";
import { useToast } from "../../components/Toast";
import { Button, Drawer, Empty, Field, Loaded, inputStyle } from "../../components/ui";

interface Props {
  joiner: HrJoinerDetail;
  onClose: () => void;
}

/** Sends the private link by email. A copied link is the way out when email does not work. */
export function WelcomeEmail({ joiner, onClose }: Props) {
  const toast = useToast();
  const queries = useQueryClient();
  const name = firstName(joiner.full_name);
  const base = `/hr/joiners/${joiner.assignment_id}`;
  const reload = () => queries.invalidateQueries({ queryKey: [base] });
  const email = useMutation({
    mutationFn: () => api.post<InviteEmail>(`${base}/invite-email`),
    onSuccess: ({ status, message }) => toast(message, status === "sent" ? "success" : "error"),
    onError: (error) => toast(error.message, "error"),
    onSettled: reload,
  });
  const invite = useMutation({
    mutationFn: () => api.post<Invite>(`${base}/invite`),
    onError: (error) => toast(error.message, "error"),
    onSettled: reload,
  });
  // The part after # is never sent to a server or saved in its logs.
  const link = invite.data && `${window.location.origin}/welcome#${invite.data.token}`;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link!);
      toast("Link copied");
    } catch {
      toast("Please select the link and copy it.", "error");
    }
  };
  return (
    <Drawer title="Welcome email" onClose={onClose}>
      <p>
        {joiner.invite_status === "sent" && joiner.invite_sent_at
          ? `Last sent to ${joiner.email} on ${dateAndTime(joiner.invite_sent_at)}.`
          : `The email goes to ${joiner.email}.`}{" "}
        It has a private link that works once, for 48 hours. A new email replaces the old link.
      </p>
      <Button busy={email.isPending} onClick={() => email.mutate()}>
        {joiner.invite_status === "sent" ? "Send it again" : "Send welcome email"}
      </Button>
      <div className="border-t border-line pt-5">
        <h3 className="mb-2 font-semibold">If email does not work</h3>
        {link ? (
          <div className="space-y-2">
            <input
              readOnly
              aria-label="Sign-up link"
              value={link}
              onFocus={(event) => event.target.select()}
              className={inputStyle}
            />
            <Button onClick={copy}>Copy link</Button>
            <p className="text-sm text-muted">
              Send this to {name} yourself. It works once, until{" "}
              {dateAndTime(invite.data!.expires_at)}. It is not shown again, and a new link replaces
              it.
            </p>
          </div>
        ) : (
          <div className="space-y-2">
            <p className="text-muted">Create a link and send it to {name} yourself.</p>
            <Button look="secondary" busy={invite.isPending} onClick={() => invite.mutate()}>
              Create sign-up link
            </Button>
          </div>
        )}
      </div>
    </Drawer>
  );
}

const isWho: Partial<Record<Party, string>> = {
  joiner: "new joiner",
  manager: "hiring manager",
  buddy: "buddy",
};

export function DraftEscalation({ joiner, onClose }: Props) {
  const people = joiner.can_write_to;
  const change = useChange();
  const toast = useToast();
  const [party, setParty] = useState(people[0]?.party);
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState("");
  const reader = people.find((p) => p.party === party);
  const draft = useMutation({
    mutationFn: () =>
      api.post<EscalationDraft>(`/hr/joiners/${joiner.assignment_id}/escalation-draft?send_to=${party}`),
    onSuccess: (found) => {
      setReason(found.reason);
      setMessage(found.message);
    },
    onError: (error) => toast(error.message, "error"),
  });
  const title = `Escalate for ${firstName(joiner.full_name)}`;
  if (!reader) {
    return (
      <Drawer title={title} onClose={onClose}>
        <Empty>
          The late steps are waiting on HR or IT, so there is nobody to write to. Open each step
          under Overdue and compliance to move it forward.
        </Empty>
      </Drawer>
    );
  }
  return (
    <Drawer title={title} onClose={onClose}>
      {people.length > 1 ? (
        <Field label="Send to" hint="Only people who are holding up a late step.">
          <select
            value={party}
            onChange={(event) => {
              setParty(event.target.value as Party);
              // The words were about the other person's steps.
              setReason("");
              setMessage("");
              draft.reset();
            }}
            className={inputStyle}
          >
            {people.map((p) => (
              <option key={p.party} value={p.party}>
                {p.name} ({isWho[p.party]})
              </option>
            ))}
          </select>
        </Field>
      ) : (
        <p>
          To {reader.name} ({isWho[reader.party]})
        </p>
      )}
      <p className="text-muted">It is sent only after you approve it under To do.</p>
      <div>
        <Button look="secondary" busy={draft.isPending} onClick={() => draft.mutate()}>
          {draft.data ? "Write it again" : "Write a draft for me"}
        </Button>
        {draft.data && (
          <>
            {draft.data.evidence.length > 0 && (
              <ul className="mt-3 list-disc space-y-1 pl-5 text-sm">
                {draft.data.evidence.map((fact) => (
                  <li key={fact}>{fact}</li>
                ))}
              </ul>
            )}
            <SourceNote degraded={draft.data.degraded} from="this joiner's late steps" />
          </>
        )}
      </div>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          change.save(
            {
              path: `/hr/joiners/${joiner.assignment_id}/escalations`,
              body: { send_to: party, reason, message },
              success: "Added to To do. Approve it there to send it.",
            },
            onClose,
          );
        }}
      >
        <Field label="Reason">
          <input
            required
            maxLength={500}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            className={inputStyle}
          />
        </Field>
        <Field label={`Message to ${reader.name}`}>
          <textarea
            rows={6}
            required
            maxLength={2000}
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            className={inputStyle}
          />
        </Field>
        <Button
          type="submit"
          busy={change.isPending}
          disabled={!reason.trim() || !message.trim()}
        >
          Add to To do
        </Button>
      </form>
    </Drawer>
  );
}

function ReasonField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <Field label="Why?" hint="This is kept on record.">
      <input
        required
        maxLength={500}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={inputStyle}
      />
    </Field>
  );
}

export function Reassign({ joiner, onClose }: Props) {
  const change = useChange();
  const [manager, setManager] = useState(joiner.manager_id);
  const [buddy, setBuddy] = useState(joiner.buddy_id ?? "");
  const [reason, setReason] = useState("");
  const newManager = manager !== joiner.manager_id;
  const newBuddy = buddy !== (joiner.buddy_id ?? "");
  return (
    <Drawer title="Change manager or buddy" onClose={onClose}>
      <Loaded query={useHrOptions()}>
        {(options) => {
          const department = options.departments.find((d) => d.name === joiner.department)?.id;
          return (
            <form
              className="space-y-4"
              onSubmit={(event) => {
                event.preventDefault();
                change.save(
                  {
                    path: `/hr/joiners/${joiner.assignment_id}/owners`,
                    body: {
                      reason,
                      manager_id: newManager ? manager : null,
                      buddy_id: newBuddy ? buddy : null,
                    },
                    success: "Saved. Their access has changed right away.",
                  },
                  onClose,
                );
              }}
            >
              <Field
                label="Hiring manager"
                hint={
                  newManager
                    ? `${joiner.manager_name} will no longer see this joiner.`
                    : `Managers in ${joiner.department}.`
                }
              >
                <select
                  value={manager}
                  onChange={(event) => setManager(event.target.value)}
                  className={inputStyle}
                >
                  {options.managers
                    .filter((m) => m.department_id === department || m.id === joiner.manager_id)
                    .map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.name}
                      </option>
                    ))}
                </select>
              </Field>
              <Field label="Buddy">
                <select
                  value={buddy}
                  onChange={(event) => setBuddy(event.target.value)}
                  className={inputStyle}
                >
                  {!joiner.buddy_id && <option value="">No buddy yet</option>}
                  {options.buddies.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                      {b.supporting > 0 && ` (supporting ${b.supporting})`}
                    </option>
                  ))}
                </select>
              </Field>
              <ReasonField value={reason} onChange={setReason} />
              <Button
                type="submit"
                busy={change.isPending}
                disabled={(!newManager && !newBuddy) || !reason.trim()}
              >
                Save change
              </Button>
            </form>
          );
        }}
      </Loaded>
    </Drawer>
  );
}

/** For someone who already has a password and cannot get in. */
export function NewPasswordLink({ joiner, onClose }: Props) {
  const toast = useToast();
  const email = useMutation({
    mutationFn: () => api.post<InviteEmail>(`/hr/joiners/${joiner.assignment_id}/invite-email`),
    onSuccess: ({ status, message }) => {
      toast(message, status === "sent" ? "success" : "error");
      if (status === "sent") onClose();
    },
    onError: (error) => toast(error.message, "error"),
  });
  return (
    <Drawer title="Send a new password link" onClose={onClose}>
      <p>
        We email {joiner.email} a private link to choose a new password. It works once, for 48 hours.
      </p>
      <p className="text-muted">Their old password works until they choose a new one.</p>
      <Button busy={email.isPending} onClick={() => email.mutate()}>
        Send link
      </Button>
    </Drawer>
  );
}

export function RemoveJoiner({ joiner, onClose }: Props) {
  const change = useChange();
  const navigate = useNavigate();
  const [reason, setReason] = useState("");
  const name = firstName(joiner.full_name);
  return (
    <Drawer title={`Remove ${joiner.full_name}`} onClose={onClose}>
      <ul className="list-disc space-y-1 pl-5">
        <li>{name} cannot sign in any more, from this moment.</li>
        <li>They leave every list, and open messages and calls about them are closed.</li>
        <li>Their record is kept. You can restore them under Candidates, Removed people.</li>
      </ul>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          change.save(
            {
              path: `/hr/joiners/${joiner.assignment_id}/remove`,
              body: { reason },
              success: `${joiner.full_name} was removed`,
            },
            () => navigate("/hr/candidates"),
          );
        }}
      >
        <ReasonField value={reason} onChange={setReason} />
        <Button type="submit" look="accent" busy={change.isPending} disabled={!reason.trim()}>
          Remove {name}
        </Button>
      </form>
    </Drawer>
  );
}

export function SwitchTemplate({ joiner, onClose }: Props) {
  const change = useChange();
  const [key, setKey] = useState("");
  const [reason, setReason] = useState("");
  return (
    <Drawer title="Switch to another role" onClose={onClose}>
      <p>
        Use this when {firstName(joiner.full_name)} moves to another role. They are a{" "}
        {joiner.designation} now.
      </p>
      <ul className="list-disc space-y-1 pl-5">
        <li>Finished work, and work waiting for a check, stays as it is.</li>
        <li>Open steps and their guides change to the new role and keep their due dates.</li>
        <li>Steps the new role does not have are removed only if nobody has started them.</li>
      </ul>
      <Loaded query={useHrOptions()}>
        {({ templates }) => (
          <form
            className="space-y-4"
            onSubmit={(event) => {
              event.preventDefault();
              change.save(
                {
                  path: `/hr/joiners/${joiner.assignment_id}/template`,
                  body: { template_key: key, reason },
                  success: "Their plan now matches the new role",
                },
                onClose,
              );
            }}
          >
            <Field label="New role">
              <select
                required
                value={key}
                onChange={(event) => setKey(event.target.value)}
                className={inputStyle}
              >
                <option value="">Choose a role</option>
                {templates
                  .filter((t) => t.key !== joiner.template_key)
                  .map((t) => (
                    <option key={t.key} value={t.key}>
                      {t.designation}
                    </option>
                  ))}
              </select>
            </Field>
            <ReasonField value={reason} onChange={setReason} />
            <Button type="submit" busy={change.isPending} disabled={!key || !reason.trim()}>
              Switch role
            </Button>
          </form>
        )}
      </Loaded>
    </Drawer>
  );
}

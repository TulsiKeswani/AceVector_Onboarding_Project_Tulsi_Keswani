import { CalendarClock, CalendarPlus } from "lucide-react";
import { useState } from "react";

import { useChange } from "../../api/hooks";
import type { HrCall } from "../../api/types";
import { dateAndTime, firstName, nowHere } from "../../components/format";
import { Place } from "../../components/Session";
import { Button, Drawer, Field, inputStyle } from "../../components/ui";

interface Props {
  assignmentId: string;
  name: string;
  call: HrCall | null;
  /** They have no password yet, so they cannot see the call on their page. */
  cannotSignIn?: boolean;
}

function CallForm({ assignmentId, name, call, cannotSignIn, onDone }: Props & { onDone: () => void }) {
  const change = useChange();
  const [topic, setTopic] = useState(call?.topic ?? "");
  const [time, setTime] = useState(call ? nowHere(new Date(call.starts_at)) : "");
  const [place, setPlace] = useState(call?.place ?? "");
  const first = firstName(name);
  return (
    <Drawer title={call ? `Change the call with ${first}` : `Schedule a call with ${first}`} onClose={onDone}>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          change.save(
            {
              path: call ? `/hr/calls/${call.id}` : `/hr/joiners/${assignmentId}/calls`,
              body: { topic, starts_at: new Date(time).toISOString(), place },
              success: call ? "Call changed" : "Call scheduled",
            },
            onDone,
          );
        }}
      >
        <p className="text-muted">
          Only {first} and HR can see this call. Their manager is not told.
          {cannotSignIn && ` ${first} has not signed up yet, so please tell them the time yourself.`}
        </p>
        <Field label="What is it about?" hint={`${first} will read this.`}>
          <input
            required
            maxLength={500}
            value={topic}
            onChange={(event) => setTopic(event.target.value)}
            className={inputStyle}
          />
        </Field>
        <Field label="Date and time">
          <input
            type="datetime-local"
            required
            min={nowHere()}
            value={time}
            onChange={(event) => setTime(event.target.value)}
            className={inputStyle}
          />
        </Field>
        <Field label="Place or meeting link">
          <input
            required
            maxLength={500}
            value={place}
            onChange={(event) => setPlace(event.target.value)}
            className={inputStyle}
          />
        </Field>
        <Button
          type="submit"
          busy={change.isPending}
          disabled={!topic.trim() || !time || !place.trim()}
        >
          {call ? "Save changes" : "Schedule call"}
        </Button>
      </form>
    </Drawer>
  );
}

/** The button to schedule a call. Hidden while one is planned, as there is only one at a time. */
export function ScheduleCall(props: Props) {
  const [open, setOpen] = useState(false);
  return (
    <>
      {!props.call && (
        <Button look="secondary" onClick={() => setOpen(true)}>
          <CalendarPlus size={16} aria-hidden /> Schedule a call
        </Button>
      )}
      {open && <CallForm {...props} onDone={() => setOpen(false)} />}
    </>
  );
}

/** The call that is planned, with what can still be done about it. */
export function PlannedCall(props: Props) {
  const change = useChange();
  const [step, setStep] = useState<"edit" | "cancel" | null>(null);
  const { call, name } = props;
  if (!call) return null;
  const over = new Date(call.starts_at) <= new Date();
  const first = firstName(name);
  const finish = (action: "complete" | "cancel", success: string) =>
    change.save({ path: `/hr/calls/${call.id}/${action}`, success }, () => setStep(null));
  return (
    <section aria-label={`Call with ${first}`} className="flex gap-3 rounded-lg bg-brand-soft p-4">
      <CalendarClock size={20} aria-hidden className="mt-0.5 shrink-0 text-brand" />
      <div className="min-w-0 flex-1">
        <p className="font-semibold">
          Call with {first}, {dateAndTime(call.starts_at)}
        </p>
        <p className="break-words">{call.topic}</p>
        <Place place={call.place} />
        <p className="text-sm text-muted">Planned by {call.planned_by}. The manager cannot see this.</p>
        {step === "cancel" ? (
          <div className="mt-3 space-y-2">
            <p className="font-medium">
              {over ? "Remove this call, because it did not take place?" : `Cancel this call? ${first} will be told.`}
            </p>
            <div className="flex flex-wrap gap-2">
              <Button busy={change.isPending} onClick={() => finish("cancel", "Call cancelled")}>
                Yes, cancel it
              </Button>
              <Button look="quiet" onClick={() => setStep(null)}>
                Keep it
              </Button>
            </div>
          </div>
        ) : (
          <div className="mt-3 flex flex-wrap gap-2">
            {over && (
              <Button busy={change.isPending} onClick={() => finish("complete", "Marked as done")}>
                It took place
              </Button>
            )}
            <Button look="secondary" onClick={() => setStep("edit")}>
              {over ? "Choose a new time" : "Change"}
            </Button>
            <Button look="quiet" onClick={() => setStep("cancel")}>
              {over ? "It did not take place" : "Cancel call"}
            </Button>
          </div>
        )}
      </div>
      {step === "edit" && <CallForm {...props} onDone={() => setStep(null)} />}
    </section>
  );
}

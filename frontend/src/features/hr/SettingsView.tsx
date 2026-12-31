import { useState } from "react";
import { Link } from "react-router-dom";

import { useChange, useCompanySettings } from "../../api/hooks";
import type { CompanySettings, PapersLeaving } from "../../api/types";
import { fullDate, nowHere, shortDate } from "../../components/format";
import { Button, Card, Empty, Field, Loaded, inputStyle } from "../../components/ui";

const TIMES = [30, 90, 180];

function KeepLonger({ person, onDone }: { person: PapersLeaving; onDone: () => void }) {
  const change = useChange();
  const [until, setUntil] = useState("");
  const [reason, setReason] = useState("");
  return (
    <form
      className="mt-3 grid w-full gap-3 rounded-lg bg-canvas p-3 sm:grid-cols-[12rem_1fr_auto] sm:items-end"
      onSubmit={(event) => {
        event.preventDefault();
        change.save(
          {
            path: `/hr/joiners/${person.assignment_id}/keep-papers`,
            body: { until, reason },
            success: `Kept until ${shortDate(until)}`,
          },
          onDone,
        );
      }}
    >
      <Field label="Keep until">
        <input
          type="date"
          required
          min={nowHere().slice(0, 10)}
          value={until}
          onChange={(event) => setUntil(event.target.value)}
          className={inputStyle}
        />
      </Field>
      <Field label="Why? This is kept on record.">
        <input
          required
          maxLength={500}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          className={inputStyle}
        />
      </Field>
      <Button type="submit" busy={change.isPending}>
        Save
      </Button>
    </form>
  );
}

function PapersLeavingList({ people, canChange }: { people: PapersLeaving[]; canChange: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  if (people.length === 0) return <Empty>No documents will be deleted in the next 7 days.</Empty>;
  return (
    <ul className="divide-y divide-line">
      {people.map((person) => (
        <li key={person.assignment_id} className="flex flex-wrap items-center gap-3 py-3">
          <div className="min-w-0 flex-1">
            {person.removed ? (
              <span className="font-semibold">{person.full_name} (removed)</span>
            ) : (
              <Link to={`/hr/candidates/${person.assignment_id}`} className="font-semibold hover:underline">
                {person.full_name}
              </Link>
            )}
            <p className="text-sm text-muted">
              {person.papers} {person.papers === 1 ? "document" : "documents"}, deleted on{" "}
              {fullDate(person.deletes_on)}
            </p>
          </div>
          {canChange && open !== person.assignment_id && (
            <Button
              look="secondary"
              aria-label={`Keep ${person.full_name}'s documents longer`}
              onClick={() => setOpen(person.assignment_id)}
            >
              Keep longer
            </Button>
          )}
          {open === person.assignment_id && <KeepLonger person={person} onDone={() => setOpen(null)} />}
        </li>
      ))}
    </ul>
  );
}

function Papers({ settings }: { settings: CompanySettings }) {
  const { keep_papers_days: now, can_change: canChange } = settings;
  const change = useChange();
  const [days, setDays] = useState(now);
  return (
    <Card title="Joiners’ documents">
      <p className="mb-4 text-muted">
        ID proofs and other papers are deleted by themselves after onboarding ends. The record that
        you checked them stays.
      </p>
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          change.save({ path: "/hr/settings/papers", body: { days }, success: "Saved" });
        }}
      >
        <Field label="Delete them after">
          <select
            className={`${inputStyle} w-auto!`}
            value={days}
            disabled={!canChange}
            onChange={(event) => setDays(Number(event.target.value))}
          >
            {TIMES.map((time) => (
              <option key={time} value={time}>
                {time} days
              </option>
            ))}
          </select>
        </Field>
        {days !== now && (
          <Button type="submit" busy={change.isPending}>
            {days < now ? "Yes, delete them sooner" : "Save"}
          </Button>
        )}
      </form>
      {days < now && (
        <p role="status" className="mt-2 text-sm">
          Older documents will then be deleted in 7 days. A deleted file cannot be brought back.
        </p>
      )}
      <h3 className="mt-6 mb-1 font-semibold">Deleted in the next 7 days</h3>
      <PapersLeavingList people={settings.leaving} canChange={canChange} />
    </Card>
  );
}

function DailyEmails({ settings }: { settings: CompanySettings }) {
  const { daily_emails: on, can_email: ready, emails_limited: limited } = settings;
  const change = useChange();
  return (
    <Card title="Daily reminder email">
      <div className="flex flex-wrap items-center gap-4">
        <div className="min-w-60 flex-1">
          <p className="font-semibold">{on ? "On" : "Off"}</p>
          <p className="text-muted">
            One email each weekday morning, only to people who have a step waiting. It lists the
            steps and a link to the portal, nothing private.
          </p>
          {!ready && <p className="mt-1 text-sm">Email is not set up yet, so nothing is sent.</p>}
          {ready && limited && (
            <p className="mt-1 text-sm">
              While the sample accounts are open to everyone, only addresses on the allowed list get it.
            </p>
          )}
        </div>
        <Button
          look="secondary"
          disabled={!settings.can_change || (!ready && !on)}
          busy={change.isPending}
          onClick={() =>
            change.save({
              path: "/hr/settings/emails",
              body: { on: !on },
              success: on ? "Reminder emails are off" : "Reminder emails are on, from the next morning",
            })
          }
        >
          {on ? "Turn off" : "Turn on"}
        </Button>
      </div>
    </Card>
  );
}

/** The few things HR decides once for everyone. */
export function SettingsView() {
  return (
    <div className="max-w-3xl space-y-5">
      <h1 className="text-2xl font-bold">Settings</h1>
      <Loaded query={useCompanySettings()}>
        {(settings) => (
          <>
            {!settings.can_change && (
              <p className="text-muted">
                You can look around here. Changing something needs an HR account with its own password.
              </p>
            )}
            <Papers key={settings.keep_papers_days} settings={settings} />
            <DailyEmails settings={settings} />
          </>
        )}
      </Loaded>
    </div>
  );
}

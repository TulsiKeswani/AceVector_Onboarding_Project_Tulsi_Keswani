import { useState } from "react";
import { Link } from "react-router-dom";

import { useAlerts } from "../../api/hooks";
import type { Alert } from "../../api/types";
import { bandName, bandTone, dayOf } from "../../components/format";
import { Badge, Button, Card, Empty, Loaded } from "../../components/ui";
import { Signals } from "../staff/Signals";
import { CloseAlert } from "./CloseAlert";
import { SupportForm } from "./SupportForm";

function AlertCard({ alert, ready }: { alert: Alert; ready: boolean }) {
  // The first one opens with its message drafted. The rest wait, so no AI is used for nothing.
  const [writing, setWriting] = useState(ready);
  const person = `/manager/joiners/${alert.assignment_id}`;
  const answered = alert.status === "support_sent";
  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-bold">
          <Link to={person} className="hover:underline">
            {alert.joiner_name}
          </Link>
        </h2>
        {alert.band !== "on_track" && (
          <Badge tone={bandTone[alert.band]}>{bandName[alert.band]}</Badge>
        )}
        <span className="ml-auto text-sm text-muted">Since {dayOf(alert.created_at)}</span>
      </div>
      {alert.signals.length > 0 ? (
        <Signals signals={alert.signals} person={person} />
      ) : (
        <p>What caused this has been sorted out. You can close it.</p>
      )}
      <div className="mt-4 space-y-3">
        {answered && !writing && (
          <p className="text-muted">You have sent support. Close this when it has helped.</p>
        )}
        {writing ? (
          <SupportForm
            assignmentId={alert.assignment_id}
            fullName={alert.joiner_name}
            draftNow
            onDone={() => setWriting(false)}
          />
        ) : (
          alert.signals.length > 0 && (
            <Button look={answered ? "secondary" : "primary"} onClick={() => setWriting(true)}>
              {answered ? "Write again" : "Draft a message"}
            </Button>
          )
        )}
        <CloseAlert alertId={alert.id} />
      </div>
    </Card>
  );
}

export function AlertsView() {
  return (
    <div className="max-w-4xl space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Alerts</h1>
        <p className="text-muted">
          A message is drafted for you to edit and send. Nothing is sent by itself.
        </p>
      </div>
      <Loaded query={useAlerts()}>
        {(alerts) => {
          const active = alerts.filter((a) => a.status !== "resolved");
          const closed = alerts.filter((a) => a.status === "resolved");
          const first = active.find((a) => a.status === "open" && a.signals.length > 0);
          return (
            <>
              {active.length === 0 && (
                <Empty>No alerts. You will see one here if a joiner falls behind.</Empty>
              )}
              {active.map((alert) => (
                <AlertCard key={alert.id} alert={alert} ready={alert === first} />
              ))}
              {closed.length > 0 && (
                <details className="rounded-xl border border-line bg-white px-5 py-3">
                  <summary className="cursor-pointer py-1 font-semibold">
                    Closed alerts ({closed.length})
                  </summary>
                  <ul className="divide-y divide-line">
                    {closed.map((alert) => (
                      <li key={alert.id} className="py-3">
                        <p className="font-semibold">{alert.joiner_name}</p>
                        <p className="break-words">{alert.resolution_note}</p>
                        <p className="text-sm text-muted">
                          Closed {alert.resolved_at && dayOf(alert.resolved_at)}
                        </p>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </>
          );
        }}
      </Loaded>
    </div>
  );
}

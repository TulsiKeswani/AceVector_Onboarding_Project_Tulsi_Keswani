import { useAlerts } from "../../api/hooks";
import type { AlertStatus } from "../../api/types";
import { bandName, bandTone, dayOf } from "../../components/format";
import { Badge, Button, Card, Empty, Loaded, type Tone } from "../../components/ui";
import type { OpenJoiner } from "../../pages/ManagerDashboard";
import { Signals } from "../staff/Signals";

const statusText: Record<AlertStatus, { label: string; tone: Tone }> = {
  open: { label: "Needs a response", tone: "bad" },
  support_sent: { label: "Support sent", tone: "brand" },
  resolved: { label: "Resolved", tone: "good" },
};

export function AlertsView({ onOpen }: { onOpen: OpenJoiner }) {
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">Alerts</h1>
      <Loaded query={useAlerts()}>
        {(alerts) =>
          alerts.length === 0 ? (
            <Empty>No alerts. You will see one here if a joiner falls behind or has a hard time.</Empty>
          ) : (
            alerts.map((alert) => (
              <Card key={alert.id}>
                <div className="mb-3 flex flex-wrap items-center gap-2">
                  <h2 className="mr-auto text-lg font-semibold">{alert.joiner_name}</h2>
                  {alert.band !== "on_track" && (
                    <Badge tone={bandTone[alert.band]}>{bandName[alert.band]}</Badge>
                  )}
                  <Badge tone={statusText[alert.status].tone}>
                    {statusText[alert.status].label}
                  </Badge>
                </div>
                <Signals signals={alert.signals} />
                <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                  <p className="text-sm text-muted">
                    Since {dayOf(alert.created_at)}
                    {alert.resolution_note && ` · Resolved: ${alert.resolution_note}`}
                  </p>
                  {alert.status !== "resolved" && (
                    <Button onClick={() => onOpen(alert.assignment_id)}>
                      {alert.status === "open" ? "Offer support" : "Follow up"}
                    </Button>
                  )}
                </div>
              </Card>
            ))
          )
        }
      </Loaded>
    </div>
  );
}

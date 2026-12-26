import { PAGE_SIZE, useEscalations } from "../../api/hooks";
import type { EscalationKind, EscalationStatus } from "../../api/types";
import { Empty, Loaded, Pager, Tabs, inputStyle } from "../../components/ui";
import { EscalationItem } from "./EscalationItem";
import { useFilters } from "./useFilters";

const tabs: Record<EscalationStatus, string> = {
  pending: "Pending approval",
  sent: "Sent",
  resolved: "Resolved",
  dismissed: "Dismissed",
};
const nothing: Record<EscalationStatus, string> = {
  pending: "Nothing needs your decision right now.",
  sent: "No messages are waiting for an outcome.",
  resolved: "Nothing has been resolved yet.",
  dismissed: "Nothing has been dismissed.",
};
const kinds: Record<EscalationKind, string> = {
  compliance_overdue: "Mandatory training",
  work_overdue: "Other late steps",
  joiner_message: "Private messages",
  low_check_in: "Low check-ins",
  raised_by_hr: "Raised by HR",
};

export function EscalationsView() {
  const { values, offset, set, setOffset } = useFilters(["status", "kind"]);
  const status = (values.status in tabs ? values.status : "pending") as EscalationStatus;
  const query = useEscalations({ status, kind: values.kind }, offset);
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Escalations</h1>
          <p className="text-muted">Drafts are ready, but nothing is sent until you approve it.</p>
        </div>
        <select
          aria-label="Kind"
          value={values.kind}
          onChange={(event) => set("kind", event.target.value)}
          className={`${inputStyle} sm:w-auto`}
        >
          <option value="">All kinds</option>
          {Object.entries(kinds).map(([value, text]) => (
            <option key={value} value={value}>
              {text}
            </option>
          ))}
        </select>
      </div>
      <Tabs
        label="Escalation status"
        names={tabs}
        current={status}
        onChange={(name) => set("status", name)}
      />
      <div role="tabpanel" aria-label={tabs[status]} className="space-y-4">
        <Loaded query={query}>
          {({ items, total }) =>
            total === 0 ? (
              <Empty>{nothing[status]}</Empty>
            ) : (
              <>
                {items.map((item) => (
                  <EscalationItem key={item.id} item={item} />
                ))}
                <Pager total={total} size={PAGE_SIZE} offset={offset} onChange={setOffset} />
              </>
            )
          }
        </Loaded>
      </div>
    </div>
  );
}

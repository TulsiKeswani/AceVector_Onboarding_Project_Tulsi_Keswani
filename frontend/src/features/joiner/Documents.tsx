import { ExternalLink } from "lucide-react";
import { useState } from "react";

import { PAGE_SIZE, useResources, useSupport } from "../../api/hooks";
import type { Resource } from "../../api/types";
import { Badge, Card, Empty, Loaded, Pager } from "../../components/ui";

const groups: { kind: Resource["kind"]; title: string }[] = [
  { kind: "learning", title: "Learning for your role" },
  { kind: "policy", title: "Company policies" },
  { kind: "document", title: "Joining documents" },
];

function FromManager() {
  const support = useSupport();
  const shared = support.data?.interventions.filter((item) => item.resource_url) ?? [];
  if (shared.length === 0) return null;
  return (
    <Card title="Shared by your manager">
      <ul className="space-y-3">
        {shared.map((item) => (
          <li key={item.id}>
            <Badge tone="brand">For you</Badge>
            <a
              href={item.resource_url!}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-1 flex items-center gap-1 font-medium text-brand underline"
            >
              {item.message} <ExternalLink size={14} aria-hidden className="shrink-0" />
            </a>
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function Documents() {
  const [offset, setOffset] = useState(0);
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">Documents</h1>
      <FromManager />
      <Loaded query={useResources(offset)}>
        {({ items: resources, total }) =>
          total === 0 ? (
            <Empty>No documents have been added yet.</Empty>
          ) : (
            <>
              {groups.map(({ kind, title }) => {
                const items = resources.filter((r) => r.kind === kind);
                return items.length === 0 ? null : (
                  <Card key={kind} title={title}>
                    <div className="divide-y divide-line">
                      {items.map((item) => (
                        <details key={item.id} className="py-3">
                          <summary className="cursor-pointer font-medium">{item.title}</summary>
                          <p className="mt-2 text-muted">{item.content}</p>
                        </details>
                      ))}
                    </div>
                  </Card>
                );
              })}
              <Pager total={total} size={PAGE_SIZE} offset={offset} onChange={setOffset} />
            </>
          )
        }
      </Loaded>
    </div>
  );
}

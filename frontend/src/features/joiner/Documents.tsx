import { ExternalLink } from "lucide-react";
import { useState } from "react";

import { PAGE_SIZE, useResources, useShared, useSupport } from "../../api/hooks";
import type { Resource } from "../../api/types";
import { Card, Empty, Loaded, Pager } from "../../components/ui";
import { SharedList } from "../sharing/SharedList";

const groups: { kind: Resource["kind"]; title: string }[] = [
  { kind: "learning", title: "Learning for your role" },
  { kind: "policy", title: "Company policies" },
  { kind: "document", title: "Joining documents" },
];

/** Files and links they shared, and links that came with an offer of help. */
function FromManager() {
  const shared = useShared();
  const offered = useSupport().data?.interventions.filter((item) => item.resource_url) ?? [];
  return (
    <Card title="From your manager">
      <Loaded query={shared}>
        {(items) =>
          items.length + offered.length === 0 ? (
            <p className="text-muted">Files and links your manager shares with you appear here.</p>
          ) : (
            <div className="space-y-2">
              <SharedList items={items} showStep />
              {offered.map((item) => (
                <a
                  key={item.id}
                  href={item.resource_url!}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-start gap-2 font-medium text-brand underline"
                >
                  <ExternalLink size={16} aria-hidden className="mt-1 shrink-0" />
                  <span className="min-w-0 break-words">{item.message}</span>
                </a>
              ))}
            </div>
          )
        }
      </Loaded>
    </Card>
  );
}

export function Documents() {
  const [offset, setOffset] = useState(0);
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">Files and guides</h1>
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

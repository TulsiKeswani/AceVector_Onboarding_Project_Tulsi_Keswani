import { ExternalLink } from "lucide-react";
import { useState } from "react";

import { PAGE_SIZE, useCompanyDocuments, useJourney, useResources, useShared, useSupport } from "../../api/hooks";
import type { Resource } from "../../api/types";
import { dayOf } from "../../components/format";
import { Card, Empty, Loaded, Pager } from "../../components/ui";
import { OpenCompanyDocument, OpenMaterial } from "../sharing/Materials";
import { SentFiles } from "../sharing/SentFiles";
import { MyFiles } from "./news";

const groups: { kind: Resource["kind"]; title: string }[] = [
  { kind: "learning", title: "Learning for your role" },
  { kind: "policy", title: "Company policies" },
  { kind: "document", title: "Joining documents" },
];

/** What came with the plan, what a person gave them, and links that came with an offer of help. */
function GivenToMe() {
  const planned = (useJourney().data?.tasks ?? []).flatMap((task) =>
    task.materials
      .filter((item) => item.given_by === "company")
      .map((item) => ({ item, task: task.title })),
  );
  const shared = useShared();
  const offered = useSupport().data?.interventions.filter((item) => item.resource_url) ?? [];
  return (
    <Card title="Given to you">
      <Loaded query={shared}>
        {(items) =>
          items.length + offered.length + planned.length === 0 ? (
            <p className="text-muted">Files and links from your manager and HR appear here.</p>
          ) : (
            <div className="space-y-2">
              <MyFiles items={items} showStep />
              {planned.map(({ item, task }) => (
                <div key={`${task}${item.title}`}>
                  <OpenMaterial item={item} />
                  <p className="pl-6 text-sm text-muted">For {task}</p>
                </div>
              ))}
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

/** The same for everyone in the company, whatever their role. */
function CompanyDocuments() {
  const documents = useCompanyDocuments();
  if (documents.data?.length === 0) return null;
  return (
    <Card title="Company documents">
      <Loaded query={documents}>
        {(items) => (
          <ul className="space-y-3">
            {items.map((item) => (
              <li key={item.id}>
                <OpenCompanyDocument item={item} />
                <p className="pl-6 text-sm text-muted">
                  {[item.step_title && `For ${item.step_title}`, `Updated ${dayOf(item.changed_at)}`]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Loaded>
    </Card>
  );
}

/** Everything they uploaded themselves, so they can find it again. */
function Uploaded() {
  const tasks = (useJourney().data?.tasks ?? []).filter((task) => task.documents.length > 0);
  if (tasks.length === 0) return null;
  return (
    <Card title="What you uploaded">
      <div className="space-y-4">
        {tasks.map((task) => (
          <div key={task.id}>
            <p className="mb-1 text-sm text-muted">For {task.title}</p>
            <SentFiles items={task.documents} showName />
          </div>
        ))}
      </div>
    </Card>
  );
}

export function Documents() {
  const [offset, setOffset] = useState(0);
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">Resources</h1>
      <GivenToMe />
      <CompanyDocuments />
      <Uploaded />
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

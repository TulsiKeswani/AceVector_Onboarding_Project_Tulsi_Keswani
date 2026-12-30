import { Lock } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import {
  PAGE_SIZE,
  useEscalations,
  useHrOptions,
  useMessages,
  useSentMessages,
  useToday,
  useWork,
} from "../../api/hooks";
import type { SentMessage } from "../../api/types";
import { dayOf } from "../../components/format";
import { Button, Card, Drawer, Empty, Field, Loaded, Pager, Tabs, inputStyle } from "../../components/ui";
import type { OpenHrJoiner } from "../../pages/HrDashboard";
import { CloseForm, EscalationItem } from "./EscalationItem";
import { MessageCard } from "./MessageCard";
import { needRow, peopleNeeds } from "./NeedRow";
import { NoteForm } from "./NoteForm";
import { StepList } from "./StepsView";
import { useFilters } from "./useFilters";

const secret = { status: "pending", confidential: "true" };
const mine = { for_hr: "true" };

function MessagesToSend() {
  const [secretFrom, setSecretFrom] = useState(0);
  const [from, setFrom] = useState(0);
  const hiddenOnes = useEscalations(secret, secretFrom);
  const messages = useMessages(from);
  return (
    <Loaded query={hiddenOnes}>
      {(hidden) => (
        <Loaded query={messages}>
          {({ items, total }) => (
            <>
              {hidden.total + total === 0 && <Empty>No message is waiting to be sent.</Empty>}
              {hidden.items.map((item) => (
                <EscalationItem key={item.id} item={item} />
              ))}
              <Pager
                total={hidden.total}
                size={PAGE_SIZE}
                offset={secretFrom}
                onChange={setSecretFrom}
              />
              {items.map((card) => (
                <MessageCard key={card.receiver_id ?? card.parts[0]!.item_ids[0]} card={card} />
              ))}
              <Pager total={total} size={PAGE_SIZE} offset={from} onChange={setFrom} />
            </>
          )}
        </Loaded>
      )}
    </Loaded>
  );
}

/** Sign-ups that failed, managers who asked for help, and calls of today. */
function PeopleToHelp() {
  const [offset, setOffset] = useState(0);
  return (
    <Loaded query={useToday()}>
      {(today) => {
        const items = peopleNeeds(today);
        if (items.length === 0) return null;
        // The list can get shorter while it is open.
        const from = offset < items.length ? offset : 0;
        return (
          <Card title="People who need you">
            <ul className="-mx-2 divide-y divide-line">
              {items.slice(from, from + PAGE_SIZE).map(needRow(true))}
            </ul>
            <Pager total={items.length} size={PAGE_SIZE} offset={from} onChange={setOffset} />
          </Card>
        );
      }}
    </Loaded>
  );
}

function OwnTasks({ onOpen }: { onOpen: OpenHrJoiner }) {
  const [offset, setOffset] = useState(0);
  return (
    <Card title="Steps to finish">
      <p className="mb-2 text-sm text-muted">
        Steps that HR or IT has to finish. IT does not sign in here, so you mark their steps as
        done.
      </p>
      <Loaded query={useWork(mine, offset)}>
        {({ items, total }) =>
          total === 0 ? (
            <Empty>Nothing is waiting on you.</Empty>
          ) : (
            <>
              <StepList items={items} onOpen={onOpen} />
              <Pager total={total} size={PAGE_SIZE} offset={offset} onChange={setOffset} />
            </>
          )
        }
      </Loaded>
      <Link to="/hr/steps" className="mt-3 inline-block text-sm font-semibold text-brand hover:underline">
        See everyone’s open steps
      </Link>
    </Card>
  );
}

function SentRow({ item }: { item: SentMessage }) {
  const [closing, setClosing] = useState(false);
  const facts = [
    `${item.sent_by ?? "HR"}, ${dayOf(item.sent_at)}`,
    item.shared_with_joiner && "Also shown to the joiner",
    item.read !== null && (item.read ? "Read" : "Not read yet"),
    item.status === "resolved" && `Resolved${item.resolution ? `: ${item.resolution}` : ""}`,
  ].filter(Boolean);
  return (
    <li className="space-y-2 py-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-72">
          <p className="font-semibold">
            To {item.receiver_name}
            {item.joiner_name && item.joiner_name !== item.receiver_name && (
              <span className="font-normal">
                , about{" "}
                <Link
                  to={`/hr/candidates/${item.assignment_id}`}
                  className="font-medium text-brand underline"
                >
                  {item.joiner_name}
                </Link>
              </span>
            )}
          </p>
          {item.confidential && (
            <p className="flex items-center gap-1.5 text-sm font-semibold text-bad">
              <Lock size={14} aria-hidden /> Confidential. Do not tell the manager.
            </p>
          )}
          <p className="break-words whitespace-pre-line">{item.message}</p>
          <p className="mt-1 text-sm break-words text-muted">{facts.join(" · ")}</p>
        </div>
        {item.status === "sent" && !closing && (
          <Button
            look="secondary"
            aria-label={`Mark the message to ${item.receiver_name} as resolved`}
            onClick={() => setClosing(true)}
          >
            Mark as resolved
          </Button>
        )}
      </div>
      {closing && (
        <CloseForm
          path={`/hr/escalations/${item.id}/resolve`}
          body={(note) => ({ note })}
          onDone={() => setClosing(false)}
        />
      )}
    </li>
  );
}

function Sent() {
  const [offset, setOffset] = useState(0);
  return (
    <Loaded query={useSentMessages(offset)}>
      {({ items, total }) =>
        total === 0 ? (
          <Empty>Nothing has been sent yet.</Empty>
        ) : (
          <Card>
            <ul className="-my-4 divide-y divide-line">
              {items.map((item) => (
                <SentRow key={item.id} item={item} />
              ))}
            </ul>
            <Pager total={total} size={PAGE_SIZE} offset={offset} onChange={setOffset} />
          </Card>
        )
      }
    </Loaded>
  );
}

function WriteMessage({ onClose }: { onClose: () => void }) {
  const [managerId, setManagerId] = useState("");
  return (
    <Drawer title="Write to a manager" onClose={onClose}>
      <Loaded query={useHrOptions()}>
        {({ managers }) => {
          const manager = managers.find((m) => m.id === managerId);
          return (
            <>
              <Field label="Manager" hint="To write about one person, open them under Candidates.">
                <select
                  value={managerId}
                  onChange={(event) => setManagerId(event.target.value)}
                  className={inputStyle}
                >
                  <option value="">Choose a manager</option>
                  {managers.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
              </Field>
              {manager && (
                <NoteForm managerId={manager.id} managerName={manager.name} onDone={onClose} />
              )}
            </>
          );
        }}
      </Loaded>
    </Drawer>
  );
}

const names = { messages: "Messages to send", tasks: "HR’s own tasks", sent: "Sent" };
type Tab = keyof typeof names;

/** All of HR's work in one place: what to send, what to finish, and what became of it. */
export function ToDoView({ onOpen }: { onOpen: OpenHrJoiner }) {
  const { values, set } = useFilters(["tab"]);
  const [writing, setWriting] = useState(false);
  const tab = (values.tab in names ? values.tab : "messages") as Tab;
  const hidden = useEscalations(secret).data?.total;
  const messages = useMessages().data?.total;
  const tasks = (useWork(mine).data?.total ?? 0) + peopleNeeds(useToday().data).length;
  const counted = (name: Tab, number?: number) => (number ? `${names[name]} (${number})` : names[name]);
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">To do</h1>
          <p className="text-muted">Messages are ready, but nothing is sent until you approve it.</p>
        </div>
        <Button look="secondary" onClick={() => setWriting(true)}>
          Write a message
        </Button>
      </div>
      <Tabs
        label="To do"
        names={{
          messages: counted("messages", (hidden ?? 0) + (messages ?? 0)),
          tasks: counted("tasks", tasks),
          sent: names.sent,
        }}
        current={tab}
        onChange={(name) => set("tab", name === "messages" ? "" : name)}
      />
      <div role="tabpanel" aria-label={names[tab]} className="space-y-4">
        {tab === "messages" && <MessagesToSend />}
        {tab === "tasks" && (
          <>
            <PeopleToHelp />
            <OwnTasks onOpen={onOpen} />
          </>
        )}
        {tab === "sent" && <Sent />}
      </div>
      {writing && <WriteMessage onClose={() => setWriting(false)} />}
    </div>
  );
}

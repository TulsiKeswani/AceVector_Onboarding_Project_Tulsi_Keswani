import { useState } from "react";

import { PAGE_SIZE, useHrOptions, useSentNotes, useSuggestedNotes } from "../../api/hooks";
import type { SentNote, SuggestedNote } from "../../api/types";
import { dayOf } from "../../components/format";
import { Badge, Button, Card, Empty, Field, Loaded, Pager, inputStyle } from "../../components/ui";
import { NoteForm } from "./NoteForm";

function Suggestion({ note }: { note: SuggestedNote }) {
  const [reviewing, setReviewing] = useState(false);
  return (
    <Card>
      <h3 className="font-semibold">About {note.joiner_name}</h3>
      <p className="text-sm text-muted">
        To {note.manager_name}
        {note.last_note_at && ` · Last note sent ${dayOf(note.last_note_at)}`}
      </p>
      <ul className="my-3 list-disc space-y-1 pl-5">
        {note.reasons.map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
      {reviewing ? (
        <NoteForm
          managerId={note.manager_id}
          managerName={note.manager_name}
          joiner={{ assignmentId: note.assignment_id, name: note.joiner_name }}
          draft={note.draft}
          onDone={() => setReviewing(false)}
        />
      ) : (
        <Button
          look={note.last_note_at ? "secondary" : "primary"}
          aria-label={`Review note about ${note.joiner_name}`}
          onClick={() => setReviewing(true)}
        >
          Review note
        </Button>
      )}
    </Card>
  );
}

function Suggestions() {
  const [offset, setOffset] = useState(0);
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">Suggested notes</h2>
      <p className="text-muted">
        Prepared from what is stuck right now. Nothing is sent until you review it.
      </p>
      <Loaded query={useSuggestedNotes(offset)}>
        {({ items, total }) =>
          total === 0 ? (
            <Empty>No manager needs a reminder right now.</Empty>
          ) : (
            <>
              {items.map((note) => (
                <Suggestion key={note.assignment_id} note={note} />
              ))}
              <Pager total={total} size={PAGE_SIZE} offset={offset} onChange={setOffset} />
            </>
          )
        }
      </Loaded>
    </section>
  );
}

export function SentNotes({ notes }: { notes: SentNote[] }) {
  return (
    <ul className="divide-y divide-line">
      {notes.map((note) => (
        <li key={note.id} className="flex items-start justify-between gap-3 py-3">
          <div className="min-w-0 flex-1">
            <p className="break-words">{note.body}</p>
            <p className="text-sm text-muted">
              {note.author_name} to {note.manager_name}, {dayOf(note.created_at)}
              {note.joiner_name && ` · About ${note.joiner_name}`}
              {note.shared_with_joiner && " · Also shared with them"}
            </p>
          </div>
          <Badge tone={note.read ? "good" : "neutral"}>{note.read ? "Read" : "Not read yet"}</Badge>
        </li>
      ))}
    </ul>
  );
}

function WriteNote({ onDone }: { onDone: () => void }) {
  const [managerId, setManagerId] = useState("");
  return (
    <Card title="Write to a manager">
      <Loaded query={useHrOptions()}>
        {({ managers }) => {
          const manager = managers.find((m) => m.id === managerId);
          return (
            <div className="space-y-3">
              <Field
                label="Manager"
                hint="To write about one joiner, open the candidate and write the note there."
              >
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
              {manager ? (
                <NoteForm managerId={manager.id} managerName={manager.name} onDone={onDone} />
              ) : (
                <Button look="quiet" onClick={onDone}>
                  Cancel
                </Button>
              )}
            </div>
          );
        }}
      </Loaded>
    </Card>
  );
}

export function HrNotesView() {
  const [writing, setWriting] = useState(false);
  const [offset, setOffset] = useState(0);
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">Notes to managers</h1>
        {!writing && (
          <Button look="secondary" onClick={() => setWriting(true)}>
            Write a note
          </Button>
        )}
      </div>
      {writing && <WriteNote onDone={() => setWriting(false)} />}
      <Suggestions />
      <Card title="Sent">
        <Loaded query={useSentNotes(offset)}>
          {({ items, total }) =>
            total === 0 ? (
              <Empty>No notes sent yet.</Empty>
            ) : (
              <>
                <SentNotes notes={items} />
                <Pager total={total} size={PAGE_SIZE} offset={offset} onChange={setOffset} />
              </>
            )
          }
        </Loaded>
      </Card>
    </div>
  );
}

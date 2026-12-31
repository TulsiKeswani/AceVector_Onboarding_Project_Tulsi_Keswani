import type { SentNote } from "../../api/types";
import { dayOf } from "../../components/format";
import { Badge } from "../../components/ui";

export function SentNotes({ notes }: { notes: SentNote[] }) {
  return (
    <ul className="divide-y divide-line">
      {notes.map((note) => (
        <li key={note.id} className="flex items-start justify-between gap-3 py-3">
          <div className="min-w-0 flex-1">
            <p className="break-words whitespace-pre-line">{note.body}</p>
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

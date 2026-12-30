import { useChange, useNotes } from "../../api/hooks";
import { dayOf } from "../../components/format";
import { Badge, Button, Card, Empty, Loaded } from "../../components/ui";

export function NotesView() {
  const change = useChange();
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">HR notes</h1>
      <Loaded query={useNotes()}>
        {(notes) =>
          notes.length === 0 ? (
            <Empty>HR has not sent you any notes.</Empty>
          ) : (
            notes.map((note) => (
              <Card key={note.id}>
                <p className="break-words whitespace-pre-line">{note.body}</p>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
                  <p className="text-sm text-muted">
                    {note.author_name}, {dayOf(note.created_at)}
                    {note.joiner_name && ` · About ${note.joiner_name}`}
                    {note.shared_with_joiner && " · Also shared with them"}
                  </p>
                  {note.read ? (
                    <Badge tone="good">Read</Badge>
                  ) : (
                    <Button
                      look="secondary"
                      busy={change.isPending}
                      onClick={() =>
                        change.save({ path: `/manager/notes/${note.id}/read`, success: "Marked as read" })
                      }
                    >
                      Mark as read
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

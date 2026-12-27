import type { PersonCard } from "../../api/types";
import { Avatar } from "../../components/ui";

/** Who this page is about, and how to reach them. */
export function PersonHeader({ title, person }: { title: string; person: PersonCard }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-4">
      <h1 className="text-2xl font-bold">{title}</h1>
      <div className="flex items-center gap-3">
        <Avatar name={person.full_name} />
        <div>
          <p className="font-semibold">{person.full_name}</p>
          <p className="text-sm text-muted">
            {person.designation} ·{" "}
            <a href={`mailto:${person.email}`} className="font-medium text-brand underline">
              Send an email
            </a>
          </p>
        </div>
      </div>
    </div>
  );
}

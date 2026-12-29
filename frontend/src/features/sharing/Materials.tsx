import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { useChange } from "../../api/hooks";
import type { CompanyDocument, Material, Task, TaskMaterial } from "../../api/types";
import { useToast } from "../../components/Toast";
import { Button, inputStyle } from "../../components/ui";
import { PickFile } from "./PickFile";
import { OpenItem } from "./SharedList";

/** A link or file that is the same for everyone, from the plan itself. */
export function OpenMaterial({ item }: { item: Material }) {
  return (
    <OpenItem
      path={`/template-files/${item.file_id}`}
      item={{
        id: item.file_id ?? item.url!,
        kind: item.file_id ? "file" : "link",
        title: item.title,
        url: item.url,
        file_name: item.file_name,
      }}
    />
  );
}

/** A link or file that HR added once for every role. */
export function OpenCompanyDocument({ item }: {
  item: Pick<CompanyDocument, "id" | "title" | "url" | "file_name">;
}) {
  return (
    <OpenItem
      path={`/company-documents/${item.id}/file`}
      item={{ ...item, kind: item.url ? "link" : "file" }}
    />
  );
}

/** Things the plan asks of a person that the joiner is still waiting for. */
export const stillToCome = (task: Task) =>
  task.materials.filter((m) => m.given_by !== "company" && !m.given);

/** One thing the plan asks this person to give the joiner: a link or a file. */
function Give({ task, item, name, canShareFiles }: {
  task: Task;
  item: TaskMaterial;
  name: string;
  canShareFiles: boolean;
}) {
  const change = useChange();
  const queries = useQueryClient();
  const toast = useToast();
  const [url, setUrl] = useState("");
  const base = `/tasks/${task.id}/materials`;
  return (
    <li className="p-3">
      <p className="mb-2 font-semibold">{item.title}</p>
      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          change.save({
            path: `${base}/link`,
            body: { title: item.title, url: url.trim() },
            success: `${item.title} given to ${name}`,
          });
        }}
      >
        <input
          type="url"
          required
          aria-label={`Link: ${item.title}`}
          placeholder="Paste a link, https://"
          maxLength={2048}
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          className={`${inputStyle} min-w-40 flex-1 basis-52`}
        />
        <Button type="submit" busy={change.isPending} disabled={!url.trim()}>
          Give link
        </Button>
        {canShareFiles && (
          <PickFile
            path={`${base}/file`}
            paper={item.title}
            label="Or choose a file"
            about={`Choose a file: ${item.title}`}
            tooBig="Give a link to it instead."
            onSent={() => {
              toast(`${item.title} given to ${name}`);
              return queries.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "me" });
            }}
          />
        )}
      </form>
    </li>
  );
}

/** What the plan asks this person to give, and what is still to come from someone else. */
export function GiveMaterials({ task, viewer, name, canShareFiles }: {
  task: Task;
  viewer: "manager" | "hr";
  /** The joiner's first name. */
  name: string;
  canShareFiles: boolean;
}) {
  if (task.status === "completed") return null;
  const missing = stillToCome(task);
  const mine = missing.filter((m) => m.can_give);
  const others = missing.filter((m) => !m.can_give);
  return (
    <>
      {mine.length > 0 && (
        <div className="mt-3">
          <p className="mb-2 font-medium">{name} needs this from you</p>
          <ul className="divide-y divide-line rounded-lg border border-line bg-white">
            {mine.map((item) => (
              <Give
                key={item.title}
                task={task}
                item={item}
                name={name}
                canShareFiles={canShareFiles}
              />
            ))}
          </ul>
        </div>
      )}
      {others.length > 0 && (
        <p className="mt-2 text-sm text-muted">
          {viewer === "hr" ? "Their manager" : "HR"} still has to give{" "}
          {others.map((m) => m.title).join(", ")}.
        </p>
      )}
    </>
  );
}

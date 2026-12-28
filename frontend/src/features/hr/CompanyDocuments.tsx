import { useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";

import { useChange, useHrCompanyDocuments } from "../../api/hooks";
import type { HrCompanyDocuments } from "../../api/types";
import { dayOf } from "../../components/format";
import { useToast } from "../../components/Toast";
import { Button, Drawer, Empty, Field, Loaded, inputStyle } from "../../components/ui";
import { OpenCompanyDocument } from "../sharing/Materials";
import { PickFile } from "../sharing/PickFile";

const HOME = "/hr/company-documents";

/** A link to paste, or a file to choose. Either one is saved straight away. */
function LinkOrFile({ about, link, file, canAddFiles, success, onSaved }: {
  about: string;
  link: { path: string; more?: object };
  file: { path: string; paper?: (file: File) => string };
  canAddFiles: boolean;
  success: string;
  onSaved: () => void;
}) {
  const change = useChange();
  const queries = useQueryClient();
  const toast = useToast();
  const [url, setUrl] = useState("");
  return (
    <div className="space-y-3">
      {canAddFiles && (
        <PickFile
          path={file.path}
          paper={file.paper}
          label="Choose a file"
          about={`Choose a file for ${about}`}
          tooBig="Add a link to it instead."
          onSent={async () => {
            toast(success);
            onSaved();
            await queries.invalidateQueries({ queryKey: [HOME] });
          }}
        />
      )}
      <form
        className="flex flex-wrap gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          change.save({ path: link.path, body: { ...link.more, url: url.trim() }, success }, onSaved);
        }}
      >
        <input
          type="url"
          required
          aria-label={`Link for ${about}`}
          placeholder={canAddFiles ? "Or paste a link, https://" : "Paste a link, https://"}
          maxLength={2048}
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          className={`${inputStyle} min-w-40 flex-1 basis-52`}
        />
        <Button type="submit" look="secondary" busy={change.isPending} disabled={!url.trim()}>
          Save link
        </Button>
      </form>
    </div>
  );
}

function AddDocument({ steps, canAddFiles, onDone }: {
  steps: HrCompanyDocuments["steps"];
  canAddFiles: boolean;
  onDone: () => void;
}) {
  const [title, setTitle] = useState("");
  const [step, setStep] = useState("");
  const name = title.trim();
  return (
    <section aria-label="Add a document" className="space-y-4 rounded-lg border border-line p-4">
      <Field label="Name">
        <input
          autoFocus
          maxLength={100}
          placeholder="Such as Code of Conduct"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          className={inputStyle}
        />
      </Field>
      <Field label="Show it on a step (optional)" hint="Every joiner also finds it under Resources.">
        <select value={step} onChange={(event) => setStep(event.target.value)} className={inputStyle}>
          <option value="">Only under Resources</option>
          {steps.map(({ key, title }) => (
            <option key={key} value={key}>
              {title}
            </option>
          ))}
        </select>
      </Field>
      {name.length < 2 ? (
        <p className="text-muted">Give it a name, then add the file or link.</p>
      ) : (
        <LinkOrFile
          about={name}
          canAddFiles={canAddFiles}
          link={{ path: `${HOME}/link`, more: { title: name, step_key: step || null } }}
          file={{
            path: `${HOME}/file${step && `?step_key=${encodeURIComponent(step)}`}`,
            paper: () => name,
          }}
          success={`“${name}” added for every role`}
          onSaved={onDone}
        />
      )}
      <Button look="quiet" className="-ml-3" onClick={onDone}>
        Cancel
      </Button>
    </section>
  );
}

function Row({ item, canAddFiles }: {
  item: HrCompanyDocuments["documents"][number];
  canAddFiles: boolean;
}) {
  const change = useChange();
  const [open, setOpen] = useState<"replace" | "remove" | null>(null);
  const path = `${HOME}/${item.id}`;
  const close = () => setOpen(null);
  return (
    <li className="space-y-3 py-4">
      <div>
        <OpenCompanyDocument item={item} />
        <p className="pl-6 text-sm text-muted">
          {item.step_title ? `On ${item.step_title}` : "Only under Resources"}
        </p>
        <p className="pl-6 text-sm text-muted">
          Updated {dayOf(item.changed_at)} by {item.changed_by}
        </p>
      </div>
      {open === null && (
        <div className="flex gap-2 pl-6">
          <Button look="secondary" aria-label={`Replace ${item.title}`} onClick={() => setOpen("replace")}>
            Replace
          </Button>
          <Button look="quiet" aria-label={`Remove ${item.title}`} onClick={() => setOpen("remove")}>
            Remove
          </Button>
        </div>
      )}
      {open === "replace" && (
        <div className="space-y-3 pl-6">
          <p>Every joiner sees the new version straight away.</p>
          <LinkOrFile
            about={item.title}
            canAddFiles={canAddFiles}
            link={{ path: `${path}/link` }}
            file={{ path: `${path}/file` }}
            success={`“${item.title}” replaced for every role`}
            onSaved={close}
          />
          <Button look="quiet" className="-ml-3" onClick={close}>
            Cancel
          </Button>
        </div>
      )}
      {open === "remove" && (
        <div className="space-y-3 pl-6">
          <p className="font-medium">Remove it for every joiner?</p>
          <div className="flex gap-2">
            <Button
              busy={change.isPending}
              onClick={() =>
                change.save({ method: "DELETE", path, success: `“${item.title}” removed` }, close)
              }
            >
              Yes, remove it
            </Button>
            <Button look="quiet" onClick={close}>
              Keep it
            </Button>
          </div>
        </div>
      )}
    </li>
  );
}

/** Documents that are the same for every role, such as policies. Each is added once. */
export function CompanyDocuments({ onClose }: { onClose: () => void }) {
  const [adding, setAdding] = useState(false);
  return (
    <Drawer title="Company documents" onClose={onClose}>
      <p className="text-muted">
        Add a document here once, and every joiner in every role has it, including the ones who have
        already started. Everyone in the company can open these, so leave out personal papers.
      </p>
      <Loaded query={useHrCompanyDocuments()}>
        {({ documents, steps, can_add_files: canAddFiles }) => (
          <div className="space-y-4">
            {adding ? (
              <AddDocument steps={steps} canAddFiles={canAddFiles} onDone={() => setAdding(false)} />
            ) : (
              <Button onClick={() => setAdding(true)}>
                <Plus size={16} aria-hidden /> Add a document
              </Button>
            )}
            {documents.length > 0 ? (
              <ul className="divide-y divide-line">
                {documents.map((item) => (
                  <Row key={item.id} item={item} canAddFiles={canAddFiles} />
                ))}
              </ul>
            ) : (
              !adding && <Empty>No documents yet. Start with your policies.</Empty>
            )}
          </div>
        )}
      </Loaded>
    </Drawer>
  );
}

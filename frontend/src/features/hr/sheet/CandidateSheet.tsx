import { useMutation } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../../../api/client";
import { useHrOptions } from "../../../api/hooks";
import type { CheckedSheet, HrOptions, Sheet } from "../../../api/types";
import { useToast } from "../../../components/Toast";
import { Button, ButtonLink, Card, Loaded } from "../../../components/ui";
import { CheckList } from "./CheckList";
import { ChooseColumns } from "./ChooseColumns";
import { UploadSheet, readSheet } from "./UploadSheet";
import { WelcomeEmails } from "./WelcomeEmails";
import type { SheetPerson } from "./columns";
import { type Row, merge } from "./rows";

const steps = ["Upload", "Choose columns", "Check and add"];

function Steps({ at }: { at: number }) {
  return (
    <ol className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
      {steps.map((name, n) => (
        <li
          key={name}
          aria-current={n === at ? "step" : undefined}
          className={n === at ? "font-semibold text-brand" : "text-muted"}
        >
          {n + 1}. {name}
        </li>
      ))}
    </ol>
  );
}

function Flow({ options }: { options: HrOptions }) {
  const toast = useToast();
  const [file, setFile] = useState<File>();
  const [sheet, setSheet] = useState<Sheet>();
  const [asked, setAsked] = useState<{ people: SheetPerson[]; date: string }>();
  const [rows, setRows] = useState<Row[]>();
  const [mostAtOnce, setMostAtOnce] = useState(0);
  const [added, setAdded] = useState<{ emails: string[]; send: boolean }>();

  const other = useMutation({
    mutationFn: (name: string) => readSheet(file!, name),
    onSuccess: setSheet,
    onError: (error) => toast(error.message, "error"),
  });
  const check = useMutation({
    mutationFn: ({ people }: { people: SheetPerson[]; date: string }) =>
      api.post<CheckedSheet>("/hr/candidate-sheets/check", { people }),
    onSuccess: (checked, { date }) => {
      setMostAtOnce(checked.most_at_once);
      setRows((before) => merge(before ?? [], checked.people, date));
    },
    onError: (error) => toast(error.message, "error"),
  });

  if (added) {
    const n = added.emails.length;
    return (
      <div className="max-w-2xl space-y-5">
        <Card title={`${n} ${n === 1 ? "candidate was" : "candidates were"} added`}>
          <p className="mb-4">
            Each has a 90-day plan, and their manager can see them now. We did not keep your sheet.
          </p>
          <ButtonLink to="/hr/candidates">See candidates</ButtonLink>
        </Card>
        <WelcomeEmails only={added.emails} start={added.send} />
      </div>
    );
  }
  const at = rows ? 2 : sheet ? 1 : 0;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Steps at={at} />
        {at > 0 && (
          <div className="flex flex-wrap gap-2">
            {at === 2 && (
              <Button look="quiet" onClick={() => setRows(undefined)}>
                Change columns
              </Button>
            )}
            <Button
              look="quiet"
              onClick={() => {
                setRows(undefined);
                setSheet(undefined);
              }}
            >
              Choose another file
            </Button>
          </div>
        )}
      </div>
      {!sheet && (
        <UploadSheet
          onRead={(found, from) => {
            setSheet(found);
            setFile(from);
          }}
        />
      )}
      {/* Stays in place behind the list, so going back keeps the chosen columns. */}
      {sheet && (
        <div hidden={!!rows}>
          <ChooseColumns
            key={sheet.sheet}
            sheet={sheet}
            busy={other.isPending || check.isPending}
            onSheet={(name) => other.mutate(name)}
            onDone={(people, date) => {
              setAsked({ people, date });
              check.mutate({ people, date });
            }}
          />
        </div>
      )}
      {rows && (
        <CheckList
          rows={rows}
          options={options}
          mostAtOnce={mostAtOnce}
          checking={check.isPending}
          onRows={setRows}
          onCheck={() => asked && check.mutate(asked)}
          onAdded={(people, send) => setAdded({ emails: people.map((p) => p.email), send })}
        />
      )}
    </div>
  );
}

export function CandidateSheet() {
  return (
    <div className="space-y-5">
      <div>
        <Link to="/hr/candidates" className="inline-flex items-center gap-1 font-medium text-brand">
          <ArrowLeft size={16} aria-hidden /> Candidates
        </Link>
        <h1 className="mt-1 text-2xl font-bold">Add candidates from a sheet</h1>
      </div>
      <Loaded query={useHrOptions()}>{(options) => <Flow options={options} />}</Loaded>
    </div>
  );
}

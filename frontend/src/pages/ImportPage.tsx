import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { FormEvent } from "react";

import { api, ApiError } from "../api/client";
import type { ImportJob } from "../api/types";
import { ErrorState } from "../components/states";
import { Button, ButtonLink, PageHeader, Panel } from "../components/ui";
import { formatNumber } from "../lib/format";

interface Issue {
  severity: string;
  message: string;
}

export default function ImportPage() {
  const queryClient = useQueryClient();
  const upload = useMutation({
    mutationFn: (form: FormData) => api.post<ImportJob>("/ingestion/jobs", form),
    onSuccess: () => queryClient.invalidateQueries(),
  });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    upload.mutate(new FormData(event.currentTarget));
  };
  const details = upload.error instanceof ApiError ? upload.error.details : null;
  const problems = (details as { issues?: Issue[] } | null)?.issues;

  return (
    <>
      <PageHeader
        title="Import customers"
        description="A file is imported completely or not at all. Customers that already exist are skipped."
      />
      <Panel className="max-w-3xl">
        <form onSubmit={submit}>
          <label htmlFor="file" className="mb-1 block text-sm font-semibold">
            CSV file
          </label>
          <input
            id="file"
            name="file"
            type="file"
            accept=".csv,text/csv"
            required
            onChange={() => upload.reset()}
            className="block w-full rounded-md border border-field p-2 file:mr-3 file:min-h-9 file:rounded file:border-0 file:bg-accent-soft file:px-3 file:font-semibold file:text-ink"
          />
          <p className="mt-2 max-w-prose text-sm text-muted">
            Use the columns of the Telco dataset. To see an example, export your customers first.
          </p>
          <Button type="submit" className="mt-5" disabled={upload.isPending}>
            {upload.isPending ? "Importing…" : "Import file"}
          </Button>
        </form>
        <div className="mt-6 empty:hidden">
          {upload.error && !problems && <ErrorState error={upload.error} />}
          {problems && (
            <div role="alert" className="rounded-md bg-danger-soft p-4">
              <p className="font-semibold">Nothing was imported. Fix these problems and try again:</p>
              <Issues issues={problems.filter((issue) => issue.severity === "error")} />
            </div>
          )}
          {upload.data && (
            <div role="status" className="rounded-md bg-accent-soft p-4">
              <p className="font-semibold">
                New customers added: {formatNumber(upload.data.rows_added)}. Already there and
                skipped: {formatNumber(upload.data.rows_skipped)}.
              </p>
              <Issues issues={upload.data.issues as unknown as Issue[]} />
              {upload.data.rows_added > 0 && (
                <div className="mt-4">
                  <p className="mb-3">New customers have no score yet.</p>
                  <ButtonLink to="/predictions">Go to Churn predictions</ButtonLink>
                </div>
              )}
            </div>
          )}
        </div>
      </Panel>
    </>
  );
}

function Issues({ issues }: { issues: Issue[] }) {
  if (issues.length === 0) return null;
  return (
    <ul className="mt-2 list-disc space-y-1 pl-5">
      {issues.map((issue) => (
        <li key={issue.message}>{issue.message}</li>
      ))}
    </ul>
  );
}

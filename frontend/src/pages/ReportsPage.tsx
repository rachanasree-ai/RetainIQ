import { useState } from "react";

import { api, describeError } from "../api/client";
import { useToast } from "../components/toast";
import { Button, PageHeader, Panel, TextField } from "../components/ui";

const REPORTS = [
  {
    kind: "risk",
    title: "Churn risk",
    text: "One line per customer: the last score in the period, the monthly charge and the expected loss.",
  },
  {
    kind: "revenue",
    title: "Revenue",
    text: "Revenue and expected loss by risk, contract, internet plan and payment method.",
  },
  {
    kind: "model",
    title: "Model performance",
    text: "The measured results of every model, and how many scores it made in the period.",
  },
];

export default function ReportsPage() {
  const toast = useToast();
  const [first, setFirst] = useState("");
  const [last, setLast] = useState("");
  const [busy, setBusy] = useState("");
  const download = async (kind: string) => {
    setBusy(kind);
    try {
      const days = { first_day: first, last_day: last };
      await api.download(`/reports/${kind}`, days, `${kind}-report.csv`);
    } catch (error) {
      toast(describeError(error));
    } finally {
      setBusy("");
    }
  };
  return (
    <>
      <PageHeader
        title="Reports"
        description="CSV files that open in Excel. They use stored scores, so an old period always gives the same result."
      />
      <Panel title="Period" note="The days on which customers were scored, in UTC. Leave both empty to include every scoring." className="mb-5">
        <div className="grid max-w-xl gap-4 sm:grid-cols-2">
          <TextField
            label="First day"
            type="date"
            value={first}
            max={last || undefined}
            onChange={(event) => setFirst(event.target.value)}
          />
          <TextField
            label="Last day"
            type="date"
            value={last}
            min={first || undefined}
            onChange={(event) => setLast(event.target.value)}
          />
        </div>
      </Panel>
      <Panel>
        <ul className="divide-y divide-line">
          {REPORTS.map(({ kind, title, text }) => (
            <li
              key={kind}
              className="flex flex-wrap items-center justify-between gap-4 py-4 first:pt-0 last:pb-0"
            >
              <div>
                <h2 className="text-lg font-semibold">{title}</h2>
                <p className="max-w-prose text-muted">{text}</p>
              </div>
              <Button
                variant="secondary"
                aria-label={`Download the ${title.toLowerCase()} report`}
                disabled={busy !== ""}
                onClick={() => void download(kind)}
              >
                {busy === kind ? "Preparing…" : "Download CSV"}
              </Button>
            </li>
          ))}
        </ul>
      </Panel>
    </>
  );
}

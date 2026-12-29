import { useQuery } from "@tanstack/react-query";
import { CircleCheck, OctagonAlert, TriangleAlert } from "lucide-react";

import { api } from "../api/client";
import type { Drift, DriftLevel, Health } from "../api/types";
import { EmptyState, Loaded } from "../components/states";
import { Facts, PageHeader, Panel, Table } from "../components/ui";
import { formatDateTime, formatNumber, formatPercent } from "../lib/format";
import { DRIFT_LABELS, featureLabel } from "../lib/labels";

const LOOK = {
  stable: { icon: CircleCheck, color: "text-low" },
  watch: { icon: TriangleAlert, color: "text-medium" },
  drift: { icon: OctagonAlert, color: "text-high" },
} satisfies Record<DriftLevel, object>;

export default function MonitoringPage() {
  const health = useQuery({
    queryKey: ["monitoring", "health"],
    queryFn: () => api.get<Health>("/monitoring/health"),
  });
  const drift = useQuery({
    queryKey: ["monitoring", "drift"],
    queryFn: () => api.get<Drift>("/monitoring/drift"),
  });
  return (
    <>
      <PageHeader
        title="Model monitoring"
        description="Shows whether the model in use still fits today's customers. Nothing is retrained automatically."
      />
      <Loaded query={health} height="h-64">
        {(data) => <HealthPanels health={data} />}
      </Loaded>
      <Panel
        className="mt-5"
        title="Have the customers changed?"
        note="Compares the first and the newest scoring of all customers by the model in use."
      >
        <Loaded query={drift} height="h-64">
          {(data) =>
            data.level === null ? (
              <EmptyState title="Two scoring runs are needed">
                Score all active customers at least twice, with 100 customers or more each time.
              </EmptyState>
            ) : (
              <DriftTable drift={data} />
            )
          }
        </Loaded>
      </Panel>
    </>
  );
}

function HealthPanels({ health }: { health: Health }) {
  const time = (value: string | null) => (value ? formatDateTime(value) : "Never");
  return (
    <div className="grid items-start gap-5 lg:grid-cols-2">
      <Panel title="What to do">
        {health.advice.length === 0 ? (
          <p className="flex gap-2">
            <CircleCheck className="mt-0.5 size-5 shrink-0 text-low" aria-hidden />
            Nothing needs attention.
          </p>
        ) : (
          <ul className="space-y-3">
            {health.advice.map((text) => (
              <li key={text} className="flex gap-2">
                <TriangleAlert className="mt-0.5 size-5 shrink-0 text-medium" aria-hidden />
                {text}
              </li>
            ))}
          </ul>
        )}
      </Panel>
      <Panel title="Model in use" note={health.model_version ?? "None"}>
        <Facts
          items={[
            ["Trained", time(health.trained_at)],
            ["Last scoring", time(health.last_scored_at)],
            [
              "Scored by this model",
              `${formatNumber(health.scored_by_this_model)} of ${formatNumber(health.active_customers)}`,
            ],
            [
              "Left after a score",
              health.left_after_scoring === 0
                ? "Nobody yet"
                : `${formatNumber(health.left_after_scoring)}, of whom ${formatNumber(health.left_and_flagged)} had been flagged`,
            ],
          ]}
        />
      </Panel>
    </div>
  );
}

function DriftTable({ drift }: { drift: Drift }) {
  return (
    <>
      <p className="mb-4 text-muted">
        {drift.first_run && formatDateTime(drift.first_run)} compared with{" "}
        {drift.latest_run && formatDateTime(drift.latest_run)}.
      </p>
      <Table label="Change per input">
        <thead>
          <tr>
            <th scope="col">Input</th>
            <th scope="col">Result</th>
            <th scope="col" className="text-right">
              Change (PSI)
            </th>
            <th scope="col">Largest shift</th>
          </tr>
        </thead>
        <tbody>
          {drift.features.map((item) => {
            const { icon: Icon, color } = LOOK[item.level];
            return (
              <tr key={item.feature}>
                <th scope="row" className="border-t border-line whitespace-nowrap">
                  {featureLabel(item.feature)}
                </th>
                <td className="whitespace-nowrap">
                  <span className="inline-flex items-center gap-1.5">
                    <Icon className={`size-4 ${color}`} aria-hidden />
                    {DRIFT_LABELS[item.level]}
                  </span>
                </td>
                <td className="text-right">{item.psi.toFixed(3)}</td>
                <td className="min-w-64">{largestShift(item)}</td>
              </tr>
            );
          })}
        </tbody>
      </Table>
      <p className="mt-4 max-w-prose text-sm text-muted">
        PSI is the Population Stability Index. Below 0.1 is stable, up to 0.25 deserves a look, and
        above that the change is large.
      </p>
    </>
  );
}

function largestShift({ feature, before, now }: Drift["features"][number]): string {
  const change = (value: string) => Math.abs((now[value] ?? 0) - (before[value] ?? 0));
  const value = Object.keys(before).reduce((a, b) => (change(b) > change(a) ? b : a));
  if (change(value) < 0.005) return "None";
  const name = feature === "tenure_months" && value !== "Not known" ? `${value} months` : value;
  return `${name}: ${formatPercent(before[value] ?? 0)} before, ${formatPercent(now[value] ?? 0)} now`;
}

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api } from "../api/client";
import { useExposure, useImportance, useRiskLimits } from "../api/queries";
import type { ScoringRun } from "../api/types";
import { useSession } from "../auth/session";
import { BarList, ChartPanel } from "../components/charts";
import { RISK_ORDER, RiskBadge } from "../components/risk";
import { EmptyState, ErrorState, Loaded } from "../components/states";
import { Button, ButtonLink, PageHeader, Panel, Table } from "../components/ui";
import { formatMoney, formatNumber, formatPercent } from "../lib/format";
import { featureLabel } from "../lib/labels";

export default function PredictionsPage() {
  const { can } = useSession();
  const queryClient = useQueryClient();
  const byRisk = useExposure("risk");
  const limits = useRiskLimits();
  const run = useMutation({
    mutationFn: () => api.post<ScoringRun>("/predictions/batch"),
    onSuccess: () => queryClient.invalidateQueries(),
  });

  return (
    <>
      <PageHeader
        title="Churn predictions"
        description="The model gives every active customer a probability of leaving."
        actions={
          can("admin", "analyst") && (
            <Button disabled={run.isPending} onClick={() => run.mutate()}>
              {run.isPending ? "Scoring…" : "Score all active customers"}
            </Button>
          )
        }
      />
      {run.error && <ErrorState error={run.error} />}
      {run.data && (
        <p role="status" className="mb-5 rounded-md bg-accent-soft p-4">
          Scored {formatNumber(run.data.scored)} customers.{" "}
          {run.data.newly_high_risk === 0
            ? "Nobody new is at High risk."
            : `${run.data.newly_high_risk} moved to High risk since their last score.`}
        </p>
      )}
      <div className="grid gap-5 xl:grid-cols-2">
        <Panel title="Active customers by risk">
          <Loaded query={byRisk}>
            {(rows) =>
              rows.length === 0 ? (
                <EmptyState title="No active customers yet" />
              ) : (
                <Table label="Active customers by risk">
                  <thead>
                    <tr>
                      <th scope="col">Risk</th>
                      <th scope="col">Probability</th>
                      <th scope="col" className="text-right">
                        Customers
                      </th>
                      <th scope="col" className="text-right">
                        Monthly revenue
                      </th>
                      <th scope="col">
                        <span className="sr-only">Open list</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...RISK_ORDER].reverse().map((name) => {
                      const row = rows.find((item) => item.group === name);
                      return (
                        <tr key={name}>
                          <td>
                            <RiskBadge category={name} />
                          </td>
                          <td>{limits.data && range(name, limits.data)}</td>
                          <td className="text-right">{formatNumber(row?.customers ?? 0)}</td>
                          <td className="text-right">{formatMoney(row?.monthly_revenue ?? 0)}</td>
                          <td className="text-right">
                            <ButtonLink
                              variant="secondary"
                              to={`/customers?status=active&risk=${name}&sort=-churn_probability`}
                              aria-label={`Show ${name} risk customers`}
                            >
                              Show
                            </ButtonLink>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </Table>
              )
            }
          </Loaded>
          {typeof limits.data?.contact_from === "number" && (
            <p className="mt-4 max-w-prose text-sm text-muted">
              Contact is advised from {formatPercent(limits.data.contact_from)}, whatever the
              category. The limit is chosen so that few leavers are missed, because losing a
              customer is assumed to cost more than one unneeded call.
            </p>
          )}
        </Panel>
        <Loaded query={useImportance()} height="h-96">
          {(data) => {
            const features = Object.entries(data.importance)
              .slice(0, 8)
              .map(([name, value]) => ({ label: featureLabel(name), value }));
            return (
              <ChartPanel
                title="What the model relies on"
                note={data.note}
                table={{
                  columns: ["Feature", "Average effect on the score"],
                  rows: features.map((item) => [item.label, item.value.toFixed(2)]),
                }}
              >
                <BarList
                  name="Average effect"
                  format={(value) => value.toFixed(2)}
                  data={features}
                />
              </ChartPanel>
            );
          }}
        </Loaded>
      </div>
    </>
  );
}

function range(name: string, limits: { medium_from: number; high_from: number }): string {
  if (name === "Low") return `Below ${formatPercent(limits.medium_from)}`;
  if (name === "High") return `${formatPercent(limits.high_from)} or more`;
  return `${formatPercent(limits.medium_from)} up to ${formatPercent(limits.high_from)}`;
}

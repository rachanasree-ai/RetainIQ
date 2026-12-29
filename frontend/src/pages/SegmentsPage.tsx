import { Link } from "react-router";

import { api } from "../api/client";
import { useSegments } from "../api/queries";
import type { SegmentRun } from "../api/types";
import { useSession } from "../auth/session";
import { BarList, ChartPanel } from "../components/charts";
import { DemoDataNote } from "../components/DemoDataNote";
import { EmptyState, Loaded } from "../components/states";
import { Button, PageHeader, Panel, Table } from "../components/ui";
import { useAction } from "../components/useAction";
import {
  formatDateTime,
  formatMoney,
  formatNumber,
  formatPercent,
  formatWholeMoney,
} from "../lib/format";

export default function SegmentsPage() {
  const { can } = useSession();
  const segments = useSegments();
  const make = useAction(
    () => api.post<SegmentRun>("/segments/runs"),
    (run) => `Made ${run.segments.length} segments from ${formatNumber(run.customers)} customers`,
  );
  return (
    <>
      <PageHeader
        title="Segments"
        description="Active customers grouped by how long they have stayed and how much they pay."
        actions={
          can("admin", "analyst") && (
            <Button disabled={make.isPending} onClick={() => make.mutate()}>
              {make.isPending ? "Working…" : segments.data ? "Update segments" : "Make segments"}
            </Button>
          )
        }
      />
      <Loaded query={segments} height="h-96">
        {(run) =>
          run ? (
            <Segments run={run} />
          ) : (
            <Panel>
              <EmptyState title="No segments yet">
                {can("admin", "analyst")
                  ? "RetainIQ finds the groups in your customers by itself."
                  : "An analyst or administrator can make them."}
              </EmptyState>
            </Panel>
          )
        }
      </Loaded>
      <DemoDataNote />
    </>
  );
}

function Segments({ run }: { run: SegmentRun }) {
  const losses = run.segments
    .filter((segment) => segment.profile.expected_monthly_loss !== null)
    .map(({ name, profile }) => ({ label: name, value: Number(profile.expected_monthly_loss) }))
    .sort((a, b) => b.value - a.value);
  return (
    <div className="space-y-5">
      <Panel title="Compare the segments" note={`Made ${formatDateTime(run.created_at)}`}>
        <Table label="Segments">
          <thead>
            <tr>
              <th scope="col">Segment</th>
              <th scope="col" className="text-right">
                Customers
              </th>
              <th scope="col" className="text-right">
                Average months
              </th>
              <th scope="col" className="text-right">
                Average charge
              </th>
              <th scope="col" className="text-right">
                Monthly revenue
              </th>
              <th scope="col" className="text-right">
                Average churn probability
              </th>
              <th scope="col" className="text-right">
                High risk
              </th>
              <th scope="col">Most common contract</th>
            </tr>
          </thead>
          <tbody>
            {run.segments.map(({ id, name, profile }) => (
              <tr key={id}>
                <td className="min-w-52">
                  <Link
                    to={`/customers?segment_id=${id}`}
                    className="font-semibold text-accent underline underline-offset-2"
                  >
                    {name}
                  </Link>
                </td>
                <td className="text-right">{formatNumber(profile.customers)}</td>
                <td className="text-right">{profile.average_tenure_months?.toFixed(0) ?? "-"}</td>
                <td className="text-right">{formatMoney(profile.average_monthly_charges)}</td>
                <td className="text-right">{formatWholeMoney(profile.monthly_revenue)}</td>
                <td className="text-right">
                  {profile.average_churn_probability === null
                    ? "Not scored"
                    : formatPercent(profile.average_churn_probability)}
                </td>
                <td className="text-right">{formatNumber(profile.high_risk_customers)}</td>
                <td className="whitespace-nowrap">
                  {profile.most_common_contract
                    ? `${profile.most_common_contract.value} (${formatPercent(profile.most_common_contract.share)})`
                    : "Not known"}
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      </Panel>
      {losses.length > 0 && (
        <ChartPanel
          title="Expected monthly loss by segment"
          note="Churn probability multiplied by the monthly charge, added up."
          table={{
            columns: ["Segment", "Expected monthly loss"],
            rows: losses.map(({ label, value }) => [label, formatMoney(value)]),
          }}
        >
          <BarList
            data={losses}
            name="Expected monthly loss"
            format={formatWholeMoney}
            labelWidth={190}
          />
        </ChartPanel>
      )}
      <Panel title="How clear are these groups?">
        <p className="max-w-prose">
          Separation is {run.quality.separation.toFixed(2)}, where 1 means fully separate groups and
          0 means overlapping ones. Stability is {run.quality.stability.toFixed(2)}, where 1 means
          that the same groups come back when part of the customers is left out. Churn risk was not
          used to make the groups.
        </p>
      </Panel>
    </div>
  );
}

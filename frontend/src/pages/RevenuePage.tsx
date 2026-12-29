import { useState } from "react";

import { usePriorities, useRevenueSummary } from "../api/queries";
import { DemoDataNote } from "../components/DemoDataNote";
import { Exposure } from "../components/Exposure";
import { PriorityTable } from "../components/PriorityTable";
import { Loaded } from "../components/states";
import { PageHeader, Pager, Panel } from "../components/ui";
import { formatMoney, formatNumber } from "../lib/format";

export default function RevenuePage() {
  const [page, setPage] = useState(1);
  const summary = useRevenueSummary();
  return (
    <>
      <PageHeader
        title="Revenue"
        description="What active customers pay each month, and how much of it is at stake."
      />
      <Panel>
        <Loaded query={summary}>
          {(data) => (
            <dl className="grid gap-x-10 gap-y-6 sm:grid-cols-3">
              <Figure name="Monthly revenue" value={data.monthly_revenue}>
                From {formatNumber(data.customers)} active customers
                {Number(data.unscored_revenue) > 0 &&
                  `, of which ${formatMoney(data.unscored_revenue)} is not scored yet`}
              </Figure>
              <Figure name="Expected loss" value={data.expected_monthly_loss}>
                Average outcome: every charge multiplied by its churn probability
              </Figure>
              <Figure name="High risk revenue" value={data.high_risk_revenue}>
                Full charge of the {formatNumber(data.high_risk_customers)} customers in the High
                category
              </Figure>
            </dl>
          )}
        </Loaded>
      </Panel>
      <div className="mt-5">
        <Exposure choose />
      </div>
      <Panel className="mt-5" title="Contact first" note="Ranked by expected monthly loss.">
        <Loaded query={usePriorities(page, 15)}>
          {(data) => (
            <>
              <PriorityTable rows={data.items} />
              <Pager page={page} pageSize={15} total={data.total} onChange={setPage} />
            </>
          )}
        </Loaded>
      </Panel>
      {summary.data && (
        <Panel className="mt-5" title="What these figures assume">
          <ul className="max-w-prose list-disc space-y-1 pl-5">
            {summary.data.assumptions.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </Panel>
      )}
      <DemoDataNote />
    </>
  );
}

function Figure({
  name,
  value,
  children,
}: {
  name: string;
  value: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <dt className="text-muted">{name}</dt>
      <dd>
        <span className="block text-3xl font-bold tracking-tight">{formatMoney(value)}</span>
        <span className="mt-1 block text-sm text-muted">{children}</span>
      </dd>
    </div>
  );
}

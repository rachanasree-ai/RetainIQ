import { useCustomers, useExposure, usePriorities, useRevenueSummary } from "../api/queries";
import type { RevenueSummary } from "../api/types";
import { useSession } from "../auth/session";
import { DemoDataNote } from "../components/DemoDataNote";
import { Exposure } from "../components/Exposure";
import { PriorityTable } from "../components/PriorityTable";
import { RevenueByRisk } from "../components/risk";
import { EmptyState, Loaded } from "../components/states";
import { ButtonLink, Facts, PageHeader, Panel } from "../components/ui";
import { formatNumber, formatPercent, formatWholeMoney } from "../lib/format";

export default function DashboardPage() {
  const { can } = useSession();
  const summary = useRevenueSummary();
  const byRisk = useExposure("risk");
  const priorities = usePriorities(1, 6);
  const left = useCustomers({ status: "churned", page_size: 1 });

  if (summary.data?.customers === 0) {
    return (
      <>
        <PageHeader title="Dashboard" />
        <Panel>
          <EmptyState title="No active customers yet">
            <p className="mb-4">Add customers to see their risk and the revenue at stake.</p>
            {can("admin", "analyst") ? (
              <ButtonLink to="/customers/import">Import customers</ButtonLink>
            ) : (
              <ButtonLink to="/customers/new">Add a customer</ButtonLink>
            )}
          </EmptyState>
        </Panel>
      </>
    );
  }

  return (
    <>
      <PageHeader title="Dashboard" />
      <div className="grid gap-5 lg:grid-cols-[1.7fr_1fr]">
        <Panel>
          <Loaded query={summary} height="h-56">
            {(data) => (
              <>
                <Headline data={data} />
                <Loaded query={byRisk} height="h-20">
                  {(rows) => <RevenueByRisk rows={rows} />}
                </Loaded>
              </>
            )}
          </Loaded>
        </Panel>
        <Panel title="Customers">
          <Loaded query={summary}>
            {(data) => (
              <Facts
                items={[
                  ["Active", formatNumber(data.customers)],
                  ["Already left", left.data ? formatNumber(left.data.total) : "…"],
                  ["High risk", formatNumber(data.high_risk_customers)],
                  ["Paid by High risk customers", formatWholeMoney(data.high_risk_revenue)],
                  ["Not scored yet", formatNumber(data.customers - data.scored_customers)],
                ]}
              />
            )}
          </Loaded>
        </Panel>
      </div>
      <div className="mt-5 grid gap-5 xl:grid-cols-[1.35fr_1fr]">
        <Panel
          title="Contact first"
          note="Ranked by expected monthly loss."
          action={
            <ButtonLink variant="secondary" to="/revenue">
              See all
            </ButtonLink>
          }
        >
          <Loaded query={priorities}>{(data) => <PriorityTable rows={data.items} />}</Loaded>
        </Panel>
        <Exposure />
      </div>
      <DemoDataNote />
    </>
  );
}

function Headline({ data }: { data: RevenueSummary }) {
  const loss = Number(data.expected_monthly_loss);
  const revenue = Number(data.monthly_revenue);
  return (
    <div className="mb-6">
      <h2 className="text-muted">Expected monthly loss</h2>
      <p className="text-5xl font-bold tracking-tight">{formatWholeMoney(loss)}</p>
      <p className="mt-2 max-w-prose text-muted">
        {formatPercent(revenue ? loss / revenue : 0)} of the {formatWholeMoney(revenue)} that active
        customers pay each month, estimated from their churn probabilities.
      </p>
    </div>
  );
}

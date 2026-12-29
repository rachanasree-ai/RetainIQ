import { Link, useSearchParams } from "react-router";

import { useRecommendations } from "../api/queries";
import { useSession } from "../auth/session";
import { RecommendationDetails } from "../components/Recommendation";
import { RiskBadge } from "../components/risk";
import { EmptyState, Loaded } from "../components/states";
import { PageHeader, Pager, Panel, SelectField } from "../components/ui";
import { formatMoney, formatPercent } from "../lib/format";
import { RECOMMENDATION_LABELS } from "../lib/labels";

const PAGE_SIZE = 5;

export default function AssistantPage() {
  const { can } = useSession();
  const [params, setParams] = useSearchParams();
  const status = params.get("status") ?? "pending";
  const page = Math.max(1, Math.trunc(Number(params.get("page"))) || 1);
  const found = useRecommendations({ status, page, page_size: PAGE_SIZE });
  return (
    <>
      <PageHeader
        title="Retention assistant"
        description="Check each suggestion before anyone contacts the customer. RetainIQ never sends a message by itself."
        actions={
          <SelectField
            label="Show"
            value={status}
            onChange={(event) => setParams({ status: event.target.value })}
          >
            {Object.entries(RECOMMENDATION_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </SelectField>
        }
      />
      {!can("admin", "customer_success_manager") && (
        <p className="mb-5 text-muted">
          You can read the suggestions. A manager or administrator approves them.
        </p>
      )}
      <Loaded query={found} height="h-96">
        {(data) =>
          data.items.length === 0 ? (
            <Panel>
              <EmptyState
                title={status === "pending" ? "Nothing is waiting for review" : "Nothing here yet"}
              >
                Suggestions appear when you add customers to a campaign, or choose “Suggest actions”
                on a customer page.
              </EmptyState>
            </Panel>
          ) : (
            <>
              <ul className="space-y-5">
                {data.items.map((item) => (
                  <li key={item.id}>
                    <Panel>
                      <div className="mb-4 flex flex-wrap items-center gap-x-5 gap-y-1 border-b border-line pb-3">
                        <h2 className="text-lg font-semibold">
                          <Link
                            to={`/customers/${item.customer_id}`}
                            className="text-accent underline underline-offset-2"
                          >
                            {item.external_id}
                          </Link>
                        </h2>
                        <RiskBadge category={item.risk_category} />
                        <span>{formatPercent(item.churn_probability)} churn probability</span>
                        <span>{formatMoney(item.monthly_charges)} a month</span>
                      </div>
                      <RecommendationDetails item={item} />
                    </Panel>
                  </li>
                ))}
              </ul>
              <Pager
                page={page}
                pageSize={PAGE_SIZE}
                total={data.total}
                onChange={(value) => setParams({ status, page: String(value) })}
              />
            </>
          )
        }
      </Loaded>
    </>
  );
}

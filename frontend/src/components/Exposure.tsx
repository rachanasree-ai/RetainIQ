import { useState } from "react";

import { type ExposureGroup, useExposure } from "../api/queries";
import type { ExposureRow } from "../api/types";
import { formatMoney, formatWholeMoney } from "../lib/format";
import { planLabel } from "../lib/labels";
import { BarList, ChartPanel } from "./charts";
import { EmptyState, Loaded } from "./states";

const GROUPS: Record<ExposureGroup, string> = {
  contract: "Contract",
  plan: "Internet plan",
  payment_method: "Payment method",
  risk: "Risk",
};

/** Expected monthly loss per group. The dashboard shows one group, the revenue page all. */
export function Exposure({ choose = false }: { choose?: boolean }) {
  const [group, setGroup] = useState<ExposureGroup>("contract");
  const name = (row: ExposureRow) =>
    group === "plan" ? planLabel(row.group) : (row.group ?? (group === "risk" ? "Not scored" : "Not known"));
  return (
    <Loaded query={useExposure(group)} height="h-72">
      {(rows) => (
        <ChartPanel
          title={`Expected monthly loss by ${GROUPS[group].toLowerCase()}`}
          note="Each customer's monthly charge multiplied by their churn probability, added up."
          controls={
            choose && (
              <select
                aria-label="Group by"
                className="min-h-10 rounded-md border border-field bg-surface px-3"
                value={group}
                onChange={(event) => setGroup(event.target.value as ExposureGroup)}
              >
                {Object.entries(GROUPS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            )
          }
          table={{
            columns: [GROUPS[group], "Customers", "Monthly revenue", "Expected loss", "High risk revenue"],
            rows: rows.map((row) => [
              name(row),
              String(row.customers),
              formatMoney(row.monthly_revenue),
              formatMoney(row.expected_monthly_loss),
              formatMoney(row.high_risk_revenue),
            ]),
          }}
        >
          {rows.length === 0 ? (
            <EmptyState title="No active customers yet" />
          ) : (
            <BarList
              name="Expected loss"
              format={formatWholeMoney}
              data={rows.map((row) => ({
                label: name(row),
                value: Number(row.expected_monthly_loss),
              }))}
            />
          )}
        </ChartPanel>
      )}
    </Loaded>
  );
}

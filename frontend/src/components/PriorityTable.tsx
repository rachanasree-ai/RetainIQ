import { Link } from "react-router";

import type { PriorityRow } from "../api/types";
import { formatMoney, formatPercent } from "../lib/format";
import { RiskBadge } from "./risk";
import { EmptyState } from "./states";
import { Table } from "./ui";

/** Whom to contact first: a likely loss of a large charge comes before a small one. */
export function PriorityTable({ rows }: { rows: PriorityRow[] }) {
  if (rows.length === 0) {
    return (
      <EmptyState title="No scored customers yet">
        Import customers, then score them on the Churn predictions page.
      </EmptyState>
    );
  }
  return (
    <Table label="Customers to contact first">
      <thead>
        <tr>
          <th scope="col">Customer</th>
          <th scope="col">Risk</th>
          <th scope="col" className="text-right">
            Probability
          </th>
          <th scope="col" className="text-right">
            Monthly charge
          </th>
          <th scope="col" className="text-right">
            Expected loss
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.customer_id}>
            <td>
              <Link
                to={`/customers/${row.customer_id}`}
                className="font-semibold text-accent underline underline-offset-2"
              >
                {row.external_id}
              </Link>
            </td>
            <td>
              <RiskBadge category={row.risk_category} />
            </td>
            <td className="text-right">{formatPercent(row.churn_probability)}</td>
            <td className="text-right">{formatMoney(row.monthly_charges)}</td>
            <td className="text-right font-semibold">{formatMoney(row.expected_monthly_loss)}</td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}

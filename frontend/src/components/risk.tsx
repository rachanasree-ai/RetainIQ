/* How RetainIQ shows risk. Always a word and an icon, never colour alone. */
import { CircleCheck, OctagonAlert, TriangleAlert } from "lucide-react";

import type { ExposureRow, RiskCategory, RiskLimits } from "../api/types";
import { formatNumber, formatPercent, formatPrecisePercent, formatWholeMoney } from "../lib/format";

const LOOK = {
  Low: { icon: CircleCheck, text: "text-low", fill: "bg-low" },
  Medium: { icon: TriangleAlert, text: "text-medium", fill: "bg-medium" },
  High: { icon: OctagonAlert, text: "text-high", fill: "bg-high" },
} satisfies Record<RiskCategory, object>;

export const RISK_ORDER: RiskCategory[] = ["Low", "Medium", "High"];

export function RiskBadge({ category }: { category: RiskCategory }) {
  const { icon: Icon, text } = LOOK[category];
  return (
    <span className="inline-flex items-center gap-1.5 font-medium">
      <Icon className={`size-4 ${text}`} aria-hidden />
      {category}
    </span>
  );
}

/** One customer on the line from "will stay" to "will leave". */
export function RiskScale({
  probability,
  category,
  limits,
}: {
  probability: number;
  category: RiskCategory;
  limits: RiskLimits;
}) {
  const bands = [
    { name: "Low", share: limits.medium_from },
    { name: "Medium", share: limits.high_from - limits.medium_from },
    { name: "High", share: 1 - limits.high_from },
  ] as const;
  const contact = limits.contact_from;
  return (
    <figure
      role="img"
      aria-label={`Churn probability ${formatPrecisePercent(probability)}, ${category} risk.${
        contact === null ? "" : ` Contact is advised from ${formatPercent(contact)}.`
      }`}
    >
      <div className="relative h-14">
        <p
          className="absolute bottom-3 flex flex-col text-3xl leading-none font-bold"
          style={
            probability < 0.5
              ? { left: `${probability * 100}%` }
              : { right: `${(1 - probability) * 100}%`, textAlign: "right" }
          }
        >
          {formatPrecisePercent(probability)}
        </p>
        <span
          className="absolute bottom-0 size-0 -translate-x-1/2 border-x-[6px] border-t-[8px] border-x-transparent border-t-ink"
          style={{ left: `${probability * 100}%` }}
        />
      </div>
      <div className="mt-1 flex gap-0.5">
        {bands.map(({ name, share }) => (
          <div key={name} style={{ width: `${share * 100}%` }}>
            <div
              className={`h-3 ${LOOK[name].fill} ${name === category ? "" : "opacity-35"} ${
                name === "Low" ? "rounded-l-full" : name === "High" ? "rounded-r-full" : ""
              }`}
            />
            <p className={`mt-1.5 text-sm ${name === category ? "font-semibold" : "text-muted"}`}>
              {name}
            </p>
          </div>
        ))}
      </div>
      {contact !== null && (
        <p className="mt-3 text-sm text-muted">
          Contact is advised from {formatPercent(contact)}.{" "}
          {probability >= contact ? "This customer is above that." : "This customer is below that."}
        </p>
      )}
    </figure>
  );
}

/** Monthly revenue split by the risk of the customers who pay it. */
export function RevenueByRisk({ rows }: { rows: ExposureRow[] }) {
  const parts = RISK_ORDER.flatMap((name) => rows.filter((row) => row.group === name));
  const total = parts.reduce((sum, row) => sum + Number(row.monthly_revenue), 0);
  if (total === 0) return null;
  return (
    <div>
      <div className="flex h-7 gap-0.5" aria-hidden>
        {parts.map((row) => (
          <div
            key={row.group}
            className={`rounded ${LOOK[row.group as RiskCategory].fill}`}
            style={{ width: `${(Number(row.monthly_revenue) / total) * 100}%` }}
          />
        ))}
      </div>
      <ul className="mt-3 grid grid-cols-3 gap-4">
        {parts.map((row) => (
          <li key={row.group}>
            <RiskBadge category={row.group as RiskCategory} />
            <p className="text-sm text-muted">
              {formatWholeMoney(row.monthly_revenue)} from {formatNumber(row.customers)} customers
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}

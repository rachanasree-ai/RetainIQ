import { ArrowDown, ArrowUp } from "lucide-react";
import { useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { api, describeError } from "../api/client";
import { useCustomers, useSegments } from "../api/queries";
import type { Customer } from "../api/types";
import { useSession } from "../auth/session";
import { RiskBadge } from "../components/risk";
import { EmptyState, Loaded } from "../components/states";
import { useToast } from "../components/toast";
import {
  Button,
  ButtonLink,
  PageHeader,
  Pager,
  Panel,
  SelectField,
  Table,
  TextField,
} from "../components/ui";
import { formatMoney, formatPercent } from "../lib/format";
import { CONTRACTS, planLabel, PLANS } from "../lib/labels";

const PAGE_SIZE = 20;
const FILTERS = ["search", "status", "risk", "contract", "plan", "segment_id"] as const;

/** Filters live in the address, so a filtered list can be bookmarked and "Back" works. */
export default function CustomersPage() {
  const { can } = useSession();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const [searchKey, setSearchKey] = useState(0);
  const typing = useRef(0);

  const filters = Object.fromEntries(FILTERS.map((name) => [name, params.get(name) ?? ""]));
  const sort = params.get("sort") ?? "external_id";
  const page = Math.max(1, Math.trunc(Number(params.get("page"))) || 1);
  const segments = useSegments().data?.segments ?? [];
  const customers = useCustomers({ ...filters, sort, page, page_size: PAGE_SIZE });
  const filtered = Object.values(filters).some(Boolean);

  const change = (name: string, value: string) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        if (value) next.set(name, value);
        else next.delete(name);
        if (name !== "page") next.delete("page");
        return next;
      },
      { replace: name === "search" },
    );
  const clear = () => {
    window.clearTimeout(typing.current);
    setSearchKey(searchKey + 1); // empties the search box
    setParams({});
  };
  const download = () =>
    api
      .download("/customers/export", filters, "customers.csv")
      .catch((error: unknown) => toast(describeError(error)));

  return (
    <>
      <PageHeader
        title="Customers"
        actions={
          <>
            <Button variant="secondary" onClick={() => void download()}>
              Export CSV
            </Button>
            {can("admin", "analyst") && (
              <ButtonLink variant="secondary" to="/customers/import">
                Import CSV
              </ButtonLink>
            )}
            <ButtonLink to="/customers/new">Add customer</ButtonLink>
          </>
        }
      />
      <Panel>
        <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          <div className="col-span-2 md:col-span-1">
            <TextField
              key={searchKey}
              label="Customer ID"
              type="search"
              maxLength={50}
              defaultValue={filters.search}
              onChange={(event) => {
                const { value } = event.target;
                window.clearTimeout(typing.current);
                typing.current = window.setTimeout(() => change("search", value.trim()), 300);
              }}
            />
          </div>
          <Filter label="Status" value={filters.status} onChange={(v) => change("status", v)}>
            <option value="active">Active</option>
            <option value="churned">Left</option>
          </Filter>
          <Filter label="Risk" value={filters.risk} onChange={(v) => change("risk", v)}>
            <option>High</option>
            <option>Medium</option>
            <option>Low</option>
          </Filter>
          <Filter label="Contract" value={filters.contract} onChange={(v) => change("contract", v)}>
            {CONTRACTS.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </Filter>
          <Filter label="Internet" value={filters.plan} onChange={(v) => change("plan", v)}>
            {PLANS.map((name) => (
              <option key={name} value={name}>
                {planLabel(name)}
              </option>
            ))}
          </Filter>
          {segments.length > 0 && (
            <Filter
              label="Segment"
              value={filters.segment_id}
              onChange={(v) => change("segment_id", v)}
            >
              {segments.map((segment) => (
                <option key={segment.id} value={segment.id}>
                  {segment.name}
                </option>
              ))}
            </Filter>
          )}
        </div>
        <Loaded query={customers} height="h-96">
          {(data) =>
            data.total === 0 ? (
              <EmptyState title={filtered ? "No customer matches these filters" : "No customers yet"}>
                {filtered ? (
                  <Button variant="secondary" className="mt-3" onClick={clear}>
                    Clear filters
                  </Button>
                ) : (
                  "Import a CSV file or add the first customer."
                )}
              </EmptyState>
            ) : (
              <div className={customers.isPlaceholderData ? "opacity-60" : ""}>
                <CustomerTable
                  customers={data.items}
                  sort={sort}
                  onSort={(value) => change("sort", value)}
                />
                <Pager
                  page={page}
                  pageSize={PAGE_SIZE}
                  total={data.total}
                  onChange={(value) => change("page", String(value))}
                />
              </div>
            )
          }
        </Loaded>
      </Panel>
    </>
  );
}

function Filter({
  label,
  value,
  onChange,
  children,
}: {
  label: string;
  value: string | undefined;
  onChange: (value: string) => void;
  children: React.ReactNode;
}) {
  return (
    <SelectField label={label} value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">All</option>
      {children}
    </SelectField>
  );
}

function CustomerTable({
  customers,
  sort,
  onSort,
}: {
  customers: Customer[];
  sort: string;
  onSort: (sort: string) => void;
}) {
  const heading = (name: string, label: string, right = false) => {
    const active = sort.replace("-", "") === name;
    const descending = sort.startsWith("-");
    const Arrow = descending ? ArrowDown : ArrowUp;
    const arrow = active && <Arrow className="size-3.5" aria-hidden />;
    return (
      <th
        scope="col"
        aria-sort={active ? (descending ? "descending" : "ascending") : undefined}
        className={right ? "text-right" : ""}
      >
        <button
          type="button"
          className="inline-flex min-h-6 items-center gap-1 underline decoration-dotted underline-offset-4 hover:text-ink"
          onClick={() => onSort(active && !descending ? `-${name}` : name)}
        >
          {right && arrow}
          {label}
          {!right && arrow}
        </button>
      </th>
    );
  };
  return (
    <Table label="Customers">
      <thead>
        <tr className="whitespace-nowrap">
          {heading("external_id", "Customer")}
          <th scope="col">Risk</th>
          {heading("churn_probability", "Probability", true)}
          {heading("monthly_charges", "Monthly charge", true)}
          <th scope="col">Contract</th>
          <th scope="col">Internet</th>
          {heading("tenure_months", "Months", true)}
          <th scope="col">Status</th>
        </tr>
      </thead>
      <tbody>
        {customers.map(({ id, external_id, status, subscription, latest_prediction: score }) => (
          <tr key={id} className="whitespace-nowrap">
            <td>
              <Link
                to={`/customers/${id}`}
                className="font-semibold text-accent underline underline-offset-2"
              >
                {external_id}
              </Link>
            </td>
            <td>{score ? <RiskBadge category={score.risk_category} /> : "Not scored"}</td>
            <td className="text-right">{score ? formatPercent(score.churn_probability) : "-"}</td>
            <td className="text-right">{formatMoney(subscription.monthly_charges)}</td>
            <td>{subscription.contract_type ?? "Not known"}</td>
            <td>{planLabel(subscription.internet_service)}</td>
            <td className="text-right">{subscription.tenure_months ?? "-"}</td>
            <td>{status === "active" ? "Active" : "Left"}</td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}

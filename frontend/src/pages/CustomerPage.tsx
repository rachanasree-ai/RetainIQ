import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";
import { useNavigate, useParams } from "react-router";

import { api, describeError } from "../api/client";
import { useCustomer, useRiskLimits } from "../api/queries";
import type { Customer, Explanation, Factor, HistoryEntry, Prediction } from "../api/types";
import { useSession } from "../auth/session";
import { RiskHistoryChart } from "../components/charts";
import { RetentionPanel } from "../components/Recommendation";
import { RiskScale } from "../components/risk";
import { EmptyState, Loaded } from "../components/states";
import { useToast } from "../components/toast";
import { Button, ButtonLink, Facts, PageHeader, Panel, Table } from "../components/ui";
import { formatDateTime, formatMoney, formatPrecisePercent } from "../lib/format";
import { featureLabel, featureValue, planLabel, SERVICE_LABELS } from "../lib/labels";

export default function CustomerPage() {
  const { id = "" } = useParams();
  return (
    <Loaded query={useCustomer(id)} height="h-96">
      {(customer) => <Profile customer={customer} />}
    </Loaded>
  );
}

function Profile({ customer }: { customer: Customer }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const active = customer.status === "active";
  const latest = customer.latest_prediction;
  const score = useMutation({
    mutationFn: () => api.post<Prediction>(`/customers/${customer.id}/predictions`),
    onSuccess: async (result) => {
      await queryClient.invalidateQueries();
      toast(`New score: ${formatPrecisePercent(result.churn_probability)}`);
    },
    onError: (error) => toast(describeError(error)),
  });
  return (
    <>
      <PageHeader
        title={customer.external_id}
        description={active ? "Active customer" : "This customer has left"}
        actions={
          <>
            <DeleteCustomer customer={customer} />
            <ButtonLink variant="secondary" to={`/customers/${customer.id}/edit`}>
              Edit
            </ButtonLink>
            {active && (
              <Button disabled={score.isPending} onClick={() => score.mutate()}>
                {score.isPending ? "Scoring…" : latest ? "Score again" : "Score customer"}
              </Button>
            )}
          </>
        }
      />
      {latest ? (
        <>
          <Risk customer={customer} latest={latest} />
          {active && <RetentionPanel customer={customer} />}
        </>
      ) : (
        <Panel>
          <EmptyState title="No score yet">
            {active
              ? "Score this customer to see the churn probability and the reasons for it."
              : "Only active customers are scored."}
          </EmptyState>
        </Panel>
      )}
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <Plan customer={customer} />
        <Panel title="About the customer">
          <Facts
            items={[
              ["Gender", customer.gender ?? "Not known"],
              ["Senior", yesNo(customer.is_senior)],
              ["Partner", yesNo(customer.has_partner)],
              ["Dependents", yesNo(customer.has_dependents)],
              ["Added", formatDateTime(customer.created_at)],
            ]}
          />
          <p className="mt-3 text-sm text-muted">
            Gender and senior status are not used by the model.
          </p>
        </Panel>
      </div>
    </>
  );
}

function Risk({
  customer,
  latest,
}: {
  customer: Customer;
  latest: NonNullable<Customer["latest_prediction"]>;
}) {
  const limits = useRiskLimits();
  const explanation = useQuery({
    queryKey: ["explanation", latest.id],
    queryFn: () => api.get<Explanation>(`/predictions/${latest.id}/explanation`),
  });
  const history = useQuery({
    queryKey: ["history", customer.id],
    queryFn: () => api.get<HistoryEntry[]>(`/customers/${customer.id}/predictions`),
  });
  return (
    <>
      <Panel title="Churn risk" note={`Scored ${formatDateTime(latest.predicted_at)}`}>
        <Loaded query={limits} height="h-28">
          {(data) => (
            <RiskScale
              probability={latest.churn_probability}
              category={latest.risk_category}
              limits={data}
            />
          )}
        </Loaded>
      </Panel>
      <div className="mt-5 grid gap-5 xl:grid-cols-[1.4fr_1fr]">
        <Panel title="Why the model gave this score">
          <Loaded query={explanation} height="h-64">
            {(data) => <Reasons explanation={data} />}
          </Loaded>
        </Panel>
        <Panel title="Risk over time">
          <Loaded query={history} height="h-64">
            {(entries) => (
              <History entries={entries} contactFrom={limits.data?.contact_from ?? null} />
            )}
          </Loaded>
        </Panel>
      </div>
    </>
  );
}

const SHOWN = 5;

function Reasons({ explanation }: { explanation: Explanation }) {
  const { increasing, decreasing } = explanation;
  const strongest = Math.max(
    ...[...increasing, ...decreasing].map((factor) => Math.abs(factor.contribution)),
  );
  return (
    <>
      <div className="grid gap-6 sm:grid-cols-2">
        <Factors title="Raises the risk" color="bg-high" factors={increasing} largest={strongest} />
        <Factors title="Lowers the risk" color="bg-low" factors={decreasing} largest={strongest} />
      </div>
      <p className="mt-4 max-w-prose text-sm text-muted">
        Longer bars had more effect. {explanation.note}
      </p>
    </>
  );
}

function Factors({
  title,
  color,
  factors,
  largest,
}: {
  title: string;
  color: string;
  factors: Factor[];
  largest: number;
}) {
  return (
    <div>
      <h3 className="mb-3 font-semibold">{title}</h3>
      {factors.length === 0 && <p className="text-muted">Nothing</p>}
      <ul className="space-y-3">
        {factors.slice(0, SHOWN).map((factor) => (
          <li key={factor.feature}>
            <p className="flex justify-between gap-3">
              <span>{featureLabel(factor.feature)}</span>
              <span className="text-right text-muted">
                {featureValue(factor.feature, factor.value)}
              </span>
            </p>
            <div
              className={`mt-1 h-2 min-w-1 rounded-r-full ${color}`}
              style={{ width: `${(Math.abs(factor.contribution) / largest) * 100}%` }}
            />
          </li>
        ))}
      </ul>
      {factors.length > SHOWN && (
        <p className="mt-3 text-sm text-muted">
          and {factors.length - SHOWN} smaller {factors.length - SHOWN === 1 ? "reason" : "reasons"}
        </p>
      )}
    </div>
  );
}

function History({
  entries,
  contactFrom,
}: {
  entries: HistoryEntry[];
  contactFrom: number | null;
}) {
  const points = entries
    .map((entry) => ({ time: entry.predicted_at, probability: entry.churn_probability }))
    .reverse();
  return (
    <>
      {points.length > 1 ? (
        <RiskHistoryChart points={points} contactFrom={contactFrom} />
      ) : (
        <p className="mb-4 text-muted">A line appears here after the second score.</p>
      )}
      <Table label="Earlier scores">
        <thead>
          <tr>
            <th scope="col">Scored</th>
            <th scope="col" className="text-right">
              Probability
            </th>
            <th scope="col" className="text-right">
              Change
            </th>
          </tr>
        </thead>
        <tbody>
          {entries.slice(0, SHOWN).map((entry) => (
            <tr key={entry.id} className="whitespace-nowrap">
              <td>{formatDateTime(entry.predicted_at)}</td>
              <td className="text-right">{formatPrecisePercent(entry.churn_probability)}</td>
              <td className="text-right">{describeChange(entry.change)}</td>
            </tr>
          ))}
        </tbody>
      </Table>
    </>
  );
}

/** In percentage points: from 20% to 30% is "+10.0", which is not the same as "+10%". */
function describeChange(change: number | null): string {
  if (change === null) return "First";
  const points = (change * 100).toFixed(1);
  if (Number(points) === 0) return "Same";
  return change > 0 ? `+${points} points` : `${points} points`;
}

function Plan({ customer }: { customer: Customer }) {
  const plan = customer.subscription;
  const services = Object.entries(SERVICE_LABELS)
    .filter(([name]) => plan.service_options[name])
    .map(([, label]) => label);
  return (
    <Panel title="Current plan">
      <Facts
        items={[
          ["Internet", planLabel(plan.internet_service)],
          ["Contract", plan.contract_type ?? "Not known"],
          ["Months as a customer", plan.tenure_months ?? "Not known"],
          ["Monthly charge", formatMoney(plan.monthly_charges)],
          ["Paid in total", plan.total_charges === null ? "Not known" : formatMoney(plan.total_charges)],
          ["Payment", plan.payment_method ?? "Not known"],
          ["Paperless billing", yesNo(plan.paperless_billing)],
          ["Services", services.join(", ") || "None"],
        ]}
      />
    </Panel>
  );
}

function DeleteCustomer({ customer }: { customer: Customer }) {
  const { can } = useSession();
  const dialog = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const toast = useToast();
  const remove = useMutation({
    mutationFn: () => api.delete(`/customers/${customer.id}`),
    onSuccess: async () => {
      await navigate("/customers");
      toast(`Deleted ${customer.external_id}`);
      queryClient.removeQueries({ queryKey: ["customer", customer.id] });
      await queryClient.invalidateQueries();
    },
    onError: (error) => {
      dialog.current?.close();
      toast(describeError(error));
    },
  });
  if (!can("admin", "analyst")) return null;
  return (
    <>
      <Button variant="danger" onClick={() => dialog.current?.showModal()}>
        Delete
      </Button>
      <dialog
        ref={dialog}
        aria-labelledby="delete-title"
        className="m-auto max-w-md rounded-lg bg-surface p-6 text-ink backdrop:bg-black/50"
      >
        <h2 id="delete-title" className="text-lg font-semibold">
          Delete {customer.external_id}?
        </h2>
        <p className="mt-2 text-muted">
          The customer disappears from every list and figure. Old scores stay in the database.
        </p>
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => dialog.current?.close()}>
            Keep
          </Button>
          <Button variant="danger" disabled={remove.isPending} onClick={() => remove.mutate()}>
            Delete customer
          </Button>
        </div>
      </dialog>
    </>
  );
}

const yesNo = (value: boolean | null) => (value === null ? "Not known" : value ? "Yes" : "No");

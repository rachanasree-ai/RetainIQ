import { useQuery } from "@tanstack/react-query";
import type { FormEvent } from "react";
import { useState } from "react";
import { Link, useParams } from "react-router";

import { api } from "../api/client";
import { useSegments } from "../api/queries";
import type { Campaign, CampaignMember, Manager, Page, Performance } from "../api/types";
import { useSession } from "../auth/session";
import { EmptyState, Loaded } from "../components/states";
import {
  Button,
  Facts,
  PageHeader,
  Pager,
  Panel,
  SelectField,
  Table,
  TextField,
} from "../components/ui";
import { useAction } from "../components/useAction";
import { formatDate, formatDay, formatMoney, formatNumber, today } from "../lib/format";
import { CAMPAIGN_LABELS, RECOMMENDATION_LABELS, RESPONSE_LABELS } from "../lib/labels";

const PAGE_SIZE = 20;

export default function CampaignPage() {
  const { id = "" } = useParams();
  const campaign = useQuery({
    queryKey: ["campaign", id],
    queryFn: () => api.get<Campaign>(`/campaigns/${id}`),
  });
  return (
    <Loaded query={campaign} height="h-96">
      {(data) => <Details campaign={data} />}
    </Loaded>
  );
}

function Details({ campaign }: { campaign: Campaign }) {
  const move = useAction(
    (status: Campaign["status"]) => api.patch<Campaign>(`/campaigns/${campaign.id}`, { status }),
    (result) => `${result.name}: ${CAMPAIGN_LABELS[result.status]}`,
  );
  const open = campaign.status !== "completed";
  return (
    <>
      <PageHeader
        title={campaign.name}
        description={`${CAMPAIGN_LABELS[campaign.status]}, ${formatDay(campaign.starts_on)} to ${formatDay(campaign.ends_on)}. ${campaign.goal ?? ""}`}
        actions={
          <>
            {campaign.status === "draft" && campaign.customers > 0 && (
              <Button disabled={move.isPending} onClick={() => move.mutate("active")}>
                Start campaign
              </Button>
            )}
            {campaign.status === "active" && (
              <Button
                variant="secondary"
                disabled={move.isPending}
                onClick={() => move.mutate("completed")}
              >
                Complete campaign
              </Button>
            )}
          </>
        }
      />
      {campaign.customers > 0 && <Results id={campaign.id} />}
      {open && <AddCustomers campaign={campaign} />}
      <Members campaign={campaign} />
    </>
  );
}

function Results({ id }: { id: string }) {
  const performance = useQuery({
    queryKey: ["campaign", id, "performance"],
    queryFn: () => api.get<Performance>(`/campaigns/${id}/performance`),
  });
  return (
    <Loaded query={performance} height="h-64">
      {({ estimated, observed, note }) => (
        <div className="mb-5">
          <div className="grid gap-5 lg:grid-cols-2">
            <Panel title="Estimated" note="Fixed on the day each customer joined.">
              <Facts
                items={[
                  ["Customers", formatNumber(estimated.customers)],
                  ["Monthly revenue", formatMoney(estimated.monthly_revenue_at_start)],
                  ["Expected monthly loss", formatMoney(estimated.estimated_monthly_loss)],
                ]}
              />
            </Panel>
            <Panel title="Observed" note="Only what people recorded.">
              <Facts
                items={[
                  ["Contacted", formatNumber(observed.contacted)],
                  ["Accepted the offer", formatNumber(observed.responses.accepted ?? 0)],
                  ["Stayed", withRevenue(observed.retained, observed.retained_monthly_revenue)],
                  ["Left", withRevenue(observed.left, observed.lost_monthly_revenue)],
                  ["Not known yet", formatNumber(observed.not_known_yet)],
                ]}
              />
            </Panel>
          </div>
          <p className="mt-3 text-sm text-muted">{note}</p>
        </div>
      )}
    </Loaded>
  );
}

const withRevenue = (customers: number, revenue: string) =>
  customers === 0 ? "0" : `${formatNumber(customers)} (${formatMoney(revenue)} a month)`;

function AddCustomers({ campaign }: { campaign: Campaign }) {
  const segments = useSegments().data?.segments ?? [];
  const add = useAction(
    (body: object) => api.post<{ added: number }>(`/campaigns/${campaign.id}/customers`, body),
    ({ added }) =>
      added === 0
        ? "No more customers match. They may be in another campaign or have no score."
        : `Added ${added} ${added === 1 ? "customer" : "customers"}`,
  );
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    add.mutate({
      highest_loss: Number(data.get("count")),
      segment_id: Number(data.get("segment")) || null,
    });
  };
  return (
    <Panel
      className="mb-5"
      title="Add customers"
      note="Those with the highest expected loss come first. Each one gets a suggestion to review."
    >
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <div className="w-40">
          <TextField
            label="How many"
            name="count"
            type="number"
            min={1}
            max={200}
            defaultValue={10}
            required
          />
        </div>
        {segments.length > 0 && (
          <div className="w-72 max-w-full">
            <SelectField label="From" name="segment">
              <option value="">All active customers</option>
              {segments.map((segment) => (
                <option key={segment.id} value={segment.id}>
                  {segment.name}
                </option>
              ))}
            </SelectField>
          </div>
        )}
        <Button type="submit" variant="secondary" disabled={add.isPending}>
          {add.isPending ? "Adding…" : "Add customers"}
        </Button>
      </form>
    </Panel>
  );
}

function Members({ campaign }: { campaign: Campaign }) {
  const [page, setPage] = useState(1);
  const members = useQuery({
    queryKey: ["campaign", campaign.id, "customers", page],
    queryFn: () =>
      api.get<Page<CampaignMember>>(`/campaigns/${campaign.id}/customers`, {
        page,
        page_size: PAGE_SIZE,
      }),
    placeholderData: (previous) => previous,
  });
  const managers = useQuery({
    queryKey: ["managers"],
    queryFn: () => api.get<Manager[]>("/managers"),
  });
  return (
    <Panel
      title="Customers"
      note="Contact is possible after a person approves the message, on the customer page or in the Retention assistant."
    >
      <Loaded query={members} height="h-72">
        {(data) =>
          data.total === 0 ? (
            <EmptyState title="No customers in this campaign yet" />
          ) : (
            <>
              <Table label="Customers in this campaign">
                <thead>
                  <tr>
                    <th scope="col">Customer</th>
                    <th scope="col" className="text-right">
                      Expected loss
                    </th>
                    <th scope="col">Message</th>
                    <th scope="col">Assigned to</th>
                    <th scope="col">Contact</th>
                    <th scope="col">Outcome</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((member) => (
                    <Member
                      key={member.id}
                      member={member}
                      campaign={campaign}
                      managers={managers.data ?? []}
                    />
                  ))}
                </tbody>
              </Table>
              <Pager page={page} pageSize={PAGE_SIZE} total={data.total} onChange={setPage} />
            </>
          )
        }
      </Loaded>
    </Panel>
  );
}

function Member({
  member,
  campaign,
  managers,
}: {
  member: CampaignMember;
  campaign: Campaign;
  managers: Manager[];
}) {
  const { can } = useSession();
  const [recording, setRecording] = useState(false);
  const url = `/campaign-customers/${member.id}`;
  const name = member.external_id;
  const update = useAction(
    (body: object) => api.patch<CampaignMember>(url, body),
    () => `Updated ${name}`,
  );
  const remove = useAction(
    () => api.delete(url),
    () => `Removed ${name} from the campaign`,
  );
  const acts = can("admin", "customer_success_manager");
  const open = campaign.status !== "completed";
  const contacted = member.contacted_at !== null;
  const { outcome } = member;

  return (
    <>
      <tr>
        <td className="whitespace-nowrap">
          <Link
            to={`/customers/${member.customer_id}`}
            className="font-semibold text-accent underline underline-offset-2"
          >
            {name}
          </Link>
        </td>
        <td className="text-right">{formatMoney(member.estimated_monthly_loss)}</td>
        <td className="whitespace-nowrap">
          {member.recommendation_status
            ? RECOMMENDATION_LABELS[member.recommendation_status]
            : "None yet"}
        </td>
        <td className="min-w-48">
          {acts && open ? (
            <select
              aria-label={`Assign ${name}`}
              className="min-h-10 w-full rounded-md border border-field bg-surface px-2"
              value={member.manager?.id ?? ""}
              disabled={update.isPending}
              onChange={(event) => update.mutate({ manager_id: event.target.value || null })}
            >
              <option value="">Nobody</option>
              {managers.map((manager) => (
                <option key={manager.id} value={manager.id}>
                  {manager.full_name}
                </option>
              ))}
            </select>
          ) : (
            (member.manager?.full_name ?? "Nobody")
          )}
        </td>
        <td className="whitespace-nowrap">
          {contacted && member.contacted_at ? (
            `Contacted ${formatDate(member.contacted_at)}`
          ) : acts && open ? (
            <div className="flex gap-2">
              {campaign.status === "active" && (
                <Button
                  variant="secondary"
                  aria-label={`Mark ${name} as contacted`}
                  disabled={update.isPending || member.recommendation_status !== "approved"}
                  title={
                    member.recommendation_status === "approved"
                      ? undefined
                      : "Approve the message on the customer page first"
                  }
                  onClick={() => update.mutate({ action_status: "contacted" })}
                >
                  Mark contacted
                </Button>
              )}
              <Button
                variant="secondary"
                aria-label={`Remove ${name}`}
                disabled={remove.isPending}
                onClick={() => remove.mutate()}
              >
                Remove
              </Button>
            </div>
          ) : (
            "Not contacted"
          )}
        </td>
        <td className="min-w-44">
          {outcome && <p>{describeOutcome(outcome)}</p>}
          {contacted && acts && !recording && (
            <Button
              variant="secondary"
              aria-label={`Record the outcome of ${name}`}
              onClick={() => setRecording(true)}
            >
              {outcome ? "Change" : "Record outcome"}
            </Button>
          )}
          {!contacted && <span className="text-muted">After contact</span>}
        </td>
      </tr>
      {recording && (
        <tr>
          <td colSpan={6} className="bg-page">
            <OutcomeForm member={member} onDone={() => setRecording(false)} />
          </td>
        </tr>
      )}
    </>
  );
}

function describeOutcome(outcome: NonNullable<CampaignMember["outcome"]>): string {
  const stayed =
    outcome.retained === null ? "not known yet if they stay" : outcome.retained ? "stayed" : "left";
  return `${RESPONSE_LABELS[outcome.customer_response]}, ${stayed}`;
}

function OutcomeForm({ member, onDone }: { member: CampaignMember; onDone: () => void }) {
  const save = useAction(
    async (body: object) => {
      const result = await api.put<CampaignMember>(`/campaign-customers/${member.id}/outcome`, body);
      onDone();
      return result;
    },
    (result) => `Saved the outcome of ${result.external_id}`,
  );
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const retained = data.get("retained");
    save.mutate({
      customer_response: data.get("response"),
      retained: retained === "" ? null : retained === "yes",
      observed_on: data.get("observed_on"),
    });
  };
  const { outcome } = member;
  const known = outcome?.retained ?? null;
  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-3 px-3 py-2">
      <SelectField
        label="Response"
        name="response"
        defaultValue={outcome?.customer_response ?? "accepted"}
      >
        {Object.entries(RESPONSE_LABELS).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </SelectField>
      <SelectField
        label="Did they stay?"
        name="retained"
        defaultValue={known === null ? "" : known ? "yes" : "no"}
      >
        <option value="">Not known yet</option>
        <option value="yes">Yes, stayed</option>
        <option value="no">No, left</option>
      </SelectField>
      <TextField
        label="Date"
        name="observed_on"
        type="date"
        max={today()}
        defaultValue={outcome?.observed_on ?? today()}
        required
      />
      <Button type="submit" disabled={save.isPending}>
        Save outcome
      </Button>
      <Button variant="secondary" onClick={onDone}>
        Cancel
      </Button>
    </form>
  );
}

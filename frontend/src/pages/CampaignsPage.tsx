import { useQuery } from "@tanstack/react-query";
import type { FormEvent } from "react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { api } from "../api/client";
import type { Campaign, Page } from "../api/types";
import { EmptyState, Loaded } from "../components/states";
import { Button, PageHeader, Pager, Panel, Table, TextArea, TextField } from "../components/ui";
import { useAction } from "../components/useAction";
import { formatDay, formatNumber, today } from "../lib/format";
import { CAMPAIGN_LABELS } from "../lib/labels";

const PAGE_SIZE = 20;

export default function CampaignsPage() {
  const [creating, setCreating] = useState(false);
  const [page, setPage] = useState(1);
  const campaigns = useQuery({
    queryKey: ["campaigns", page],
    queryFn: () => api.get<Page<Campaign>>("/campaigns", { page, page_size: PAGE_SIZE }),
    placeholderData: (previous) => previous,
  });
  return (
    <>
      <PageHeader
        title="Campaigns"
        description="Plan who is contacted, then record what really happened."
        actions={!creating && <Button onClick={() => setCreating(true)}>New campaign</Button>}
      />
      {creating && <NewCampaign onCancel={() => setCreating(false)} />}
      <Panel>
        <Loaded query={campaigns} height="h-72">
          {(data) =>
            data.total === 0 ? (
              <EmptyState title="No campaigns yet">
                Create one, then add the customers with the highest expected loss.
              </EmptyState>
            ) : (
              <>
                <Table label="Campaigns">
                  <thead>
                    <tr>
                      <th scope="col">Campaign</th>
                      <th scope="col">Status</th>
                      <th scope="col">Dates</th>
                      <th scope="col" className="text-right">
                        Customers
                      </th>
                      <th scope="col" className="text-right">
                        Contacted
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((campaign) => (
                      <tr key={campaign.id}>
                        <td className="min-w-48">
                          <Link
                            to={`/campaigns/${campaign.id}`}
                            className="font-semibold text-accent underline underline-offset-2"
                          >
                            {campaign.name}
                          </Link>
                        </td>
                        <td>{CAMPAIGN_LABELS[campaign.status]}</td>
                        <td className="whitespace-nowrap">
                          {formatDay(campaign.starts_on)} to {formatDay(campaign.ends_on)}
                        </td>
                        <td className="text-right">{formatNumber(campaign.customers)}</td>
                        <td className="text-right">{formatNumber(campaign.contacted)}</td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
                <Pager page={page} pageSize={PAGE_SIZE} total={data.total} onChange={setPage} />
              </>
            )
          }
        </Loaded>
      </Panel>
    </>
  );
}

function NewCampaign({ onCancel }: { onCancel: () => void }) {
  const navigate = useNavigate();
  const [start, setStart] = useState(today());
  const create = useAction(
    async (body: object) => {
      const campaign = await api.post<Campaign>("/campaigns", body);
      await navigate(`/campaigns/${campaign.id}`);
      return campaign;
    },
    (campaign) => `Created ${campaign.name}`,
  );
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    create.mutate({ ...data, goal: data.goal || null });
  };
  return (
    <Panel title="New campaign" className="mb-5">
      <form onSubmit={submit} className="max-w-2xl space-y-4">
        <TextField label="Name" name="name" minLength={3} maxLength={100} autoFocus required />
        <TextArea label="Goal (optional)" name="goal" rows={2} maxLength={500} />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="First day"
            name="starts_on"
            type="date"
            value={start}
            onChange={(event) => setStart(event.target.value)}
            required
          />
          <TextField label="Last day" name="ends_on" type="date" min={start} required />
        </div>
        <div className="flex gap-2">
          <Button type="submit" disabled={create.isPending}>
            Create campaign
          </Button>
          <Button variant="secondary" onClick={onCancel}>
            Cancel
          </Button>
        </div>
      </form>
    </Panel>
  );
}

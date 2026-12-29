import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../api/client";
import type { AuditEntry, Page } from "../api/types";
import { Loaded } from "../components/states";
import { PageHeader, Pager, Panel, Table } from "../components/ui";
import { formatDateTime } from "../lib/format";

const readable = (name: string) => name.replaceAll("_", " ");

export default function ActivityPage() {
  const [page, setPage] = useState(1);
  const entries = useQuery({
    queryKey: ["activity", page],
    queryFn: () => api.get<Page<AuditEntry>>("/audit-logs", { page }),
    placeholderData: (previous) => previous,
    staleTime: 0,
  });
  return (
    <>
      <PageHeader title="Activity log" description="Who changed what, newest first." />
      <Panel>
        <Loaded query={entries} height="h-96">
          {(data) => (
            <>
              <Table label="Activity">
                <thead>
                  <tr>
                    <th scope="col">Time</th>
                    <th scope="col">User</th>
                    <th scope="col">Action</th>
                    <th scope="col">On</th>
                    <th scope="col">Details</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((entry) => (
                    <tr key={entry.id} className="align-top">
                      <td className="whitespace-nowrap">{formatDateTime(entry.created_at)}</td>
                      <td>{entry.user_email ?? "Command line"}</td>
                      <td className="whitespace-nowrap">{readable(entry.action)}</td>
                      <td className="whitespace-nowrap">{readable(entry.entity_type)}</td>
                      <td className="max-w-md min-w-32 text-sm break-words text-muted">
                        {Object.entries(entry.changes)
                          .map(([name, value]) => `${readable(name)}: ${describe(value)}`)
                          .join(", ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </Table>
              <Pager page={page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )}
        </Loaded>
      </Panel>
    </>
  );
}

/** A list is "before, after". An object is a whole new plan, which the customer page shows. */
function describe(value: unknown): string {
  if (Array.isArray(value)) return value.map((item) => readable(String(item))).join(" to ");
  if (typeof value === "object" && value !== null) return "changed";
  return value === null ? "not known" : readable(String(value));
}

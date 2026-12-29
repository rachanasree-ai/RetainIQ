import { useState } from "react";
import { Link } from "react-router";

import { api } from "../api/client";
import { useNotifications } from "../api/queries";
import { EmptyState, Loaded } from "../components/states";
import { Button, PageHeader, Pager, Panel } from "../components/ui";
import { useAction } from "../components/useAction";
import { formatDateTime } from "../lib/format";

const PAGE_SIZE = 20;

export default function NotificationsPage() {
  const [page, setPage] = useState(1);
  const notifications = useNotifications(page, PAGE_SIZE);
  const read = useAction(
    (id: string) => api.post(`/notifications/${id}/read`),
    () => "Marked as read",
  );
  const readAll = useAction(
    () => api.post("/notifications/read-all"),
    () => "Marked everything as read",
  );
  return (
    <>
      <PageHeader
        title="Notifications"
        actions={
          (notifications.data?.unread ?? 0) > 0 && (
            <Button
              variant="secondary"
              disabled={readAll.isPending}
              onClick={() => readAll.mutate()}
            >
              Mark all as read
            </Button>
          )
        }
      />
      <Panel>
        <Loaded query={notifications} height="h-72">
          {(data) =>
            data.total === 0 ? (
              <EmptyState title="No notifications yet">
                You hear about new high-risk customers, failed imports, changed customer data and
                customers assigned to you.
              </EmptyState>
            ) : (
              <>
                <ul className="divide-y divide-line">
                  {data.items.map((item) => (
                    <li
                      key={item.id}
                      className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0"
                    >
                      <div>
                        <Link
                          to={item.link}
                          className={`underline underline-offset-2 ${item.read_at ? "" : "font-semibold text-accent"}`}
                        >
                          {item.message}
                        </Link>
                        <p className="text-sm text-muted">
                          {formatDateTime(item.created_at)}
                          {!item.read_at && ", unread"}
                        </p>
                      </div>
                      {!item.read_at && (
                        <Button
                          variant="secondary"
                          aria-label={`Mark as read: ${item.message}`}
                          disabled={read.isPending}
                          onClick={() => read.mutate(item.id)}
                        >
                          Mark as read
                        </Button>
                      )}
                    </li>
                  ))}
                </ul>
                <Pager page={page} pageSize={PAGE_SIZE} total={data.total} onChange={setPage} />
              </>
            )
          }
        </Loaded>
      </Panel>
    </>
  );
}

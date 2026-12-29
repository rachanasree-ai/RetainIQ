import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, describeError } from "../api/client";
import type { Page, Role, User } from "../api/types";
import { useSession } from "../auth/session";
import { Loaded } from "../components/states";
import { useToast } from "../components/toast";
import { Button, PageHeader, Pager, Panel, Table } from "../components/ui";
import { formatDateTime } from "../lib/format";
import { ROLE_LABELS } from "../lib/labels";

export default function UsersPage() {
  const { user: me } = useSession();
  const [page, setPage] = useState(1);
  const queryClient = useQueryClient();
  const toast = useToast();
  const users = useQuery({
    queryKey: ["users", page],
    queryFn: () => api.get<Page<User>>("/users", { page }),
    placeholderData: (previous) => previous,
  });
  const update = useMutation({
    mutationFn: ({ id, ...changes }: { id: string; role?: Role; is_active?: boolean }) =>
      api.patch<User>(`/users/${id}`, changes),
    onSuccess: async (user) => {
      await queryClient.invalidateQueries({ queryKey: ["users"] });
      toast(
        user.is_active
          ? `${user.full_name} is an active ${ROLE_LABELS[user.role]}`
          : `${user.full_name} can no longer sign in`,
      );
    },
    onError: (error) => toast(describeError(error)),
  });

  return (
    <>
      <PageHeader
        title="Users"
        description="People create their own account. You decide what each of them may do."
      />
      <Panel>
        <Loaded query={users} height="h-64">
          {(data) => (
            <>
              <Table label="Users">
                <thead>
                  <tr>
                    <th scope="col">Name</th>
                    <th scope="col">Email</th>
                    <th scope="col">Role</th>
                    <th scope="col">Joined</th>
                    <th scope="col">Access</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((user) => (
                    <tr key={user.id}>
                      <td className="font-semibold">{user.full_name}</td>
                      <td>{user.email}</td>
                      <td>
                        {user.id === me.id ? (
                          `${ROLE_LABELS[user.role]} (you)`
                        ) : (
                          <select
                            aria-label={`Role of ${user.full_name}`}
                            className="min-h-10 rounded-md border border-field bg-surface px-2"
                            value={user.role}
                            disabled={update.isPending}
                            onChange={(event) =>
                              update.mutate({ id: user.id, role: event.target.value as Role })
                            }
                          >
                            {Object.entries(ROLE_LABELS).map(([value, label]) => (
                              <option key={value} value={value}>
                                {label}
                              </option>
                            ))}
                          </select>
                        )}
                      </td>
                      <td className="whitespace-nowrap">{formatDateTime(user.created_at)}</td>
                      <td>
                        {user.id !== me.id && (
                          <Button
                            variant={user.is_active ? "danger" : "secondary"}
                            disabled={update.isPending}
                            aria-label={`${user.is_active ? "Deactivate" : "Activate"} ${user.full_name}`}
                            onClick={() =>
                              update.mutate({ id: user.id, is_active: !user.is_active })
                            }
                          >
                            {user.is_active ? "Deactivate" : "Activate"}
                          </Button>
                        )}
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

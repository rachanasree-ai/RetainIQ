import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { Navigate, Outlet, useLocation, useNavigate } from "react-router";

import { api, ApiError, hasSession, setSessionEndHandler, signOut } from "../api/client";
import type { Role, User } from "../api/types";
import { ErrorState } from "../components/states";
import { USER_KEY } from "./keys";
import { SessionContext, useSession } from "./session";

async function loadUser(): Promise<User | null> {
  if (!(await hasSession())) return null;
  try {
    return await api.get<User>("/users/me");
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}

/** Shows the pages inside it only to a signed-in user. After a reload, the login cookie is used. */
export function RequireSession() {
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { data: user, error, refetch } = useQuery({ queryKey: USER_KEY, queryFn: loadUser });

  useEffect(() => {
    setSessionEndHandler(() => queryClient.setQueryData(USER_KEY, null));
  }, [queryClient]);

  if (error) {
    return (
      <main className="mx-auto max-w-lg p-6 pt-24">
        <ErrorState error={error} onRetry={() => void refetch()} />
      </main>
    );
  }
  if (user === undefined) {
    return (
      <p role="status" className="p-8 text-muted">
        Opening RetainIQ…
      </p>
    );
  }
  if (user === null) {
    const from = location.pathname + location.search;
    return <Navigate to="/login" replace state={{ from }} />;
  }

  const session = {
    user,
    can: (...roles: Role[]) => roles.includes(user.role),
    signOut: async () => {
      await signOut();
      queryClient.clear(); // the next person must not see this person's data
      await navigate("/login", { replace: true });
    },
  };
  return (
    <SessionContext value={session}>
      <Outlet />
    </SessionContext>
  );
}

export function RequireRole({ roles }: { roles: Role[] }) {
  const { can } = useSession();
  if (can(...roles)) return <Outlet />;
  return (
    <ErrorState error={new ApiError(403, "Your role cannot open this page. Ask an administrator.")} />
  );
}


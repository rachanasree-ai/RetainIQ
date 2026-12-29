import { createContext, use } from "react";

import type { Role, User } from "../api/types";

export interface Session {
  user: User;
  /** Hiding a button is only a convenience. The API checks every permission again. */
  can: (...roles: Role[]) => boolean;
  signOut: () => Promise<void>;
}

export const SessionContext = createContext<Session | null>(null);

export function useSession(): Session {
  const session = use(SessionContext);
  if (!session) throw new Error("useSession needs a signed-in page around it");
  return session;
}

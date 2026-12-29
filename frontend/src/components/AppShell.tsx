import {
  Activity,
  Bell,
  ChartNoAxesColumn,
  CircleDollarSign,
  FileDown,
  History,
  Layers,
  LayoutDashboard,
  LogOut,
  Megaphone,
  Menu,
  MessageSquareText,
  Settings,
  Target,
  UserCog,
  Users,
  X,
} from "lucide-react";
import { Suspense, useState } from "react";
import { NavLink, Outlet } from "react-router";

import { describeError } from "../api/client";
import { useNotifications } from "../api/queries";
import type { Role } from "../api/types";
import { useSession } from "../auth/session";
import { ROLE_LABELS } from "../lib/labels";
import { Loading } from "./states";
import { useToast } from "./toast";

const EVERYONE: Role[] = ["admin", "analyst", "customer_success_manager"];
const PAGES = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, roles: EVERYONE },
  { to: "/customers", label: "Customers", icon: Users, roles: EVERYONE },
  { to: "/segments", label: "Segments", icon: Layers, roles: EVERYONE },
  { to: "/predictions", label: "Churn predictions", icon: Target, roles: EVERYONE },
  { to: "/revenue", label: "Revenue", icon: CircleDollarSign, roles: EVERYONE },
  { to: "/assistant", label: "Retention assistant", icon: MessageSquareText, roles: EVERYONE },
  { to: "/campaigns", label: "Campaigns", icon: Megaphone, roles: EVERYONE },
  { to: "/reports", label: "Reports", icon: FileDown, roles: EVERYONE },
  { to: "/notifications", label: "Notifications", icon: Bell, roles: EVERYONE },
  { to: "/models", label: "Models", icon: ChartNoAxesColumn, roles: ["admin", "analyst"] },
  { to: "/monitoring", label: "Model monitoring", icon: Activity, roles: ["admin", "analyst"] },
  { to: "/users", label: "Users", icon: UserCog, roles: ["admin"] },
  { to: "/activity", label: "Activity log", icon: History, roles: ["admin"] },
  { to: "/settings", label: "Settings", icon: Settings, roles: EVERYONE },
] satisfies { to: string; label: string; icon: typeof Users; roles: Role[] }[];

export function AppShell() {
  const { user, can, signOut } = useSession();
  const [open, setOpen] = useState(false);
  const toast = useToast();
  const unread = useNotifications(1, 1).data?.unread ?? 0;
  const MenuIcon = open ? X : Menu;

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[15rem_1fr]">
      <a
        href="#content"
        className="sr-only z-10 rounded-md bg-surface p-3 focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Skip to content
      </a>
      <div className="bg-nav text-nav-ink lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col">
        <div className="flex items-center justify-between px-4 py-3 lg:px-5 lg:pt-6">
          <p className="flex items-center gap-2.5 text-lg font-bold text-white">
            <img src="/icon.svg" alt="" className="size-7 rounded-md ring-1 ring-white/20" />
            RetainIQ
          </p>
          <button
            type="button"
            className="grid size-10 place-items-center rounded-md lg:hidden"
            aria-expanded={open}
            aria-controls="menu"
            onClick={() => setOpen(!open)}
          >
            <MenuIcon className="size-5" aria-hidden />
            <span className="sr-only">{open ? "Close menu" : "Open menu"}</span>
          </button>
        </div>
        <div
          id="menu"
          className={`${open ? "flex" : "hidden"} flex-1 flex-col justify-between gap-4 overflow-y-auto px-3 pb-4 lg:flex lg:pt-3`}
        >
          <nav aria-label="Main">
            <ul className="space-y-0.5">
              {PAGES.filter((page) => can(...page.roles)).map(({ to, label, icon: Icon }) => (
                <li key={to}>
                  <NavLink
                    to={to}
                    end={to === "/"}
                    onClick={() => setOpen(false)}
                    className={({ isActive }) =>
                      `flex min-h-10 items-center gap-3 rounded-md px-3 font-medium outline-offset-[-2px] focus-visible:outline-white ${
                        isActive ? "bg-nav-active text-white" : "hover:text-white"
                      }`
                    }
                  >
                    <Icon className="size-[1.125rem] shrink-0" aria-hidden />
                    {label}
                    {to === "/notifications" && unread > 0 && (
                      <span className="ml-auto rounded-full bg-white px-2 text-sm font-semibold text-nav">
                        {unread} <span className="sr-only">unread</span>
                      </span>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
          <div className="border-t border-white/15 px-3 pt-4">
            <p className="font-semibold break-words text-white">{user.full_name}</p>
            <p className="text-sm">{ROLE_LABELS[user.role]}</p>
            <button
              type="button"
              className="mt-2 flex min-h-10 items-center gap-2 font-medium hover:text-white focus-visible:outline-white"
              onClick={() => signOut().catch((error: unknown) => toast(describeError(error)))}
            >
              <LogOut className="size-4" aria-hidden />
              Sign out
            </button>
          </div>
        </div>
      </div>
      <main id="content" tabIndex={-1} className="min-w-0 p-4 outline-none sm:p-6 lg:p-8">
        <div className="mx-auto max-w-7xl">
          <Suspense fallback={<Loading height="h-64" />}>
            <Outlet />
          </Suspense>
        </div>
      </main>
    </div>
  );
}

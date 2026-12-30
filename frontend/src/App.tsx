import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy } from "react";
import { Route, Routes } from "react-router";

import { ApiError } from "./api/client";
import { RequireRole, RequireSession } from "./auth/RequireSession";
import { signUpOpen } from "./auth/signUp";
import { AppShell } from "./components/AppShell";
import { EmptyState } from "./components/states";
import { ToastProvider } from "./components/ToastProvider";
import { ButtonLink } from "./components/ui";
import { EditCustomerPage, NewCustomerPage } from "./pages/CustomerFormPage";
import { LoginPage, RegisterPage } from "./pages/SignIn";

// Each page is downloaded when it is first opened, so signing in stays fast.
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const CustomersPage = lazy(() => import("./pages/CustomersPage"));
const CustomerPage = lazy(() => import("./pages/CustomerPage"));
const ImportPage = lazy(() => import("./pages/ImportPage"));
const PredictionsPage = lazy(() => import("./pages/PredictionsPage"));
const SegmentsPage = lazy(() => import("./pages/SegmentsPage"));
const AssistantPage = lazy(() => import("./pages/AssistantPage"));
const CampaignsPage = lazy(() => import("./pages/CampaignsPage"));
const CampaignPage = lazy(() => import("./pages/CampaignPage"));
const ReportsPage = lazy(() => import("./pages/ReportsPage"));
const NotificationsPage = lazy(() => import("./pages/NotificationsPage"));
const MonitoringPage = lazy(() => import("./pages/MonitoringPage"));
const RevenuePage = lazy(() => import("./pages/RevenuePage"));
const ModelsPage = lazy(() => import("./pages/ModelsPage"));
const UsersPage = lazy(() => import("./pages/UsersPage"));
const ActivityPage = lazy(() => import("./pages/ActivityPage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        // Trying again helps when the server or network failed, not when the answer was "no".
        retry: (count, error) =>
          count < 1 && (!(error instanceof ApiError) || error.status === 0 || error.status >= 500),
      },
    },
  });
}

export function App({ client }: { client: QueryClient }) {
  return (
    <QueryClientProvider client={client}>
      <ToastProvider>
        <Routes>
          <Route path="login" element={<LoginPage />} />
          {signUpOpen() && <Route path="register" element={<RegisterPage />} />}
          <Route element={<RequireSession />}>
            <Route element={<AppShell />}>
              <Route index element={<DashboardPage />} />
              <Route path="customers" element={<CustomersPage />} />
              <Route path="customers/new" element={<NewCustomerPage />} />
              <Route path="customers/:id" element={<CustomerPage />} />
              <Route path="customers/:id/edit" element={<EditCustomerPage />} />
              <Route path="predictions" element={<PredictionsPage />} />
              <Route path="revenue" element={<RevenuePage />} />
              <Route path="segments" element={<SegmentsPage />} />
              <Route path="assistant" element={<AssistantPage />} />
              <Route path="campaigns" element={<CampaignsPage />} />
              <Route path="campaigns/:id" element={<CampaignPage />} />
              <Route path="reports" element={<ReportsPage />} />
              <Route path="notifications" element={<NotificationsPage />} />
              <Route path="settings" element={<SettingsPage />} />
              <Route element={<RequireRole roles={["admin", "analyst"]} />}>
                <Route path="customers/import" element={<ImportPage />} />
                <Route path="models" element={<ModelsPage />} />
                <Route path="monitoring" element={<MonitoringPage />} />
              </Route>
              <Route element={<RequireRole roles={["admin"]} />}>
                <Route path="users" element={<UsersPage />} />
                <Route path="activity" element={<ActivityPage />} />
              </Route>
              <Route
                path="*"
                element={
                  <EmptyState title="This page does not exist">
                    <div className="mt-4">
                      <ButtonLink to="/">Go to the dashboard</ButtonLink>
                    </div>
                  </EmptyState>
                }
              />
            </Route>
          </Route>
        </Routes>
      </ToastProvider>
    </QueryClientProvider>
  );
}

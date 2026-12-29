import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";

import type { Customer, User } from "../api/types";
import { App, createQueryClient } from "../App";

export interface Call {
  method: string;
  path: string;
  query: URLSearchParams;
  body: unknown;
}
type Answer = unknown | ((call: Call) => unknown);

export const status = (code: number, content: unknown = null) =>
  new Response(content === null ? null : JSON.stringify(content), { status: code });

export const failure = (code: number, message: string, details: unknown = null) =>
  status(code, { error: { code: "test", message, details, request_id: "r" } });

/** Replaces the network for a signed-in user. Keys look like "GET /customers". */
export function fakeApi(answers: Record<string, Answer>): Call[] {
  const calls: Call[] = [];
  const known: typeof answers = {
    "POST /auth/refresh": { access_token: "t" },
    "GET /notifications": { items: [], total: 0, page: 1, page_size: 1, unread: 0 },
    "GET /segments": null,
    ...answers,
  };
  vi.stubGlobal("fetch", async (address: string, init: RequestInit) => {
    const url = new URL(address, "http://localhost");
    const body = typeof init.body === "string" ? JSON.parse(init.body) : init.body;
    const call = {
      method: init.method ?? "GET",
      path: url.pathname.replace("/api/v1", ""),
      query: url.searchParams,
      body,
    };
    calls.push(call);
    const answer = known[`${call.method} ${call.path}`];
    if (answer === undefined) return failure(404, `Not faked: ${call.method} ${call.path}`);
    const result = typeof answer === "function" ? await answer(call) : answer;
    return result instanceof Response ? result : status(200, result);
  });
  return calls;
}

export const user = (role: User["role"] = "admin"): User => ({
  id: "u1",
  email: "asha@example.com",
  full_name: "Asha Test",
  role,
  is_active: true,
  created_at: "2026-12-01T10:00:00Z",
});

export const customer: Customer = {
  id: "c1",
  external_id: "7590-VHVEG",
  status: "active",
  gender: "Female",
  is_senior: false,
  has_partner: true,
  has_dependents: null,
  created_at: "2026-12-01T10:00:00Z",
  subscription: {
    contract_type: "Month-to-month",
    internet_service: "DSL",
    payment_method: "Electronic check",
    paperless_billing: true,
    tenure_months: 1,
    monthly_charges: "29.85",
    total_charges: null,
    started_at: "2026-12-01T10:00:00Z",
    service_options: { phone_service: false, online_backup: true },
  },
  latest_prediction: null,
} as unknown as Customer;

export function openApp(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App client={createQueryClient()} />
    </MemoryRouter>,
  );
}

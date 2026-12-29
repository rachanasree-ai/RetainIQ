import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { type Call, failure, fakeApi, openApp, status, user } from "./helpers";

const page = (items: unknown[]) => ({ items, total: items.length, page: 1, page_size: 20 });
const suggestion = {
  id: "r1",
  customer_id: "c1",
  external_id: "7590-VHVEG",
  status: "pending",
  churn_probability: 0.82,
  risk_category: "High",
  monthly_charges: "80.00",
  summary: "Expected monthly loss $65.60.",
  actions: [{ code: "longer_contract", title: "Offer a longer contract", reason: "Pays monthly" }],
  subject: "Can we help you?",
  message: "Hello, we would like to talk to you about your plan.",
  edited: false,
  created_at: "2026-12-20T10:00:00Z",
  reviewed_by: null,
  reviewed_at: null,
  review_note: null,
};
const campaign = {
  id: "k1",
  name: "Spring calls",
  goal: null,
  status: "active",
  starts_on: "2026-03-01",
  ends_on: "2026-03-31",
  created_at: "2026-02-20T10:00:00Z",
  customers: 2,
  contacted: 0,
};
const member = {
  id: "m1",
  customer_id: "c1",
  external_id: "7590-VHVEG",
  manager: null,
  action_status: "planned",
  contacted_at: null,
  monthly_charges: "80.00",
  estimated_monthly_loss: "65.60",
  recommendation_id: "r1",
  recommendation_status: "approved",
  outcome: null,
};
const performance = {
  estimated: {
    customers: 2,
    monthly_revenue_at_start: "150.00",
    estimated_monthly_loss: "90.00",
  },
  observed: {
    contacted: 0,
    responses: {},
    retained: 0,
    left: 0,
    not_known_yet: 0,
    retained_monthly_revenue: "0.00",
    lost_monthly_revenue: "0.00",
  },
  note: "These figures do not prove anything.",
};

beforeEach(() => {
  vi.stubGlobal("ResizeObserver", class {
      observe() {}
      unobserve() {}
      disconnect() {}
    });
});

test("a manager corrects the message and approves it", async () => {
  const calls = fakeApi({
    "GET /users/me": user("customer_success_manager"),
    "GET /recommendations": page([suggestion]),
    "POST /recommendations/r1/decision": { ...suggestion, status: "approved" },
  });
  openApp("/assistant");
  const message = await screen.findByLabelText("Message");
  await userEvent.clear(message);
  await userEvent.type(message, "Hello, may we call you this week?");
  await userEvent.click(screen.getByRole("button", { name: "Approve" }));
  expect(await screen.findByText("Approved: 7590-VHVEG")).toBeInTheDocument();
  expect(calls.find((call) => call.method === "POST" && call.body)?.body).toEqual({
    decision: "approve",
    note: null,
    subject: "Can we help you?",
    message: "Hello, may we call you this week?",
  });
});

test("rejecting sends the note and no text", async () => {
  const calls = fakeApi({
    "GET /users/me": user(),
    "GET /recommendations": page([suggestion]),
    "POST /recommendations/r1/decision": { ...suggestion, status: "rejected" },
  });
  openApp("/assistant");
  await userEvent.type(await screen.findByLabelText(/Note for colleagues/), "Already called");
  await userEvent.click(screen.getByRole("button", { name: "Reject" }));
  await screen.findByText("Rejected: 7590-VHVEG");
  expect(calls.find((call) => call.method === "POST" && call.body)?.body).toEqual({
    decision: "reject",
    note: "Already called",
  });
});

test("an analyst reads suggestions but cannot decide", async () => {
  fakeApi({ "GET /users/me": user("analyst"), "GET /recommendations": page([suggestion]) });
  openApp("/assistant");
  expect(await screen.findByText("Offer a longer contract")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
  expect(screen.getByText(/A manager or administrator approves them/)).toBeInTheDocument();
});

test("only customers with an approved message can be marked as contacted", async () => {
  const waiting = {
    ...member,
    id: "m2",
    external_id: "1111-AAAAA",
    recommendation_status: "pending",
  };
  const calls = fakeApi({
    "GET /users/me": user("customer_success_manager"),
    "GET /campaigns/k1": campaign,
    "GET /campaigns/k1/performance": performance,
    "GET /campaigns/k1/customers": page([member, waiting]),
    "GET /managers": [{ id: "u1", full_name: "Asha Test" }],
    "PATCH /campaign-customers/m1": { ...member, action_status: "contacted" },
  });
  openApp("/campaigns/k1");
  expect(
    await screen.findByRole("button", { name: "Mark 1111-AAAAA as contacted" }),
  ).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "Mark 7590-VHVEG as contacted" }));
  await screen.findByText("Updated 7590-VHVEG");
  expect(calls.find((call) => call.method === "PATCH")?.body).toEqual({
    action_status: "contacted",
  });
  expect(screen.getByText(/do not prove anything/)).toBeInTheDocument();
});

test("an outcome can stay open until it is known", async () => {
  const contacted = {
    ...member,
    action_status: "contacted",
    contacted_at: "2026-03-05T10:00:00Z",
  };
  const calls = fakeApi({
    "GET /users/me": user(),
    "GET /campaigns/k1": { ...campaign, status: "completed", contacted: 1 },
    "GET /campaigns/k1/performance": performance,
    "GET /campaigns/k1/customers": page([contacted]),
    "GET /managers": [],
    "PUT /campaign-customers/m1/outcome": contacted,
  });
  openApp("/campaigns/k1");
  await userEvent.click(
    await screen.findByRole("button", { name: "Record the outcome of 7590-VHVEG" }),
  );
  await userEvent.selectOptions(screen.getByLabelText("Response"), "Did not answer");
  await userEvent.click(screen.getByRole("button", { name: "Save outcome" }));
  await waitFor(() => expect(calls.some((call) => call.method === "PUT")).toBe(true));
  expect(calls.find((call) => call.method === "PUT")?.body).toMatchObject({
    customer_response: "no_answer",
    retained: null,
  });
  expect(screen.queryByRole("heading", { name: "Add customers" })).not.toBeInTheDocument();
});

test("a new campaign opens after it is created", async () => {
  const calls = fakeApi({
    "GET /users/me": user("analyst"),
    "GET /campaigns": page([]),
    "POST /campaigns": { ...campaign, status: "draft", customers: 0 },
    "GET /campaigns/k1": { ...campaign, status: "draft", customers: 0 },
    "GET /campaigns/k1/customers": page([]),
    "GET /managers": [],
  });
  openApp("/campaigns");
  await userEvent.click(await screen.findByRole("button", { name: "New campaign" }));
  await userEvent.type(screen.getByLabelText("Name"), "Spring calls");
  await userEvent.clear(screen.getByLabelText("First day"));
  await userEvent.type(screen.getByLabelText("First day"), "2026-03-01");
  await userEvent.type(screen.getByLabelText("Last day"), "2026-03-31");
  await userEvent.click(screen.getByRole("button", { name: "Create campaign" }));
  expect(await screen.findByRole("heading", { name: "Spring calls" })).toBeInTheDocument();
  expect(calls.find((call) => call.path === "/campaigns" && call.method === "POST")?.body).toEqual({
    name: "Spring calls",
    goal: null,
    starts_on: "2026-03-01",
    ends_on: "2026-03-31",
  });
  expect(screen.queryByRole("button", { name: "Start campaign" })).not.toBeInTheDocument();
});

test("segments link to their customers, and a manager cannot update them", async () => {
  fakeApi({
    "GET /users/me": user("customer_success_manager"),
    "GET /segments": {
      id: 1,
      created_at: "2026-12-20T10:00:00Z",
      customers: 200,
      quality: { separation: 0.48, stability: 0.96 },
      segments: [
        {
          id: 7,
          name: "Newer customers, larger bills",
          profile: {
            customers: 200,
            average_tenure_months: 11.7,
            average_monthly_charges: "77.40",
            monthly_revenue: "15480.00",
            average_churn_probability: null,
            high_risk_customers: 0,
            expected_monthly_loss: null,
            most_common_contract: { value: "Month-to-month", share: 0.8 },
            most_common_internet: null,
          },
        },
      ],
    },
  });
  openApp("/segments");
  expect(
    await screen.findByRole("link", { name: "Newer customers, larger bills" }),
  ).toHaveAttribute("href", "/customers?segment_id=7");
  expect(screen.getByText("Not scored")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Update segments" })).not.toBeInTheDocument();
});

test("the menu shows unread notifications until they are read", async () => {
  let unread = 1;
  const item = () => ({
    id: "n1",
    kind: "high_risk",
    message: "2 customers moved to High risk",
    link: "/customers?risk=High",
    read_at: unread ? null : "2026-12-20T11:00:00Z",
    created_at: "2026-12-20T10:00:00Z",
  });
  fakeApi({
    "GET /users/me": user(),
    "GET /notifications": () => ({ ...page([item()]), unread }),
    "POST /notifications/read-all": () => {
      unread = 0;
      return status(204);
    },
  });
  openApp("/notifications");
  expect(await screen.findByRole("link", { name: /^Notifications\s*1 unread$/ })).toBeInTheDocument();
  await userEvent.click(await screen.findByRole("button", { name: "Mark all as read" }));
  expect(await screen.findByRole("link", { name: "Notifications" })).toBeInTheDocument();
});

test("monitoring names the largest shift, and is closed to managers", async () => {
  const health = {
    model_version: "churn-1",
    trained_at: "2026-12-01T10:00:00Z",
    last_scored_at: "2026-12-20T10:00:00Z",
    active_customers: 100,
    scored_by_this_model: 100,
    left_after_scoring: 0,
    left_and_flagged: 0,
    drift_level: "drift",
    advice: ["The customers have changed a lot."],
  };
  const drift = {
    model_version: "churn-1",
    first_run: "2026-12-01T10:00:00Z",
    latest_run: "2026-12-20T10:00:00Z",
    level: "drift",
    features: [
      {
        feature: "contract",
        psi: 0.41,
        level: "drift",
        before: { "One year": 0.6, "Two year": 0.3, "Month-to-month": 0.1 },
        now: { "One year": 0.2, "Two year": 0.5, "Month-to-month": 0.3 },
      },
    ],
  };
  fakeApi({
    "GET /users/me": user("analyst"),
    "GET /monitoring/health": health,
    "GET /monitoring/drift": drift,
  });
  const { unmount } = openApp("/monitoring");
  const table = await screen.findByRole("region", { name: "Change per input" });
  expect(within(table).getByText("Changed a lot")).toBeInTheDocument();
  expect(within(table).getByText("One year: 60% before, 20% now")).toBeInTheDocument();
  unmount();
  fakeApi({ "GET /users/me": user("customer_success_manager") });
  openApp("/monitoring");
  expect(await screen.findByRole("alert")).toHaveTextContent("Your role cannot open this page");
});

test("a report for the chosen days is requested, and a refusal is shown", async () => {
  const calls = fakeApi({
    "GET /users/me": user(),
    "GET /reports/risk": failure(422, "The first day must not be after the last day"),
  });
  openApp("/reports");
  await userEvent.type(await screen.findByLabelText("First day"), "2026-01-31");
  await userEvent.click(screen.getByRole("button", { name: "Download the churn risk report" }));
  expect(await screen.findByText(/must not be after the last day/)).toBeInTheDocument();
  const sent = calls.find((call) => call.path === "/reports/risk");
  expect(sent?.query.get("first_day")).toBe("2026-01-31");
  expect(sent?.query.has("last_day")).toBe(false);
});

test("an administrator changes the risk limits in percent", async () => {
  const limits = { medium_from: 0.3, high_from: 0.7, contact_from: 0.16 };
  const calls = fakeApi({
    "GET /users/me": user(),
    "GET /settings/risk-thresholds": limits,
    "PUT /settings/risk-thresholds": (call: Call) => ({ ...limits, ...(call.body as object) }),
  });
  openApp("/settings");
  const high = await screen.findByLabelText("High starts at (%)");
  await userEvent.clear(high);
  await userEvent.type(high, "60");
  await userEvent.click(screen.getByRole("button", { name: "Save limits" }));
  expect(await screen.findByText(/Score all customers again/)).toBeInTheDocument();
  expect(calls.find((call) => call.method === "PUT")?.body).toEqual({
    medium_from: 0.3,
    high_from: 0.6,
  });
});

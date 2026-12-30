import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { type Call, customer, failure, fakeApi, openApp, user } from "./helpers";

const limits = { medium_from: 0.3, high_from: 0.7, contact_from: 0.16 };
const page = (items: unknown[]) => ({ items, total: items.length, page: 1, page_size: 20 });

beforeEach(() => {
  // jsdom has no layout, so the charts have no size to draw in.
  vi.stubGlobal("ResizeObserver", class {
      observe() {}
      unobserve() {}
      disconnect() {}
    });
});

test("a visitor signs in and lands on the page they asked for", async () => {
  let signedIn = false;
  fakeApi({
    "GET /users/me": () => (signedIn ? user() : failure(401, "Sign in")),
    "POST /auth/refresh": failure(401, "Sign in"),
    "POST /auth/login": (call: Call) => {
      const { password } = call.body as { password: string };
      if (password !== "right-password") return failure(401, "Wrong email or password");
      signedIn = true;
      return { access_token: "t" };
    },
    "GET /customers": page([customer]),
  });
  openApp("/customers");

  await userEvent.type(await screen.findByLabelText("Email"), "asha@example.com");
  await userEvent.type(screen.getByLabelText("Password"), "wrong");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Wrong email or password");

  await userEvent.clear(screen.getByLabelText("Password"));
  await userEvent.type(screen.getByLabelText("Password"), "right-password");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("link", { name: "7590-VHVEG" })).toBeInTheDocument();
});

test("with sign-up off, a visitor can only sign in", async () => {
  vi.stubEnv("VITE_SIGN_UP", "off");
  fakeApi({
    "GET /users/me": () => failure(401, "Sign in"),
    "POST /auth/refresh": () => failure(401, "Sign in"),
  });
  openApp("/register");
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Create an account" })).not.toBeInTheDocument();
});

test("signing out returns to the sign-in page", async () => {
  fakeApi({
    "GET /users/me": user(),
    "GET /customers": page([]),
    "POST /auth/logout": () => new Response(null, { status: 204 }),
  });
  openApp("/customers");
  await userEvent.click(await screen.findByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
});

test("a Customer Success Manager sees only what the role allows", async () => {
  fakeApi({ "GET /users/me": user("customer_success_manager"), "GET /customers": page([]) });
  openApp("/customers");
  await screen.findByRole("heading", { name: "Customers" });
  expect(screen.queryByRole("link", { name: "Users" })).not.toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Import CSV" })).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Add customer" })).toBeInTheDocument();
});

test("a page outside the role explains itself and loads nothing", async () => {
  const calls = fakeApi({ "GET /users/me": user("analyst") });
  openApp("/users");
  expect(await screen.findByRole("alert")).toHaveTextContent("Your role cannot open this page");
  const always = ["/users/me", "/auth/refresh", "/notifications"];
  expect(calls.filter((call) => !always.includes(call.path))).toEqual([]);
});

test("filters are sent to the API, and an empty result can be cleared", async () => {
  const calls = fakeApi({
    "GET /users/me": user(),
    "GET /customers": (call: Call) => page(call.query.get("risk") ? [] : [customer]),
  });
  openApp("/customers?page=3");
  await userEvent.selectOptions(await screen.findByLabelText("Risk"), "High");
  expect(await screen.findByText("No customer matches these filters")).toBeInTheDocument();
  expect(calls.at(-1)?.query.get("risk")).toBe("High");
  expect(calls.at(-1)?.query.get("page")).toBe("1");
  await userEvent.click(screen.getByRole("button", { name: "Clear filters" }));
  expect(await screen.findByRole("link", { name: "7590-VHVEG" })).toBeInTheDocument();
});

test("a server problem is shown with a way to try again", async () => {
  let broken = true;
  fakeApi({
    "GET /users/me": user(),
    "GET /customers": () => (broken ? failure(400, "The database is asleep") : page([customer])),
  });
  openApp("/customers");
  expect(await screen.findByText("The database is asleep")).toBeInTheDocument();
  broken = false;
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("link", { name: "7590-VHVEG" })).toBeInTheDocument();
});

test("the profile shows the score, its reasons and the contact advice", async () => {
  const scored = {
    ...customer,
    latest_prediction: {
      id: "p1",
      churn_probability: 0.82,
      risk_category: "High",
      predicted_at: "2026-12-20T10:00:00Z",
    },
  };
  fakeApi({
    "GET /users/me": user(),
    "GET /customers/c1": scored,
    "GET /settings/risk-thresholds": limits,
    "GET /customers/c1/predictions": [
      { ...scored.latest_prediction, change: 0.1 },
      { ...scored.latest_prediction, id: "p0", churn_probability: 0.72, change: null },
    ],
    "GET /predictions/p1/explanation": {
      increasing: [{ feature: "tenure_months", value: 1, contribution: 1.2 }],
      decreasing: [{ feature: "online_backup", value: "Yes", contribution: -0.3 }],
      note: "These are not causes.",
    },
  });
  openApp("/customers/c1");
  expect(
    await screen.findByRole("img", { name: /82\.0%, High risk\. Contact is advised from 16%/ }),
  ).toBeInTheDocument();
  expect(await screen.findByText("1 month")).toBeInTheDocument();
  expect(screen.getByText(/These are not causes/)).toBeInTheDocument();
  expect(await screen.findByText("+10.0 points")).toBeInTheDocument();
});

test("editing personal details does not create a new plan", async () => {
  const calls = fakeApi({
    "GET /users/me": user(),
    "GET /customers/c1": customer,
    "PATCH /customers/c1": customer,
  });
  openApp("/customers/c1/edit");
  await userEvent.selectOptions(await screen.findByLabelText("Has dependents"), "Yes");
  await userEvent.click(screen.getByRole("button", { name: "Save customer" }));
  await screen.findByRole("heading", { name: "7590-VHVEG" });
  const sent = calls.find((call) => call.method === "PATCH")?.body;
  expect(sent).toMatchObject({ has_dependents: true, is_senior: false });
  expect(sent).not.toHaveProperty("subscription");
});

test("a changed charge is sent as a new plan, with every service included", async () => {
  const calls = fakeApi({
    "GET /users/me": user(),
    "GET /customers/c1": customer,
    "PATCH /customers/c1": customer,
  });
  openApp("/customers/c1/edit");
  const charge = await screen.findByLabelText("Monthly charge ($)");
  await userEvent.clear(charge);
  await userEvent.type(charge, "35.50");
  await userEvent.click(screen.getByRole("button", { name: "Save customer" }));
  await waitFor(() => expect(calls.some((call) => call.method === "PATCH")).toBe(true));
  const sent = calls.find((call) => call.method === "PATCH")?.body as {
    subscription: { monthly_charges: string; service_options: Record<string, boolean> };
  };
  expect(sent.subscription.monthly_charges).toBe("35.50");
  expect(sent.subscription.service_options).toMatchObject({
    online_backup: true,
    phone_service: false,
  });
  expect(Object.keys(sent.subscription.service_options)).toHaveLength(8);
});

test("a refused file lists every problem and says nothing was imported", async () => {
  fakeApi({
    "GET /users/me": user("analyst"),
    "POST /ingestion/jobs": failure(422, "The file has problems", {
      issues: [
        { severity: "error", message: "Row 2: tenure is negative" },
        { severity: "warning", message: "One blank total" },
      ],
    }),
  });
  openApp("/customers/import");
  const file = new File(["a,b"], "c.csv", { type: "text/csv" });
  await userEvent.upload(await screen.findByLabelText("CSV file"), file);
  // Submitted directly: jsdom treats a required file field as empty even with a file in it.
  fireEvent.submit(screen.getByRole("button", { name: "Import file" }));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Nothing was imported");
  expect(within(alert).getAllByRole("listitem")).toHaveLength(1);
});

test("scoring reports the result", async () => {
  fakeApi({
    "GET /users/me": user("analyst"),
    "GET /revenue/exposure": [],
    "GET /settings/risk-thresholds": limits,
    "GET /models/active/importance": { importance: { contract: 0.5 }, note: "Average effect" },
    "POST /predictions/batch": { scored: 1035, risk_counts: {}, newly_high_risk: 2 },
  });
  openApp("/predictions");
  await userEvent.click(await screen.findByRole("button", { name: "Score all active customers" }));
  expect(await screen.findByText(/Scored 1,035 customers/)).toHaveTextContent("2 moved to High");
});

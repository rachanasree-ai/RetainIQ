/* Plain words for the names used inside the API. */
import type { DriftLevel, RecommendationStatus, Role, ServiceOptions } from "../api/types";

export const SERVICE_LABELS: Record<keyof ServiceOptions, string> = {
  phone_service: "Phone service",
  multiple_lines: "Multiple lines",
  online_security: "Online security",
  online_backup: "Online backup",
  device_protection: "Device protection",
  tech_support: "Tech support",
  streaming_tv: "Streaming TV",
  streaming_movies: "Streaming movies",
};

const FEATURE_LABELS: Record<string, string> = {
  ...SERVICE_LABELS,
  partner: "Partner",
  dependents: "Dependents",
  tenure_months: "Tenure",
  contract: "Contract",
  internet_service: "Internet",
  payment_method: "Payment",
  paperless_billing: "Paperless billing",
  churn_probability: "Churn probability",
};

export const ROLE_LABELS: Record<Role, string> = {
  admin: "Admin",
  analyst: "Analyst",
  customer_success_manager: "Customer Success Manager",
};

export const RECOMMENDATION_LABELS: Record<RecommendationStatus, string> = {
  pending: "Waiting for review",
  approved: "Approved",
  rejected: "Rejected",
  replaced: "Replaced",
};

export const CAMPAIGN_LABELS = { draft: "Draft", active: "Active", completed: "Completed" };

export const RESPONSE_LABELS = {
  accepted: "Accepted the offer",
  declined: "Declined the offer",
  no_answer: "Did not answer",
};

export const DRIFT_LABELS: Record<DriftLevel, string> = {
  stable: "Stable",
  watch: "Watch",
  drift: "Changed a lot",
};

export const CONTRACTS = ["Month-to-month", "One year", "Two year"] as const;
export const PLANS = ["DSL", "Fiber optic", "No"] as const;
export const PAYMENT_METHODS = [
  "Electronic check",
  "Mailed check",
  "Bank transfer (automatic)",
  "Credit card (automatic)",
] as const;

export const featureLabel = (name: string) => FEATURE_LABELS[name] ?? name;

/** The internet plan is stored as "No" for customers who only have a phone. */
export const planLabel = (plan: string | null) =>
  plan === "No" ? "No internet" : (plan ?? "Not known");

export function featureValue(name: string, value: string | number | null): string {
  if (value === null) return "not known";
  if (name === "tenure_months") return `${value} ${Number(value) === 1 ? "month" : "months"}`;
  return String(value);
}

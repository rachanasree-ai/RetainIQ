/* Short names for the types that `npm run types` generates from the API. */
import type { components } from "./schema";

type Schemas = components["schemas"];

export type AuditEntry = Schemas["AuditEntry"];
export type Customer = Schemas["CustomerOut"];
export type CustomerInput = Schemas["CustomerIn"];
export type CustomerUpdate = Schemas["CustomerUpdate"];
export type Explanation = Schemas["ExplanationOut"];
export type ExposureRow = Schemas["ExposureRow"];
export type Factor = Schemas["Factor"];
export type HistoryEntry = Schemas["HistoryEntry"];
export type Importance = Schemas["ImportanceOut"];
export type ImportJob = Schemas["IngestionJobOut"];
export type Model = Schemas["ModelOut"];
export type Prediction = Schemas["PredictionOut"];
export type PriorityRow = Schemas["PriorityRow"];
export type RevenueSummary = Schemas["RevenueSummary"];
export type RiskCategory = Schemas["RiskCategory"];
export type RiskLimits = Schemas["RiskLimits"];
export type Role = Schemas["RoleName"];
export type ScoringRun = Schemas["ScoringRunOut"];
export type ServiceOptions = Schemas["ServiceOptions"];
export type SubscriptionInput = Schemas["SubscriptionIn"];
export type User = Schemas["UserOut"];

export interface Page<Item> {
  items: Item[];
  total: number;
  page: number;
  page_size: number;
}

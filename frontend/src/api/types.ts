/* Short names for the types that `npm run types` generates from the API. */
import type { components } from "./schema";

type Schemas = components["schemas"];

export type AuditEntry = Schemas["AuditEntry"];
export type Campaign = Schemas["CampaignOut"];
export type CampaignMember = Schemas["MemberOut"];
export type Customer = Schemas["CustomerOut"];
export type CustomerInput = Schemas["CustomerIn"];
export type CustomerUpdate = Schemas["CustomerUpdate"];
export type Drift = Schemas["DriftOut"];
export type DriftLevel = Schemas["DriftLevel"];
export type Explanation = Schemas["ExplanationOut"];
export type ExposureRow = Schemas["ExposureRow"];
export type Factor = Schemas["Factor"];
export type Health = Schemas["HealthOut"];
export type HistoryEntry = Schemas["HistoryEntry"];
export type Importance = Schemas["ImportanceOut"];
export type ImportJob = Schemas["IngestionJobOut"];
export type Manager = Schemas["ManagerOut"];
export type Model = Schemas["ModelOut"];
export type Notifications = Schemas["NotificationPage"];
export type Performance = Schemas["PerformanceOut"];
export type Prediction = Schemas["PredictionOut"];
export type PriorityRow = Schemas["PriorityRow"];
export type Recommendation = Schemas["RecommendationOut"];
export type RecommendationStatus = Schemas["RecommendationStatus"];
export type RevenueSummary = Schemas["RevenueSummary"];
export type RiskCategory = Schemas["RiskCategory"];
export type RiskLimits = Schemas["RiskLimits"];
export type Role = Schemas["RoleName"];
export type ScoringRun = Schemas["ScoringRunOut"];
export type SegmentRun = Schemas["SegmentRunOut"];
export type ServiceOptions = Schemas["ServiceOptions"];
export type SubscriptionInput = Schemas["SubscriptionIn"];
export type User = Schemas["UserOut"];

export interface Page<Item> {
  items: Item[];
  total: number;
  page: number;
  page_size: number;
}

/* Data that more than one page needs. */
import { useQuery } from "@tanstack/react-query";

import { api } from "./client";
import type {
  Customer,
  ExposureRow,
  Importance,
  Notifications,
  Page,
  PriorityRow,
  Recommendation,
  RevenueSummary,
  RiskLimits,
  SegmentRun,
} from "./types";

export type ExposureGroup = "plan" | "contract" | "payment_method" | "risk";

export const useRevenueSummary = () =>
  useQuery({
    queryKey: ["revenue", "summary"],
    queryFn: () => api.get<RevenueSummary>("/revenue/summary"),
  });

export const useExposure = (group: ExposureGroup) =>
  useQuery({
    queryKey: ["revenue", "exposure", group],
    queryFn: () => api.get<ExposureRow[]>("/revenue/exposure", { group_by: group }),
  });

export const usePriorities = (page: number, pageSize: number) =>
  useQuery({
    queryKey: ["revenue", "priorities", page, pageSize],
    queryFn: () =>
      api.get<Page<PriorityRow>>("/revenue/priorities", { page, page_size: pageSize }),
    placeholderData: (previous) => previous,
  });

export const useCustomers = (filters: Record<string, string | number>) =>
  useQuery({
    queryKey: ["customers", filters],
    queryFn: () => api.get<Page<Customer>>("/customers", filters),
    placeholderData: (previous) => previous, // keep the table on screen while the next page loads
  });

export const useCustomer = (id: string) =>
  useQuery({ queryKey: ["customer", id], queryFn: () => api.get<Customer>(`/customers/${id}`) });

export const useRiskLimits = () =>
  useQuery({
    queryKey: ["risk-limits"],
    queryFn: () => api.get<RiskLimits>("/settings/risk-thresholds"),
  });

export const useImportance = () =>
  useQuery({
    queryKey: ["importance"],
    queryFn: () => api.get<Importance>("/models/active/importance"),
  });

/** The newest segments, or null when nobody made any yet. */
export const useSegments = () =>
  useQuery({ queryKey: ["segments"], queryFn: () => api.get<SegmentRun | null>("/segments") });

export const useRecommendations = (filters: Record<string, string | number>) =>
  useQuery({
    queryKey: ["recommendations", filters],
    queryFn: () => api.get<Page<Recommendation>>("/recommendations", filters),
    placeholderData: (previous) => previous,
  });

export const useNotifications = (page: number, pageSize: number) =>
  useQuery({
    queryKey: ["notifications", page, pageSize],
    queryFn: () => api.get<Notifications>("/notifications", { page, page_size: pageSize }),
    placeholderData: (previous) => previous,
    refetchInterval: 60_000,
  });

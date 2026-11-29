/**
 * Препоръки: четене — viewer+, генериране и смяна на статуса — editor+.
 * Приоритетът и категорията се определят от сигналите на сървъра, не от модела.
 */
import { request } from "@/lib/api";
import type { PeriodQuery } from "./analytics";
import type { AIAnalysis, Confidence, MetricValue } from "./ai";
import { businessPath, type IsoDate, type Page } from "./common";

export const RECOMMENDATION_PRIORITIES = ["high", "medium", "low"] as const;
export type RecommendationPriority = (typeof RECOMMENDATION_PRIORITIES)[number];

export const RECOMMENDATION_STATUSES = ["new", "accepted", "rejected", "done", "superseded"] as const;
export type RecommendationStatus = (typeof RECOMMENDATION_STATUSES)[number];

export const RECOMMENDATION_CATEGORIES = [
  "pricing",
  "sales",
  "expenses",
  "profitability",
  "reviews",
  "data_quality",
] as const;
export type RecommendationCategory = (typeof RECOMMENDATION_CATEGORIES)[number];

/** Допустимите смени (STATUS_TRANSITIONS в backend). */
export const STATUS_TRANSITIONS: Record<RecommendationStatus, RecommendationStatus[]> = {
  new: ["accepted", "rejected"],
  accepted: ["done"],
  rejected: [],
  done: [],
  superseded: [],
};

export interface RecommendationSignal {
  id: string;
  category: RecommendationCategory;
  severity: RecommendationPriority;
  metric_keys: string[];
  details: Record<string, unknown>;
}

export interface Recommendation {
  id: number;
  analysis: number | null;
  category: RecommendationCategory;
  priority: RecommendationPriority;
  title: string;
  explanation: string;
  action_steps: string[];
  expected_impact: string;
  evidence: {
    metrics?: Record<string, MetricValue>;
    signals?: RecommendationSignal[];
  };
  confidence: Confidence | string;
  is_hypothesis: boolean;
  period_start: IsoDate;
  period_end: IsoDate;
  status: RecommendationStatus;
  status_comment: string;
  status_changed_by: number | null;
  status_changed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface RecommendationFilters {
  /** Един статус или няколко през запетая (напр. "new,accepted"). */
  status?: string;
  priority?: RecommendationPriority | "";
  category?: RecommendationCategory | "";
  page?: number;
  page_size?: number;
}

export type GenerateResult =
  | {
      status: "created";
      analysis: AIAnalysis<unknown>;
      recommendations: Recommendation[];
    }
  | { status: "no_signals"; detail: string; analysis: null; recommendations: [] };

export const MAX_COMMENT_LENGTH = 1000;

const path = (businessId: number, rest = "") => businessPath(businessId, `recommendations/${rest}`);

export const recommendationsApi = {
  list: (businessId: number, query: RecommendationFilters, signal?: AbortSignal) =>
    request<Page<Recommendation>>(path(businessId), { query: { ...query }, signal }),
  get: (businessId: number, id: number, signal?: AbortSignal) =>
    request<Recommendation>(path(businessId, `${id}/`), { signal }),
  update: (
    businessId: number,
    id: number,
    input: { status?: RecommendationStatus; status_comment?: string },
  ) => request<Recommendation>(path(businessId, `${id}/`), { method: "PATCH", body: input }),
  generate: (businessId: number, period: PeriodQuery) =>
    request<GenerateResult>(path(businessId, "generate/"), { method: "POST", body: period }),
};

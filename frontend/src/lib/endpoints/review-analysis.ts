/** Анализ на отзиви: нов анализ — editor+, история — viewer+. */
import { request } from "@/lib/api";
import type { PeriodQuery } from "./analytics";
import type { AIAnalysis } from "./ai";
import { businessPath, type Page } from "./common";

export type Severity = "low" | "medium" | "high";

export interface ReviewTheme {
  title: string;
  description: string;
  review_ids: number[];
  /** Изчислява се на сървъра от review_ids. */
  mention_count: number;
}

export interface Complaint extends ReviewTheme {
  severity: Severity;
  suggested_action: string;
}

export interface ReviewAnalysisResult {
  summary: string;
  positive_themes: ReviewTheme[];
  complaints: Complaint[];
  data_gaps: string[];
}

export type ReviewAnalysis = AIAnalysis<ReviewAnalysisResult>;

/** Период по подразбиране за нов анализ (DEFAULT_ANALYSIS_DAYS в backend). */
export const REVIEW_ANALYSIS_DEFAULT_DAYS = 90;
export const MIN_REVIEWS_WITH_TEXT = 3;

const path = (businessId: number, rest = "") => businessPath(businessId, `reviews/analysis/${rest}`);

export const reviewAnalysisApi = {
  list: (businessId: number, page: number, signal?: AbortSignal) =>
    request<Page<ReviewAnalysis>>(path(businessId), { query: { page, page_size: 10 }, signal }),
  get: (businessId: number, id: number, signal?: AbortSignal) =>
    request<ReviewAnalysis>(path(businessId, `${id}/`), { signal }),
  create: (businessId: number, period: PeriodQuery) =>
    request<ReviewAnalysis>(path(businessId), { method: "POST", body: period }),
};

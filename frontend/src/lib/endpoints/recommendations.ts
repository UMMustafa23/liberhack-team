/** Препоръки (за таблото — само списък; пълната страница е отделна). */
import { request } from "@/lib/api";
import { businessPath, type IsoDate, type Page } from "./common";

export type RecommendationPriority = "high" | "medium" | "low";
export type RecommendationStatus = "new" | "accepted" | "rejected" | "done" | "superseded";
export type RecommendationCategory =
  | "pricing"
  | "sales"
  | "expenses"
  | "profitability"
  | "reviews"
  | "data_quality";

export interface Recommendation {
  id: number;
  category: RecommendationCategory;
  priority: RecommendationPriority;
  title: string;
  explanation: string;
  action_steps: string[];
  expected_impact: string;
  confidence: string;
  is_hypothesis: boolean;
  period_start: IsoDate;
  period_end: IsoDate;
  status: RecommendationStatus;
  created_at: string;
}

export const recommendationsApi = {
  list: (
    businessId: number,
    query: { status?: RecommendationStatus; page_size?: number },
    signal?: AbortSignal,
  ) =>
    request<Page<Recommendation>>(businessPath(businessId, "recommendations/"), {
      query,
      signal,
    }),
};

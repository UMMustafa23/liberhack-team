/** Общи типове на AI анализите (анализ на отзиви, AI Mentor, препоръки). */
import type { Decimal, Period } from "./common";

export type AIStatus = "success" | "failed";
export type Confidence = "low" | "medium" | "high";

/** Стойност на показател от входа на модела (Decimal като низ, число, текст или null). */
export type MetricValue = Decimal | number | string | null;

export interface AIAnalysis<R> {
  id: number;
  analysis_type: string;
  status: AIStatus;
  period: Period | null;
  metrics: Record<string, MetricValue> | null;
  result: R | null;
  error_code: string;
  model_name: string;
  created_at: string;
}

export interface Insight {
  title: string;
  explanation: string;
  metric_keys: string[];
  confidence: Confidence;
  is_hypothesis: boolean;
}

/** Най-дългият период за AI анализ (MAX_PERIOD_DAYS в backend). */
export const AI_MAX_PERIOD_DAYS = 365;

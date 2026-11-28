/**
 * AI Mentor: беседите са лични (всеки вижда само своите).
 * Въпрос — editor+, четене и изтриване — viewer+.
 */
import { request } from "@/lib/api";
import type { PeriodQuery } from "./analytics";
import type { AIAnalysis, Insight } from "./ai";
import { businessPath, type Page } from "./common";

export const MAX_QUESTION_LENGTH = 1000;

export interface MentorAnswer {
  answer: string;
  insights: Insight[];
  data_gaps: string[];
  suggested_questions: string[];
}

export interface MentorTurn extends Omit<AIAnalysis<MentorAnswer>, "analysis_type" | "model_name"> {
  question: string | null;
}

export interface MentorConversation {
  id: number;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface MentorConversationDetail extends MentorConversation {
  turns: MentorTurn[];
}

const mentor = (businessId: number, path: string) => businessPath(businessId, `mentor/${path}`);

export const mentorApi = {
  conversations: (businessId: number, signal?: AbortSignal) =>
    request<Page<MentorConversation>>(mentor(businessId, "conversations/"), {
      query: { page_size: 100 },
      signal,
    }),
  conversation: (businessId: number, id: number, signal?: AbortSignal) =>
    request<MentorConversationDetail>(mentor(businessId, `conversations/${id}/`), { signal }),
  remove: (businessId: number, id: number) =>
    request<void>(mentor(businessId, `conversations/${id}/`), { method: "DELETE" }),
  ask: (
    businessId: number,
    input: { question: string; conversation_id?: number | null } & PeriodQuery,
  ) =>
    request<{ conversation: MentorConversation; turn: MentorTurn }>(mentor(businessId, "ask/"), {
      method: "POST",
      body: input,
    }),
};

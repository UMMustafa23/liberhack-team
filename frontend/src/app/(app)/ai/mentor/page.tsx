"use client";

import { useState, type FormEvent } from "react";

import { AiPeriodSelect, lastDaysPeriod, type AiPeriodDays } from "@/components/ai/ai-period-select";
import { DataGaps, InsightList } from "@/components/ai/insights";
import { ConfirmDialog } from "@/components/dialog";
import { QuerySection } from "@/components/query-section";
import { ActionButton, Card, FormError, inputClass, Spinner, Warning } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { aiErrorMessage, aiFailureText } from "@/lib/ai-errors";
import {
  MAX_QUESTION_LENGTH,
  mentorApi,
  type MentorConversation,
  type MentorTurn,
} from "@/lib/endpoints/mentor";
import { errorMessage } from "@/lib/errors";
import { formatDate, formatDateTime } from "@/lib/format";
import { fill, t } from "@/lib/messages";
import { useCurrentBusiness } from "@/lib/permissions";
import type { Currency } from "@/lib/types";
import { useQuery } from "@/lib/use-query";

const DEFAULT_DAYS: AiPeriodDays = 30;

function Turn({
  turn,
  currency,
  onSuggested,
}: {
  turn: MentorTurn;
  currency: Currency;
  onSuggested?: (question: string) => void;
}) {
  const result = turn.status === "success" ? turn.result : null;
  return (
    <li className="space-y-2">
      <div className="ml-auto max-w-[85%] rounded-2xl rounded-br-sm bg-emerald-700 px-4 py-2 text-sm text-white">
        <p className="sr-only">{t.mentor.you}:</p>
        <p className="whitespace-pre-wrap">{turn.question ?? "—"}</p>
      </div>
      <div className="max-w-[95%] rounded-2xl rounded-bl-sm border border-slate-200 bg-slate-50 px-4 py-3 text-sm">
        <p className="mb-1 text-xs font-semibold text-emerald-800">
          {t.mentor.mentor}
          <span className="ml-2 font-normal text-slate-500">
            {formatDateTime(turn.created_at)}
            {turn.period && ` · ${fill(t.ai.periodRange, { from: formatDate(turn.period.date_from), to: formatDate(turn.period.date_to) })}`}
          </span>
        </p>
        {result ? (
          <>
            <p className="whitespace-pre-wrap text-slate-800">{result.answer}</p>
            <InsightList insights={result.insights} metrics={turn.metrics} currency={currency} />
            <DataGaps gaps={result.data_gaps} />
            {onSuggested && result.suggested_questions.length > 0 && (
              <div className="mt-3">
                <p className="mb-1 text-xs font-medium text-slate-500">{t.mentor.suggested}</p>
                <div className="flex flex-wrap gap-1.5">
                  {result.suggested_questions.map((question) => (
                    <button
                      key={question}
                      type="button"
                      onClick={() => onSuggested(question)}
                      className="rounded-full border border-emerald-200 bg-white px-3 py-1 text-xs text-emerald-800 hover:bg-emerald-50"
                    >
                      {question}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </>
        ) : (
          <p className="text-red-700">
            {t.ai.failed}: {aiFailureText(turn.error_code)}
          </p>
        )}
      </div>
    </li>
  );
}

function ConversationList({
  items,
  selectedId,
  onSelect,
}: {
  items: MentorConversation[];
  selectedId: number | null;
  onSelect: (id: number) => void;
}) {
  if (items.length === 0) return <p className="text-sm text-slate-500">{t.mentor.noConversations}</p>;
  return (
    <ul className="space-y-1">
      {items.map((item) => (
        <li key={item.id}>
          <button
            type="button"
            onClick={() => onSelect(item.id)}
            aria-current={item.id === selectedId ? "true" : undefined}
            className={`w-full rounded-lg px-3 py-2 text-left text-sm transition ${
              item.id === selectedId ? "bg-emerald-50 text-emerald-900" : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            <span className="line-clamp-2 font-medium">{item.title || "—"}</span>
            <span className="block text-xs text-slate-500">{formatDateTime(item.updated_at)}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

export default function MentorPage() {
  const { business, canEdit } = useCurrentBusiness();
  const id = business.id;
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [days, setDays] = useState<AiPeriodDays>(DEFAULT_DAYS);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [askError, setAskError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const conversations = useQuery(`${id}|mentor-list`, (signal) => mentorApi.conversations(id, signal));
  const detail = useQuery(selectedId === null ? null : `${id}|mentor|${selectedId}`, (signal) =>
    mentorApi.conversation(id, selectedId as number, signal),
  );
  const selected = conversations.data?.results.find((item) => item.id === selectedId) ?? null;

  function startNew() {
    setSelectedId(null);
    setAskError(null);
    setQuestion("");
  }

  async function ask(text: string) {
    const trimmed = text.trim();
    if (!trimmed || pending) return;
    if (trimmed.length > MAX_QUESTION_LENGTH) {
      setAskError(fill(t.mentor.tooLong, { max: MAX_QUESTION_LENGTH }));
      return;
    }
    setPending(trimmed);
    setAskError(null);
    try {
      const response = await mentorApi.ask(id, {
        question: trimmed,
        conversation_id: selectedId,
        ...lastDaysPeriod(days),
      });
      setQuestion("");
      if (response.conversation.id === selectedId) detail.reload();
      else setSelectedId(response.conversation.id);
      conversations.reload();
    } catch (error) {
      setAskError(aiErrorMessage(error));
      // Неуспешният опит (502) се записва в беседата — показваме го.
      if (error instanceof ApiError && error.status === 502) {
        setQuestion("");
        if (selectedId !== null) detail.reload();
        else {
          try {
            const list = await mentorApi.conversations(id);
            const latest = list.results[0];
            if (latest) setSelectedId(latest.id);
          } catch {
            // Списъкът ще се презареди по-долу.
          }
        }
        conversations.reload();
      }
    } finally {
      setPending(null);
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void ask(question);
  }

  async function onDelete() {
    if (selectedId === null) return;
    setDeleteBusy(true);
    setDeleteError(null);
    try {
      await mentorApi.remove(id, selectedId);
      setDeleting(false);
      setSelectedId(null);
      conversations.reload();
    } catch (error) {
      setDeleteError(errorMessage(error) || t.common.unexpectedError);
    } finally {
      setDeleteBusy(false);
    }
  }

  const turns = detail.data?.turns ?? [];
  const lastTurn = turns[turns.length - 1];

  return (
    <div className="grid gap-6 lg:grid-cols-4">
      <aside className="lg:col-span-1">
        <Card
          title={t.mentor.conversations}
          actions={
            canEdit ? (
              <ActionButton size="sm" variant="secondary" onClick={startNew}>
                {t.mentor.newConversation}
              </ActionButton>
            ) : undefined
          }
        >
          <QuerySection query={conversations}>
            {(data) => <ConversationList items={data.results} selectedId={selectedId} onSelect={setSelectedId} />}
          </QuerySection>
          <p className="mt-3 text-xs text-slate-500">{t.mentor.privateNote}</p>
        </Card>
      </aside>

      <section className="space-y-4 lg:col-span-3">
        <Card
          title={selected?.title || t.mentor.emptyTitle}
          actions={
            selectedId !== null ? (
              <ActionButton size="sm" variant="ghost" onClick={() => setDeleting(true)}>
                {t.mentor.delete}
              </ActionButton>
            ) : undefined
          }
        >
          {selectedId === null ? (
            <div className="space-y-3 text-sm text-slate-600">
              <p>{t.mentor.emptyText}</p>
              {canEdit && (
                <div className="flex flex-wrap gap-1.5">
                  {t.mentor.examples.map((example) => (
                    <button
                      key={example}
                      type="button"
                      onClick={() => setQuestion(example)}
                      className="rounded-full border border-slate-300 bg-white px-3 py-1 text-xs text-slate-700 hover:border-emerald-600"
                    >
                      {example}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <QuerySection query={detail}>
              {() => (
                <ul className="space-y-5">
                  {turns.map((turn) => (
                    <Turn
                      key={turn.id}
                      turn={turn}
                      currency={business.currency}
                      onSuggested={canEdit && turn === lastTurn ? (text) => void ask(text) : undefined}
                    />
                  ))}
                </ul>
              )}
            </QuerySection>
          )}
          {pending && (
            <div className="mt-5 space-y-2">
              <div className="ml-auto max-w-[85%] rounded-2xl rounded-br-sm bg-emerald-700/80 px-4 py-2 text-sm text-white">
                <p className="whitespace-pre-wrap">{pending}</p>
              </div>
              <Spinner label={t.mentor.asking} />
            </div>
          )}
        </Card>

        {canEdit ? (
          <form onSubmit={onSubmit} noValidate className="space-y-2 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <FormError message={askError} />
            <label htmlFor="mentor-question" className="sr-only">
              {t.mentor.question}
            </label>
            <textarea
              id="mentor-question"
              rows={3}
              value={question}
              maxLength={MAX_QUESTION_LENGTH}
              onChange={(event) => setQuestion(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
                  event.preventDefault();
                  void ask(question);
                }
              }}
              placeholder={t.mentor.placeholder}
              disabled={pending !== null}
              className={inputClass}
            />
            <div className="flex flex-wrap items-center justify-between gap-3">
              <AiPeriodSelect value={days} onChange={setDays} disabled={pending !== null} />
              <div className="flex items-center gap-3">
                <span className="text-xs text-slate-500">
                  {fill(t.mentor.chars, { count: question.length, max: MAX_QUESTION_LENGTH })}
                </span>
                <ActionButton type="submit" loading={pending !== null} disabled={!question.trim()}>
                  {pending ? t.mentor.asking : t.mentor.ask}
                </ActionButton>
              </div>
            </div>
          </form>
        ) : (
          <Warning>{t.mentor.viewerNote}</Warning>
        )}
      </section>

      <ConfirmDialog
        open={deleting}
        title={t.mentor.deleteTitle}
        message={fill(t.mentor.deleteText, { name: selected?.title ?? "" })}
        confirmLabel={t.common.delete}
        busy={deleteBusy}
        error={deleteError}
        onConfirm={onDelete}
        onClose={() => {
          setDeleting(false);
          setDeleteError(null);
        }}
      />
    </div>
  );
}

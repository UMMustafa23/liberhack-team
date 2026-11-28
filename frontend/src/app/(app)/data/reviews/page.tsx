"use client";

import {
  DateRangeFilter,
  formText,
  SelectFilter,
  SOURCE_OPTIONS,
  type DateRange,
} from "@/components/data/filters";
import { ResourceManager, type Column } from "@/components/data/resource-manager";
import { Field, SelectField, TextAreaField } from "@/components/ui";
import { reviewsApi, type Review, type ReviewInput } from "@/lib/endpoints/data";
import { formatDate, today } from "@/lib/format";
import { fill, t } from "@/lib/messages";

interface ReviewFilters extends DateRange {
  rating: string;
  source: string;
}

const RATINGS = [5, 4, 3, 2, 1] as const;
const RATING_OPTIONS = RATINGS.map((value) => ({
  value: String(value),
  label: fill(t.reviews.ratingLabel, { rating: value }),
}));

function Stars({ rating }: { rating: number }) {
  return (
    <span aria-label={fill(t.reviews.ratingLabel, { rating })} className="whitespace-nowrap text-amber-500">
      {"★".repeat(rating)}
      <span className="text-slate-300">{"★".repeat(Math.max(0, 5 - rating))}</span>
    </span>
  );
}

export default function ReviewsPage() {
  const columns: Column<Review>[] = [
    { header: t.reviews.date, cell: (r) => formatDate(r.review_date) },
    { header: t.reviews.rating, cell: (r) => <Stars rating={r.rating} /> },
    {
      header: t.reviews.text,
      cell: (r) =>
        r.review_text ? (
          <span className="line-clamp-2 max-w-lg">{r.review_text}</span>
        ) : (
          <span className="text-slate-400">{t.reviews.noText}</span>
        ),
    },
    { header: t.data.source, cell: (r) => t.sources[r.source] ?? r.source },
  ];

  return (
    <ResourceManager<Review, ReviewInput, ReviewFilters>
      api={reviewsApi}
      columns={columns}
      addTitle={t.reviews.addTitle}
      editTitle={t.reviews.editTitle}
      describe={(r) => `${fill(t.reviews.ratingLabel, { rating: r.rating })}, ${formatDate(r.review_date)}`}
      filters={{
        initial: { date_from: "", date_to: "", rating: "", source: "" },
        toQuery: (f) => ({ ...f }),
        render: (f, set) => (
          <>
            <DateRangeFilter filters={f} setFilters={set} />
            <SelectFilter
              label={t.reviews.rating}
              value={f.rating}
              onChange={(rating) => set({ ...f, rating })}
              options={RATING_OPTIONS}
            />
            <SelectFilter
              label={t.data.source}
              value={f.source}
              onChange={(source) => set({ ...f, source })}
              options={SOURCE_OPTIONS}
            />
          </>
        ),
      }}
      parseForm={(form) => ({
        rating: Number(formText(form, "rating")),
        review_date: formText(form, "review_date"),
        review_text: formText(form, "review_text"),
      })}
      renderForm={(r, errors) => (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            <SelectField
              label={t.reviews.rating}
              name="rating"
              defaultValue={String(r?.rating ?? 5)}
              errors={errors.rating}
            >
              {RATING_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </SelectField>
            <Field
              label={t.reviews.date}
              name="review_date"
              type="date"
              defaultValue={r?.review_date ?? today()}
              required
              errors={errors.review_date}
            />
          </div>
          <TextAreaField
            label={t.reviews.text}
            name="review_text"
            rows={4}
            defaultValue={r?.review_text}
            optional
            errors={errors.review_text}
          />
        </>
      )}
    />
  );
}

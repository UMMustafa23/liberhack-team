/**
 * CRUD за данните на бизнеса: продукти, продажби, разходи, отзиви.
 * Списъците са с пагинация ({count, next, previous, results}).
 */
import { request, type Query } from "@/lib/api";
import { businessPath, type DataSource, type Decimal, type IsoDate, type Page } from "./common";

interface Timestamps {
  id: number;
  source: DataSource;
  import_batch: number | null;
  created_at: string;
  updated_at: string;
}

export interface Product extends Timestamps {
  name: string;
  description: string;
  category: string;
  selling_price: Decimal;
  unit_cost: Decimal | null;
  is_active: boolean;
}
export type ProductInput = Pick<
  Product,
  "name" | "description" | "category" | "selling_price" | "unit_cost" | "is_active"
>;

export interface Sale extends Timestamps {
  product: number;
  product_name: string;
  quantity: Decimal;
  unit_price: Decimal;
  total_amount: Decimal;
  /** ISO дата и час. */
  sold_at: string;
}
export interface SaleInput {
  product: number | null;
  quantity: string;
  /** Празно → цената на продукта. */
  unit_price?: string;
  sold_at: string;
}

export const EXPENSE_CATEGORIES = [
  "ingredients",
  "rent",
  "salaries",
  "utilities",
  "marketing",
  "equipment",
  "delivery",
  "taxes",
  "other",
] as const;
export type ExpenseCategory = (typeof EXPENSE_CATEGORIES)[number];

export interface Expense extends Timestamps {
  category: ExpenseCategory;
  description: string;
  amount: Decimal;
  expense_date: IsoDate;
}
export type ExpenseInput = Pick<Expense, "category" | "description" | "amount" | "expense_date">;

export interface Review extends Timestamps {
  rating: number;
  review_text: string;
  review_date: IsoDate;
}
export type ReviewInput = Pick<Review, "rating" | "review_text" | "review_date">;

export interface ResourceApi<T, Input> {
  list: (businessId: number, query: Query, signal?: AbortSignal) => Promise<Page<T>>;
  create: (businessId: number, input: Input) => Promise<T>;
  update: (businessId: number, id: number, input: Partial<Input>) => Promise<T>;
  remove: (businessId: number, id: number) => Promise<void>;
}

function resource<T, Input>(name: string): ResourceApi<T, Input> {
  return {
    list: (businessId, query, signal) =>
      request<Page<T>>(businessPath(businessId, `${name}/`), { query, signal }),
    create: (businessId, input) =>
      request<T>(businessPath(businessId, `${name}/`), { method: "POST", body: input }),
    update: (businessId, id, input) =>
      request<T>(businessPath(businessId, `${name}/${id}/`), { method: "PATCH", body: input }),
    remove: (businessId, id) =>
      request<void>(businessPath(businessId, `${name}/${id}/`), { method: "DELETE" }),
  };
}

export const productsApi = resource<Product, ProductInput>("products");
export const salesApi = resource<Sale, SaleInput>("sales");
export const expensesApi = resource<Expense, ExpenseInput>("expenses");
export const reviewsApi = {
  ...resource<Review, ReviewInput>("reviews"),
  get: (businessId: number, id: number, signal?: AbortSignal) =>
    request<Review>(businessPath(businessId, `reviews/${id}/`), { signal }),
};

/** Най-голямата страница, която API позволява (за падащи списъци). */
export const MAX_PAGE_SIZE = 200;

/**
 * Клиент за Django API.
 *
 * Входът е чрез сесия на Django: всяка заявка е с credentials: "include".
 * POST/PATCH/PUT/DELETE изпращат CSRF токена в хедъра X-CSRFToken. Токенът
 * се взима от GET /auth/csrf/ и се пази в паметта; след вход, регистрация и
 * изход Django го сменя, затова тогава се нулира.
 */
import { API_URL } from "@/lib/config";
import type {
  Business,
  BusinessInput,
  DetailResponse,
  RegisterInput,
  User,
} from "@/lib/types";

export type FieldErrors = Record<string, string[]>;

export class ApiError extends Error {
  readonly status: number;
  /** Общо съобщение: `detail` или `non_field_errors` от DRF. */
  readonly detail: string | null;
  /** Грешки по полета от валидацията на сериализатора. */
  readonly fieldErrors: FieldErrors;
  /** Машинен код, ако backend го връща (напр. no_business_data). */
  readonly code: string | null;

  constructor(status: number, body: unknown) {
    const parsed = parseErrorBody(body);
    super(parsed.detail ?? `HTTP ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.detail = parsed.detail;
    this.fieldErrors = parsed.fieldErrors;
    this.code = parsed.code;
  }

  /** Няма връзка със сървъра (status 0). */
  get isNetworkError(): boolean {
    return this.status === 0;
  }
}

function toMessages(value: unknown): string[] {
  if (typeof value === "string") return [value];
  if (Array.isArray(value)) return value.flatMap(toMessages);
  return [];
}

function parseErrorBody(body: unknown): {
  detail: string | null;
  fieldErrors: FieldErrors;
  code: string | null;
} {
  const fieldErrors: FieldErrors = {};
  let detail: string | null = null;
  let code: string | null = null;

  if (typeof body === "string") return { detail: body || null, fieldErrors, code };
  if (Array.isArray(body)) return { detail: toMessages(body)[0] ?? null, fieldErrors, code };
  if (body === null || typeof body !== "object") return { detail, fieldErrors, code };

  for (const [key, value] of Object.entries(body as Record<string, unknown>)) {
    if (key === "detail") {
      detail = toMessages(value)[0] ?? null;
    } else if (key === "code" && typeof value === "string") {
      code = value;
    } else if (key === "non_field_errors") {
      detail = detail ?? toMessages(value)[0] ?? null;
    } else {
      const messages = toMessages(value);
      if (messages.length > 0) fieldErrors[key] = messages;
    }
  }
  return { detail, fieldErrors, code };
}

const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

let csrfToken: string | null = null;
let csrfRequest: Promise<string> | null = null;

async function getCsrfToken(): Promise<string> {
  if (csrfToken) return csrfToken;
  // Едновременните заявки чакат един и същ отговор.
  csrfRequest ??= request<{ csrfToken: string }>("/auth/csrf/")
    .then((data) => {
      csrfToken = data.csrfToken;
      return data.csrfToken;
    })
    .finally(() => {
      csrfRequest = null;
    });
  return csrfRequest;
}

/** Забравя токена (Django го сменя при вход и изход). */
export function resetCsrfToken(): void {
  csrfToken = null;
}

function isCsrfFailure(error: ApiError): boolean {
  // DRF връща непреведено "CSRF Failed: ..." при липсващ или стар токен.
  return error.status === 403 && (error.detail ?? "").startsWith("CSRF Failed");
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
}

async function send<T>(path: string, options: RequestOptions, retryOnCsrf: boolean): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = {
    Accept: "application/json",
    "Accept-Language": "bg",
  };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (UNSAFE_METHODS.has(method)) headers["X-CSRFToken"] = await getCsrfToken();

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      credentials: "include",
      cache: "no-store",
      signal: options.signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, null);
  }

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    const error = new ApiError(response.status, data);
    // 403 при CSRF означава, че заявката не е изпълнена — безопасно е да се повтори веднъж.
    if (retryOnCsrf && UNSAFE_METHODS.has(method) && isCsrfFailure(error)) {
      resetCsrfToken();
      return send<T>(path, options, false);
    }
    throw error;
  }
  return data as T;
}

export function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return send<T>(path, options, true);
}

async function withNewCsrf<T>(promise: Promise<T>): Promise<T> {
  try {
    return await promise;
  } finally {
    resetCsrfToken();
  }
}

export const authApi = {
  me: () => request<User>("/auth/me/"),
  login: (email: string, password: string) =>
    withNewCsrf(request<User>("/auth/login/", { method: "POST", body: { email, password } })),
  register: (input: RegisterInput) =>
    withNewCsrf(request<User>("/auth/register/", { method: "POST", body: input })),
  logout: () => withNewCsrf(request<void>("/auth/logout/", { method: "POST" })),
  requestPasswordReset: (email: string) =>
    request<DetailResponse>("/auth/password/reset/", { method: "POST", body: { email } }),
  confirmPasswordReset: (input: {
    uid: string;
    token: string;
    new_password: string;
    new_password_confirm: string;
  }) => request<DetailResponse>("/auth/password/reset/confirm/", { method: "POST", body: input }),
};

export const businessApi = {
  list: () => request<Business[]>("/businesses/"),
  create: (input: BusinessInput) =>
    request<Business>("/businesses/", { method: "POST", body: input }),
};

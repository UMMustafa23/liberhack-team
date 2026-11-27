// Every call to the backend goes through here. Types mirror backend/app/models.py:
// when the backend changes a model, update the matching type below.

export type User = { id: number; email: string; name: string };

export type Item = {
  id: number;
  title: string;
  description: string;
  category: string;
  done: boolean;
  owner_id: number;
  created_at: string;
};
export type ItemInput = Pick<Item, "title" | "description" | "category">;

const TOKEN_KEY = "token";

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}
export function setToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable */
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const res = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });
  if (res.status === 401) setToken(null);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (${res.status})`);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  // auth
  login: (email: string, password: string) =>
    post<{ access_token: string; user: User }>("/api/auth/login", { email, password }),
  register: (name: string, email: string, password: string) =>
    post<{ access_token: string; user: User }>("/api/auth/register", { name, email, password }),
  me: () => request<User>("/api/auth/me"),

  // items (rename with the backend)
  listItems: (q?: string) => request<Item[]>(`/api/items${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  createItem: (data: ItemInput) => post<Item>("/api/items", data),
  updateItem: (id: number, data: Partial<Item>) =>
    request<Item>(`/api/items/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteItem: (id: number) => request<void>(`/api/items/${id}`, { method: "DELETE" }),

  // ai
  chat: (message: string) => post<{ reply: string }>("/api/ai/chat", { message }),
  analyzeItem: (id: number) => post<{ summary: string; tags: string[] }>(`/api/ai/analyze-item/${id}`),
};

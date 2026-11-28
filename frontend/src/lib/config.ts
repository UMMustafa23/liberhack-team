// Адрес на Django API, напр. http://localhost:8000/api (от .env: NEXT_PUBLIC_API_URL).
export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api").replace(
  /\/+$/,
  "",
);

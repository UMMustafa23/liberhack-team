// Адрес на Django API, напр. http://localhost:8000/api (от .env: NEXT_PUBLIC_API_URL).
export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api").replace(
  /\/+$/,
  "",
);

// Подсказка за най-големия файл за импорт (IMPORT_MAX_FILE_SIZE_MB в backend). Истинската проверка е в API.
export const IMPORT_MAX_FILE_MB = 10;

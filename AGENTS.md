# Instructions for AI coding assistants (Claude, Copilot, Cursor, ChatGPT…)

Paste this file into your AI chat or keep it in the repo root (Claude Code reads CLAUDE.md, Cursor/Copilot read AGENTS.md: copy it to CLAUDE.md too if needed).
It keeps code from 6 people + their AIs consistent.

## Stack (do not add new frameworks without asking the tech lead)
- Backend: Python 3.11+, FastAPI, SQLModel (SQLite locally, Postgres-compatible), PyJWT auth.
- Frontend: React 19 + TypeScript + Vite + Tailwind CSS v4, react-router-dom v7, lucide-react icons.
- AI: always call `ask_ai()` / `ask_ai_json()` from `backend/app/ai.py`. Never call an LLM API from the frontend (keys must stay on the server).

## Backend rules
- Tables and schemas live in `backend/app/models.py`, using the pattern `XBase` → `X(table=True)` → `XCreate` / `XUpdate` / `XRead`.
- One router per resource in `backend/app/routers/`, prefix `/api/<plural>`, then register it in `app/main.py`.
- Protected endpoints use `user: User = Depends(get_current_user)`; DB access uses `session: Session = Depends(get_session)`.
- Return the `XRead` model and raise `HTTPException` with a clear message on errors.
- Add demo data for new entities to `backend/seed.py`.

## Frontend rules
- All HTTP calls go through `frontend/src/api.ts` (add a function + a TypeScript type there). Never use raw `fetch` in components.
- Use the components in `src/components/ui.tsx` (Button, Input, Card, PageHeader, ErrorText) before writing new styles.
- Colors: use `brand-*` classes for the accent color, `slate-*` for neutrals. No other color palettes unless for status (red = error, green = success).
- One page = one file in `src/pages/`, registered in `App.tsx` and added to `NAV` in `components/Layout.tsx`.
- Mobile first: every page must work at 390px width (the bottom tab bar covers the last 80px).
- Every page needs a loading state, an empty state and an error state.

## Git
- Never push to `main` directly. Branch `feat/<short-name>`, open a PR, and the tech lead merges.
- Small commits; pull `main` often (at least every hour).

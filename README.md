# LiberHack Template

Full-stack starter: **FastAPI + SQLModel (SQLite) + React/Vite/Tailwind**, with login, a CRUD example, and AI features already wired up.
It works on laptops and phones (installable as a PWA via "Add to Home Screen").

```
backend/   FastAPI API    → http://localhost:8000  (docs: /docs)
frontend/  React app      → http://localhost:5173
AGENTS.md  rules to give your AI assistant so everyone's code matches
```

## Run it (first time ~3 min)

**Backend** (Python 3.11+):
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # Windows: copy .env.example .env
python seed.py                # demo user: demo@liberhack.dev / demo1234
uvicorn app.main:app --reload
```

**Frontend** (Node 20+), in a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. To try it on your phone, use the "Network:" URL Vite prints (same Wi-Fi).

## Turn on real AI
In `backend/.env` set `AI_PROVIDER=anthropic` (or `openai`) and paste the key.
Keep `mock` until then: the app works without a key, so a dead API never breaks your demo.
Any OpenAI-compatible service (Groq, OpenRouter, Ollama) works via `OPENAI_BASE_URL`.

## Where to change things when the topic drops
| What | File |
|---|---|
| Main entity (rename `Item`) | `backend/app/models.py`, `backend/app/routers/items.py`, `frontend/src/api.ts`, `frontend/src/pages/Items.tsx` |
| AI personality / prompts | `APP_SYSTEM_PROMPT` in `backend/app/routers/ai.py` |
| Add an API resource | copy `routers/items.py`, then register it in `app/main.py` |
| Add a page | `src/pages/X.tsx` + route in `App.tsx` + link in `components/Layout.tsx` |
| App name | `APP_NAME` in `Layout.tsx`, `<title>` in `index.html`, `manifest.webmanifest` |
| Brand color | `@theme` in `frontend/src/index.css` |
| Demo data | `backend/seed.py` |

## Demo / deploy (one server)
```bash
cd frontend && npm run build      # creates frontend/dist
cd ../backend && uvicorn app.main:app --host 0.0.0.0 --port 8000
```
FastAPI then serves the React app as well, so one URL serves everything. Deploy to Render/Railway as a single Python service
(build: `cd frontend && npm i && npm run build && cd ../backend && pip install -r requirements.txt`,
start: `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT`).

To switch to Postgres, change `DATABASE_URL` and `pip install psycopg[binary]`. No code changes are needed.

# FlowCast — Free-Tier Deployment Brief

Stack: Neon/Supabase (Postgres) + Render (FastAPI) + Vercel (React). All free tiers.

## 1. Database — Neon or Supabase
1. Create a free project; copy the **pooled** connection string
   (Neon: "Pooled connection"; Supabase: port 6543 "Transaction" pooler).
   Pooled strings matter: Render free instances + serverless Postgres have low
   connection caps, and the backend pool is already tuned small (pool_size=2).
2. No migrations needed — `main.py` runs `Base.metadata.create_all` on boot.

## 2. Backend — Render (free web service)
1. Push this repo to GitHub.
2. Render dashboard → New → Blueprint → select the repo. `render.yaml` at the
   repo root provisions the service with `rootDir: backend`.
3. Set environment variables when prompted:
   - `DATABASE_URL` — the pooled string from step 1
   - `CORS_ORIGINS` — your Vercel URL once known (comma-separated list allowed)
4. Free-tier notes:
   - Instances sleep after 15 min idle; first request takes ~30–60 s to cold-start.
   - 512 MB RAM: if the Prophet build is too heavy for your instance, remove
     `prophet` from `requirements.txt` — the engine automatically falls back to
     the rolling-average forecaster with no code changes.

## 3. Frontend — Vercel (zero-config)
1. Vercel dashboard → New Project → import the repo.
2. Set **Root Directory** to `frontend`. Vercel auto-detects Vite; `vercel.json`
   pins build output and SPA rewrites.
3. Add environment variable:
   - `VITE_API_BASE_URL` = `https://flowcast-api.onrender.com` (your Render URL)
4. Deploy, copy the resulting `*.vercel.app` URL, and add it to `CORS_ORIGINS`
   on Render, then redeploy the backend service.

## 4. Local development
```bash
# backend
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000   # SQLite fallback, no env vars needed

# frontend (separate terminal)
cd frontend
npm install
npm run dev                              # Vite proxies /api -> :8000
```

# FlowCast

End-to-end cashflow forecasting portfolio project: CSV ingestion with
multi-currency FX normalization (Pandas), 90-day balance forecasting
(Prophet with a rolling-average fallback), and a heuristic risk engine
(subscription detection, σ-based anomaly flagging, Runway Risk Score) —
served by FastAPI + PostgreSQL and visualized in a React/TypeScript
dashboard with Recharts.

```
flowcast/
├── backend/
│   ├── main.py                     # FastAPI app, CORS, DB session middleware
│   ├── database.py                 # Engine/session, DATABASE_URL env config
│   ├── models.py                   # Account / Transaction / Insight + indexes
│   ├── api/routes.py               # POST /api/upload, GET /api/dashboard/{id}
│   └── services/
│       ├── data_pipeline.py        # CSV cleaning, date/amount parsing, FX → USD
│       └── ml_engine.py            # ForecastEngine + HeuristicAnalyzer
├── frontend/
│   └── src/
│       ├── api/{client,types}.ts   # Axios wrappers + strict TS interfaces
│       ├── components/             # ForecastChart, RiskSidebar, UploadPanel
│       └── App.tsx                 # upload → loading → dashboard state machine
├── render.yaml                     # Render free-tier blueprint (backend)
├── frontend/vercel.json            # Vercel zero-config spec (frontend)
└── DEPLOYMENT.md                   # Neon/Supabase + Render + Vercel walkthrough
```

See `DEPLOYMENT.md` for hosting and local-dev instructions.

CSV format expected: `Date, Description, Amount, Currency` — mixed date
formats, formatted currency strings ("$1,234.56", "(500.00)", "1.234,56"),
and reverse-chronological ordering are all handled by the pipeline.

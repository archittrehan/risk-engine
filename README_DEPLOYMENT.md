# Risk Engine — Deployment & Run Guide

Everything you need to run the full system end-to-end.

```
risk_engine/
├── data_pipeline/         ← The 4 generation/training scripts (already built)
├── model_artifacts/       ← Persisted model + lookup tables (already built)
├── backend/               ← FastAPI service (NEW)
└── frontend/              ← React dashboard (NEW)
```

---

## One-Time Setup

### 1. Prerequisites

- Python 3.10+
- Node.js 18+ and npm

### 2. Train and persist the model

If you haven't already run `save_model.py`, do it now (one-time):

```bash
cd risk_engine/
python save_model.py
```

This loads the training data and saves:
- `model_artifacts/model.json` — the XGBoost model
- `model_artifacts/feature_columns.json` — feature order
- `model_artifacts/pincode_lookup.csv` — 5,000 pincodes
- `model_artifacts/device_lookup.csv` — ~200K devices (with ring counts)
- `model_artifacts/address_lookup.csv` — ~200K addresses
- `model_artifacts/user_history_lookup.csv` — ~206K users

### 3. Install backend dependencies

```bash
cd risk_engine/backend/
pip install -r requirements.txt
```

### 4. Install frontend dependencies

```bash
cd risk_engine/frontend/
npm install
```

---

## Running The System

You need **two terminal windows** — one for the backend, one for the frontend.

### Terminal 1 — Backend (FastAPI)

```bash
cd risk_engine/backend/
python -m uvicorn main:app --reload --port 8000
```

Wait until you see:
```
✓ Model + 55 features loaded
✓ Pincode lookup: 5,000
✓ Device lookup: 195,924
✓ Address lookup: 201,266
✓ User history lookup: 206,175
✓ SHAP explainer ready
Application startup complete.
Uvicorn running on http://0.0.0.0:8000
```

The initial startup takes 30-60 seconds because it's loading large lookup dicts into memory. Subsequent requests are fast.

### Terminal 2 — Frontend (Vite dev server)

```bash
cd risk_engine/frontend/
npm run dev
```

You'll see:
```
VITE v5.4.x ready in 300 ms
➜ Local: http://localhost:5173/
```

### Open the dashboard

Visit **http://localhost:5173** in your browser.

---

## Using The System

### First time? Visit the Simulator first

The queue starts empty because the backend has no orders yet. Click **Simulator** in the top nav, then click any of the scenario cards to generate orders.

| Scenario | Expected Risk Score |
|---|---|
| Genuine customer | 5–25 (auto-approve) |
| RTO-prone | 30–50 (soft intervention) |
| Ambiguous | 40–70 (varies) |
| New user, high-value | 35–60 |
| Device farm ring | 70–95 (flagged) |
| Address ring | 75–95 (flagged) |

Generate 8–10 orders across different scenarios to populate the queue, then click **Queue** to see them.

### The reviewer workflow

1. **Queue page** shows all flagged orders, sorted by risk score (highest first)
2. Click any row to open the **Dossier** for that order
3. The dossier shows three evidence buckets:
   - **Who** — identity signals (account age, verification, name match)
   - **Where** — geographic signals (pincode tier, RTO rate, address ring)
   - **How** — behavioral/network signals (device ring, session speed, VPN, payment method)
4. Each signal shows its direction (↑ raises risk, ↓ lowers it), confidence tier, and SHAP impact value
5. The **Profile Facts** sidebar shows raw account context
6. Choose one of four actions:
   - **Approve** — trust the user, complete the order
   - **Approve · Prepaid only** — block CoD, require UPI/Card
   - **Request Verification** — trigger 4-hour SLA (state machine TBD)
   - **Reject & Block** — confirmed bad actor
7. Add reviewer notes (required when overriding the model)
8. Submit — the decision is logged to SQLite

The queue auto-refreshes every 10 seconds so new simulated orders appear without manual refresh.

---

## Architecture Reminder

The system is designed so that the simulator is a **drop-in replacement for a real e-commerce platform**. When you eventually integrate with a real checkout:

```
Real e-commerce checkout  →  POST /score  →  Risk decision returned
                                                       ↓
                                               (stored in SQLite)
                                                       ↓
                                          Reviewer Dashboard sees it
```

The only change required: the real checkout system calls `POST /score` instead of `POST /simulate/order`. Everything downstream — the dashboard, reviewer workflow, decision logging — works identically.

---

## API Reference

| Endpoint | Method | Purpose |
|---|---|---|
| `/score` | POST | Score a checkout payload (real integration point) |
| `/orders/queue?limit=N` | GET | Pending review orders, sorted by risk |
| `/orders/{id}` | GET | Full Detective Toolkit data for one order |
| `/orders/{id}/decision` | POST | Record reviewer action |
| `/stats` | GET | Dashboard summary |
| `/simulate/order?scenario=X` | POST | Mock checkout simulator |
| `/simulate/scenarios` | GET | List available scenarios |
| `/health` | GET | Health check |
| `/docs` | GET | Auto-generated OpenAPI docs (Swagger UI) |

You can explore the API interactively at **http://localhost:8000/docs**.

---

## What's Still Not Built (from the blueprint)

For full transparency on remaining work:

| Component | Status |
|---|---|
| Threshold simulator tool ("if I move θ from 40→35...") | Not built |
| 4-hour verification SLA state machine + auto-cancel | Schema exists, scheduler not built |
| 2% random audit slice sampling | Not built |
| Feedback loop retraining pipeline | Schema captures decisions, retrainer not built |
| Reviewer accuracy tracking | Captured in DB, no dashboard |

These are all **server-side additions** to the existing FastAPI — they don't require changes to the frontend. Tell me which to build next and I'll add them.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError` on backend startup | `pip install -r backend/requirements.txt` |
| `Cannot reach API` on the frontend | Check Terminal 1 is running and finished loading |
| Backend takes 60s to start | Normal — it's loading 600K+ lookup rows into memory |
| Queue empty even after running simulator | The simulator generates `auto_approve` orders sometimes; try `fraud_device_ring` |
| Frontend port 5173 in use | Change `port` in `vite.config.js` |
| Backend port 8000 in use | `python -m uvicorn main:app --port 8001` (then update `vite.config.js` proxy target) |

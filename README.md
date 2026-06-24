# The Risk Ledger

> An explainable risk-scoring engine for Indian e-commerce fraud and RTO (Return-To-Origin) detection. Built during an ML internship in 2026.

The system scores incoming orders on a 0–100 risk scale in real-time, routes them through tiered decision pathways (auto-approve, friction, manual review, auto-block), and surfaces SHAP-based explanations so reviewers understand *why* an order was flagged. A custom analytics dashboard lets the fraud ops team simulate threshold changes and see the business impact live.

---

## Highlights

- **End-to-end ML pipeline** — synthetic data generation → cleaning → feature engineering → XGBoost training → SHAP explainability → FastAPI inference
- **Production-realistic calibration** — model trained on 500K orders with 2.5% fraud / 13% RTO rates (matching real Indian e-commerce baselines)
- **Explainable decisions** — every flagged order shows its top SHAP reasons bucketed into *Who / Where / How* signals
- **Interactive threshold simulator** — adjust decision tier cutoffs in the dashboard and see net business impact (fraud leakage, conversion loss, false blocks) recompute live
- **Score-band based financial framework** — uses measured per-band bad-rates from test data instead of universal assumptions; correctly models that bad outcomes are fixed in data, the model only routes them
- **Fraud pattern detection** — high-risk orders auto-grouped into named patterns (Device Ring, Address Ring, Bot-like, RTO Habitual, Geographic Risk, etc.) for systemic investigation
- **Per-pincode risk view** — top risky pincodes from training data surface in the dashboard

---

## Tech Stack

| Layer | Tools |
|---|---|
| **ML / Data** | Python · pandas · NumPy · XGBoost · SHAP · scikit-learn |
| **Backend** | FastAPI · Uvicorn · SQLite |
| **Frontend** | React (Vite) · React Router |
| **Storage** | SQLite (orders, decisions, audit log) · CSV (lookup tables) |

---

## Architecture

```
                 ┌─────────────────────────────────────────────┐
                 │         Data Generation Pipeline             │
                 │  01_generate → 02_clean → 03_features →      │
                 │  04_train_model → save_model                 │
                 │  (500K synthetic orders, calibrated to       │
                 │   real Indian e-commerce baselines)          │
                 └─────────────────────┬───────────────────────┘
                                       │
                                       ▼
                            ┌─────────────────────┐
                            │  model_artifacts/    │
                            │  • model.json        │
                            │  • feature_columns   │
                            │  • lookup tables     │
                            └──────────┬──────────┘
                                       │
                                       ▼
            ┌────────────────────────────────────────────────┐
            │           FastAPI Backend (port 8000)           │
            │                                                  │
            │  POST /score    ── Score incoming order          │
            │  GET  /orders/  ── List / filter past orders     │
            │  POST /review   ── Record reviewer decision      │
            │  GET  /analytics ── Aggregate dashboard data     │
            │                                                  │
            │  Inference: load model + lookups once,           │
            │  serve scoring + SHAP explanations               │
            └─────────────────────┬───────────────────────────┘
                                  │
                                  ▼
            ┌────────────────────────────────────────────────┐
            │       React Dashboard (Vite, port 5173)         │
            │                                                  │
            │  • Review Queue  ── reviewer workbench           │
            │  • Order Detail  ── full SHAP breakdown          │
            │  • Audit Log     ── filterable order history     │
            │                     with pattern filtering       │
            │  • Analytics     ── threshold simulator,         │
            │                     financial impact,            │
            │                     fraud patterns,              │
            │                     risky pincodes               │
            │  • Simulator     ── generate test traffic        │
            └────────────────────────────────────────────────┘
```

---

## Demo

### Analytics Dashboard with Threshold Simulator

![Analytics Dashboard](docs/screenshots/analytics.png)

The Threshold Simulator lets the fraud ops team adjust decision tier cutoffs and instantly see how it impacts:
- Order distribution across the four tiers
- Expected fraud leakage and RTO leakage per tier
- False block costs (lost revenue + LTV)
- CoD conversion loss from friction
- Net business savings vs no-model baseline

### Fraud Pattern Detection

![Fraud Patterns](docs/screenshots/patterns.png)

High-risk orders (score ≥ 65) are automatically grouped into named fraud patterns based on their top SHAP reason. Each card links through to the Audit Log filtered to that pattern.

### Order Detail with SHAP Breakdown

![Order Detail](docs/screenshots/order_detail.png)

Every flagged order shows its risk score, decision tier, and an ordered list of SHAP reasons categorised into *Who*, *Where*, and *How* buckets.

---

## Project Structure

```
risk-engine/
├── data_pipeline/                  # Data generation + training
│   ├── 01_generate_dirty_data.py   # 500K synthetic orders w/ realistic noise
│   ├── 02_clean_data.py            # Cleaning + quality report
│   ├── 03_feature_engineering.py   # 55 features incl. graph signals
│   └── 04_train_model.py           # XGBoost + SHAP
│
├── backend/                        # FastAPI inference server
│   ├── main.py                     # API routes
│   ├── inference.py                # Model loading + scoring
│   ├── cleaning.py                 # Per-request data cleaning
│   ├── features.py                 # Per-request feature building
│   ├── database.py                 # SQLite layer + fraud-pattern logic
│   ├── schemas.py                  # Pydantic request/response models
│   └── requirements.txt
│
├── frontend/                       # React (Vite) dashboard
│   └── src/
│       ├── api.js
│       ├── App.jsx
│       └── pages/
│           ├── ReviewQueue.jsx
│           ├── OrderDetail.jsx
│           ├── AllOrders.jsx
│           ├── Analytics.jsx       # Threshold simulator + financial impact
│           └── Simulator.jsx
│
├── save_model.py                   # Persist trained model + lookups
├── seed_orders.py                  # Generate realistic test traffic
└── .gitignore
```

> Note: `raw_data/`, `clean_data/`, `model_artifacts/`, and `risk_engine.db` are gitignored. They're regenerated locally by running the pipeline (see Setup below).

---

## Setup

### Prerequisites
- Python 3.10+
- Node.js 18+
- ~2 GB free disk (for generated data and model artifacts)

### 1. Clone & install backend

```bash
git clone git@github.com:archittrehan/risk-engine.git
cd risk-engine

python3 -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt
```

### 2. Generate data and train model

The pipeline regenerates all data and artifacts from scratch (~15 minutes total):

```bash
python data_pipeline/01_generate_dirty_data.py
python data_pipeline/02_clean_data.py
python data_pipeline/03_feature_engineering.py
python data_pipeline/04_train_model.py
python save_model.py
```

### 3. Start the backend

```bash
cd backend
python -m uvicorn main:app --reload --port 8000
```

Wait for `Application startup complete`.

### 4. Install and start the frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

### 5. (Optional) Seed test orders

In a third terminal:

```bash
python seed_orders.py 1000
```

Generates 1,000 realistic orders across different risk archetypes so the dashboard has data to show.

---

## Methodology Notes

A few non-obvious design decisions worth calling out:

**Calibrated data over high-AUC data.** An earlier version of the model trained on data with 7.7% fraud and achieved AUC 0.80, but that fraud rate was unrealistic. The current model trains on calibrated 2.5% fraud / 13% RTO and achieves AUC 0.66 — lower headline number, but a much more honest reflection of production performance. Industry-realistic fraud detection on calibrated data typically lands in the 0.70–0.75 AUC range; the model's 82% precision in the Auto-Block tier (S ≥ 85) is where the real business value lives.

**Score-band based financial modelling.** Early dashboard versions used universal baseline rates (e.g. 2.5% fraud across all tiers) combined with per-tier assumed rates (0.3% in Auto-Approve, etc.). This produced misleading savings claims at extreme thresholds — setting "everything auto-approve" would falsely show ₹1.2L in savings. The current framework uses **measured per-score-band bad rates** from the test set, so the math correctly reflects that bad outcomes are fixed in data and the model only routes them. Setting "everything auto-approve" now correctly shows ₹0 savings.

**Honest accounting of conversion loss.** CoD-to-prepaid pushes in the Soft Intervention tier cause ~25% customer drop-off in Indian e-commerce. Each lost customer means both immediate order revenue and lost LTV (~₹8,000 estimated). The dashboard counts both, which revealed that the Soft Intervention tier in its current form is often net-negative for the business — a finding that would have been invisible under naive "leakage prevented" accounting.

**False block cost includes current order + LTV.** When the model blocks a real customer (15% of Auto-Block tier orders are false positives), the cost isn't just the lost LTV — the current order revenue is also gone. The dashboard counts both consistently.

---

## Notes

Built as part of an ML internship in 2026 in the Indian D2C nutrition / e-commerce space. The fraud and RTO baselines are calibrated to that context; the synthetic data and methodology generalise to comparable categories.

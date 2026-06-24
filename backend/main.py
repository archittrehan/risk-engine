"""
FastAPI service — main entry point.

Endpoints:
  POST /score                       Score a checkout payload (the e-commerce integration point)
  GET  /orders/queue                Reviewer queue
  GET  /orders/{id}                 Order detail (Detective Toolkit data)
  POST /orders/{id}/decision        Record reviewer decision
  GET  /stats                       Dashboard stats
  POST /simulate/order              Mock checkout simulator
  GET  /health                      Health check

Run with: uvicorn main:app --reload --port 8000
"""
import uuid
import random
from datetime import datetime, timedelta
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from schemas import (
    CheckoutPayload, ScoreResponse, ReasonItem,
    ReviewerDecision, DecisionResponse,
    QueueOrder, OrderDetail, StatsResponse
)
from inference import get_engine
from database import (
    init_db, save_order, get_queue, get_order,
    record_decision, get_stats, get_all_orders, get_analytics, get_raw_orders, get_pincode_risk, get_fraud_patterns
)

app = FastAPI(
    title="Risk Scoring Engine API",
    description="Production API for the Explainable Risk-Scoring Engine",
    version="1.0.0"
)

# CORS — allow the React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # In production, restrict to your domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    init_db()
    # Trigger engine load now so first request is fast
    get_engine()


@app.get("/health")
def health():
    return {"status": "ok", "service": "risk-scoring-engine"}


# =============================================================================
# CORE SCORING ENDPOINT — this is what a real e-commerce checkout would call
# =============================================================================
@app.post("/score", response_model=ScoreResponse)
def score_checkout(payload: CheckoutPayload):
    """Score a checkout payload and return the risk decision + reasons."""
    engine = get_engine()
    payload_dict = payload.model_dump()

    # Generate an order ID
    order_id = f"ORD{datetime.utcnow().strftime('%Y%m%d%H%M%S')}{uuid.uuid4().hex[:6].upper()}"

    # Score
    result = engine.score(payload_dict)

    # Persist
    save_order(order_id, payload.account_id, payload_dict, result)

    return ScoreResponse(
        order_id=order_id,
        risk_score=result['risk_score'],
        decision=result['decision'],
        cod_allowed=result['cod_allowed'],
        cod_limit_inr=result['cod_limit_inr'],
        reasons=[ReasonItem(**r) for r in result['reasons']],
        requires_review=result['requires_review']
    )


# =============================================================================
# REVIEWER ENDPOINTS
# =============================================================================
@app.get("/orders/queue", response_model=list[QueueOrder])
def list_queue(limit: int = 100):
    """List pending orders for review, highest risk first."""
    rows = get_queue(limit=limit)
    return [QueueOrder(**r) for r in rows]
@app.get("/audit/orders")
def list_all_orders(
    decision: Optional[str] = None,
    status: Optional[str] = None,
    pattern: Optional[str] = None,
    min_score: Optional[float] = None,
    max_score: Optional[float] = None,
    limit: int = 200
):
    """All orders with optional filters. Used by the audit log view."""
    return get_all_orders(
        decision_filter=decision,
        status_filter=status,
        pattern_filter=pattern,
        min_score=min_score,
        max_score=max_score,
        limit=limit
    )

@app.get("/orders/raw")
def orders_raw():
    """Raw order data for client-side threshold simulation."""
    return get_raw_orders()


@app.get("/orders/{order_id}", response_model=OrderDetail)
def get_order_detail(order_id: str):
    """Full Detective Toolkit data for one order."""
    order = get_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Split reasons into Who/Where/How buckets
    who_signals = [r for r in order['reasons'] if r['bucket'] == 'who']
    where_signals = [r for r in order['reasons'] if r['bucket'] == 'where']
    how_signals = [r for r in order['reasons'] if r['bucket'] == 'how']

    ctx = order['context']
    return OrderDetail(
        order_id=order['order_id'],
        account_id=order['account_id'],
        risk_score=order['risk_score'],
        decision=order['decision'],
        status=order['status'],
        order_value_inr=order['order_value_inr'],
        payment_method=order['payment_method'],
        created_at=datetime.fromisoformat(order['created_at']),
        who_signals=[ReasonItem(**r) for r in who_signals],
        where_signals=[ReasonItem(**r) for r in where_signals],
        how_signals=[ReasonItem(**r) for r in how_signals],
        account_age_days=ctx.get('account_age_days', 0),
        email_verified=order['payload'].get('email_verified', False),
        phone_verified=order['payload'].get('phone_verified', False),
        prior_orders=ctx.get('prior_orders', 0),
        prior_rto_rate=ctx.get('prior_rto_rate', 0.0),
        device_unique_accounts=ctx.get('device_unique_accounts', 1),
        address_unique_accounts=ctx.get('address_unique_accounts', 1),
        pincode=ctx.get('pincode'),
        pincode_rto_rate=ctx.get('pincode_rto_rate'),
        cod_allowed=order['cod_allowed'],
        cod_limit_inr=order['cod_limit_inr'],
    )


@app.post("/orders/{order_id}/decision", response_model=DecisionResponse)
def submit_decision(order_id: str, decision: ReviewerDecision):
    """Record a reviewer's decision on a flagged order."""
    if decision.order_id != order_id:
        raise HTTPException(status_code=400, detail="Order ID mismatch")

    success = record_decision(order_id, decision.reviewer_id, decision.action, decision.notes)
    if not success:
        raise HTTPException(status_code=404, detail="Order not found")

    return DecisionResponse(
        success=True,
        order_id=order_id,
        new_status=decision.action,
        message=f"Decision '{decision.action}' recorded for {order_id}"
    )


@app.get("/stats", response_model=StatsResponse)
def stats():
    return StatsResponse(**get_stats())

@app.get("/analytics")
def analytics():
    """Decision distribution analytics."""
    return get_analytics()

@app.get("/analytics/patterns")
def analytics_patterns():
    """Group high-risk orders by detected fraud pattern."""
    return get_fraud_patterns()

@app.get("/analytics/pincodes")
def analytics_pincodes(limit: int = 20):
    """Top risky pincodes by training-data fraud rate."""
    return get_pincode_risk(limit)


# =============================================================================
# MOCK CHECKOUT SIMULATOR — generates one realistic order on demand
# =============================================================================
SCENARIOS = ['genuine', 'rto_prone', 'fraud_device_ring', 'fraud_address_ring',
             'ambiguous', 'new_user_high_value']


@app.post("/simulate/order", response_model=ScoreResponse)
def simulate_order(scenario: Optional[str] = None):
    """Generate a synthetic checkout request matching a scenario and score it.
    Available scenarios: genuine, rto_prone, fraud_device_ring, fraud_address_ring,
    ambiguous, new_user_high_value. Random if not specified."""

    scenario = scenario or random.choice(SCENARIOS)
    payload = _generate_synthetic_payload(scenario)

    # Route through real scoring endpoint
    return score_checkout(CheckoutPayload(**payload))

def _pick_account_with_history(prefer_rto: bool = False):
    """Pick a real account_id from the user history lookup so the order
    inherits actual prior history. Returns (account_id, signup_date_iso) or (None, None)."""
    engine = get_engine()
    user_lookup = engine.user_lookup
    if not user_lookup:
        return None, None

    # Candidates: accounts with at least 2 prior orders so history is meaningful
    if prefer_rto:
        # Accounts that have actually had RTOs — good for the rto_prone scenario
        candidates = [aid for aid, info in user_lookup.items()
                      if info['total_orders'] >= 2 and info['rto_rate'] > 0.2]
    else:
        candidates = [aid for aid, info in user_lookup.items()
                      if info['total_orders'] >= 2]

    if not candidates:
        return None, None

    account_id = random.choice(candidates)
    # Give it a believable older signup date so account_age reflects a real customer
    signup = (datetime.utcnow() - timedelta(days=random.randint(120, 700))).isoformat()
    return account_id, signup

def _pick_real_pincode(max_tier: int = 4):
    """Pick a real pincode from the lookup so tier and RTO rate resolve correctly.
    max_tier=4 = full realistic distribution (genuine customers live everywhere,
    including remote Tier 3/4 areas)."""
    engine = get_engine()
    if not engine.pincode_lookup:
        return None
    candidates = [pc for pc, info in engine.pincode_lookup.items()
                  if info['tier'] <= max_tier]
    if not candidates:
        candidates = list(engine.pincode_lookup.keys())
    return random.choice(candidates)

def _generate_synthetic_payload(scenario: str) -> dict:
    """Generate a checkout payload matching a given scenario archetype."""
    MALE_FIRST = ['Rahul', 'Amit', 'Vikram', 'Rohan', 'Arjun', 'Karan', 'Manish']
    FEMALE_FIRST = ['Priya', 'Sneha', 'Anjali', 'Pooja', 'Neha', 'Divya']
    LAST = ['Sharma', 'Verma', 'Gupta', 'Singh', 'Kumar', 'Patel', 'Reddy']

    gender = random.choice(['M', 'F'])
    fn = random.choice(MALE_FIRST if gender == 'M' else FEMALE_FIRST)
    ln = random.choice(LAST)

    # Defaults
    p = {
        'account_id': f"U{random.randint(900000, 999999)}",
        'first_name': fn,
        'last_name': ln,
        'email': f"{fn.lower()}.{ln.lower()}@gmail.com",
        'phone': f"{random.choice([6,7,8,9])}{random.randint(100000000, 999999999)}",
        'signup_date': (datetime.utcnow() - timedelta(days=random.randint(30, 700))).isoformat(),
        'email_verified': True,
        'phone_verified': True,
        'device_id': ''.join(random.choices('0123456789ABCDEF', k=16)),
        'address_id': f"A{random.randint(100000, 999999)}",
        'pincode': _pick_real_pincode() or f"{random.choice([11,40,20,30,50,75])}{random.randint(1000,9999)}",
        'payment_method': 'UPI',
        'order_value_inr': round(random.uniform(500, 8000), 0),
        'session_duration_sec': random.randint(60, 300),
        'vpn_detected': False,
        'name_on_payment': f"{fn} {ln}",
        'os': random.choice(['Android 13', 'Android 14', 'iOS 17']),
        'fingerprint_confidence': 'high'
    }

    # Scenario overrides — use known device/address IDs that exist in lookups
    # to actually trigger the graph features
    if scenario == 'fraud_device_ring':
        engine = get_engine()
        # Pick a device known to have many accounts
        ring_devices = [did for did, info in engine.device_lookup.items()
                       if info['unique_accounts'] >= 8]
        if ring_devices:
            p['device_id'] = random.choice(ring_devices)
        p['signup_date'] = (datetime.utcnow() - timedelta(days=random.randint(0, 5))).isoformat()
        p['email_verified'] = False
        p['phone_verified'] = False
        p['payment_method'] = 'COD'
        p['order_value_inr'] = round(random.uniform(5000, 25000), 0)
        p['session_duration_sec'] = random.randint(5, 25)
        p['vpn_detected'] = True

    elif scenario == 'fraud_address_ring':
        engine = get_engine()
        ring_addrs = [aid for aid, info in engine.address_lookup.items()
                     if info['unique_accounts'] >= 8]
        if ring_addrs:
            p['address_id'] = random.choice(ring_addrs)
        p['signup_date'] = (datetime.utcnow() - timedelta(days=random.randint(0, 10))).isoformat()
        p['email_verified'] = False
        p['payment_method'] = 'COD'
        p['order_value_inr'] = round(random.uniform(3000, 20000), 0)
        # Mismatched payment name (common in fraud)
        p['name_on_payment'] = f"{random.choice(MALE_FIRST + FEMALE_FIRST)} {random.choice(LAST)}"

    elif scenario == 'rto_prone':
        # Tier 3/4 pincode with high RTO history
        engine = get_engine()
        high_rto_pcs = [pc for pc, info in engine.pincode_lookup.items()
                       if info['rolling_30d_rto_rate'] > 0.25]
        if high_rto_pcs:
            p['pincode'] = random.choice(high_rto_pcs)
        p['payment_method'] = 'COD'
        p['order_value_inr'] = round(random.uniform(800, 3500), 0)
        # Pull a real account that actually has RTO history
        acct, signup = _pick_account_with_history(prefer_rto=True)
        if acct:
            p['account_id'] = acct
            p['signup_date'] = signup

    elif scenario == 'new_user_high_value':
        p['signup_date'] = (datetime.utcnow() - timedelta(days=random.randint(0, 3))).isoformat()
        p['email_verified'] = False
        p['order_value_inr'] = round(random.uniform(15000, 45000), 0)
        p['payment_method'] = 'COD'

    elif scenario == 'ambiguous':
        # New-ish account, high value, but verified
        p['signup_date'] = (datetime.utcnow() - timedelta(days=random.randint(2, 20))).isoformat()
        p['order_value_inr'] = round(random.uniform(8000, 18000), 0)
        # Slight name mismatch (family member ordering)
        p['name_on_payment'] = f"{random.choice(MALE_FIRST + FEMALE_FIRST)} {ln}"

    # For genuine customers, 60% of the time reuse a real account with history
    if scenario == 'genuine' and random.random() < 0.6:
        acct, signup = _pick_account_with_history(prefer_rto=False)
        if acct:
            p['account_id'] = acct
            p['signup_date'] = signup

    return p


@app.get("/simulate/scenarios")
def list_scenarios():
    """List available simulator scenarios."""
    return {
        'scenarios': [
            {'id': 'genuine', 'name': 'Genuine customer', 'description': 'Normal verified customer, typical order'},
            {'id': 'rto_prone', 'name': 'RTO-prone customer', 'description': 'Legitimate user in high-RTO pincode'},
            {'id': 'fraud_device_ring', 'name': 'Device farm ring', 'description': 'Account from a device shared by many'},
            {'id': 'fraud_address_ring', 'name': 'Address ring', 'description': 'Order to an address with many accounts'},
            {'id': 'ambiguous', 'name': 'Ambiguous case', 'description': 'Looks risky but could be legit (family gifting etc.)'},
            {'id': 'new_user_high_value', 'name': 'New user, high-value COD', 'description': 'Fresh account, large CoD order'},
        ]
    }

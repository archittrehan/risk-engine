"""
SQLite-backed order store.
Persists every scored order, reviewer decisions, and audit logs.
"""
import sqlite3
import json
from datetime import datetime
from typing import Optional, List, Dict
from contextlib import contextmanager
import os
import re

# ============================================================
# FRAUD PATTERN DETECTION (shared logic)
# ============================================================
FRAUD_PATTERNS = {
    'device_ring':     {'label': 'Device Ring',       'desc': 'Same device used by multiple accounts',         'severity': 'high'},
    'address_ring':    {'label': 'Address Ring',      'desc': 'Same address used by multiple accounts',        'severity': 'high'},
    'bot_behavior':    {'label': 'Bot-like Behavior', 'desc': 'Suspiciously fast session (<30s)',              'severity': 'medium'},
    'rto_habitual':    {'label': 'RTO Habitual',      'desc': 'Customer has high prior RTO rate',              'severity': 'medium'},
    'geographic_risk': {'label': 'Geographic Risk',   'desc': 'Order from high-risk pincode tier',             'severity': 'low_med'},
    'multi_factor':    {'label': 'Multi-Factor Risk', 'desc': 'Multiple risk signals without single dominant', 'severity': 'low_med'},
    'other':           {'label': 'Other',             'desc': 'Pattern unclassified',                          'severity': 'low'},
}


def detect_pattern(reasons_json_str: str) -> str:
    """Detect fraud pattern from order's reasons JSON. Returns pattern key."""
    if not reasons_json_str:
        return 'other'
    
    try:
        reasons = json.loads(reasons_json_str)
    except Exception:
        return 'other'
    
    if not reasons:
        return 'other'
    
    up_reasons = [x for x in reasons if x.get('direction') == 'up']
    if not up_reasons:
        return 'other'
    
    top = up_reasons[0]
    top_text = top.get('text', '').lower()
    
    # Pattern 1: Device Ring
    m = re.search(r'device shared across (\d+) accounts', top_text)
    if m and int(m.group(1)) >= 4:
        return 'device_ring'
    
    # Pattern 2: Address Ring
    m = re.search(r'address shared across (\d+) accounts', top_text)
    if m and int(m.group(1)) >= 5:
        return 'address_ring'
    
    # Pattern 3: Bot-like (check top 3 reasons)
    for reason in up_reasons[:3]:
        text = reason.get('text', '').lower()
        m = re.search(r'session duration (\d+)s', text)
        if m and int(m.group(1)) < 30:
            return 'bot_behavior'
    
    # Pattern 4: RTO Habitual (check top 3 reasons)
    for reason in up_reasons[:3]:
        text = reason.get('text', '').lower()
        m = re.search(r'rto rate:? (\d+)%', text)
        if m and int(m.group(1)) >= 50:
            return 'rto_habitual'
    
    # Pattern 5: Geographic Risk
    if 'tier 4' in top_text or 'tier 3' in top_text:
        return 'geographic_risk'
    
    # Pattern 6: Multi-Factor
    if len(up_reasons) >= 3:
        top_impact = abs(up_reasons[0].get('impact', 0))
        second_impact = abs(up_reasons[1].get('impact', 0))
        if second_impact > 0 and top_impact < 2 * second_impact:
            return 'multi_factor'
    
    return 'other'
_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(_BACKEND_DIR)
DB_PATH = os.environ.get("DB_PATH", os.path.join(PROJECT_ROOT, "risk_engine.db"))

def init_db():
    """Create tables if they don't exist."""
    with get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                payment_method TEXT NOT NULL,
                order_value_inr REAL NOT NULL,
                risk_score REAL NOT NULL,
                decision TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                cod_allowed INTEGER NOT NULL,
                cod_limit_inr REAL NOT NULL,
                payload_json TEXT NOT NULL,
                reasons_json TEXT NOT NULL,
                context_json TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
            CREATE INDEX IF NOT EXISTS idx_orders_created ON orders(created_at);

            CREATE TABLE IF NOT EXISTS reviewer_decisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL,
                reviewer_id TEXT NOT NULL,
                action TEXT NOT NULL,
                notes TEXT,
                decided_at TEXT NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders (order_id)
            );

            CREATE INDEX IF NOT EXISTS idx_decisions_order ON reviewer_decisions(order_id);
        """)


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def save_order(order_id: str, account_id: str, payload: dict, score_result: dict) -> None:
    """Persist a newly scored order."""
    status_map = {
        'auto_approve': 'approved',
        'soft_intervention': 'approved_with_intervention',
        'manual_review': 'pending',
        'auto_block': 'blocked',
    }
    status = status_map.get(score_result['decision'], 'pending')

    with get_conn() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO orders
            (order_id, account_id, created_at, payment_method, order_value_inr,
             risk_score, decision, status, cod_allowed, cod_limit_inr,
             payload_json, reasons_json, context_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            order_id,
            account_id,
            datetime.utcnow().isoformat(),
            payload['payment_method'],
            payload['order_value_inr'],
            score_result['risk_score'],
            score_result['decision'],
            status,
            int(score_result['cod_allowed']),
            score_result['cod_limit_inr'],
            json.dumps(payload, default=str),
            json.dumps(score_result['reasons']),
            json.dumps(score_result['context'])
        ))


def get_queue(limit: int = 100) -> List[Dict]:
    """List of pending review orders, highest risk first."""
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT order_id, account_id, created_at, payment_method, order_value_inr,
                   risk_score, decision, status, reasons_json
            FROM orders
            WHERE status = 'pending'
            ORDER BY risk_score DESC, created_at DESC
            LIMIT ?
        """, (limit,)).fetchall()

    out = []
    for r in rows:
        reasons = json.loads(r['reasons_json'])
        top_reason = reasons[0]['text'] if reasons else 'No reasons available'
        out.append({
            'order_id': r['order_id'],
            'account_id': r['account_id'],
            'risk_score': r['risk_score'],
            'order_value_inr': r['order_value_inr'],
            'payment_method': r['payment_method'],
            'created_at': r['created_at'],
            'status': r['status'],
            'top_reason': top_reason,
        })
    return out


def get_all_orders(
    decision_filter: Optional[str] = None,
    status_filter: Optional[str] = None,
    pattern_filter: Optional[str] = None,
    min_score: Optional[float] = None,
    max_score: Optional[float] = None,
    limit: int = 200
) -> List[Dict]:
    """List all orders with optional filters, newest first."""
    query = """
        SELECT order_id, account_id, created_at, payment_method, order_value_inr,
               risk_score, decision, status, reasons_json
        FROM orders
        WHERE 1=1
    """
    params = []

    if decision_filter and decision_filter != 'all':
        query += " AND decision = ?"
        params.append(decision_filter)

    if status_filter and status_filter != 'all':
        query += " AND status = ?"
        params.append(status_filter)

    if min_score is not None:
        query += " AND risk_score >= ?"
        params.append(min_score)

    if max_score is not None:
        query += " AND risk_score <= ?"
        params.append(max_score)

    # Pattern filter requires post-query filtering (computed from reasons_json)
    # So we get more rows then filter, hence boost limit if pattern is active
    effective_limit = limit * 5 if (pattern_filter and pattern_filter != 'all') else limit
    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(effective_limit)

    with get_conn() as conn:
        rows = conn.execute(query, params).fetchall()

    out = []
    for r in rows:
        pattern = detect_pattern(r['reasons_json'])
        
        # Apply pattern filter
        if pattern_filter and pattern_filter != 'all' and pattern != pattern_filter:
            continue
        
        reasons = json.loads(r['reasons_json']) if r['reasons_json'] else []
        top_reason = reasons[0]['text'] if reasons else 'No reasons available'
        out.append({
            'order_id': r['order_id'],
            'account_id': r['account_id'],
            'risk_score': r['risk_score'],
            'order_value_inr': r['order_value_inr'],
            'payment_method': r['payment_method'],
            'created_at': r['created_at'],
            'status': r['status'],
            'decision': r['decision'],
            'top_reason': top_reason,
            'pattern': pattern,
        })
        
        # Respect requested limit
        if len(out) >= limit:
            break
    
    return out



def get_order(order_id: str) -> Optional[Dict]:
    """Full detail for one order."""
    with get_conn() as conn:
        row = conn.execute("""
            SELECT * FROM orders WHERE order_id = ?
        """, (order_id,)).fetchone()
    if not row:
        return None
    return {
        'order_id': row['order_id'],
        'account_id': row['account_id'],
        'created_at': row['created_at'],
        'payment_method': row['payment_method'],
        'order_value_inr': row['order_value_inr'],
        'risk_score': row['risk_score'],
        'decision': row['decision'],
        'status': row['status'],
        'cod_allowed': bool(row['cod_allowed']),
        'cod_limit_inr': row['cod_limit_inr'],
        'payload': json.loads(row['payload_json']),
        'reasons': json.loads(row['reasons_json']),
        'context': json.loads(row['context_json']),
    }


def record_decision(order_id: str, reviewer_id: str, action: str, notes: Optional[str]) -> bool:
    """Record reviewer decision and update order status."""
    status_map = {
        'approve': 'approved',
        'approve_prepaid': 'approved_prepaid_only',
        'request_verification': 'awaiting_verification',
        'reject': 'rejected',
    }
    new_status = status_map.get(action)
    if not new_status:
        return False

    with get_conn() as conn:
        # Check order exists
        exists = conn.execute("SELECT 1 FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        if not exists:
            return False
        conn.execute("""
            INSERT INTO reviewer_decisions (order_id, reviewer_id, action, notes, decided_at)
            VALUES (?, ?, ?, ?, ?)
        """, (order_id, reviewer_id, action, notes, datetime.utcnow().isoformat()))
        conn.execute("UPDATE orders SET status = ? WHERE order_id = ?", (new_status, order_id))
    return True


def get_stats() -> Dict:
    """Dashboard stats."""
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) as c FROM orders").fetchone()['c']
        auto_approved = conn.execute(
            "SELECT COUNT(*) as c FROM orders WHERE decision = 'auto_approve'"
        ).fetchone()['c']
        flagged = conn.execute(
            "SELECT COUNT(*) as c FROM orders WHERE decision IN ('manual_review', 'auto_block')"
        ).fetchone()['c']
        pending = conn.execute(
            "SELECT COUNT(*) as c FROM orders WHERE status = 'pending'"
        ).fetchone()['c']
        avg = conn.execute("SELECT AVG(risk_score) as a FROM orders").fetchone()['a'] or 0

        action_rows = conn.execute("""
            SELECT action, COUNT(*) as c FROM reviewer_decisions GROUP BY action
        """).fetchall()
        decisions = {r['action']: r['c'] for r in action_rows}

    return {
        'total_orders_today': total,
        'auto_approved': auto_approved,
        'flagged_for_review': flagged,
        'pending_review': pending,
        'avg_risk_score': round(avg, 2),
        'decisions_today': decisions,
    }



# ============================================================
# COST ASSUMPTIONS — tune these as business needs change
# ============================================================
COST_PER_RTO = 400              # ₹ per RTO order (whey protein logistics)
COST_FALSE_BLOCK = 8000        # ₹ lost LTV when a genuine customer is blocked
COST_MANUAL_REVIEW = 13         # ₹ per order reviewed (loaded cost)
# Fraud cost = actual order value (computed per order)

# Per-tier bad-outcome rates (estimated assumptions — tune as real data arrives)
TIER_RATES = {
    'auto_approve': {
        'fraud_rate': 0.003,    # 0.3% — slipped past the model
        'rto_rate':   0.06,     # 6% — low-risk pincode mostly
    },
    'soft_intervention': {
        'fraud_rate': 0.01,     # 1% — friction reduces fraud
        'rto_rate':   0.12,     # 12% — mid-tier customers
    },
    'manual_review': {
        # Reviewer-approved orders still have some leakage
        'fraud_rate': 0.03,     # 3% in reviewer-approved orders
        'rto_rate':   0.18,     # 18% in reviewer-approved orders
    },
    'auto_block': {
        'false_block_rate': 0.15,  # 15% are wrongly blocked good customers
    },
}

# Baseline rates (what would happen with no model at all)
BASELINE_FRAUD_RATE = 0.025     # 2.5% of orders are fraud in real Indian e-commerce
BASELINE_RTO_RATE = 0.15        # 15% RTO baseline


def get_analytics() -> Dict:
    """Decision distribution + honest financial cost accounting.

    No 'savings' inflated by counting fraud caught as money saved.
    Only tracks model's actual costs vs no-model baseline cost.
    """
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) as c FROM orders").fetchone()['c']

        # Decision tier distribution
        tier_rows = conn.execute("""
            SELECT decision, COUNT(*) as c, AVG(order_value_inr) as avg_value,
                   SUM(order_value_inr) as total_value
            FROM orders GROUP BY decision
        """).fetchall()
        tiers = {
            r['decision']: {
                'count': r['c'],
                'avg_value': round(r['avg_value'] or 0, 0),
                'total_value': round(r['total_value'] or 0, 0),
            } for r in tier_rows
        }

        # Score histogram — 10 buckets of 10 points each
        hist_rows = conn.execute("""
            SELECT CAST(risk_score / 10 AS INT) as bucket, COUNT(*) as c
            FROM orders GROUP BY bucket ORDER BY bucket
        """).fetchall()
        histogram = {int(r['bucket']) * 10: r['c'] for r in hist_rows}
        full_histogram = []
        for b in range(0, 100, 10):
            full_histogram.append({
                'range': f"{b}-{b+9}",
                'bucket': b,
                'count': histogram.get(b, 0)
            })

        # Payment method split
        pay_rows = conn.execute("""
            SELECT payment_method, COUNT(*) as c FROM orders GROUP BY payment_method
        """).fetchall()
        payment_split = {r['payment_method']: r['c'] for r in pay_rows}

        avg_score = conn.execute("SELECT AVG(risk_score) as a FROM orders").fetchone()['a'] or 0

        # ============================================================
        # FINANCIAL IMPACT — honest cost-only accounting
        # ============================================================
        financial = {}

        for tier_name in ['auto_approve', 'soft_intervention', 'manual_review', 'auto_block']:
            tier = tiers.get(tier_name, {'count': 0, 'avg_value': 0, 'total_value': 0})
            count = tier['count']
            avg_val = tier['avg_value']

            if count == 0:
                financial[tier_name] = {
                    'fraud_cost': 0, 'rto_cost': 0,
                    'false_block_cost': 0, 'review_cost': 0,
                    'total_cost': 0
                }
                continue

            if tier_name == 'auto_block':
                # Only cost from this tier is false blocks (lost LTV)
                false_blocks = count * TIER_RATES['auto_block']['false_block_rate']
                false_block_cost = round(false_blocks * COST_FALSE_BLOCK, 0)
                financial[tier_name] = {
                    'fraud_cost': 0,
                    'rto_cost': 0,
                    'false_block_cost': false_block_cost,
                    'review_cost': 0,
                    'total_cost': false_block_cost,
                    'false_blocks_count': round(false_blocks, 1),
                }

            elif tier_name == 'manual_review':
                # Reviewer time cost + leakage from approved orders
                rates = TIER_RATES['manual_review']
                review_cost = round(count * COST_MANUAL_REVIEW, 0)
                leaked_fraud = count * rates['fraud_rate']
                leaked_rto = count * rates['rto_rate']
                fraud_cost = round(leaked_fraud * avg_val, 0)
                rto_cost = round(leaked_rto * COST_PER_RTO, 0)
                financial[tier_name] = {
                    'fraud_cost': fraud_cost,
                    'rto_cost': rto_cost,
                    'false_block_cost': 0,
                    'review_cost': review_cost,
                    'total_cost': fraud_cost + rto_cost + review_cost,
                    'leaked_fraud': round(leaked_fraud, 1),
                    'leaked_rto': round(leaked_rto, 1),
                }

            else:
                # auto_approve and soft_intervention: pure leakage tiers
                rates = TIER_RATES[tier_name]
                leaked_fraud = count * rates['fraud_rate']
                leaked_rto = count * rates['rto_rate']
                fraud_cost = round(leaked_fraud * avg_val, 0)
                rto_cost = round(leaked_rto * COST_PER_RTO, 0)
                financial[tier_name] = {
                    'fraud_cost': fraud_cost,
                    'rto_cost': rto_cost,
                    'false_block_cost': 0,
                    'review_cost': 0,
                    'total_cost': fraud_cost + rto_cost,
                    'leaked_fraud': round(leaked_fraud, 1),
                    'leaked_rto': round(leaked_rto, 1),
                }

        # Model total cost = sum of all tier costs
        model_total_cost = sum(f['total_cost'] for f in financial.values())
        model_total_fraud = sum(f['fraud_cost'] for f in financial.values())
        model_total_rto = sum(f['rto_cost'] for f in financial.values())
        model_total_false_blocks = sum(f['false_block_cost'] for f in financial.values())
        model_total_review = sum(f['review_cost'] for f in financial.values())

        # Baseline: what if no model? All orders go through, base rates apply.
        baseline_total_value = sum(t['total_value'] for t in tiers.values())
        baseline_fraud_cost = round(BASELINE_FRAUD_RATE * baseline_total_value, 0)
        baseline_rto_cost = round(BASELINE_RTO_RATE * total * COST_PER_RTO, 0)
        baseline_total_cost = baseline_fraud_cost + baseline_rto_cost

        # Net business improvement = baseline_cost - model_cost
        # (Positive = model saves money. Negative = model costs more than no action.)
        business_savings = baseline_total_cost - model_total_cost

    return {
        'total_orders': total,
        'tiers': tiers,
        'histogram': full_histogram,
        'payment_split': payment_split,
        'avg_score': round(avg_score, 1),
        'financial': financial,
        'summary': {
            'baseline_cost': round(baseline_total_cost, 0),
            'baseline_fraud': baseline_fraud_cost,
            'baseline_rto': baseline_rto_cost,
            'model_cost': round(model_total_cost, 0),
            'model_fraud_leak': round(model_total_fraud, 0),
            'model_rto_leak': round(model_total_rto, 0),
            'model_false_blocks': round(model_total_false_blocks, 0),
            'model_review_cost': round(model_total_review, 0),
            'business_savings': round(business_savings, 0),
        },
        'cost_assumptions': {
            'rto_cost': COST_PER_RTO,
            'false_block_cost': COST_FALSE_BLOCK,
            'review_cost': COST_MANUAL_REVIEW,
            'baseline_fraud_rate': BASELINE_FRAUD_RATE,
            'baseline_rto_rate': BASELINE_RTO_RATE,
        },
    }





def get_raw_orders() -> List[Dict]:
    """Return raw order data for client-side threshold simulation.
    Each order's score is fixed; only the tier assignment can be recomputed
    client-side using different threshold cutoffs.
    """
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT 
                order_id,
                risk_score,
                payment_method,
                order_value_inr
            FROM orders
            ORDER BY risk_score DESC
        """).fetchall()
        return [dict(r) for r in rows]
def get_pincode_risk(limit: int = 20) -> List[Dict]:
    """Top risky pincodes by training-data fraud rate."""
    import csv
    import os
    
    artifacts_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'model_artifacts')
    lookup_path = os.path.join(artifacts_dir, 'pincode_lookup.csv')
    
    pincodes = []
    with open(lookup_path) as f:
        reader = csv.DictReader(f)
        for row in reader:
            pincodes.append({
                'pincode': row['pincode'],
                'tier': int(row['tier']),
                'fraud_rate': float(row['rolling_30d_fraud_rate']),
                'rto_rate': float(row['rolling_30d_rto_rate']),
                'volume_30d': int(row['order_volume_30d']),
            })
    
    # Sort by fraud rate descending, take top N
    pincodes.sort(key=lambda x: x['fraud_rate'], reverse=True)
    return pincodes[:limit]
def get_fraud_patterns() -> Dict:
    """Group high-risk orders (S>=65) by detected fraud pattern."""
    patterns_collected = {k: {'orders': [], **v} for k, v in FRAUD_PATTERNS.items()}
    
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT order_id, reasons_json
            FROM orders
            WHERE risk_score >= 65
            ORDER BY risk_score DESC
        """).fetchall()
        
        for r in rows:
            pattern = detect_pattern(r['reasons_json'])
            patterns_collected[pattern]['orders'].append(r['order_id'])
    
    total = sum(len(p['orders']) for p in patterns_collected.values())
    result = []
    for key, p in patterns_collected.items():
        count = len(p['orders'])
        if count == 0:
            continue
        result.append({
            'key': key,
            'label': p['label'],
            'desc': p['desc'],
            'severity': p['severity'],
            'count': count,
            'pct': (count / total * 100) if total > 0 else 0,
            'sample_order_ids': p['orders'][:5],
        })
    
    return {'total_high_risk': total, 'patterns': result}
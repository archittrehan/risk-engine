"""
Pydantic schemas — the API contract.
These define exactly what data the frontend can send and what it gets back.
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Literal
from datetime import datetime


# =============================================================================
# REQUEST: What the e-commerce checkout sends to /score
# =============================================================================
class CheckoutPayload(BaseModel):
    """Mirrors what a real e-commerce checkout would send at the point of order placement."""
    # Identity
    account_id: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    signup_date: Optional[datetime] = None
    email_verified: bool = False
    phone_verified: bool = False

    # Order
    device_id: str
    address_id: str
    pincode: Optional[str] = None
    payment_method: Literal['COD', 'UPI', 'Credit Card', 'Debit Card', 'Net Banking', 'Wallet']
    order_value_inr: float
    session_duration_sec: int
    vpn_detected: bool = False
    name_on_payment: Optional[str] = None

    # Device metadata
    os: Optional[str] = "Android 13"
    fingerprint_confidence: Optional[Literal['high', 'medium', 'low']] = 'medium'


# =============================================================================
# RESPONSE: What we send back to the checkout
# =============================================================================
class ReasonItem(BaseModel):
    """A single human-readable reason driving the score."""
    text: str                          # "Device shared across 14 accounts"
    impact: float                      # SHAP value (+ pushes risk up, - pushes down)
    direction: Literal['up', 'down']
    bucket: Literal['who', 'where', 'how']  # Detective Toolkit category
    confidence: Literal['high', 'medium', 'low']  # Evidence tier


class ScoreResponse(BaseModel):
    """The full risk decision returned at checkout."""
    order_id: str
    risk_score: float                  # 0–100
    decision: Literal['auto_approve', 'soft_intervention', 'manual_review', 'auto_block']
    cod_allowed: bool
    cod_limit_inr: float               # Per blueprint Formula B
    reasons: List[ReasonItem]
    requires_review: bool


# =============================================================================
# REVIEWER ACTIONS
# =============================================================================
class ReviewerDecision(BaseModel):
    order_id: str
    reviewer_id: str
    action: Literal['approve', 'approve_prepaid', 'request_verification', 'reject']
    notes: Optional[str] = None


class DecisionResponse(BaseModel):
    success: bool
    order_id: str
    new_status: str
    message: str


# =============================================================================
# QUEUE & DETAIL VIEWS
# =============================================================================
class QueueOrder(BaseModel):
    """Summary view for the reviewer's queue list."""
    order_id: str
    account_id: str
    risk_score: float
    order_value_inr: float
    payment_method: str
    created_at: datetime
    status: str
    top_reason: str                    # Single most important reason for at-a-glance


class OrderDetail(BaseModel):
    """Full detail for the Detective Toolkit view."""
    order_id: str
    account_id: str
    risk_score: float
    decision: str
    status: str
    order_value_inr: float
    payment_method: str
    created_at: datetime

    # Detective Toolkit buckets
    who_signals: List[ReasonItem]
    where_signals: List[ReasonItem]
    how_signals: List[ReasonItem]

    # Profile context
    account_age_days: int
    email_verified: bool
    phone_verified: bool
    prior_orders: int
    prior_rto_rate: float

    # Address/device context
    device_unique_accounts: int
    address_unique_accounts: int
    pincode: Optional[str]
    pincode_rto_rate: Optional[float]

    # CoD context
    cod_allowed: bool
    cod_limit_inr: float


# =============================================================================
# STATS
# =============================================================================
class StatsResponse(BaseModel):
    total_orders_today: int
    auto_approved: int
    flagged_for_review: int
    pending_review: int
    avg_risk_score: float
    decisions_today: dict   # {action: count}

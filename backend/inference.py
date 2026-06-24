"""
Inference engine — the core scoring logic.
Loads the model and lookup tables once at startup, then services scoring requests.
"""
import json
import os
import pandas as pd
import numpy as np
import xgboost as xgb
import shap
from typing import Dict, List
from datetime import datetime

from cleaning import clean_payload
from features import build_features, compute_cod_limit

_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(_BACKEND_DIR)
ARTIFACTS_DIR = os.environ.get("ARTIFACTS_DIR", os.path.join(PROJECT_ROOT, "model_artifacts"))
COD_LIMIT_ENABLED = False  # Phase 2 feature — disabled while validating core model
class RiskEngine:
    """Singleton that holds the loaded model + lookups."""

    def __init__(self):
        print(f"Loading model from {ARTIFACTS_DIR}...")

        # Load XGBoost model
        self.model = xgb.XGBClassifier()
        self.model.load_model(f"{ARTIFACTS_DIR}/model.json")

        # Load feature column order
        with open(f"{ARTIFACTS_DIR}/feature_columns.json") as f:
            self.feature_columns = json.load(f)
        print(f"  ✓ Model + {len(self.feature_columns)} features loaded")

        # Load lookup tables — use df.set_index() and to_dict() which is much faster than iterrows
        pincode_df = pd.read_csv(f"{ARTIFACTS_DIR}/pincode_lookup.csv", dtype={'pincode': str})
        self.pincode_lookup = pincode_df.set_index('pincode')[
            ['tier', 'rolling_30d_rto_rate', 'rolling_30d_fraud_rate']
        ].to_dict('index')
        print(f"  ✓ Pincode lookup: {len(self.pincode_lookup):,}")

        device_df = pd.read_csv(f"{ARTIFACTS_DIR}/device_lookup.csv")
        self.device_lookup = device_df.set_index('device_id')[
            ['unique_accounts', 'total_orders']
        ].to_dict('index')
        print(f"  ✓ Device lookup: {len(self.device_lookup):,}")

        address_df = pd.read_csv(f"{ARTIFACTS_DIR}/address_lookup.csv")
        self.address_lookup = address_df.set_index('address_id')[
            ['unique_accounts', 'total_orders']
        ].to_dict('index')
        print(f"  ✓ Address lookup: {len(self.address_lookup):,}")

        user_df = pd.read_csv(f"{ARTIFACTS_DIR}/user_history_lookup.csv")
        self.user_lookup = user_df.set_index('account_id')[
            ['total_orders', 'rto_count', 'rto_rate', 'cod_count', 'cod_success_rate']
        ].to_dict('index')
        print(f"  ✓ User history lookup: {len(self.user_lookup):,}")

        # SHAP explainer (uses the loaded model)
        self.explainer = shap.TreeExplainer(self.model)
        print("  ✓ SHAP explainer ready")

    def score(self, payload: dict) -> dict:
        """Score a single checkout payload. Returns dict with score, decision, reasons."""

        # 1. Clean
        cleaned = clean_payload(payload)

        # 2. Build feature vector
        lookups = {
            'pincode': self.pincode_lookup,
            'device': self.device_lookup,
            'address': self.address_lookup,
            'user_history': self.user_lookup
        }
        X = build_features(cleaned, lookups, self.feature_columns)

        # 3. Score
        proba = float(self.model.predict_proba(X)[0, 1])
        risk_score = round(proba * 100, 2)

        # 4. SHAP explanations
        shap_values = self.explainer.shap_values(X)[0]  # array of contributions

        # 5. Build human-readable reasons
        reasons = self._build_reasons(X, shap_values, cleaned)

        # 6. Decision tier (per blueprint)
        if risk_score < 35:
            decision = 'auto_approve'
        elif risk_score < 65:
            decision = 'soft_intervention'
        elif risk_score < 85:
            decision = 'manual_review'
        else:
            decision = 'auto_block'

        # 7. Dynamic CoD limit (Formula B) — gated behind a flag (Phase 2 feature)
        account_age_days = int(X['account_age_days'].iloc[0])
        if COD_LIMIT_ENABLED:
            cod_success_rate = float(X['prior_cod_success_rate'].iloc[0])
            cod_prior_count = int(X['prior_cod_count'].iloc[0])
            cod_limit = compute_cod_limit(risk_score, account_age_days, cod_success_rate, cod_prior_count)
            is_cod = int(X['is_cod'].iloc[0])
            is_first = int(X['is_first_order'].iloc[0])
            cod_allowed = (
                (risk_score < 40 and is_first == 0) or
                (cleaned['order_value_inr'] <= 3000 and risk_score < 60)
            )
        else:
            cod_limit = 0.0
            cod_allowed = False

        return {
            'risk_score': risk_score,
            'decision': decision,
            'reasons': reasons,
            'cod_allowed': bool(cod_allowed),
            'cod_limit_inr': cod_limit,
            'requires_review': decision in ('manual_review', 'auto_block'),
            # Context for the detailed view
            'context': {
                'account_age_days': account_age_days,
                'prior_orders': int(self.user_lookup.get(cleaned['account_id'], {}).get('total_orders', 0)),                'prior_rto_rate': float(X['prior_rto_rate'].iloc[0]),
                'device_unique_accounts': int(X['device_unique_accounts'].iloc[0]),
                'address_unique_accounts': int(X['address_unique_accounts'].iloc[0]),
                'pincode': cleaned.get('pincode'),
                'pincode_rto_rate': float(X['rolling_30d_rto_rate'].iloc[0]),
            }
        }

    def _build_reasons(self, X: pd.DataFrame, shap_values: np.ndarray, cleaned: dict) -> List[dict]:
        """Convert SHAP values to human-readable, bucketed reasons."""

        # Feature → (label template, bucket, confidence_tier)
        FEATURE_META = {
            'device_unique_accounts': ('Device shared across {v:.0f} accounts', 'how', 'high'),
            'address_unique_accounts': ('Address shared across {v:.0f} accounts', 'where', 'high'),
            'account_age_days': ('Account is {v:.0f} days old', 'who', 'high'),
            'is_new_account': ('New account (less than 7 days old)', 'who', 'high'),
            'is_very_new_account': ('Very new account (less than 2 days old)', 'who', 'high'),
            'order_value_inr': ('Order value ₹{v:,.0f}', 'how', 'high'),
            'high_value_order': ('High-value order (> ₹5,000)', 'how', 'high'),
            'very_high_value_order': ('Very high-value order (> ₹15,000)', 'how', 'high'),
            'session_duration_sec': ('Session duration {v:.0f}s', 'how', 'medium'),
            'fast_session': ('Fast checkout session (<30s)', 'how', 'medium'),
            'very_fast_session': ('Very fast session (<15s) — bot-like', 'how', 'medium'),
            'vpn_detected': ('VPN/proxy detected', 'how', 'medium'),
            'is_cod': ('Cash-on-Delivery payment', 'how', 'high'),
            'rolling_30d_rto_rate': ('Pincode has {v:.0%} RTO rate (last 30d)', 'where', 'high'),
            'rolling_30d_fraud_rate': ('Pincode has {v:.0%} fraud rate (last 30d)', 'where', 'high'),
            'prior_rto_rate': ('Customer prior RTO rate: {v:.0%}', 'who', 'high'),
            'prior_cod_success_rate': ('Customer prior COD success: {v:.0%}', 'who', 'high'),
            'suspected_device_ring': ('Device ring suspected', 'how', 'high'),
            'suspected_address_ring': ('Address ring suspected', 'where', 'high'),
            'is_first_order': ('First-ever order on this account', 'who', 'high'),
            'email_verified': ('Email not verified', 'who', 'high'),
            'phone_verified': ('Phone not verified', 'who', 'high'),
            'identity_strength': ('Identity strength: {v:.0f}/3', 'who', 'high'),
            'tier': ('Pincode tier {v:.0f}', 'where', 'high'),
            'name_match_mismatch': ('Payment name does not match account name', 'who', 'high'),
            'name_match_family_match': ('Payment name suggests family member', 'who', 'medium'),
            'pincode_valid': ('Pincode format invalid', 'where', 'high'),
            'address_total_orders': ('Address has {v:.0f} total orders', 'where', 'medium'),
            'device_total_orders': ('Device has {v:.0f} total orders', 'how', 'medium'),
        }

        feature_names = X.columns.tolist()
        values = X.iloc[0].values

        # Pair (feature, value, shap) and sort by |shap|
        pairs = []
        for i, fname in enumerate(feature_names):
            if abs(shap_values[i]) < 0.05:
                continue
            meta = FEATURE_META.get(fname)
            if not meta:
                continue  # Skip features without nice labels
            label_template, bucket, confidence = meta
            try:
                label = label_template.format(v=values[i])
            except (KeyError, IndexError, ValueError):
                label = label_template
            # For boolean-style features, only show when "on"
            if fname in {'is_new_account', 'is_very_new_account', 'high_value_order',
                         'very_high_value_order', 'fast_session', 'very_fast_session',
                         'vpn_detected', 'is_cod', 'suspected_device_ring',
                         'suspected_address_ring', 'is_first_order',
                         'name_match_mismatch', 'name_match_family_match',
                         'order_value_suspicious'}:
                if values[i] == 0:
                    continue
            # email_verified / phone_verified: only show when missing
            if fname in {'email_verified', 'phone_verified'}:
                if values[i] == 1:
                    continue
            pairs.append({
                'text': label,
                'impact': float(shap_values[i]),
                'direction': 'up' if shap_values[i] > 0 else 'down',
                'bucket': bucket,
                'confidence': confidence
            })

        pairs.sort(key=lambda p: abs(p['impact']), reverse=True)
        return pairs[:8]  # Return top 8 reasons


# Singleton instance
_engine: RiskEngine | None = None


def get_engine() -> RiskEngine:
    global _engine
    if _engine is None:
        _engine = RiskEngine()
    return _engine

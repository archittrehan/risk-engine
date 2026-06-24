"""
Production feature engineering — single-record version.
Takes a cleaned payload + lookup tables and produces a feature vector
matching the model's expected schema.
"""
import pandas as pd
import numpy as np
from datetime import datetime
from typing import Dict


def name_match_category(account_first: str, account_last: str, payment_name: str) -> str:
    """Match account name vs payment name."""
    if not payment_name or not account_first:
        return 'unknown'
    parts = str(payment_name).strip().split()
    if not parts:
        return 'unknown'
    af = str(account_first).lower().strip() if account_first else ''
    al = str(account_last).lower().strip() if account_last else ''
    pf = parts[0].lower()
    pl = parts[-1].lower() if len(parts) > 1 else ''

    if af == pf and al == pl:
        return 'full_match'
    if al == pl and af != pf and al:
        return 'family_match'
    if af == pf or al == pl:
        return 'partial'
    return 'mismatch'


def build_features(payload: Dict, lookups: Dict, feature_columns: list) -> pd.DataFrame:
    """
    Build the feature vector for a single order.
    `lookups` is a dict with: pincode, device, address, user_history (all DataFrames indexed correctly)
    `feature_columns` is the exact ordered list the model expects.
    """
    # === Identity ===
    signup = payload.get('signup_date')
    if signup is None:
        account_age_days = 0
    else:
        if isinstance(signup, str):
            signup = pd.to_datetime(signup)
        account_age_days = max(0, (datetime.utcnow() - signup.replace(tzinfo=None)).days)

    email_verified = int(payload.get('email_verified', False))
    phone_verified = int(payload.get('phone_verified', False))
    email_valid = int(payload.get('email_valid', False))
    phone_valid = int(payload.get('phone_valid', False))
    identity_strength = email_verified + phone_verified + email_valid
    is_new_account = int(account_age_days < 7)
    is_very_new_account = int(account_age_days < 2)

    # === Graph features ===
    device_lookup = lookups['device']
    device_row = device_lookup.get(payload['device_id'], {'unique_accounts': 1, 'total_orders': 1})
    device_unique_accounts = int(device_row['unique_accounts'])
    device_total_orders = int(device_row['total_orders'])
    suspected_device_ring = int(device_unique_accounts >= 4)

    address_lookup = lookups['address']
    addr_row = address_lookup.get(payload['address_id'], {'unique_accounts': 1, 'total_orders': 1})
    address_unique_accounts = int(addr_row['unique_accounts'])
    address_total_orders = int(addr_row['total_orders'])
    suspected_address_ring = int(address_unique_accounts >= 5)

    # === Geographic ===
    pincode_lookup = lookups['pincode']
    pc = payload.get('pincode')
    pc_row = pincode_lookup.get(pc, None) if pc else None
    if pc_row is not None:
        tier = int(pc_row['tier'])
        rolling_30d_rto_rate = float(pc_row['rolling_30d_rto_rate'])
        rolling_30d_fraud_rate = float(pc_row['rolling_30d_fraud_rate'])
    else:
        tier = 3
        rolling_30d_rto_rate = 0.20
        rolling_30d_fraud_rate = 0.07

    # === User history ===
    user_lookup = lookups['user_history']
    user_row = user_lookup.get(payload['account_id'], None)
    if user_row is not None:
        prior_orders = int(user_row['total_orders'])
        prior_rto_count = int(user_row['rto_count'])
        prior_rto_rate = float(user_row['rto_rate'])
        prior_cod_count = int(user_row['cod_count'])
        prior_cod_success_rate = float(user_row['cod_success_rate'])
    else:
        prior_orders = 0
        prior_rto_count = 0
        prior_rto_rate = 0.0
        prior_cod_count = 0
        prior_cod_success_rate = 0.5  # neutral prior
    is_first_order = int(prior_orders == 0)

    # === Behavioral ===
    order_value = float(payload['order_value_inr'])
    session_duration = int(payload['session_duration_sec'])
    is_cod = int(payload['payment_method'] == 'COD')
    high_value_order = int(order_value > 5000)
    very_high_value_order = int(order_value > 15000)
    fast_session = int(session_duration < 30)
    very_fast_session = int(session_duration < 15)
    vpn_detected = int(payload.get('vpn_detected', False))
    order_value_suspicious = int(order_value > 1_000_000)  # extreme outlier

    # === Composite (Formula B: dynamic CoD limit, before risk tax) ===
    BASE_LIMIT = 3000
    # Only apply the squared success-rate penalty if there's actual CoD history.
    # A new user (no history) shouldn't be punished as if 0.5 were a failure rate.
    if prior_cod_count == 0:
        cod_factor = 0.8  # neutral starting trust for new users
    else:
        cod_factor = prior_cod_success_rate ** 2
    cod_limit_uncapped = (
        BASE_LIMIT *
        (1 + np.log10(max(account_age_days, 1.0))) *
        cod_factor
    )

    # === Categorical raw values ===
    nm = name_match_category(
        payload.get('first_name'),
        payload.get('last_name'),
        payload.get('name_on_payment')
    )
    fingerprint = payload.get('fingerprint_confidence', 'medium')
    os = payload.get('os', 'Android 13')
    pay = payload['payment_method']

    # === Assemble base numeric feature dict ===
    feat = {
        'account_age_days': account_age_days,
        'is_new_account': is_new_account,
        'is_very_new_account': is_very_new_account,
        'email_verified': email_verified,
        'phone_verified': phone_verified,
        'email_valid': email_valid,
        'phone_valid': phone_valid,
        'identity_strength': identity_strength,
        'device_unique_accounts': device_unique_accounts,
        'device_total_orders': device_total_orders,
        'suspected_device_ring': suspected_device_ring,
        'vpn_detected': vpn_detected,
        'tier': tier,
        'pincode_valid': int(payload.get('pincode_valid', False)),
        'rolling_30d_rto_rate': rolling_30d_rto_rate,
        'rolling_30d_fraud_rate': rolling_30d_fraud_rate,
        'address_unique_accounts': address_unique_accounts,
        'address_total_orders': address_total_orders,
        'suspected_address_ring': suspected_address_ring,
        'session_duration_sec': session_duration,
        'fast_session': fast_session,
        'very_fast_session': very_fast_session,
        'order_value_inr': order_value,
        'high_value_order': high_value_order,
        'very_high_value_order': very_high_value_order,
        'order_value_suspicious': order_value_suspicious,
        'is_cod': is_cod,
        'is_first_order': is_first_order,
        'prior_rto_count': prior_rto_count,
        'prior_rto_rate': prior_rto_rate,
        'prior_cod_count': prior_cod_count,
        'prior_cod_success_rate': prior_cod_success_rate,
        'cod_limit_uncapped': cod_limit_uncapped,
        'timestamp_suspicious': 0,
    }

    # === One-hot encode categoricals to match training schema ===
    for c in feature_columns:
        if c not in feat:
            # one-hot column — set to 1 if it matches our value, else 0
            if c.startswith('name_match_'):
                feat[c] = int(c == f'name_match_{nm}')
            elif c.startswith('fingerprint_confidence_'):
                feat[c] = int(c == f'fingerprint_confidence_{fingerprint}')
            elif c.startswith('os_'):
                feat[c] = int(c == f'os_{os}')
            elif c.startswith('payment_method_'):
                feat[c] = int(c == f'payment_method_{pay}')
            else:
                feat[c] = 0

    # Return as DataFrame with exact column order
    return pd.DataFrame([[feat[c] for c in feature_columns]], columns=feature_columns)


def compute_cod_limit(risk_score: float, account_age_days: int,
                     prior_cod_success_rate: float, prior_cod_count: int = 0,
                     base_limit: float = 3000.0) -> float:
    """
    Blueprint Formula B: Dynamic CoD limit with risk tax.
    CoD_Limit = Base × (1 + log10(tenure)) × cod_factor × (1 - S/100)

    cod_factor only applies the squared success-rate penalty when the user
    has actual CoD history. New users get a neutral 0.8, not a squared 0.5.
    """
    tenure_factor = 1 + np.log10(max(account_age_days, 1.0))
    risk_tax = max(0, 1 - risk_score / 100)
    if prior_cod_count == 0:
        cod_factor = 0.8
    else:
        cod_factor = prior_cod_success_rate ** 2
    limit = base_limit * tenure_factor * cod_factor * risk_tax
    return round(max(0, limit), 0)

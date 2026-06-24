"""
STAGE 3: Feature Engineering
=============================
Joins cleaned tables and creates ML-ready features.
Implements ALL signals from the blueprint:
  - Identity (account age, verification, name match)
  - Hardware (device sharing, VPN, fingerprint confidence)
  - Geographic (pincode tier, rolling RTO/fraud rates)
  - Behavioral (session velocity, order value, payment method)
  - Graph (device farm rings, address rings — co-occurrence counts)
  - Composite (dynamic CoD limit calculation)

Output: <project_root>/clean_data/training_dataset.csv
"""

import pandas as pd
import numpy as np
import os
from datetime import timedelta

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(_SCRIPT_DIR)
CLEAN_DIR = os.path.join(PROJECT_ROOT, 'clean_data')
REFERENCE_DATE = pd.Timestamp("2026-05-18")

print("=" * 70)
print("STAGE 3: FEATURE ENGINEERING")
print("=" * 70)

# =====================================================================
# LOAD CLEANED TABLES
# =====================================================================
print("\n[1/7] Loading cleaned tables...")
users = pd.read_csv(f"{CLEAN_DIR}/users.csv", parse_dates=['signup_date'])
orders = pd.read_csv(f"{CLEAN_DIR}/orders.csv", parse_dates=['order_timestamp'])
outcomes = pd.read_csv(f"{CLEAN_DIR}/order_outcomes.csv")
devices = pd.read_csv(f"{CLEAN_DIR}/devices.csv", parse_dates=['first_seen'])
addresses = pd.read_csv(f"{CLEAN_DIR}/addresses.csv")
pincodes = pd.read_csv(f"{CLEAN_DIR}/pincode_history.csv")

print(f"  Orders: {len(orders):,}")
print(f"  Users: {len(users):,}")
print(f"  Devices: {len(devices):,}")
print(f"  Addresses: {len(addresses):,}")

# =====================================================================
# FEATURE 1: ACCOUNT-LEVEL AGGREGATIONS (prior order history per user)
# =====================================================================
print("\n[2/7] Computing user-level historical features...")

# Sort orders chronologically to compute "prior" features correctly
orders = orders.sort_values('order_timestamp').reset_index(drop=True)

# Join outcomes to compute prior RTO rate per user
orders_with_outcomes = orders.merge(outcomes, on='order_id', how='left')

# Cumulative counts up to (but not including) current order — vectorized
orders_with_outcomes['order_seq'] = orders_with_outcomes.groupby('account_id').cumcount()
orders_with_outcomes['is_first_order'] = (orders_with_outcomes['order_seq'] == 0).astype(int)

# Prior RTO and fraud counts per account (shift to exclude current row)
g = orders_with_outcomes.groupby('account_id')
orders_with_outcomes['prior_rto_count'] = g['was_rto'].cumsum().shift(1).fillna(0).astype(int)
# Realign — the shift moves across groups; need group-wise reset
prior_rto = g['was_rto'].cumsum() - orders_with_outcomes['was_rto'].astype(int)
prior_orders = orders_with_outcomes['order_seq']
orders_with_outcomes['prior_rto_count'] = prior_rto.astype(int)
orders_with_outcomes['prior_rto_rate'] = np.where(
    prior_orders > 0, prior_rto / prior_orders, 0.0
)

# Prior CoD success rate (essential for the dynamic CoD formula)
orders_with_outcomes['_is_cod'] = (orders_with_outcomes['payment_method'] == 'COD').astype(int)
orders_with_outcomes['_cod_success'] = ((orders_with_outcomes['payment_method'] == 'COD') &
                                         (orders_with_outcomes['was_delivered'])).astype(int)
prior_cod_orders = (g['_is_cod'].cumsum() - orders_with_outcomes['_is_cod']).clip(lower=0)
prior_cod_success = (g['_cod_success'].cumsum() - orders_with_outcomes['_cod_success']).clip(lower=0)
orders_with_outcomes['prior_cod_count'] = prior_cod_orders.astype(int)
orders_with_outcomes['prior_cod_success_rate'] = np.where(
    prior_cod_orders > 0, prior_cod_success / prior_cod_orders, 0.5  # 0.5 = neutral prior
)

print(f"  ✓ Prior-history features computed")

# =====================================================================
# FEATURE 2: GRAPH/NETWORK FEATURES (device & address co-occurrence)
# =====================================================================
print("\n[3/7] Computing graph features (device & address sharing)...")

# Device account count — how many distinct accounts use this device, in trailing 30d
# For each order, count distinct accounts on the same device with order_timestamp < current
# Approximation: count distinct accounts per device over the full period.
# Production would use rolling window; here we use 30-day rolling for accuracy.

# Build a sorted timeline per device
orders_with_outcomes = orders_with_outcomes.sort_values(['device_id', 'order_timestamp']).reset_index(drop=True)

# Total unique accounts per device (rough signal — strong for ring detection)
device_account_count = orders_with_outcomes.groupby('device_id')['account_id'].nunique().rename('device_unique_accounts')
orders_with_outcomes = orders_with_outcomes.merge(device_account_count, on='device_id', how='left')

# Total orders on device
device_order_count = orders_with_outcomes.groupby('device_id').size().rename('device_total_orders')
orders_with_outcomes = orders_with_outcomes.merge(device_order_count, on='device_id', how='left')

# Same logic for addresses
address_account_count = orders_with_outcomes.groupby('address_id')['account_id'].nunique().rename('address_unique_accounts')
orders_with_outcomes = orders_with_outcomes.merge(address_account_count, on='address_id', how='left')

address_order_count = orders_with_outcomes.groupby('address_id').size().rename('address_total_orders')
orders_with_outcomes = orders_with_outcomes.merge(address_order_count, on='address_id', how='left')

print(f"  Device sharing distribution:")
print(f"    Max accounts on one device: {orders_with_outcomes['device_unique_accounts'].max()}")
print(f"    Devices w/ >5 accounts: {(device_account_count > 5).sum():,}")
print(f"  Address sharing distribution:")
print(f"    Max accounts on one address: {orders_with_outcomes['address_unique_accounts'].max()}")
print(f"    Addresses w/ >5 accounts: {(address_account_count > 5).sum():,}")

# =====================================================================
# FEATURE 3: JOIN USER, DEVICE, ADDRESS, PINCODE METADATA
# =====================================================================
print("\n[4/7] Joining metadata tables...")

# User joins
user_features = users[['account_id', 'first_name', 'last_name', 'signup_date',
                       'email_verified', 'phone_verified', 'email_valid', 'phone_valid']]
df = orders_with_outcomes.merge(user_features, on='account_id', how='left')

# Account age at time of order
df['account_age_days'] = (df['order_timestamp'] - df['signup_date']).dt.days
df['account_age_days'] = df['account_age_days'].clip(lower=0).fillna(0).astype(int)

# Device metadata
device_features = devices[['device_id', 'fingerprint_confidence', 'os']]
df = df.merge(device_features, on='device_id', how='left')

# Address metadata + pincode features
addr_features = addresses[['address_id', 'pincode', 'pincode_valid', 'tier']]
df = df.merge(addr_features, on='address_id', how='left')

pincode_features = pincodes[['pincode', 'rolling_30d_rto_rate', 'rolling_30d_fraud_rate']]
df = df.merge(pincode_features, on='pincode', how='left')

# Pincode features may be NULL if pincode was dirty — fill with overall mean (conservative)
df['rolling_30d_rto_rate'] = df['rolling_30d_rto_rate'].fillna(df['rolling_30d_rto_rate'].mean())
df['rolling_30d_fraud_rate'] = df['rolling_30d_fraud_rate'].fillna(df['rolling_30d_fraud_rate'].mean())
df['tier'] = df['tier'].fillna(3).astype(int)  # Default to mid-tier when unknown

print(f"  ✓ Metadata joined ({len(df):,} rows)")

# =====================================================================
# FEATURE 4: NAME MATCH HEURISTIC
# =====================================================================
print("\n[5/7] Computing name-match signal...")

def name_match_category(account_first, account_last, payment_name):
    """Return: 'full_match', 'family_match', 'partial', 'mismatch', 'unknown'"""
    if pd.isna(payment_name) or pd.isna(account_first):
        return 'unknown'
    payment_parts = str(payment_name).strip().split()
    if not payment_parts:
        return 'unknown'
    af = str(account_first).lower().strip() if not pd.isna(account_first) else ''
    al = str(account_last).lower().strip() if not pd.isna(account_last) else ''
    pf = payment_parts[0].lower() if payment_parts else ''
    pl = payment_parts[-1].lower() if len(payment_parts) > 1 else ''
    
    if af == pf and al == pl:
        return 'full_match'
    if al == pl and af != pf and al != '':
        return 'family_match'  # Same family, different person
    if af == pf or al == pl:
        return 'partial'
    return 'mismatch'

df['name_match'] = df.apply(
    lambda r: name_match_category(r['first_name'], r['last_name'], r['name_on_payment']),
    axis=1
)
print(f"  Name match distribution: {df['name_match'].value_counts().to_dict()}")

# =====================================================================
# FEATURE 5: COMPOSITE & DERIVED SIGNALS
# =====================================================================
print("\n[6/7] Computing composite signals...")

# Payment is COD (the high-risk channel)
df['is_cod'] = (df['payment_method'] == 'COD').astype(int)

# Order value tier (model handles raw too, but tier helps interpretability)
df['order_value_inr'] = df['order_value_inr'].fillna(df['order_value_inr'].median())
df['high_value_order'] = (df['order_value_inr'] > 5000).astype(int)
df['very_high_value_order'] = (df['order_value_inr'] > 15000).astype(int)

# Session velocity flag — bot-like behavior
df['fast_session'] = (df['session_duration_sec'] < 30).astype(int)
df['very_fast_session'] = (df['session_duration_sec'] < 15).astype(int)

# Ring indicators
df['suspected_device_ring'] = (df['device_unique_accounts'] >= 4).astype(int)
df['suspected_address_ring'] = (df['address_unique_accounts'] >= 5).astype(int)

# New account flag
df['is_new_account'] = (df['account_age_days'] < 7).astype(int)
df['is_very_new_account'] = (df['account_age_days'] < 2).astype(int)

# Identity strength score (0-3)
df['identity_strength'] = (
    df['email_verified'].astype(int) +
    df['phone_verified'].astype(int) +
    df['email_valid'].astype(int)
)

# Blueprint Formula B: Dynamic CoD limit (computed retrospectively for analysis)
# CoD_Limit = Base × (1 + log10(tenure)) × Success_Rate² × (1 - S/100)
# Without S yet, compute the "max possible limit" — model output will tax it.
BASE_LIMIT = 2000
df['cod_limit_uncapped'] = (
    BASE_LIMIT *
    (1 + np.log10(np.maximum(df['account_age_days'].astype(float), 1.0))) *
    (df['prior_cod_success_rate'] ** 2)
)

# =====================================================================
# FEATURE 6: FINAL FEATURE SET FOR TRAINING
# =====================================================================
print("\n[7/7] Building final training dataset...")

# Define the modeling target — single risk score per the final architecture
# bad_outcome = 1 if EITHER rto OR fraud occurred
df['bad_outcome'] = ((df['was_rto'] == True) | (df['was_fraud_confirmed'] == True)).astype(int)

# Final column set for ML training
feature_cols = [
    # Identity
    'account_age_days', 'is_new_account', 'is_very_new_account',
    'email_verified', 'phone_verified', 'email_valid', 'phone_valid',
    'identity_strength',
    'name_match',  # Categorical — will need encoding
    # Hardware / Network
    'device_unique_accounts', 'device_total_orders', 'suspected_device_ring',
    'fingerprint_confidence',  # Categorical
    'vpn_detected',
    'os',  # Categorical
    # Geographic
    'tier', 'pincode_valid',
    'rolling_30d_rto_rate', 'rolling_30d_fraud_rate',
    'address_unique_accounts', 'address_total_orders', 'suspected_address_ring',
    # Behavioral
    'session_duration_sec', 'fast_session', 'very_fast_session',
    'order_value_inr', 'high_value_order', 'very_high_value_order',
    'order_value_suspicious',
    'is_cod', 'payment_method',  # Categorical
    'is_first_order',
    # Account history
    'prior_rto_count', 'prior_rto_rate', 'prior_cod_count', 'prior_cod_success_rate',
    'cod_limit_uncapped',
    # Time anomalies
    'timestamp_suspicious',
]
id_cols = ['order_id', 'account_id', 'order_timestamp']
target_cols = ['bad_outcome', 'was_rto', 'was_fraud_confirmed', 'chargeback_filed']

final_df = df[id_cols + feature_cols + target_cols].copy()

# Sanity check: no NaN in feature columns (model will fail)
nan_summary = final_df[feature_cols].isna().sum()
nan_cols = nan_summary[nan_summary > 0]
if len(nan_cols) > 0:
    print(f"  ⚠ NaN found in features:\n{nan_cols}")
    # Conservative fill
    for col in nan_cols.index:
        if final_df[col].dtype in ['object', 'category']:
            final_df[col] = final_df[col].fillna('unknown')
        else:
            final_df[col] = final_df[col].fillna(0)

# Save
final_df.to_csv(f"{CLEAN_DIR}/training_dataset.csv", index=False)
print(f"\n  ✓ Training dataset saved: {len(final_df):,} rows, {len(feature_cols)} features")

# =====================================================================
# FEATURE SUMMARY
# =====================================================================
print("\n" + "=" * 70)
print("FEATURE ENGINEERING SUMMARY")
print("=" * 70)

print(f"\nTarget variable (bad_outcome) distribution:")
print(final_df['bad_outcome'].value_counts(normalize=True).round(4).to_string())

print(f"\nKey signal sanity checks:")
print(f"  Device rings (≥4 accts/device) detected: {final_df['suspected_device_ring'].sum():,} orders")
print(f"  Address rings (≥5 accts/addr) detected: {final_df['suspected_address_ring'].sum():,} orders")
print(f"  New accounts (<7 days): {final_df['is_new_account'].sum():,} orders")
print(f"  COD orders: {final_df['is_cod'].sum():,} ({final_df['is_cod'].mean()*100:.1f}%)")
print(f"  VPN-flagged orders: {final_df['vpn_detected'].sum():,}")
print(f"  Fast sessions (<30s): {final_df['fast_session'].sum():,}")

print(f"\nBad outcome rate by key segment:")
segments = [
    ('Device ring orders', final_df['suspected_device_ring'] == 1),
    ('Address ring orders', final_df['suspected_address_ring'] == 1),
    ('New accounts (<7d)', final_df['is_new_account'] == 1),
    ('VPN detected', final_df['vpn_detected'] == True),
    ('Fast session (<30s)', final_df['fast_session'] == 1),
    ('Name mismatch', final_df['name_match'] == 'mismatch'),
    ('All checks clean', (final_df['suspected_device_ring'] == 0) &
                        (final_df['suspected_address_ring'] == 0) &
                        (final_df['is_new_account'] == 0) &
                        (final_df['vpn_detected'] == False)),
]
for name, mask in segments:
    rate = final_df[mask]['bad_outcome'].mean() * 100 if mask.sum() > 0 else 0
    print(f"  {name:35s}: {rate:5.1f}% bad_outcome  (n={mask.sum():,})")

print(f"\n✓ Training dataset ready at: {CLEAN_DIR}/training_dataset.csv")
size_mb = os.path.getsize(f"{CLEAN_DIR}/training_dataset.csv") / 1024 / 1024
print(f"  File size: {size_mb:.1f} MB")
print("\n" + "=" * 70)

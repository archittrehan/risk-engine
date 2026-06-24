"""
STAGE 2: Data Cleaning Pipeline
================================
Takes raw dirty synthetic data and produces clean, model-ready data.
Generates a Data Quality Report showing exactly what was cleaned.

This cleaning logic mirrors what would run in production as a pre-inference
sanitization step.

Input:  <project_root>/raw_data/
Output: <project_root>/clean_data/
"""

import pandas as pd
import numpy as np
import re
import os
from datetime import datetime

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(_SCRIPT_DIR)
RAW_DIR = os.path.join(PROJECT_ROOT, 'raw_data')
OUT_DIR = os.path.join(PROJECT_ROOT, 'dirty_data')
CLEAN_DIR = os.path.join(PROJECT_ROOT, 'clean_data')
os.makedirs(CLEAN_DIR, exist_ok=True)

REFERENCE_DATE = pd.Timestamp("2026-05-18")

# Tracks every cleaning action for the audit report
quality_report = {
    'table': [], 'field': [], 'issue': [], 'count': [], 'action': []
}

def log_issue(table, field, issue, count, action):
    quality_report['table'].append(table)
    quality_report['field'].append(field)
    quality_report['issue'].append(issue)
    quality_report['count'].append(int(count))
    quality_report['action'].append(action)

print("=" * 70)
print("STAGE 2: CLEANING DIRTY DATA")
print("=" * 70)

# =====================================================================
# CLEAN: USERS
# =====================================================================
print("\n[1/6] Cleaning users.csv...")
users = pd.read_csv(f"{RAW_DIR}/users.csv")
n0 = len(users)
print(f"  Loaded {n0:,} rows")

# --- Name cleaning ---
def clean_name(name):
    """Standardize: trim, title-case, handle blanks."""
    if pd.isna(name) or str(name).strip() == '':
        return None
    s = str(name).strip()
    # Collapse internal whitespace
    s = re.sub(r'\s+', ' ', s)
    # Title case (handles 'RAHUL' or 'rahul' → 'Rahul')
    s = s.title()
    return s

# Count dirt before cleaning
fn_blank = users['first_name'].isna().sum() + (users['first_name'].astype(str).str.strip() == '').sum()
fn_caps = (users['first_name'].astype(str).str.isupper() & (users['first_name'].astype(str).str.len() > 1)).sum()
fn_whitespace = users['first_name'].astype(str).str.contains(r'^\s|\s$', na=False, regex=True).sum()

users['first_name'] = users['first_name'].apply(clean_name)
users['last_name'] = users['last_name'].apply(clean_name)

log_issue('users', 'first_name', 'blank/null', fn_blank, 'flagged as NULL')
log_issue('users', 'first_name', 'inconsistent case', fn_caps, 'standardized to Title case')
log_issue('users', 'first_name', 'extra whitespace', fn_whitespace, 'trimmed and collapsed')

# --- Email cleaning ---
EMAIL_TYPO_FIX = {
    'gmial.com': 'gmail.com', 'gamil.com': 'gmail.com', 'gmail.co': 'gmail.com',
    'yaho.com': 'yahoo.com', 'hotmial.com': 'hotmail.com'
}
EMAIL_REGEX = re.compile(r'^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$')

def clean_email(email):
    """Normalize, fix common typos, validate."""
    if pd.isna(email) or str(email).strip() == '':
        return None, 'missing'
    s = str(email).strip().lower()
    # Fix double-@
    s = re.sub(r'@+', '@', s)
    # Domain typo correction
    for typo, fix in EMAIL_TYPO_FIX.items():
        if s.endswith(typo):
            s = s[:-len(typo)] + fix
            break
    # Validate format
    if not EMAIL_REGEX.match(s):
        return s, 'invalid_format'  # keep but flag
    return s, 'valid'

email_results = users['email'].apply(clean_email)
users['email'] = email_results.apply(lambda x: x[0])
email_status = email_results.apply(lambda x: x[1])

log_issue('users', 'email', 'missing/blank', (email_status == 'missing').sum(), 'set to NULL')
# Count how many had typo domains by re-scanning raw emails
raw_emails = pd.read_csv(f"{RAW_DIR}/users.csv", usecols=['email'])['email'].fillna('').astype(str).str.lower()
typo_pattern = '|'.join(re.escape(t) for t in EMAIL_TYPO_FIX.keys())
typo_count = raw_emails.str.contains(typo_pattern, regex=True, na=False).sum()
log_issue('users', 'email', 'domain typo (gmial→gmail etc.)', typo_count, 'auto-corrected')
log_issue('users', 'email', 'still invalid after fix', (email_status == 'invalid_format').sum(),
          'kept but flagged in email_valid column')
users['email_valid'] = email_status == 'valid'

# --- Phone cleaning ---
def clean_phone(phone):
    """Normalize Indian phones to plain 10-digit format."""
    if pd.isna(phone) or str(phone).strip() == '':
        return None, 'missing'
    # Strip all non-digits
    digits = re.sub(r'\D', '', str(phone))
    # Handle country code variants
    if digits.startswith('0091'):
        digits = digits[4:]
    elif digits.startswith('91') and len(digits) == 12:
        digits = digits[2:]
    # Validate: must be exactly 10 digits, start with 6/7/8/9 (Indian mobile)
    if len(digits) == 10 and digits[0] in '6789':
        return digits, 'valid'
    return digits, 'invalid'

phone_results = users['phone'].apply(clean_phone)
users['phone'] = phone_results.apply(lambda x: x[0])
phone_status = phone_results.apply(lambda x: x[1])

log_issue('users', 'phone', 'missing', (phone_status == 'missing').sum(), 'set to NULL')
log_issue('users', 'phone', 'invalid (wrong length/prefix)', (phone_status == 'invalid').sum(),
          'kept but flagged in phone_valid column')
log_issue('users', 'phone', 'mixed formats (+91, 0091, spaces)',
          n0 - (phone_status == 'missing').sum() - (phone_status == 'invalid').sum(),
          'normalized to plain 10-digit')
users['phone_valid'] = phone_status == 'valid'

# --- Date fields ---
users['signup_date'] = pd.to_datetime(users['signup_date'], errors='coerce')
n_bad_dates = users['signup_date'].isna().sum()
log_issue('users', 'signup_date', 'unparseable dates', n_bad_dates, 'set to NULL')

# Future signup dates (sanity check)
future_dates = (users['signup_date'] > REFERENCE_DATE).sum()
log_issue('users', 'signup_date', 'future dates (clock skew)', future_dates, 'capped at reference date')
users.loc[users['signup_date'] > REFERENCE_DATE, 'signup_date'] = REFERENCE_DATE

users.to_csv(f"{CLEAN_DIR}/users.csv", index=False)
print(f"  ✓ Saved cleaned users ({len(users):,} rows)")

# =====================================================================
# CLEAN: ADDRESSES
# =====================================================================
print("\n[2/6] Cleaning addresses.csv...")
addresses = pd.read_csv(f"{RAW_DIR}/addresses.csv")
n0 = len(addresses)
print(f"  Loaded {n0:,} rows")

# --- Pincode validation ---
def clean_pincode(pc):
    """Indian pincode: exactly 6 digits, first digit 1-8."""
    if pd.isna(pc) or str(pc).strip() == '':
        return None, 'missing'
    s = str(pc).strip()
    # Common dirt: O instead of 0
    s = s.replace('O', '0').replace('o', '0')
    # Strip non-digits
    s = re.sub(r'\D', '', s)
    if len(s) == 6 and s[0] in '12345678':
        return s, 'valid'
    return s if s else None, 'invalid'

pc_results = addresses['pincode'].apply(clean_pincode)
addresses['pincode'] = pc_results.apply(lambda x: x[0])
pc_status = pc_results.apply(lambda x: x[1])

log_issue('addresses', 'pincode', 'missing', (pc_status == 'missing').sum(), 'set to NULL')
log_issue('addresses', 'pincode', 'invalid (wrong length / letter-O)', (pc_status == 'invalid').sum(),
          'attempted correction; flagged if still invalid')
addresses['pincode_valid'] = pc_status == 'valid'

# --- Address text cleaning ---
def clean_address(addr):
    if pd.isna(addr) or str(addr).strip() == '':
        return None
    s = str(addr).strip()
    s = re.sub(r'\s+', ' ', s)
    s = re.sub(r',{2,}', ',', s)
    s = re.sub(r',\s*$', '', s)
    # Expand abbreviations
    s = re.sub(r'\bSt\.?\b', 'Street', s)
    s = re.sub(r'\bRd\.?\b', 'Road', s)
    s = re.sub(r'\bH\.?\s*No\.?\b', 'House No.', s, flags=re.IGNORECASE)
    s = re.sub(r'\bApt\.?\b', 'Apartment', s)
    return s

addr_dirty = addresses['address_text'].astype(str).str.contains(r',,|\s{2,}|^\s|\s$', regex=True, na=False).sum()
addresses['address_text'] = addresses['address_text'].apply(clean_address)
log_issue('addresses', 'address_text', 'formatting noise (commas/whitespace)', addr_dirty,
          'normalized')

addr_missing = addresses['address_text'].isna().sum()
log_issue('addresses', 'address_text', 'missing', addr_missing, 'set to NULL')

addresses.to_csv(f"{CLEAN_DIR}/addresses.csv", index=False)
print(f"  ✓ Saved cleaned addresses ({len(addresses):,} rows)")

# =====================================================================
# CLEAN: DEVICES
# =====================================================================
print("\n[3/6] Cleaning devices.csv...")
devices = pd.read_csv(f"{RAW_DIR}/devices.csv")
n0 = len(devices)
print(f"  Loaded {n0:,} rows")

# Case-normalize device IDs (some are lowercase, some uppercase)
devices['device_id'] = devices['device_id'].astype(str).str.upper().str.strip()
devices['first_seen'] = pd.to_datetime(devices['first_seen'], errors='coerce')

# Dedup after case normalization
n_before_dedup = len(devices)
devices = devices.drop_duplicates(subset='device_id', keep='first').reset_index(drop=True)
n_dedup_removed = n_before_dedup - len(devices)
log_issue('devices', 'device_id', 'case-inconsistent duplicates', n_dedup_removed,
          'normalized to uppercase and deduplicated')

devices.to_csv(f"{CLEAN_DIR}/devices.csv", index=False)
print(f"  ✓ Saved cleaned devices ({len(devices):,} rows)")

# =====================================================================
# CLEAN: ORDERS (the heaviest table)
# =====================================================================
print("\n[4/6] Cleaning orders.csv...")
orders = pd.read_csv(f"{RAW_DIR}/orders.csv")
n0 = len(orders)
print(f"  Loaded {n0:,} rows")

# --- Remove duplicate orders ---
n_before = len(orders)
orders = orders.drop_duplicates(subset='order_id', keep='first').reset_index(drop=True)
n_dupes = n_before - len(orders)
log_issue('orders', 'order_id', 'duplicate rows', n_dupes, 'removed (kept first occurrence)')

# --- Normalize device_id casing ---
orders['device_id'] = orders['device_id'].astype(str).str.upper().str.strip()

# --- Clean name_on_payment ---
orders['name_on_payment'] = orders['name_on_payment'].apply(clean_name)

# --- Order value sanity checks ---
n_value_null = orders['order_value_inr'].isna().sum()
log_issue('orders', 'order_value_inr', 'missing values', n_value_null, 'set to NULL (flagged)')

# Suspicious extra-zero (data entry error)
# Heuristic: values > Rs 1,00,000 are rare; if previous orders for that account were all < 10K, suspicious
value_p99 = orders['order_value_inr'].quantile(0.99)
suspicious_high = (orders['order_value_inr'] > value_p99 * 10).sum()
log_issue('orders', 'order_value_inr', f'extreme outliers (>{value_p99*10:.0f}, likely data entry error)',
          suspicious_high, 'flagged in order_value_suspicious column')
orders['order_value_suspicious'] = orders['order_value_inr'] > value_p99 * 10

# --- Session duration ---
n_session_null = orders['session_duration_sec'].isna().sum()
log_issue('orders', 'session_duration_sec', 'missing values', n_session_null,
          'imputed with median')
session_median = orders['session_duration_sec'].median()
orders['session_duration_sec'] = orders['session_duration_sec'].fillna(session_median)

# --- Timestamp validation ---
orders['order_timestamp'] = pd.to_datetime(orders['order_timestamp'], errors='coerce')
n_bad_ts = orders['order_timestamp'].isna().sum()
log_issue('orders', 'order_timestamp', 'unparseable timestamps', n_bad_ts, 'set to NULL')

future_orders = (orders['order_timestamp'] > REFERENCE_DATE).sum()
log_issue('orders', 'order_timestamp', 'future-dated orders (clock skew)', future_orders,
          'flagged in timestamp_suspicious column')
orders['timestamp_suspicious'] = orders['order_timestamp'] > REFERENCE_DATE

orders.to_csv(f"{CLEAN_DIR}/orders.csv", index=False)
print(f"  ✓ Saved cleaned orders ({len(orders):,} rows)")

# =====================================================================
# CLEAN: OUTCOMES
# =====================================================================
print("\n[5/6] Cleaning order_outcomes.csv...")
outcomes = pd.read_csv(f"{RAW_DIR}/order_outcomes.csv")
n0 = len(outcomes)

# Only keep outcomes for orders that survived dedup
valid_order_ids = set(orders['order_id'])
n_before = len(outcomes)
outcomes = outcomes[outcomes['order_id'].isin(valid_order_ids)].reset_index(drop=True)
n_orphan = n_before - len(outcomes)
log_issue('order_outcomes', 'order_id', 'orphan outcomes (no matching order)', n_orphan,
          'removed')

outcomes.to_csv(f"{CLEAN_DIR}/order_outcomes.csv", index=False)
print(f"  ✓ Saved cleaned outcomes ({len(outcomes):,} rows)")

# =====================================================================
# COPY PINCODE_HISTORY (already clean)
# =====================================================================
print("\n[6/6] Pincode history (no cleaning needed)...")
pc_hist = pd.read_csv(f"{RAW_DIR}/pincode_history.csv")
pc_hist.to_csv(f"{CLEAN_DIR}/pincode_history.csv", index=False)
print(f"  ✓ Saved {len(pc_hist):,} pincode records")

# =====================================================================
# DATA QUALITY REPORT
# =====================================================================
print("\n" + "=" * 70)
print("DATA QUALITY REPORT")
print("=" * 70)

dq_df = pd.DataFrame(quality_report)
# Filter zero-count rows for readability
dq_df_nonzero = dq_df[dq_df['count'] > 0].sort_values(['table', 'count'], ascending=[True, False])

print(f"\n{'Table':<20} {'Field':<25} {'Issue':<45} {'Count':>10} {'Action':<35}")
print("-" * 140)
for _, row in dq_df_nonzero.iterrows():
    print(f"{row['table']:<20} {row['field']:<25} {row['issue']:<45} {row['count']:>10,} {row['action']:<35}")

dq_df.to_csv(f"{CLEAN_DIR}/_data_quality_report.csv", index=False)

total_issues = dq_df['count'].sum()
print(f"\nTotal dirt items handled: {total_issues:,}")

print("\n" + "=" * 70)
print("STAGE 2 COMPLETE — clean data ready for feature engineering")
print("=" * 70)

print("\nCleaned files:")
for f in sorted(os.listdir(CLEAN_DIR)):
    size_mb = os.path.getsize(f"{CLEAN_DIR}/{f}") / 1024 / 1024
    print(f"    {f:35s} {size_mb:>8.1f} MB")

"""
Train model and persist artifacts for the API to load at startup.
Saves: model.json, feature_columns.json, pincode_lookup.csv, device_lookup.csv, address_lookup.csv
"""
import pandas as pd
import numpy as np
import json
import os
import xgboost as xgb

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
CLEAN_DIR = os.path.join(PROJECT_ROOT, 'clean_data')
ARTIFACTS_DIR = os.path.join(PROJECT_ROOT, 'model_artifacts')
os.makedirs(ARTIFACTS_DIR, exist_ok=True)

print("Loading training data...")
df = pd.read_csv(f"{CLEAN_DIR}/training_dataset.csv", parse_dates=['order_timestamp'])
print(f"  {len(df):,} rows loaded")

# Encode categoricals (same as training script)
categorical_cols = ['name_match', 'fingerprint_confidence', 'os', 'payment_method']
df_encoded = pd.get_dummies(df, columns=categorical_cols, prefix=categorical_cols, drop_first=False)
bool_cols = df_encoded.select_dtypes(include=['bool']).columns
df_encoded[bool_cols] = df_encoded[bool_cols].astype(int)

# Time-based split
df_encoded = df_encoded.sort_values('order_timestamp').reset_index(drop=True)
split_idx = int(len(df_encoded) * 0.80)
train = df_encoded.iloc[:split_idx]

DROP_COLS = ['order_id', 'account_id', 'order_timestamp',
             'was_rto', 'was_fraud_confirmed', 'chargeback_filed']
feature_cols = [c for c in df_encoded.columns if c not in DROP_COLS + ['bad_outcome']]

X_train = train[feature_cols]
y_train = train['bad_outcome']
scale_pos_weight = (y_train == 0).sum() / (y_train == 1).sum()

print(f"Training XGBoost on {len(X_train):,} rows...")
model = xgb.XGBClassifier(
    n_estimators=200, max_depth=7, learning_rate=0.1,
    scale_pos_weight=scale_pos_weight, eval_metric='auc',
    tree_method='hist', n_jobs=-1, random_state=42
)
model.fit(X_train, y_train, verbose=False)

# Save model
model.save_model(f"{ARTIFACTS_DIR}/model.json")
print(f"✓ Model saved")

# Save feature column order (critical for inference)
with open(f"{ARTIFACTS_DIR}/feature_columns.json", "w") as f:
    json.dump(feature_cols, f)
print(f"✓ Feature columns saved ({len(feature_cols)} features)")

# Save lookup tables the API will need
# Pincode lookup (rolling 30d rates)
pincodes = pd.read_csv(f"{CLEAN_DIR}/pincode_history.csv")
pincodes.to_csv(f"{ARTIFACTS_DIR}/pincode_lookup.csv", index=False)
print(f"✓ Pincode lookup saved ({len(pincodes):,} rows)")

# Device → account count map (for graph features at inference)
orders = pd.read_csv(f"{CLEAN_DIR}/orders.csv")
device_counts = orders.groupby('device_id').agg(
    unique_accounts=('account_id', 'nunique'),
    total_orders=('order_id', 'count')
).reset_index()
device_counts.to_csv(f"{ARTIFACTS_DIR}/device_lookup.csv", index=False)
print(f"✓ Device lookup saved ({len(device_counts):,} devices)")

# Address → account count map
address_counts = orders.groupby('address_id').agg(
    unique_accounts=('account_id', 'nunique'),
    total_orders=('order_id', 'count')
).reset_index()
address_counts.to_csv(f"{ARTIFACTS_DIR}/address_lookup.csv", index=False)
print(f"✓ Address lookup saved ({len(address_counts):,} addresses)")

# User history lookup (prior RTO/CoD rates)
outcomes = pd.read_csv(f"{CLEAN_DIR}/order_outcomes.csv")
joined = orders.merge(outcomes, on='order_id')
joined['is_cod'] = (joined['payment_method'] == 'COD').astype(int)
joined['cod_success'] = joined['is_cod'] & joined['was_delivered']
user_history = joined.groupby('account_id').agg(
    total_orders=('order_id', 'count'),
    rto_count=('was_rto', 'sum'),
    cod_count=('is_cod', 'sum'),
    cod_success_count=('cod_success', 'sum')
).reset_index()
user_history['rto_rate'] = user_history['rto_count'] / user_history['total_orders']
user_history['cod_success_rate'] = np.where(
    user_history['cod_count'] > 0,
    user_history['cod_success_count'] / user_history['cod_count'],
    0.5
)
user_history.to_csv(f"{ARTIFACTS_DIR}/user_history_lookup.csv", index=False)
print(f"✓ User history lookup saved ({len(user_history):,} users)")

print("\n✓ All artifacts saved to:", ARTIFACTS_DIR)

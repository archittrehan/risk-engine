"""
STAGE 4: Model Training + SHAP Explainability
==============================================
Trains XGBoost classifier on the engineered features.
Implements blueprint specifications:
  - Class-weight tuning (scale_pos_weight) instead of SMOTE
  - SHAP values for explainability layer
  - Time-based train/test split (realistic deployment scenario)
  - Comprehensive evaluation: precision, recall, AUC, confusion matrix
  - Sample SHAP explanations for flagged orders

Output:
  - <project_root>/clean_data/model_evaluation.json
  - <project_root>/clean_data/sample_explanations.csv
"""

import pandas as pd
import numpy as np
import json
import os
from datetime import datetime

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(_SCRIPT_DIR)
CLEAN_DIR = os.path.join(PROJECT_ROOT, 'clean_data')

print("=" * 70)
print("STAGE 4: MODEL TRAINING + EXPLAINABILITY")
print("=" * 70)

# =====================================================================
# LOAD DATA
# =====================================================================
print("\n[1/6] Loading training dataset...")
df = pd.read_csv(f"{CLEAN_DIR}/training_dataset.csv", parse_dates=['order_timestamp'])
print(f"  Loaded {len(df):,} rows × {len(df.columns)} columns")

# =====================================================================
# ENCODE CATEGORICALS
# =====================================================================
print("\n[2/6] Encoding categorical features...")
categorical_cols = ['name_match', 'fingerprint_confidence', 'os', 'payment_method']

# One-hot encode for simplicity (XGBoost can handle these directly via DMatrix but OHE is cleaner)
df_encoded = pd.get_dummies(df, columns=categorical_cols, prefix=categorical_cols, drop_first=False)

# Convert all bool columns to int for XGBoost compatibility
bool_cols = df_encoded.select_dtypes(include=['bool']).columns
df_encoded[bool_cols] = df_encoded[bool_cols].astype(int)

print(f"  → {len(df_encoded.columns)} columns after encoding")

# =====================================================================
# TRAIN/TEST SPLIT (time-based — realistic for deployment)
# =====================================================================
print("\n[3/6] Time-based train/test split...")
df_encoded = df_encoded.sort_values('order_timestamp').reset_index(drop=True)
split_idx = int(len(df_encoded) * 0.80)
split_date = df_encoded.iloc[split_idx]['order_timestamp']

train = df_encoded.iloc[:split_idx]
test = df_encoded.iloc[split_idx:]

print(f"  Split date: {split_date}")
print(f"  Train: {len(train):,} ({train['bad_outcome'].mean()*100:.1f}% positive)")
print(f"  Test:  {len(test):,} ({test['bad_outcome'].mean()*100:.1f}% positive)")

# Drop ID and target leakage columns
DROP_COLS = ['order_id', 'account_id', 'order_timestamp',
             'was_rto', 'was_fraud_confirmed', 'chargeback_filed']
feature_cols = [c for c in df_encoded.columns if c not in DROP_COLS + ['bad_outcome']]

X_train, y_train = train[feature_cols], train['bad_outcome']
X_test, y_test = test[feature_cols], test['bad_outcome']

print(f"  Features used: {len(feature_cols)}")

# =====================================================================
# TRAIN XGBOOST (with class weights per blueprint)
# =====================================================================
print("\n[4/6] Training XGBoost model...")

try:
    import xgboost as xgb
except ImportError:
    print("  Installing xgboost...")
    os.system("pip install xgboost --break-system-packages --quiet")
    import xgboost as xgb

# Per blueprint: use scale_pos_weight (NOT SMOTE)
neg_count = (y_train == 0).sum()
pos_count = (y_train == 1).sum()
scale_pos_weight = neg_count / pos_count
print(f"  scale_pos_weight = {scale_pos_weight:.2f}")

model = xgb.XGBClassifier(
    n_estimators=200,
    max_depth=7,
    learning_rate=0.1,
    scale_pos_weight=scale_pos_weight,
    eval_metric='auc',
    tree_method='hist',
    n_jobs=-1,
    random_state=42
)

# Train
import time
t0 = time.time()
model.fit(X_train, y_train, eval_set=[(X_test, y_test)], verbose=False)
train_time = time.time() - t0
print(f"  ✓ Training complete in {train_time:.1f}s")

# =====================================================================
# EVALUATE
# =====================================================================
print("\n[5/6] Evaluating model...")
from sklearn.metrics import (classification_report, roc_auc_score, confusion_matrix,
                              precision_recall_curve, average_precision_score)

y_pred_proba = model.predict_proba(X_test)[:, 1]
y_pred = (y_pred_proba >= 0.5).astype(int)

# Risk Score (0-100) per blueprint Formula A
risk_scores = (y_pred_proba * 100).round(2)

auc = roc_auc_score(y_test, y_pred_proba)
ap = average_precision_score(y_test, y_pred_proba)
print(f"\n  ROC-AUC:           {auc:.4f}")
print(f"  Avg Precision:     {ap:.4f}")
print(f"\n  Classification report at threshold=0.5:")
print(classification_report(y_test, y_pred, target_names=['Clean', 'Risky'], digits=4))

# Confusion matrix
cm = confusion_matrix(y_test, y_pred)
print(f"  Confusion matrix:")
print(f"                    Predicted Clean    Predicted Risky")
print(f"    Actual Clean    {cm[0,0]:>13,}    {cm[0,1]:>15,}")
print(f"    Actual Risky    {cm[1,0]:>13,}    {cm[1,1]:>15,}")

# Performance at the blueprint thresholds (S < 40 = auto-approve, S >= 40 = review)
review_threshold = 0.40
y_pred_review = (y_pred_proba >= review_threshold).astype(int)
flagged_for_review = y_pred_review.sum()
caught_bad = ((y_pred_review == 1) & (y_test == 1)).sum()
total_bad = y_test.sum()

print(f"\n  At blueprint review threshold S≥40:")
print(f"    Orders auto-approved (S<40):  {len(y_test) - flagged_for_review:,} ({(1 - flagged_for_review/len(y_test))*100:.1f}%)")
print(f"    Orders flagged for review:    {flagged_for_review:,} ({flagged_for_review/len(y_test)*100:.1f}%)")
print(f"    Recall on bad outcomes:       {caught_bad/total_bad*100:.1f}%")
print(f"    Precision of review queue:    {caught_bad/flagged_for_review*100:.1f}%")

# =====================================================================
# SHAP EXPLANATIONS (the blueprint's reasoning engine)
# =====================================================================
print("\n[6/6] Generating SHAP explanations for sample flagged orders...")

try:
    import shap
except ImportError:
    print("  Installing shap...")
    os.system("pip install shap --break-system-packages --quiet")
    import shap

# Use TreeExplainer (fast for XGBoost)
explainer = shap.TreeExplainer(model)

# Sample 50 flagged orders for explanation generation
flagged_test = test[y_pred_review == 1].head(50)
flagged_features = flagged_test[feature_cols]
shap_values = explainer.shap_values(flagged_features)

# Generate human-readable explanations
FEATURE_TO_LABEL = {
    'device_unique_accounts': 'Device shared across {v:.0f} accounts',
    'address_unique_accounts': 'Address shared across {v:.0f} accounts',
    'account_age_days': 'Account is {v:.0f} days old',
    'is_new_account': 'New account (less than 7 days old)',
    'is_very_new_account': 'Very new account (less than 2 days old)',
    'order_value_inr': 'Order value Rs {v:,.0f}',
    'high_value_order': 'High-value order (> Rs 5,000)',
    'very_high_value_order': 'Very high-value order (> Rs 15,000)',
    'fast_session': 'Fast checkout session (<30s)',
    'very_fast_session': 'Very fast session (<15s) - bot-like',
    'vpn_detected': 'VPN/proxy detected',
    'is_cod': 'Cash-on-Delivery payment',
    'rolling_30d_rto_rate': 'Pincode has {v:.0%} RTO rate (last 30d)',
    'rolling_30d_fraud_rate': 'Pincode has {v:.0%} fraud rate (last 30d)',
    'prior_rto_rate': 'Customer prior RTO rate: {v:.0%}',
    'suspected_device_ring': 'Device ring suspected',
    'suspected_address_ring': 'Address ring suspected',
    'is_first_order': 'First-ever order on this account',
    'email_verified': 'Email not verified',
    'phone_verified': 'Phone not verified',
    'name_match_mismatch': 'Payment name does not match account name',
    'name_match_family_match': 'Payment name suggests family member',
    'identity_strength': 'Identity strength score: {v:.0f}/3',
    'tier': 'Pincode tier {v:.0f}',
}

def humanize_explanation(feature_name, feature_value, shap_value):
    """Convert (feature, value, SHAP impact) to a human-readable string."""
    direction = "↑" if shap_value > 0 else "↓"
    template = FEATURE_TO_LABEL.get(feature_name)
    if template:
        try:
            label = template.format(v=feature_value)
        except (KeyError, ValueError):
            label = template
    else:
        label = f"{feature_name}={feature_value}"
    return f"{direction} {label} (impact: {shap_value:+.3f})"

# For each flagged order, get top 5 SHAP contributors
explanations = []
for i in range(len(flagged_test)):
    order_row = flagged_test.iloc[i]
    sv = shap_values[i]
    # Top 5 features by absolute SHAP value
    top_indices = np.argsort(np.abs(sv))[::-1][:5]
    reasons = []
    for idx in top_indices:
        fname = feature_cols[idx]
        fval = flagged_features.iloc[i, idx]
        s = sv[idx]
        if abs(s) < 0.05:  # Skip negligible contributions
            continue
        reasons.append(humanize_explanation(fname, fval, s))
    
    explanations.append({
        'order_id': order_row['order_id'],
        'risk_score': float(y_pred_proba[test.index.get_loc(order_row.name)] * 100),
        'actual_outcome': 'BAD' if order_row['bad_outcome'] == 1 else 'CLEAN',
        'order_value_inr': float(order_row['order_value_inr']),
        'top_reasons': ' | '.join(reasons[:5])
    })

explanations_df = pd.DataFrame(explanations).sort_values('risk_score', ascending=False)
explanations_df.to_csv(f"{CLEAN_DIR}/sample_explanations.csv", index=False)

print(f"\n  Sample explanations for top-5 highest-risk orders:\n")
for _, row in explanations_df.head(5).iterrows():
    print(f"  {row['order_id']} | Risk Score: {row['risk_score']:.1f} | Outcome: {row['actual_outcome']} | Value: Rs {row['order_value_inr']:,.0f}")
    for reason in row['top_reasons'].split(' | '):
        print(f"    {reason}")
    print()

# =====================================================================
# GLOBAL FEATURE IMPORTANCE
# =====================================================================
print("\nTop 15 most important features (by SHAP magnitude on sample):")
mean_abs_shap = np.abs(shap_values).mean(axis=0)
importance_df = pd.DataFrame({'feature': feature_cols, 'mean_abs_shap': mean_abs_shap}).sort_values(
    'mean_abs_shap', ascending=False)
for _, row in importance_df.head(15).iterrows():
    bar = '█' * int(row['mean_abs_shap'] * 50)
    print(f"  {row['feature']:35s} {row['mean_abs_shap']:.4f}  {bar}")

# =====================================================================
# SAVE EVALUATION SUMMARY
# =====================================================================
eval_summary = {
    'dataset': {
        'total_rows': len(df),
        'features': len(feature_cols),
        'train_size': len(train),
        'test_size': len(test),
        'positive_rate_train': float(y_train.mean()),
        'positive_rate_test': float(y_test.mean()),
    },
    'metrics': {
        'roc_auc': float(auc),
        'average_precision': float(ap),
        'confusion_matrix_at_0.5': cm.tolist(),
        'review_threshold_metrics_at_0.40': {
            'flagged_pct': float(flagged_for_review / len(y_test)),
            'recall_on_bad': float(caught_bad / total_bad),
            'precision_of_queue': float(caught_bad / flagged_for_review),
        }
    },
    'training_time_sec': float(train_time),
    'scale_pos_weight': float(scale_pos_weight),
    'top_10_features': importance_df.head(10).to_dict('records'),
}

with open(f"{CLEAN_DIR}/model_evaluation.json", 'w') as f:
    json.dump(eval_summary, f, indent=2, default=str)

print("\n" + "=" * 70)
print("STAGE 4 COMPLETE — model trained, evaluated, explanations generated")
print("=" * 70)
print(f"\nArtifacts saved:")
print(f"  • {CLEAN_DIR}/model_evaluation.json")
print(f"  • {CLEAN_DIR}/sample_explanations.csv")

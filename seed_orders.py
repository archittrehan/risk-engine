"""
Seed script — bulk-generate orders with a realistic traffic mix.
Run once from the terminal to populate the database for analytics.

Usage:
    python seed_orders.py            # generates 1000 orders (default)
    python seed_orders.py 500        # generates 500 orders

Requires the backend to be running on localhost:8000.
"""
import sys
import random
import time
import urllib.request
import urllib.error
import json
from collections import Counter

API = "http://localhost:8000"

SCENARIO_WEIGHTS = {
    "genuine":             0.70,
    "rto_prone":           0.17,
    "ambiguous":           0.05,
    "new_user_high_value": 0.03,
    "fraud_device_ring":   0.03,
    "fraud_address_ring":  0.02,
}

def pick_scenario():
    r = random.random()
    cumulative = 0.0
    for scenario, weight in SCENARIO_WEIGHTS.items():
        cumulative += weight
        if r <= cumulative:
            return scenario
    return "genuine"

def post_order(scenario):
    url = f"{API}/simulate/order?scenario={scenario}"
    req = urllib.request.Request(url, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.URLError as e:
        return {"error": str(e)}

def check_backend():
    try:
        with urllib.request.urlopen(f"{API}/health", timeout=5) as resp:
            return resp.status == 200
    except Exception:
        return False

def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1000

    print("=" * 60)
    print(f"SEEDING {n:,} ORDERS — realistic traffic mix")
    print("=" * 60)

    if not check_backend():
        print("\n  ERROR: Backend not reachable at http://localhost:8000")
        print("  Start it first:  python -m uvicorn main:app --reload --port 8000\n")
        sys.exit(1)

    print("\nScenario mix:")
    for s, w in SCENARIO_WEIGHTS.items():
        print(f"  {s:22s} {w*100:4.0f}%")
    print()

    scenario_counts = Counter()
    decision_counts = Counter()
    failed = 0
    t0 = time.time()

    for i in range(1, n + 1):
        scenario = pick_scenario()
        scenario_counts[scenario] += 1
        result = post_order(scenario)

        if "error" in result:
            failed += 1
        else:
            decision_counts[result.get("decision", "unknown")] += 1

        if i % 50 == 0 or i == n:
            elapsed = time.time() - t0
            rate = i / elapsed if elapsed > 0 else 0
            print(f"  [{i:>5}/{n}]  {rate:5.1f} orders/sec   "
                  f"approve={decision_counts.get('auto_approve',0)} "
                  f"soft={decision_counts.get('soft_intervention',0)} "
                  f"review={decision_counts.get('manual_review',0)} "
                  f"block={decision_counts.get('auto_block',0)}")

    elapsed = time.time() - t0
    print("\n" + "=" * 60)
    print("DONE")
    print("=" * 60)
    print(f"  Total generated:  {n - failed:,}")
    if failed:
        print(f"  Failed:           {failed:,}")
    print(f"  Time:             {elapsed:.1f}s ({n/elapsed:.1f} orders/sec)")

    print(f"\n  Scenario breakdown (what we asked for):")
    for s in SCENARIO_WEIGHTS:
        c = scenario_counts.get(s, 0)
        print(f"    {s:22s} {c:>5}  ({c/n*100:4.1f}%)")

    print(f"\n  Decision breakdown (what the model decided):")
    total_decided = sum(decision_counts.values())
    for d in ["auto_approve", "soft_intervention", "manual_review", "auto_block"]:
        c = decision_counts.get(d, 0)
        pct = c / total_decided * 100 if total_decided else 0
        print(f"    {d:22s} {c:>5}  ({pct:4.1f}%)")

    print(f"\n  View the full distribution in the dashboard -> Analytics tab.")
    print()

if __name__ == "__main__":
    main()

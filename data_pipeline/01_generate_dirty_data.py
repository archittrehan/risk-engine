"""
STAGE 1: Generate Dirty Synthetic E-Commerce Data
==================================================
Produces 500K orders with REALISTIC noise — typos, missing values,
inconsistent formats, duplicates. Mimics raw production data.

Output: <project_root>/raw_data/
"""

import numpy as np
import pandas as pd
from datetime import datetime, timedelta
import os
import random
import string

SEED = 42
np.random.seed(SEED)
random.seed(SEED)

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(_SCRIPT_DIR)
OUT_DIR = os.path.join(PROJECT_ROOT, 'raw_data')
CLEAN_DIR = os.path.join(PROJECT_ROOT, 'clean_data')
os.makedirs(OUT_DIR, exist_ok=True)

N_ORDERS = 500_000
REFERENCE_DATE = datetime(2026, 5, 18)
START_DATE = REFERENCE_DATE - timedelta(days=365)

print("=" * 70)
print("STAGE 1: GENERATING DIRTY SYNTHETIC DATA (500K orders)")
print("=" * 70)

# =====================================================================
# ARCHETYPE ALLOCATION
# =====================================================================
ARCHETYPES = {
    'genuine':         {'prop': 0.89, 'rto_rate': 0.08, 'fraud_rate': 0.005},
    'rto_prone':       {'prop': 0.08, 'rto_rate': 0.55, 'fraud_rate': 0.02},
    'fraud_device':    {'prop': 0.012, 'rto_rate': 0.40, 'fraud_rate': 0.85},
    'fraud_address':   {'prop': 0.010, 'rto_rate': 0.45, 'fraud_rate': 0.82},
    'ambiguous':       {'prop': 0.005, 'rto_rate': 0.18, 'fraud_rate': 0.08},
    'noise':           {'prop': 0.003, 'rto_rate': 0.20, 'fraud_rate': 0.08},
}

# =====================================================================
# REFERENCE DATA: PINCODES
# =====================================================================
print("\n[1/6] Generating pincode universe...")

N_PINCODES = 5000
TIER_PROPS = {1: 0.15, 2: 0.30, 3: 0.35, 4: 0.20}
TIER_RTO = {1: 0.08, 2: 0.14, 3: 0.22, 4: 0.38}
TIER_FRAUD = {1: 0.010, 2: 0.018, 3: 0.025, 4: 0.030}
TIER_PREFIXES = {1: [11, 40, 56, 70], 2: [20, 30, 41, 60],
                 3: [50, 62, 75, 80], 4: [78, 79, 85, 88]}

pincode_rows = []
used_pincodes = set()
for tier, prop in TIER_PROPS.items():
    n = int(N_PINCODES * prop)
    for _ in range(n * 2):  # Oversample to handle dedup
        if len([p for p in pincode_rows if p['tier'] == tier]) >= n:
            break
        prefix = random.choice(TIER_PREFIXES[tier])
        pc = f"{prefix}{random.randint(1000, 9999)}"
        if pc in used_pincodes:
            continue
        used_pincodes.add(pc)
        pincode_rows.append({
            'pincode': pc,
            'tier': tier,
            'rolling_30d_rto_rate': round(np.clip(np.random.normal(TIER_RTO[tier], 0.05), 0.02, 0.55), 4),
            'rolling_30d_fraud_rate': round(np.clip(np.random.normal(TIER_FRAUD[tier], 0.03), 0.01, 0.20), 4),
            'order_volume_30d': random.randint(50, 5000)
        })

pincode_df = pd.DataFrame(pincode_rows)
# Tier-based pincode pool for sampling
pincodes_by_tier = {t: pincode_df[pincode_df['tier'] == t]['pincode'].tolist() for t in [1, 2, 3, 4]}
print(f"  → {len(pincode_df):,} pincodes (T1:{len(pincodes_by_tier[1])}, T2:{len(pincodes_by_tier[2])}, T3:{len(pincodes_by_tier[3])}, T4:{len(pincodes_by_tier[4])})")

# =====================================================================
# REFERENCE DATA: NAMES (Indian context)
# =====================================================================
MALE_FIRST = ['Rahul', 'Amit', 'Vikram', 'Suresh', 'Rohan', 'Arjun', 'Karan', 'Nitin',
              'Sanjay', 'Manish', 'Deepak', 'Akash', 'Vikas', 'Ankit', 'Rajesh',
              'Prakash', 'Mohit', 'Naveen', 'Pawan', 'Sandeep', 'Varun', 'Yash',
              'Aditya', 'Siddharth', 'Harsh', 'Gaurav', 'Tarun', 'Ravi', 'Anil']
FEMALE_FIRST = ['Priya', 'Sneha', 'Anjali', 'Pooja', 'Neha', 'Divya', 'Ritu', 'Kavya',
                'Meera', 'Shreya', 'Nisha', 'Rekha', 'Sunita', 'Anita', 'Kavita',
                'Lakshmi', 'Aditi', 'Swati', 'Tanvi', 'Riya', 'Ishita', 'Nandini',
                'Payal', 'Komal', 'Simran', 'Aarti', 'Deepika']
LAST = ['Sharma', 'Verma', 'Gupta', 'Singh', 'Kumar', 'Patel', 'Reddy', 'Iyer',
        'Nair', 'Joshi', 'Mishra', 'Yadav', 'Agarwal', 'Bhat', 'Choudhary',
        'Rao', 'Pillai', 'Shetty', 'Khan', 'Das', 'Mehta', 'Kapoor', 'Bose',
        'Malhotra', 'Banerjee', 'Chatterjee', 'Pandey', 'Saxena']

def random_name(gender=None):
    g = gender or random.choice(['M', 'F'])
    first = random.choice(MALE_FIRST if g == 'M' else FEMALE_FIRST)
    last = random.choice(LAST)
    return first, last, g

# =====================================================================
# DIRT INJECTORS — REALISTIC NOISE PATTERNS
# =====================================================================
def dirty_name(name, dirt_prob=0.06):
    """Inject realistic name dirt: case, whitespace, typos."""
    if random.random() > dirt_prob:
        return name
    choice = random.random()
    if choice < 0.30:
        return name.upper()                             # ALL CAPS
    elif choice < 0.50:
        return name.lower()                             # all lower
    elif choice < 0.65:
        return f"  {name}  "                            # extra whitespace
    elif choice < 0.80:
        return name.replace('a', 'aa', 1) if 'a' in name else name + 'h'  # typo
    elif choice < 0.92:
        return name[0] + '.'                            # initial only
    else:
        return ''                                       # blank
        
def dirty_email(first, last, dirt_prob=0.10):
    """Generate emails with realistic typos and variations."""
    if not first:
        return None if random.random() < 0.5 else ''
    domains = ['gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com', 'rediffmail.com']
    typo_domains = ['gmial.com', 'gamil.com', 'yaho.com', 'hotmial.com', 'gmail.co']
    
    # Pick domain (with typo probability)
    domain = random.choice(typo_domains) if random.random() < 0.04 else random.choice(domains)
    
    # Build local part with realistic patterns
    pattern = random.random()
    base_first = first.lower().strip()
    base_last = last.lower().strip() if last else ''
    if pattern < 0.4:
        local = f"{base_first}.{base_last}"
    elif pattern < 0.7:
        local = f"{base_first}{random.randint(1, 999)}"
    elif pattern < 0.9:
        local = f"{base_first}{base_last}"
    else:
        local = f"{base_first}_{base_last}{random.randint(0, 99)}"
    
    email = f"{local}@{domain}"
    
    # Inject dirt
    if random.random() < dirt_prob:
        d = random.random()
        if d < 0.3:
            return None                                 # missing
        elif d < 0.5:
            return email.upper()                        # case issue
        elif d < 0.7:
            return f" {email} "                         # whitespace
        elif d < 0.85:
            return email.replace('@', '@@')             # double @
        else:
            return email.replace('.', '', 1)            # missing dot
    return email

def dirty_phone(dirt_prob=0.12):
    """Indian phone numbers in inconsistent formats."""
    base = f"{random.choice([6, 7, 8, 9])}{random.randint(100000000, 999999999)}"
    
    if random.random() < dirt_prob:
        d = random.random()
        if d < 0.15:
            return None                                 # missing
        elif d < 0.30:
            return base[:9]                             # truncated
        elif d < 0.40:
            return base + str(random.randint(0, 9))     # too long
        else:
            return base
    
    # Format variations (this is realistic — different systems format differently)
    fmt = random.random()
    if fmt < 0.45:
        return base                                     # plain 10-digit
    elif fmt < 0.65:
        return f"+91{base}"                             # +91 prefix
    elif fmt < 0.78:
        return f"+91-{base}"                            # +91 with dash
    elif fmt < 0.88:
        return f"+91 {base[:5]} {base[5:]}"             # spaced
    elif fmt < 0.95:
        return f"0091{base}"                            # 0091 prefix
    else:
        return f"91{base}"                              # just 91

def dirty_pincode(real_pincode, dirt_prob=0.02):
    """Pincode entry errors."""
    if random.random() < dirt_prob:
        d = random.random()
        if d < 0.4:
            return None                                 # missing
        elif d < 0.7:
            return real_pincode[:5]                     # truncated (5 digits)
        elif d < 0.85:
            return real_pincode + str(random.randint(0, 9))  # extra digit
        else:
            return real_pincode.replace('0', 'O')       # letter O instead of zero
    return real_pincode

def dirty_address(pincode, dirt_prob=0.08):
    """Generate addresses with inconsistent formatting."""
    flat = random.choice(['Flat', 'Apt', 'Apartment', 'House', 'H.No.', '#', 'Plot'])
    flat_no = random.randint(1, 999)
    street_types = ['Street', 'St.', 'St', 'Road', 'Rd.', 'Rd', 'Marg', 'Lane', 'Cross']
    street_name = random.choice(['MG', 'Gandhi', 'Nehru', 'Park', 'Main', 'Church',
                                  'Temple', 'Market', 'Station', 'Hospital'])
    locality = random.choice(['Andheri', 'Bandra', 'Koramangala', 'Indiranagar', 'Salt Lake',
                              'Banjara Hills', 'Sector 17', 'Whitefield', 'Powai', 'Saket'])
    addr = f"{flat} {flat_no}, {street_name} {random.choice(street_types)}, {locality}"
    
    if random.random() < dirt_prob:
        d = random.random()
        if d < 0.2:
            return None                                 # missing
        elif d < 0.4:
            return addr + ",,"                          # trailing commas
        elif d < 0.6:
            return "  " + addr.replace(", ", ",  ")     # whitespace mess
        elif d < 0.8:
            return addr.upper()                         # all caps
        else:
            return addr.replace(",", "")                # no commas at all
    return addr

# =====================================================================
# USER POOL GENERATION (with archetype-specific patterns)
# =====================================================================
print("\n[2/6] Generating user pool by archetype...")

# How many orders per archetype
orders_per_archetype = {k: int(N_ORDERS * v['prop']) for k, v in ARCHETYPES.items()}

# Users per archetype (orders / avg orders per user)
USERS_PER_ARCHETYPE = {
    'genuine':       (180_000, 1, 12),    # share matches, ~2.5 orders/user
    'rto_prone':     (16_000, 2, 8),      # decreased to match 8% share
    'fraud_device':  (1_600, 1, 5),       # decreased to match 1.2% share
    'fraud_address': (1_400, 1, 4),       # decreased to match 1.0% share
    'ambiguous':     (1_200, 1, 4),       # decreased
    'noise':         (700, 1, 6),         # decreased
}

users = []
user_id_counter = 100000  # Start at 100000 to look like real IDs

for archetype, (n_users, min_o, max_o) in USERS_PER_ARCHETYPE.items():
    for _ in range(n_users):
        first, last, gender = random_name()
        
        # Account age varies by archetype
        if archetype in ['fraud_device', 'fraud_address']:
            tenure_days = random.randint(0, 30)         # Fresh accounts
        elif archetype == 'rto_prone':
            tenure_days = random.randint(15, 400)
        elif archetype == 'ambiguous':
            tenure_days = random.randint(0, 200)
        else:
            tenure_days = int(np.clip(np.random.exponential(180), 1, 900))
        
        signup_date = REFERENCE_DATE - timedelta(days=tenure_days)
        
        # Verification status — fraud accounts often unverified
        if archetype in ['fraud_device', 'fraud_address']:
            email_verified = random.random() < 0.30
            phone_verified = random.random() < 0.50
        elif archetype == 'noise':
            email_verified = random.random() < 0.50
            phone_verified = random.random() < 0.60
        else:
            email_verified = random.random() < 0.88
            phone_verified = random.random() < 0.93
        
        users.append({
            'account_id': f"U{user_id_counter}",
            'first_name': dirty_name(first),
            'last_name': dirty_name(last),
            'email': dirty_email(first, last),
            'phone': dirty_phone(),
            'gender': gender,
            'signup_date': signup_date,
            'email_verified': email_verified,
            'phone_verified': phone_verified,
            'archetype': archetype  # Internal label — will be dropped before training
        })
        user_id_counter += 1

users_df = pd.DataFrame(users)
print(f"  → {len(users_df):,} users created")
print(f"     Archetype split: {dict(users_df['archetype'].value_counts())}")

# =====================================================================
# DEVICE POOL — with seeded device farm rings
# =====================================================================
print("\n[3/6] Generating device pool with seeded fraud rings...")

# Genuine + RTO-prone + ambiguous + noise users get mostly unique devices
# Fraud_device users SHARE devices in rings (5-15 accounts per device)

def random_device_id():
    return ''.join(random.choices(string.hexdigits.upper(), k=16))

device_records = []
account_to_device = {}  # primary device per account

# Step 1: Genuine, RTO-prone, ambiguous, noise — mostly unique devices
non_fraud_users = users_df[~users_df['archetype'].isin(['fraud_device'])]['account_id'].tolist()

# 5% of legit users actually share device with a family member (1-3 accounts/device)
n_family_shared = int(len(non_fraud_users) * 0.05)
family_groups = []
remaining_users = non_fraud_users.copy()
random.shuffle(remaining_users)
i = 0
while i < n_family_shared and len(remaining_users) > 3:
    grp_size = random.randint(2, 3)
    grp = [remaining_users.pop() for _ in range(grp_size)]
    family_groups.append(grp)
    i += grp_size

# Assign devices for family groups (shared)
for grp in family_groups:
    shared_device = random_device_id()
    for acct in grp:
        account_to_device[acct] = shared_device

# Assign unique devices to remaining non-fraud users
for acct in remaining_users:
    account_to_device[acct] = random_device_id()

# Step 2: Device farm rings — multiple accounts per device
fraud_device_users = users_df[users_df['archetype'] == 'fraud_device']['account_id'].tolist()
n_device_rings = max(1, len(fraud_device_users) // 10)  # ~10 accounts per ring
ring_size_dist = np.random.choice([5, 7, 10, 12, 15], size=n_device_rings,
                                   p=[0.15, 0.30, 0.30, 0.15, 0.10])

idx = 0
for ring_id, ring_size in enumerate(ring_size_dist):
    ring_device = random_device_id()
    end_idx = min(idx + ring_size, len(fraud_device_users))
    for acct in fraud_device_users[idx:end_idx]:
        account_to_device[acct] = ring_device
    idx = end_idx
    if idx >= len(fraud_device_users):
        break
# Remaining fraud_device users get unique devices (lone wolves)
for acct in fraud_device_users[idx:]:
    account_to_device[acct] = random_device_id()

# Build devices_df with metadata
unique_devices = set(account_to_device.values())
OS_OPTIONS = ['Android 13', 'Android 12', 'Android 14', 'iOS 17', 'iOS 16', 'Windows 11', 'macOS 14']
device_rows = []
for did in unique_devices:
    device_rows.append({
        'device_id': did,
        'os': random.choice(OS_OPTIONS),
        'first_seen': REFERENCE_DATE - timedelta(days=random.randint(1, 600)),
        'fingerprint_confidence': random.choice(['high', 'medium', 'low'])
    })
devices_df = pd.DataFrame(device_rows)
print(f"  → {len(devices_df):,} unique devices")
print(f"     Device farm rings: {n_device_rings}, total ring accounts: {len(fraud_device_users)}")
print(f"     Family-shared devices: {len(family_groups)} groups")

# =====================================================================
# ADDRESS POOL — with seeded address ring clusters
# =====================================================================
print("\n[4/6] Generating address pool with seeded address rings...")

# Same pattern: fraud_address users cluster on shared delivery addresses
account_to_address = {}
address_records = []

# Non-address-fraud users: mostly unique addresses, archetype determines pincode tier
non_addr_fraud = users_df[users_df['archetype'] != 'fraud_address']

for _, user in non_addr_fraud.iterrows():
    arch = user['archetype']
    # Genuine: balanced across tiers. RTO-prone: Tier 3/4 heavy. Etc.
    if arch == 'rto_prone':
        tier = np.random.choice([1, 2, 3, 4], p=[0.05, 0.15, 0.40, 0.40])
    elif arch == 'fraud_device':
        tier = np.random.choice([1, 2, 3, 4], p=[0.10, 0.20, 0.40, 0.30])
    elif arch == 'ambiguous':
        tier = np.random.choice([1, 2, 3, 4], p=[0.15, 0.30, 0.30, 0.25])
    elif arch == 'noise':
        tier = np.random.choice([1, 2, 3, 4], p=[0.25, 0.25, 0.25, 0.25])
    else:  # genuine
        tier = np.random.choice([1, 2, 3, 4], p=[0.30, 0.35, 0.25, 0.10])
    
    pc = random.choice(pincodes_by_tier[tier])
    addr_id = f"A{len(address_records) + 100000}"
    address_records.append({
        'address_id': addr_id,
        'pincode': dirty_pincode(pc),
        'true_pincode': pc,  # for internal joining; will be dropped
        'address_text': dirty_address(pc),
        'tier': tier
    })
    account_to_address[user['account_id']] = addr_id

# Address ring fraud: clusters of accounts share same address
fraud_addr_users = users_df[users_df['archetype'] == 'fraud_address']['account_id'].tolist()
n_addr_rings = max(1, len(fraud_addr_users) // 12)  # ~12 accounts per ring
addr_ring_sizes = np.random.choice([8, 12, 15, 20, 25], size=n_addr_rings,
                                    p=[0.20, 0.30, 0.25, 0.15, 0.10])

idx = 0
for ring_id, rsize in enumerate(addr_ring_sizes):
    # Address rings tend to be in tier 3-4 areas (cheap real estate, less scrutiny)
    tier = np.random.choice([2, 3, 4], p=[0.20, 0.40, 0.40])
    pc = random.choice(pincodes_by_tier[tier])
    shared_addr_id = f"A{len(address_records) + 100000}"
    address_records.append({
        'address_id': shared_addr_id,
        'pincode': dirty_pincode(pc),
        'true_pincode': pc,
        'address_text': dirty_address(pc),
        'tier': tier
    })
    end_idx = min(idx + rsize, len(fraud_addr_users))
    for acct in fraud_addr_users[idx:end_idx]:
        account_to_address[acct] = shared_addr_id
    idx = end_idx
    if idx >= len(fraud_addr_users):
        break
# Lone wolves
for acct in fraud_addr_users[idx:]:
    addr_id = f"A{len(address_records) + 100000}"
    tier = np.random.choice([2, 3, 4], p=[0.30, 0.40, 0.30])
    pc = random.choice(pincodes_by_tier[tier])
    address_records.append({
        'address_id': addr_id,
        'pincode': dirty_pincode(pc),
        'true_pincode': pc,
        'address_text': dirty_address(pc),
        'tier': tier
    })
    account_to_address[acct] = addr_id

addresses_df = pd.DataFrame(address_records)
print(f"  → {len(addresses_df):,} unique addresses")
print(f"     Address rings: {n_addr_rings}, total ring accounts: {len(fraud_addr_users)}")

# =====================================================================
# ORDER GENERATION — the main event (500K rows)
# =====================================================================
print("\n[5/6] Generating 500K orders (this takes a moment)...")

PAYMENT_METHODS = ['COD', 'UPI', 'Credit Card', 'Debit Card', 'Net Banking', 'Wallet']
PAYMENT_DIST = {
    'genuine':       [0.45, 0.30, 0.10, 0.08, 0.04, 0.03],
    'rto_prone':     [0.75, 0.15, 0.04, 0.03, 0.02, 0.01],   # Heavy COD users
    'fraud_device':  [0.85, 0.08, 0.03, 0.02, 0.01, 0.01],   # COD heavy (scammer pattern)
    'fraud_address': [0.88, 0.06, 0.02, 0.02, 0.01, 0.01],
    'ambiguous':     [0.50, 0.25, 0.10, 0.08, 0.04, 0.03],
    'noise':         [0.40, 0.25, 0.12, 0.10, 0.08, 0.05],
}

# Pre-compute archetype-keyed user list for fast sampling
users_by_archetype = {a: users_df[users_df['archetype'] == a].to_dict('records')
                      for a in ARCHETYPES.keys()}

# How many orders we need per archetype
target_orders = {a: int(N_ORDERS * v['prop']) for a, v in ARCHETYPES.items()}
# Adjust to exactly 500K
diff = N_ORDERS - sum(target_orders.values())
target_orders['genuine'] += diff

print(f"  Order plan: {target_orders}")

orders = []
outcomes = []
order_id_counter = 1000000

# Generate orders per archetype
for archetype, n_target in target_orders.items():
    pool = users_by_archetype[archetype]
    pool_size = len(pool)
    arch_meta = ARCHETYPES[archetype]
    pay_probs = PAYMENT_DIST[archetype]
    
    print(f"  Generating {n_target:,} orders for archetype '{archetype}'...")
    
    # Vectorized random draws
    user_indices = np.random.randint(0, pool_size, size=n_target)
    pay_choices = np.random.choice(PAYMENT_METHODS, size=n_target, p=pay_probs)
    days_offset = np.random.randint(0, 365, size=n_target)
    
    # Order values — log-normal, archetype-dependent
    if archetype in ['fraud_device', 'fraud_address']:
        # High-value bias for fraud
        values = np.clip(np.random.lognormal(mean=8.2, sigma=0.9, size=n_target), 200, 80000)
    elif archetype == 'rto_prone':
        values = np.clip(np.random.lognormal(mean=7.0, sigma=0.7, size=n_target), 200, 15000)
    else:
        values = np.clip(np.random.lognormal(mean=7.3, sigma=0.8, size=n_target), 100, 40000)
    values = np.round(values, 0)
    
    # Session durations (in seconds) — fraud is FAST (bot-like)
    if archetype in ['fraud_device', 'fraud_address']:
        sessions = np.clip(np.random.exponential(scale=25, size=n_target), 5, 600)
    elif archetype == 'noise':
        sessions = np.clip(np.random.exponential(scale=200, size=n_target), 10, 3600)
    else:
        sessions = np.clip(np.random.exponential(scale=180, size=n_target) + 30, 30, 3600)
    sessions = sessions.astype(int)
    
    # VPN usage
    if archetype in ['fraud_device', 'fraud_address']:
        vpn_flags = np.random.random(n_target) < 0.45
    elif archetype == 'ambiguous':
        vpn_flags = np.random.random(n_target) < 0.15
    else:
        vpn_flags = np.random.random(n_target) < 0.04
    
    # Outcome rolls — archetype determines base probabilities
    rto_rolls = np.random.random(n_target) < arch_meta['rto_rate']
    fraud_rolls = np.random.random(n_target) < arch_meta['fraud_rate']
    
    for i in range(n_target):
        user = pool[user_indices[i]]
        order_date = REFERENCE_DATE - timedelta(days=int(days_offset[i]),
                                                 hours=random.randint(0, 23),
                                                 minutes=random.randint(0, 59))
        # Some timestamp dirt — ~0.5% have impossible dates (clock skew bugs)
        if random.random() < 0.005:
            order_date = REFERENCE_DATE + timedelta(days=random.randint(1, 30))
        
        # ~0.3% have suspicious extra-zero data entry errors
        order_value = float(values[i])
        if random.random() < 0.003:
            order_value = order_value * 10  # extra zero typo
        
        order_id = f"ORD{order_id_counter}"
        order_id_counter += 1
        
        device_id = account_to_device.get(user['account_id'], random_device_id())
        # Device dirt: some IDs are inconsistently cased
        if random.random() < 0.05:
            device_id = device_id.lower()
        
        address_id = account_to_address.get(user['account_id'])
        
        orders.append({
            'order_id': order_id,
            'account_id': user['account_id'],
            'device_id': device_id,
            'address_id': address_id,
            'payment_method': pay_choices[i],
            'order_value_inr': order_value,
            'session_duration_sec': int(sessions[i]),
            'vpn_detected': bool(vpn_flags[i]),
            'order_timestamp': order_date,
            'name_on_payment': None,  # Filled below
            '_archetype': archetype  # Internal — drop before training
        })
        
        # Name on payment — usually matches, but mismatches in fraud
        if archetype in ['fraud_device', 'fraud_address'] and random.random() < 0.55:
            # Mismatch — totally different person
            fname, lname, _ = random_name()
            name_on_payment = f"{fname} {lname}"
        elif archetype == 'ambiguous' and random.random() < 0.25:
            # Family member (likely match on last name)
            fname, _, _ = random_name()
            name_on_payment = f"{fname} {user['last_name']}".strip()
        elif random.random() < 0.03:
            # Random benign mismatch
            fname, lname, _ = random_name()
            name_on_payment = f"{fname} {lname}"
        else:
            # Match
            name_on_payment = f"{user['first_name']} {user['last_name']}".strip()
        orders[-1]['name_on_payment'] = dirty_name(name_on_payment, dirt_prob=0.04)
        
        # Outcome label — RTO and fraud can co-occur
        is_rto = bool(rto_rolls[i])
        is_fraud = bool(fraud_rolls[i])
        # Fraud orders disproportionately also become RTO
        if is_fraud and not is_rto and random.random() < 0.40:
            is_rto = True
        # Successful delivery if neither
        delivered = not (is_rto or is_fraud)
        
        outcomes.append({
            'order_id': order_id,
            'was_delivered': delivered,
            'was_rto': is_rto,
            'was_fraud_confirmed': is_fraud,
            'chargeback_filed': is_fraud and (pay_choices[i] in ['Credit Card', 'Debit Card']) and random.random() < 0.6
        })

orders_df = pd.DataFrame(orders)
outcomes_df = pd.DataFrame(outcomes)

# Inject ~0.1% duplicate orders (real data has these from retry bugs)
n_dupes = int(N_ORDERS * 0.001)
dup_indices = np.random.choice(len(orders_df), size=n_dupes, replace=False)
duplicates = orders_df.iloc[dup_indices].copy()
orders_df = pd.concat([orders_df, duplicates], ignore_index=True)

# Inject ~0.2% rows with NULL order values (real data corruption)
null_indices = np.random.choice(len(orders_df), size=int(len(orders_df) * 0.002), replace=False)
orders_df.loc[null_indices, 'order_value_inr'] = np.nan

# Inject ~0.3% NULL session durations
null_idx2 = np.random.choice(len(orders_df), size=int(len(orders_df) * 0.003), replace=False)
orders_df.loc[null_idx2, 'session_duration_sec'] = np.nan

print(f"  → {len(orders_df):,} orders generated (incl. {n_dupes} intentional duplicates)")
print(f"     Outcomes: delivered={outcomes_df['was_delivered'].sum():,}, "
      f"rto={outcomes_df['was_rto'].sum():,}, "
      f"fraud={outcomes_df['was_fraud_confirmed'].sum():,}")

# =====================================================================
# SAVE ALL TABLES
# =====================================================================
print("\n[6/6] Saving raw (dirty) data...")

users_out = users_df.drop(columns=['archetype']).copy()  # Keep archetype hidden
users_out.to_csv(f"{OUT_DIR}/users.csv", index=False)

devices_df.to_csv(f"{OUT_DIR}/devices.csv", index=False)

addresses_out = addresses_df.drop(columns=['true_pincode']).copy()
addresses_out.to_csv(f"{OUT_DIR}/addresses.csv", index=False)

orders_out = orders_df.drop(columns=['_archetype']).copy()
orders_out.to_csv(f"{OUT_DIR}/orders.csv", index=False)

outcomes_df.to_csv(f"{OUT_DIR}/order_outcomes.csv", index=False)

pincode_df.to_csv(f"{OUT_DIR}/pincode_history.csv", index=False)

# Save the hidden archetype labels separately — used for validation only
archetype_labels = users_df[['account_id', 'archetype']].copy()
archetype_labels.to_csv(f"{OUT_DIR}/_archetype_labels.csv", index=False)

print(f"\n✓ Raw dirty data written to {OUT_DIR}/")
print(f"  Files:")
for f in sorted(os.listdir(OUT_DIR)):
    size_mb = os.path.getsize(f"{OUT_DIR}/{f}") / 1024 / 1024
    print(f"    {f:35s} {size_mb:>8.1f} MB")

print("\n" + "=" * 70)
print("STAGE 1 COMPLETE — proceeding to cleaning layer next")
print("=" * 70)

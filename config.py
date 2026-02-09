"""
Configuration file for VM scheduling simulation
"""
import time
import os

# ==================== Random Seed ====================
RANDOM_SEED = None  # True random

# ==================== Host Configuration ====================
NUM_HOSTS = 200              # Number of hosts
HOST_CPU = 80                # CPU cores per host
HOST_MEM = 320               # Memory (GB) per host
HOST_DISK = 5000             # Storage (GB) per host
NUMA_NODES_PER_HOST = 2      # NUMA nodes per host
# Each NUMA node: (40 cores, 160GB, 2500GB)

# ==================== VM Spec Pool ====================
VM_SPECS = [
    # Small specs (<8C) - highest proportion - 减少2GB内存配置
    (1, 4, 10),      # 1c4g10g (从2g改为4g)
    (2, 4, 20),      # 2c4g20g
    (2, 8, 40),      # 2c8g40g (从4g改为8g)
    (4, 8, 100),     # 4c8g100g
    (4, 16, 200),    # 4c16g200g
    (6, 12, 150),    # 6c12g150g
    (6, 24, 300),    # 6c24g300g
    (8, 16, 200),    # 8c16g200g (新增)
    (8, 32, 400),    # 8c32g400g (新增)
    
    # Medium specs (8-32C)
    (10, 20, 200),   # 10c20g200g
    (10, 40, 400),   # 10c40g400g
    (16, 32, 400),   # 16c32g400g
    (16, 64, 800),   # 16c64g800g
    (20, 40, 500),   # 20c40g500g
    (20, 80, 1000),  # 20c80g1000g
    (32, 64, 800),   # 32c64g800g
    (32, 128, 1600), # 32c128g1600g
    
    # Sub-large spec
    (48, 96, 500),   # 48c96g500g
    
    # Large spec
    (64, 128, 1024), # 64c128g1024g
]

# Spec classification thresholds
SPEC_LARGE = 64      # Large spec CPU threshold
SPEC_SUB_LARGE = 48  # Sub-large spec CPU threshold
SPEC_SMALL = 8       # Small spec CPU threshold

# ==================== Timeslot and Request Configuration ====================
NUM_TIMESLOTS = 200                    # Total number of timeslots
NORMAL_REQUEST_MIN = 15                # Normal timeslot request lower bound (从20降到15)
NORMAL_REQUEST_MAX = 80                # Normal timeslot request upper bound (从150降到80)
HIGH_CONCURRENCY_PROBABILITY = 0.10    # High concurrency timeslot probability (从0.15降到0.10)
HIGH_CONCURRENCY_MIN = 80              # High concurrency request lower bound (从100降到80)
HIGH_CONCURRENCY_MAX = 500             # High concurrency request upper bound (从1000降到500)
HIGH_CONCURRENCY_REPEAT_RATIO = 0.6    # Repeat spec ratio in high concurrency
HIGH_CONCURRENCY_REPEAT_SPEC_MAX = 4   # Max CPU for repeat spec in high concurrency

# ==================== VM Lifecycle Configuration ====================
VM_LIFETIME_MEAN = 25        # Mean VM lifetime (timeslots) - 从30降到25
VM_LIFETIME_STD = 6          # Standard deviation of VM lifetime - 从8降到6
VM_LIFETIME_MIN = 1          # Minimum VM lifetime

# ==================== Scheduling Algorithm Configuration ====================
NUM_WORKERS = 16                 # Number of concurrent workers
RECENT_TIMESLOTS = 10            # Recent timeslot window
RECENT_WEIGHT_DIVISOR = 200      # Recent weight divisor
NUMA_THRESHOLD = 12              # NUMA single node CPU threshold (<12c single NUMA, >=12c dual NUMA)
TOP_K_CANDIDATES = 10            # Final candidate set size (for baseline algorithms)
INITIAL_K = 10                   # Initial K value for adaptive K algorithm
PAGE_SIZE = 100                  # Page size for filtering

# Resource balance weights
WEIGHT_CPU = 0.4
WEIGHT_MEM = 0.3
WEIGHT_DISK = 0.3

# Fragmentation configuration
FRAGMENT_SPEC_HOST = 64          # Host fragmentation spec
FRAGMENT_SPEC_NUMA = 32          # NUMA fragmentation spec
FRAGMENT_WEIGHT = 1.0            # Fragmentation penalty weight (kept for baseline algorithms)

# Spec matching tiers (static partitioning by host ID)
LARGE_SPEC_HOST_RATIO = 0.15     # First 15% hosts (0-29) for large spec
SUB_LARGE_SPEC_HOST_RATIO = 0.15 # Middle 15% hosts (30-59) for sub-large spec
# Remaining 70% hosts (60-199) for other specs

# Spec matching priority
MATCH_PRIORITY_LARGE = 0         # Large spec match
MATCH_PRIORITY_SUB_LARGE = 1     # Sub-large spec match
MATCH_PRIORITY_OTHER = 2         # Other spec match

# ==================== Ours Algorithm Configuration ====================
# Multi-weight sorting configuration
WEIGHT_LABEL_MATCH = 0.3         # Label matching weight (weakened from baseline)
WEIGHT_PERFECT_FIT = 5.0         # Perfect fit bonus (high priority when fragmentation = 0)
WEIGHT_STATE_SCORE = 1.0         # State score weight
WEIGHT_FRAGMENTATION = 2.0       # Fragmentation penalty weight (reversed: lower frag is better)

# State score alpha - dynamic based on concurrency
# alpha = 10 * concurrent_count / (current_requests / num_hosts * 3)
DYNAMIC_ALPHA_BASE = 10.0
DYNAMIC_ALPHA_TOLERANCE = 3.0    # Tolerance factor for concurrent count

# ==================== Output Configuration ====================
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), 'results')  # Output directory for results

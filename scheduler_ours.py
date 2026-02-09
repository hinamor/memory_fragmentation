"""
Ours: Optimized scheduling algorithm with:
- Estimated resource filtering (not stale resources)
- Multi-weight comprehensive sorting (label matching + perfect fit + state score + fragmentation)
- Dynamic alpha for state_score
- Adaptive K
"""
import random
from typing import List, Optional, Tuple, Dict
from collections import deque
import config
from request_gen import Host, Request, VM

def schedule_timeslot(hosts: List[Host], requests: List[Request], timeslot: int) -> dict:
    """
    Schedule all requests in a timeslot using 16 workers with shared state
    
    Returns: {
        'conflicts': int,
        'rejections': int,
        'allocated': int,
    }
    """
    # Initialize shared state table at the beginning of timeslot
    shared_state = initialize_shared_state(hosts)
    
    # Distribute requests to 16 worker queues
    worker_queues = [deque() for _ in range(config.NUM_WORKERS)]
    for i, req in enumerate(requests):
        worker_queues[i % config.NUM_WORKERS].append(req)
    
    conflicts = 0
    rejections = 0
    allocated = 0
    
    # Adaptive K
    K = config.INITIAL_K
    
    # Calculate dynamic alpha based on total requests
    total_requests = len(requests)
    expected_concurrent = total_requests / config.NUM_HOSTS * config.DYNAMIC_ALPHA_TOLERANCE
    
    # Process until all queues are empty
    while any(q for q in worker_queues):
        # 16 workers make decisions (sequential simulation of concurrent)
        decisions = []
        for worker_id, queue in enumerate(worker_queues):
            if queue:
                req = queue[0]  # Peek
                decision = allocate_request(req, hosts, timeslot, shared_state, K, expected_concurrent)
                decisions.append((worker_id, req, decision))
            else:
                decisions.append((worker_id, None, None))
        
        # Randomize decision order
        random.shuffle(decisions)
        
        # Try to allocate in randomized order
        round_has_conflict = False
        for worker_id, req, decision in decisions:
            if req is None:
                continue
            
            if decision is None:
                # Rejection
                worker_queues[worker_id].popleft()
                rejections += 1
                # No need to update shared state since decision is None
            else:
                # Try to allocate
                host_id, numa_ids = decision
                success = try_allocate(hosts[host_id], req, numa_ids, timeslot)
                
                # Decrement concurrent count and update estimated resources
                shared_state[host_id]['concurrent_count'] -= 1
                update_estimated_resources_actual(shared_state, hosts[host_id])
                
                if success:
                    worker_queues[worker_id].popleft()
                    allocated += 1
                else:
                    # Conflict, keep in queue
                    conflicts += 1
                    round_has_conflict = True
        
        # Adjust K based on whether there was conflict in this round
        if round_has_conflict:
            K = min(K * 2, config.NUM_HOSTS)
        else:
            K = max(K - 1, 1)
    
    return {
        'conflicts': conflicts,
        'rejections': rejections,
        'allocated': allocated
    }

def initialize_shared_state(hosts: List[Host]) -> Dict:
    """
    Initialize shared state table with current resource usage
    
    Returns: {
        host_id: {
            'concurrent_count': 0,
            'estimated_resources': {
                'numa0_cpu': used/total,
                'numa0_mem': used/total,
                'numa0_disk': used/total,
                'numa1_cpu': used/total,
                'numa1_mem': used/total,
                'numa1_disk': used/total,
            }
        }
    }
    """
    shared_state = {}
    for host in hosts:
        estimated_resources = {}
        for i, numa in enumerate(host.numa_nodes):
            estimated_resources[f'numa{i}_cpu'] = numa.used_cpu / numa.total_cpu
            estimated_resources[f'numa{i}_mem'] = numa.used_mem / numa.total_mem
            estimated_resources[f'numa{i}_disk'] = numa.used_disk / numa.total_disk
        
        shared_state[host.host_id] = {
            'concurrent_count': 0,
            'estimated_resources': estimated_resources
        }
    
    return shared_state

def update_estimated_resources_predicted(shared_state: Dict, host_id: int, request: Request, numa_ids: List[int]):
    """
    Update estimated resources after decision (before actual allocation)
    Based on predicted allocation
    """
    state = shared_state[host_id]
    est_res = state['estimated_resources']
    
    if len(numa_ids) == 1:
        # Single NUMA: update the selected NUMA
        numa_id = numa_ids[0]
        est_res[f'numa{numa_id}_cpu'] += request.cpu / (config.HOST_CPU // config.NUMA_NODES_PER_HOST)
        est_res[f'numa{numa_id}_mem'] += request.mem / (config.HOST_MEM // config.NUMA_NODES_PER_HOST)
        est_res[f'numa{numa_id}_disk'] += request.disk / (config.HOST_DISK // config.NUMA_NODES_PER_HOST)
    else:
        # Dual NUMA: update both NUMAs
        half_cpu = request.cpu // 2
        half_mem = request.mem // 2
        half_disk = request.disk // 2
        for numa_id in numa_ids:
            est_res[f'numa{numa_id}_cpu'] += half_cpu / (config.HOST_CPU // config.NUMA_NODES_PER_HOST)
            est_res[f'numa{numa_id}_mem'] += half_mem / (config.HOST_MEM // config.NUMA_NODES_PER_HOST)
            est_res[f'numa{numa_id}_disk'] += half_disk / (config.HOST_DISK // config.NUMA_NODES_PER_HOST)

def update_estimated_resources_actual(shared_state: Dict, host: Host):
    """
    Update estimated resources with actual resource usage after allocation attempt
    """
    state = shared_state[host.host_id]
    est_res = state['estimated_resources']
    
    for i, numa in enumerate(host.numa_nodes):
        est_res[f'numa{i}_cpu'] = numa.used_cpu / numa.total_cpu
        est_res[f'numa{i}_mem'] = numa.used_mem / numa.total_mem
        est_res[f'numa{i}_disk'] = numa.used_disk / numa.total_disk

def can_fit_estimated(shared_state: Dict, host: Host, request: Request) -> bool:
    """
    Check if host can fit request based on estimated resources (not stale actual resources)
    """
    state = shared_state[host.host_id]
    est_res = state['estimated_resources']
    
    # Calculate estimated available resources
    for i in range(config.NUMA_NODES_PER_HOST):
        numa_total_cpu = config.HOST_CPU // config.NUMA_NODES_PER_HOST
        numa_total_mem = config.HOST_MEM // config.NUMA_NODES_PER_HOST
        numa_total_disk = config.HOST_DISK // config.NUMA_NODES_PER_HOST
        
        est_free_cpu = numa_total_cpu * (1 - est_res[f'numa{i}_cpu'])
        est_free_mem = numa_total_mem * (1 - est_res[f'numa{i}_mem'])
        est_free_disk = numa_total_disk * (1 - est_res[f'numa{i}_disk'])
    
    # Check if host has enough total resources
    total_est_free_cpu = sum((config.HOST_CPU // config.NUMA_NODES_PER_HOST) * (1 - est_res[f'numa{i}_cpu']) 
                             for i in range(config.NUMA_NODES_PER_HOST))
    total_est_free_mem = sum((config.HOST_MEM // config.NUMA_NODES_PER_HOST) * (1 - est_res[f'numa{i}_mem']) 
                             for i in range(config.NUMA_NODES_PER_HOST))
    total_est_free_disk = sum((config.HOST_DISK // config.NUMA_NODES_PER_HOST) * (1 - est_res[f'numa{i}_disk']) 
                              for i in range(config.NUMA_NODES_PER_HOST))
    
    return (total_est_free_cpu >= request.cpu and 
            total_est_free_mem >= request.mem and 
            total_est_free_disk >= request.disk)

def allocate_request(request: Request, hosts: List[Host], timeslot: int, shared_state: Dict, 
                    K: int, expected_concurrent: float) -> Optional[Tuple[int, List[int]]]:
    """
    Make allocation decision for a single request using shared state with optimized multi-weight sorting
    
    Returns: (host_id, numa_ids) or None (rejection)
    """
    # Step 1: Filter using ESTIMATED resources (not stale actual resources)
    candidates = []
    for host in hosts:
        if can_fit_estimated(shared_state, host, request):
            candidates.append(host)
    
    if not candidates:
        return None
    
    # Limit to PAGE_SIZE for efficiency (simulate paging)
    if len(candidates) > config.PAGE_SIZE:
        # Sort by some basic criteria first, then take top PAGE_SIZE
        candidates_scored = []
        for host in candidates:
            # Simple score: free resources
            free_ratio = (host.free_cpu() / host.total_cpu + 
                         host.free_mem() / host.total_mem + 
                         host.free_disk() / host.total_disk) / 3
            candidates_scored.append((host, free_ratio))
        candidates_scored.sort(key=lambda x: x[1], reverse=True)
        candidates = [h for h, _ in candidates_scored[:config.PAGE_SIZE]]
    
    # Step 2: NUMA filtering first (to determine which NUMAs will be used)
    numa_candidates = []
    for host in candidates:
        if request.cpu < config.NUMA_THRESHOLD:
            # Single NUMA: choose the NUMA with minimum CPU usage
            best_numa = min(host.numa_nodes, key=lambda n: n.used_cpu)
            if best_numa.can_fit(request.cpu, request.mem, request.disk):
                numa_candidates.append((host, [best_numa.numa_id]))
        else:
            # Dual NUMA: split evenly
            half_cpu = request.cpu // 2
            half_mem = request.mem // 2
            half_disk = request.disk // 2
            if all(numa.can_fit(half_cpu, half_mem, half_disk) for numa in host.numa_nodes):
                numa_candidates.append((host, [0, 1]))
    
    if not numa_candidates:
        return None
    
    # Step 3: Calculate all weights for comprehensive sorting
    large_boundary = int(config.NUM_HOSTS * config.LARGE_SPEC_HOST_RATIO)
    sub_large_boundary = large_boundary + int(config.NUM_HOSTS * config.SUB_LARGE_SPEC_HOST_RATIO)
    
    # Request's spec matching priority
    if request.cpu == config.SPEC_LARGE:
        req_match_priority = config.MATCH_PRIORITY_LARGE
    elif request.cpu == config.SPEC_SUB_LARGE:
        req_match_priority = config.MATCH_PRIORITY_SUB_LARGE
    else:
        req_match_priority = config.MATCH_PRIORITY_OTHER
    
    def get_match_priority(host):
        if host.host_id < large_boundary:
            return config.MATCH_PRIORITY_LARGE
        elif host.host_id < sub_large_boundary:
            return config.MATCH_PRIORITY_SUB_LARGE
        else:
            return config.MATCH_PRIORITY_OTHER
    
    # Calculate dynamic alpha for this timeslot
    dynamic_alpha = config.DYNAMIC_ALPHA_BASE / max(expected_concurrent, 1.0)
    
    comprehensive_candidates = []
    for host, numa_ids in numa_candidates:
        # 1. Label matching score (normalized to 0-1, lower difference is better)
        host_match_priority = get_match_priority(host)
        label_match_distance = abs(host_match_priority - req_match_priority)
        label_match_score = 1.0 - (label_match_distance / 2.0)  # Normalize to 0-1
        
        # 2. Perfect fit bonus (check if allocation results in zero fragmentation)
        simulated_free_cpu = host.free_cpu() - request.cpu
        fragmentation_after = simulated_free_cpu % config.FRAGMENT_SPEC_HOST
        perfect_fit_score = 1.0 if fragmentation_after == 0 else 0.0
        
        # 3. State score (lower is better, so we'll negate it for consistent "higher is better")
        state = shared_state[host.host_id]
        concurrent_count = state['concurrent_count']
        estimated_res_sum = sum(state['estimated_resources'].values())
        state_score = dynamic_alpha * concurrent_count + estimated_res_sum
        # Normalize: assume max state_score could be around 10-20, normalize to 0-1 and invert
        normalized_state_score = max(0, 1.0 - (state_score / 20.0))
        
        # 4. Fragmentation score (lower fragmentation is better, so invert)
        frag_rate = (simulated_free_cpu % config.FRAGMENT_SPEC_HOST) / host.total_cpu
        # Normalize: max frag_rate is ~0.8 (64/80), invert so lower frag = higher score
        fragmentation_score = 1.0 - frag_rate / 0.8
        
        # 5. Comprehensive weighted score (higher is better)
        comprehensive_score = (
            config.WEIGHT_LABEL_MATCH * label_match_score +
            config.WEIGHT_PERFECT_FIT * perfect_fit_score +
            config.WEIGHT_STATE_SCORE * normalized_state_score +
            config.WEIGHT_FRAGMENTATION * fragmentation_score
        )
        
        comprehensive_candidates.append((host, numa_ids, comprehensive_score, 
                                        label_match_score, perfect_fit_score, 
                                        state_score, fragmentation_score))
    
    # Step 4: Sort by comprehensive score (higher is better)
    comprehensive_candidates.sort(key=lambda x: x[2], reverse=True)
    
    # Step 5: TopK random selection (K is adaptive)
    k = min(K, len(comprehensive_candidates))
    selected = random.choice(comprehensive_candidates[:k])
    
    # Update shared state: increment concurrent count and update estimated resources
    host_id = selected[0].host_id
    numa_ids = selected[1]
    shared_state[host_id]['concurrent_count'] += 1
    update_estimated_resources_predicted(shared_state, host_id, request, numa_ids)
    
    return (host_id, numa_ids)

def try_allocate(host: Host, request: Request, numa_ids: List[int], timeslot: int) -> bool:
    """
    Try to allocate request to host on specified NUMA nodes
    
    Returns: True if successful, False if conflict
    """
    if len(numa_ids) == 1:
        # Single NUMA
        numa = host.numa_nodes[numa_ids[0]]
        if not numa.can_fit(request.cpu, request.mem, request.disk):
            return False
        
        # Allocate
        vm = VM(
            vm_id=f"vm_{timeslot}_{request.request_id}",
            cpu=request.cpu,
            mem=request.mem,
            disk=request.disk,
            created_timeslot=timeslot,
            host_id=host.host_id,
            numa_ids=numa_ids,
            lifetime=request.lifetime
        )
        numa.allocate(vm)
        host.vms.append(vm)
        
    else:
        # Dual NUMA
        half_cpu = request.cpu // 2
        half_mem = request.mem // 2
        half_disk = request.disk // 2
        
        if not all(host.numa_nodes[nid].can_fit(half_cpu, half_mem, half_disk) for nid in numa_ids):
            return False
        
        # Allocate (create two VMs for dual NUMA)
        for nid in numa_ids:
            vm = VM(
                vm_id=f"vm_{timeslot}_{request.request_id}_numa{nid}",
                cpu=half_cpu,
                mem=half_mem,
                disk=half_disk,
                created_timeslot=timeslot,
                host_id=host.host_id,
                numa_ids=[nid],
                lifetime=request.lifetime
            )
            host.numa_nodes[nid].allocate(vm)
            host.vms.append(vm)
    
    # Update recent allocations
    host.recent_allocations.append(1)
    
    return True

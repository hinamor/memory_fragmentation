"""
Baseline+FragWeight scheduling algorithm (with spec matching and fragmentation weight)
"""
import random
from typing import List, Optional, Tuple
from collections import deque
import config
from request_gen import Host, Request, VM

def schedule_timeslot(hosts: List[Host], requests: List[Request], timeslot: int) -> dict:
    """
    Schedule all requests in a timeslot using 16 workers
    
    Returns: {
        'conflicts': int,
        'rejections': int,
        'allocated': int,
    }
    """
    # Distribute requests to 16 worker queues
    worker_queues = [deque() for _ in range(config.NUM_WORKERS)]
    for i, req in enumerate(requests):
        worker_queues[i % config.NUM_WORKERS].append(req)
    
    conflicts = 0
    rejections = 0
    allocated = 0
    
    # Process until all queues are empty
    while any(q for q in worker_queues):
        # 16 workers make decisions (sequential simulation of concurrent)
        decisions = []
        for worker_id, queue in enumerate(worker_queues):
            if queue:
                req = queue[0]  # Peek
                decision = allocate_request(req, hosts, timeslot)
                decisions.append((worker_id, req, decision))
            else:
                decisions.append((worker_id, None, None))
        
        # Randomize decision order
        random.shuffle(decisions)
        
        # Try to allocate in randomized order
        for worker_id, req, decision in decisions:
            if req is None:
                continue
            
            if decision is None:
                # Rejection
                worker_queues[worker_id].popleft()
                rejections += 1
            else:
                # Try to allocate
                host_id, numa_ids = decision
                success = try_allocate(hosts[host_id], req, numa_ids, timeslot)
                if success:
                    worker_queues[worker_id].popleft()
                    allocated += 1
                else:
                    # Conflict, keep in queue
                    conflicts += 1
    
    return {
        'conflicts': conflicts,
        'rejections': rejections,
        'allocated': allocated
    }

def allocate_request(request: Request, hosts: List[Host], timeslot: int) -> Optional[Tuple[int, List[int]]]:
    """
    Make allocation decision for a single request
    
    Returns: (host_id, numa_ids) or None (rejection)
    """
    # Step 1: Basic resource filtering
    candidates = []
    for host in hosts:
        if host.can_fit(request.cpu, request.mem, request.disk):
            candidates.append(host)
    
    if not candidates:
        return None
    
    # Step 2: Weight calculation and sorting (with fragmentation penalty)
    weighted_candidates = []
    for host in candidates:
        # Resource balance score
        cpu_balance = host.free_cpu() / host.total_cpu
        mem_balance = host.free_mem() / host.total_mem
        disk_balance = host.free_disk() / host.total_disk
        balance_score = (config.WEIGHT_CPU * cpu_balance + 
                        config.WEIGHT_MEM * mem_balance + 
                        config.WEIGHT_DISK * disk_balance)
        
        # Recent allocation weight
        recent_count = sum(host.recent_allocations)
        recent_weight = 1 - (recent_count / config.RECENT_WEIGHT_DIVISOR)
        
        # Fragmentation penalty (simulate after allocation)
        simulated_free_cpu = host.free_cpu() - request.cpu
        fragmentation_penalty = (simulated_free_cpu % config.FRAGMENT_SPEC_HOST) / host.total_cpu
        
        # Combined weight (higher is better, fragmentation is penalty so subtract)
        weight = balance_score + recent_weight - (config.FRAGMENT_WEIGHT * fragmentation_penalty)
        
        weighted_candidates.append((host, weight))
    
    # Sort by weight descending
    weighted_candidates.sort(key=lambda x: x[1], reverse=True)
    
    # Step 3: NUMA filtering
    numa_candidates = []
    for host, weight in weighted_candidates:
        if request.cpu < config.NUMA_THRESHOLD:
            # Single NUMA: choose the NUMA with minimum CPU usage
            best_numa = min(host.numa_nodes, key=lambda n: n.used_cpu)
            if best_numa.can_fit(request.cpu, request.mem, request.disk):
                numa_candidates.append((host, [best_numa.numa_id], weight))
        else:
            # Dual NUMA: split evenly
            half_cpu = request.cpu // 2
            half_mem = request.mem // 2
            half_disk = request.disk // 2
            if all(numa.can_fit(half_cpu, half_mem, half_disk) for numa in host.numa_nodes):
                numa_candidates.append((host, [0, 1], weight))
    
    if not numa_candidates:
        return None
    
    # Step 4: Spec matching priority sorting
    large_boundary = int(config.NUM_HOSTS * config.LARGE_SPEC_HOST_RATIO)
    sub_large_boundary = large_boundary + int(config.NUM_HOSTS * config.SUB_LARGE_SPEC_HOST_RATIO)
    
    if request.cpu == config.SPEC_LARGE:
        match_priority = config.MATCH_PRIORITY_LARGE
    elif request.cpu == config.SPEC_SUB_LARGE:
        match_priority = config.MATCH_PRIORITY_SUB_LARGE
    else:
        match_priority = config.MATCH_PRIORITY_OTHER
    
    def get_match_priority(host):
        if host.host_id < large_boundary:
            return config.MATCH_PRIORITY_LARGE
        elif host.host_id < sub_large_boundary:
            return config.MATCH_PRIORITY_SUB_LARGE
        else:
            return config.MATCH_PRIORITY_OTHER
    
    # Sort by: match_priority ascending, then weight descending
    numa_candidates.sort(key=lambda x: (abs(get_match_priority(x[0]) - match_priority), -x[2]))
    
    # Step 5: TopK random selection
    k = min(config.TOP_K_CANDIDATES, len(numa_candidates))
    selected = random.choice(numa_candidates[:k])
    
    return (selected[0].host_id, selected[1])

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

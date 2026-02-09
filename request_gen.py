"""
Request generation and host initialization module
"""
import random
from collections import deque
from typing import List
import numpy as np
import config

class NUMANode:
    """NUMA node with resource tracking"""
    def __init__(self, numa_id):
        self.numa_id = numa_id
        self.total_cpu = config.HOST_CPU // config.NUMA_NODES_PER_HOST
        self.total_mem = config.HOST_MEM // config.NUMA_NODES_PER_HOST
        self.total_disk = config.HOST_DISK // config.NUMA_NODES_PER_HOST
        self.used_cpu = 0
        self.used_mem = 0
        self.used_disk = 0
        self.vms = []
    
    def free_cpu(self):
        return self.total_cpu - self.used_cpu
    
    def free_mem(self):
        return self.total_mem - self.used_mem
    
    def free_disk(self):
        return self.total_disk - self.used_disk
    
    def can_fit(self, cpu, mem, disk):
        return (self.free_cpu() >= cpu and 
                self.free_mem() >= mem and 
                self.free_disk() >= disk)
    
    def allocate(self, vm):
        self.used_cpu += vm.cpu
        self.used_mem += vm.mem
        self.used_disk += vm.disk
        self.vms.append(vm)
    
    def deallocate(self, vm):
        self.used_cpu -= vm.cpu
        self.used_mem -= vm.mem
        self.used_disk -= vm.disk
        self.vms.remove(vm)

class Host:
    """Host with two NUMA nodes"""
    def __init__(self, host_id):
        self.host_id = host_id
        self.numa_nodes = [NUMANode(i) for i in range(config.NUMA_NODES_PER_HOST)]
        self.vms = []
        self.recent_allocations = deque(maxlen=config.RECENT_TIMESLOTS)
        for _ in range(config.RECENT_TIMESLOTS):
            self.recent_allocations.append(0)
    
    @property
    def total_cpu(self):
        return config.HOST_CPU
    
    @property
    def total_mem(self):
        return config.HOST_MEM
    
    @property
    def total_disk(self):
        return config.HOST_DISK
    
    def used_cpu(self):
        return sum(numa.used_cpu for numa in self.numa_nodes)
    
    def used_mem(self):
        return sum(numa.used_mem for numa in self.numa_nodes)
    
    def used_disk(self):
        return sum(numa.used_disk for numa in self.numa_nodes)
    
    def free_cpu(self):
        return self.total_cpu - self.used_cpu()
    
    def free_mem(self):
        return self.total_mem - self.used_mem()
    
    def free_disk(self):
        return self.total_disk - self.used_disk()
    
    def can_fit(self, cpu, mem, disk):
        return (self.free_cpu() >= cpu and 
                self.free_mem() >= mem and 
                self.free_disk() >= disk)

class VM:
    """Virtual machine"""
    def __init__(self, vm_id, cpu, mem, disk, created_timeslot, host_id, numa_ids, lifetime):
        self.vm_id = vm_id
        self.cpu = cpu
        self.mem = mem
        self.disk = disk
        self.created_timeslot = created_timeslot
        self.host_id = host_id
        self.numa_ids = numa_ids
        self.lifetime = lifetime  # VM lifetime in timeslots

class Request:
    """VM request"""
    def __init__(self, request_id, timeslot, cpu, mem, disk, lifetime):
        self.request_id = request_id
        self.timeslot = timeslot
        self.cpu = cpu
        self.mem = mem
        self.disk = disk
        self.lifetime = lifetime  # VM lifetime in timeslots

def initialize_hosts() -> List[Host]:
    """Initialize 200 hosts with two NUMA nodes each"""
    return [Host(i) for i in range(config.NUM_HOSTS)]

def generate_requests() -> List[List[Request]]:
    """
    Generate requests for all timeslots
    Returns: requests[timeslot] = [Request1, Request2, ...]
    
    Each request has a lifetime sampled from N(40, 10), ceil to integer, min 1
    """
    requests = []
    
    for t in range(config.NUM_TIMESLOTS):
        timeslot_requests = []
        
        # Determine if high concurrency timeslot
        is_high_concurrency = random.random() < config.HIGH_CONCURRENCY_PROBABILITY
        
        if is_high_concurrency:
            # High concurrency timeslot
            num_requests = random.randint(config.HIGH_CONCURRENCY_MIN, config.HIGH_CONCURRENCY_MAX)
            
            # 60% requests use the same small spec
            repeat_count = int(num_requests * config.HIGH_CONCURRENCY_REPEAT_RATIO)
            # Choose a random spec with CPU <= 4
            small_specs = [spec for spec in config.VM_SPECS if spec[0] <= config.HIGH_CONCURRENCY_REPEAT_SPEC_MAX]
            repeat_spec = random.choice(small_specs)
            
            # Generate repeat requests
            for i in range(repeat_count):
                lifetime = max(config.VM_LIFETIME_MIN, int(np.ceil(np.random.normal(config.VM_LIFETIME_MEAN, config.VM_LIFETIME_STD))))
                req = Request(
                    request_id=f"req_{t}_{i}",
                    timeslot=t,
                    cpu=repeat_spec[0],
                    mem=repeat_spec[1],
                    disk=repeat_spec[2],
                    lifetime=lifetime
                )
                timeslot_requests.append(req)
            
            # Generate remaining 40% with random specs
            for i in range(repeat_count, num_requests):
                spec = random.choice(config.VM_SPECS)
                lifetime = max(config.VM_LIFETIME_MIN, int(np.ceil(np.random.normal(config.VM_LIFETIME_MEAN, config.VM_LIFETIME_STD))))
                req = Request(
                    request_id=f"req_{t}_{i}",
                    timeslot=t,
                    cpu=spec[0],
                    mem=spec[1],
                    disk=spec[2],
                    lifetime=lifetime
                )
                timeslot_requests.append(req)
        else:
            # Normal timeslot
            num_requests = random.randint(config.NORMAL_REQUEST_MIN, config.NORMAL_REQUEST_MAX)
            for i in range(num_requests):
                spec = random.choice(config.VM_SPECS)
                lifetime = max(config.VM_LIFETIME_MIN, int(np.ceil(np.random.normal(config.VM_LIFETIME_MEAN, config.VM_LIFETIME_STD))))
                req = Request(
                    request_id=f"req_{t}_{i}",
                    timeslot=t,
                    cpu=spec[0],
                    mem=spec[1],
                    disk=spec[2],
                    lifetime=lifetime
                )
                timeslot_requests.append(req)
        
        requests.append(timeslot_requests)
    
    return requests

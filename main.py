"""
Main entry point for VM scheduling simulation
"""
import random
import numpy as np
import os
import config
import request_gen
import scheduler
import scheduler_frag
import scheduler_no_label
import scheduler_ours
import visualize

def main():
    """Main function"""
    # Set random seed
    if config.RANDOM_SEED is not None:
        random.seed(config.RANDOM_SEED)
        np.random.seed(config.RANDOM_SEED)
    
    # Create output directory
    os.makedirs(config.OUTPUT_DIR, exist_ok=True)
    
    print("Generating requests...")
    all_requests = request_gen.generate_requests()
    
    print(f"Total requests across {config.NUM_TIMESLOTS} timeslots: {sum(len(reqs) for reqs in all_requests)}")
    
    # Plot request info (initial, will update later with VM counts)
    fig_req, axes_req = visualize.plot_request_info(all_requests, config.OUTPUT_DIR)
    
    # Define algorithms
    algorithms = [
        ('Baseline', scheduler.schedule_timeslot),
        ('Baseline+FragWeight', scheduler_frag.schedule_timeslot),
        ('Baseline-Label', scheduler_no_label.schedule_timeslot),
        ('Ours: Baseline+FragWeight+SharedState', scheduler_ours.schedule_timeslot)
    ]
    
    results_dict = {}
    
    # Run each algorithm
    for alg_name, schedule_func in algorithms:
        print(f"\n{'='*60}")
        print(f"Running algorithm: {alg_name}")
        print(f"{'='*60}")
        
        # Initialize hosts
        hosts = request_gen.initialize_hosts()
        
        # Statistics containers
        timeslot_data = []
        total_conflicts = 0
        total_rejections = 0
        total_allocated = 0
        total_requests = 0
        total_vm_lifetime = 0
        stopped_vm_count = 0
        
        # Run simulation
        for timeslot in range(config.NUM_TIMESLOTS):
            if (timeslot + 1) % 20 == 0:
                print(f"Processing timeslot {timeslot + 1}/{config.NUM_TIMESLOTS}...")
            
            # Get requests for this timeslot
            requests = all_requests[timeslot]
            total_requests += len(requests)
            
            # Schedule requests
            result = schedule_func(hosts, requests, timeslot)
            total_conflicts += result['conflicts']
            total_rejections += result['rejections']
            total_allocated += result['allocated']
            
            # Calculate metrics after allocation
            vm_count = sum(len(host.vms) for host in hosts)
            
            # CPU and MEM loads
            cpu_loads = [host.used_cpu() / host.total_cpu * 100 for host in hosts]
            mem_loads = [host.used_mem() / host.total_mem * 100 for host in hosts]
            avg_cpu_load = np.mean(cpu_loads)
            avg_mem_load = np.mean(mem_loads)
            cpu_variance = np.var(cpu_loads)
            mem_variance = np.var(mem_loads)
            
            # Fragmentation
            host_frag_rates = [(host.free_cpu() % config.FRAGMENT_SPEC_HOST) / host.total_cpu for host in hosts]
            numa_frag_rates = []
            for host in hosts:
                for numa in host.numa_nodes:
                    numa_frag_rates.append((numa.free_cpu() % config.FRAGMENT_SPEC_NUMA) / numa.total_cpu)
            avg_host_frag = np.mean(host_frag_rates)
            avg_numa_frag = np.mean(numa_frag_rates)
            
            # Calculate large spec CPU usage per host
            host_large_cpu = []
            for host in hosts:
                large_cpu = sum(vm.cpu for vm in host.vms if vm.cpu in [config.SPEC_LARGE, config.SPEC_SUB_LARGE])
                host_large_cpu.append(large_cpu / host.total_cpu * 100)
            
            # Record timeslot data
            timeslot_data.append({
                'timeslot': timeslot,
                'request_count': len(requests),
                'vm_count': vm_count,
                'allocated': result['allocated'],
                'conflicts': result['conflicts'],
                'rejections': result['rejections'],
                'avg_cpu_load': avg_cpu_load,
                'avg_mem_load': avg_mem_load,
                'cpu_variance': cpu_variance,
                'mem_variance': mem_variance,
                'avg_host_fragmentation': avg_host_frag,
                'avg_numa_fragmentation': avg_numa_frag,
                'host_cpu_loads': cpu_loads,
                'host_large_cpu': host_large_cpu
            })
            
            # Stop VMs based on lifetime (after recording metrics)
            vms_to_stop = []
            for host in hosts:
                for vm in host.vms:
                    if timeslot >= vm.created_timeslot + vm.lifetime:
                        vms_to_stop.append((host, vm))
            
            for host, vm in vms_to_stop:
                # Calculate lifetime
                lifetime = timeslot - vm.created_timeslot
                total_vm_lifetime += lifetime
                stopped_vm_count += 1
                
                # Deallocate VM
                for numa_id in vm.numa_ids:
                    host.numa_nodes[numa_id].deallocate(vm)
                host.vms.remove(vm)
        
        # Calculate overall statistics
        avg_vm_lifetime = total_vm_lifetime / stopped_vm_count if stopped_vm_count > 0 else 0
        avg_rejection_rate = (total_rejections / total_requests * 100) if total_requests > 0 else 0
        avg_conflict_rate = (total_conflicts / (total_conflicts + total_allocated) * 100) if (total_conflicts + total_allocated) > 0 else 0
        avg_cpu_load = np.mean([d['avg_cpu_load'] for d in timeslot_data])
        avg_mem_load = np.mean([d['avg_mem_load'] for d in timeslot_data])
        avg_host_fragmentation = np.mean([d['avg_host_fragmentation'] for d in timeslot_data])
        avg_numa_fragmentation = np.mean([d['avg_numa_fragmentation'] for d in timeslot_data])
        
        results_dict[alg_name] = {
            'timeslot_data': timeslot_data,
            'total_requests': total_requests,
            'total_allocated': total_allocated,
            'total_rejections': total_rejections,
            'total_conflicts': total_conflicts,
            'avg_rejection_rate': avg_rejection_rate,
            'avg_conflict_rate': avg_conflict_rate,
            'avg_cpu_load': avg_cpu_load,
            'avg_mem_load': avg_mem_load,
            'avg_vm_lifetime': avg_vm_lifetime,
            'avg_host_fragmentation': avg_host_fragmentation,
            'avg_numa_fragmentation': avg_numa_fragmentation
        }
    
    # Print statistics
    visualize.print_statistics(results_dict)
    
    # Plot results
    print("\nGenerating plots...")
    visualize.plot_performance_timeslot(results_dict, config.OUTPUT_DIR)
    visualize.plot_performance_avg(results_dict, config.OUTPUT_DIR)
    visualize.plot_performance_all(results_dict, config.OUTPUT_DIR)
    
    # Update request_info with VM counts
    print("Updating request_info with VM counts...")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle('Request Information', fontsize=16, fontweight='bold')
    
    # Regenerate request count and spec distributions
    request_counts = [len(reqs) for reqs in all_requests]
    axes[0, 0].plot(range(len(all_requests)), request_counts, linewidth=1.5)
    axes[0, 0].set_xlabel('Timeslot')
    axes[0, 0].set_ylabel('Request Count')
    axes[0, 0].set_title('Request Count per Timeslot')
    axes[0, 0].grid(True, alpha=0.3)
    
    # VM count per timeslot
    for alg_name, data in results_dict.items():
        vm_counts = [d['vm_count'] for d in data['timeslot_data']]
        timeslots = [d['timeslot'] for d in data['timeslot_data']]
        axes[0, 1].plot(timeslots, vm_counts, label=alg_name, linewidth=1.5)
    axes[0, 1].set_xlabel('Timeslot')
    axes[0, 1].set_ylabel('VM Count')
    axes[0, 1].set_title('VM Count per Timeslot')
    axes[0, 1].legend(fontsize=8)
    axes[0, 1].grid(True, alpha=0.3)
    
    # CPU and Memory spec distributions
    from collections import Counter
    flat_requests = [req for timeslot_reqs in all_requests for req in timeslot_reqs]
    
    cpu_specs = [req.cpu for req in flat_requests]
    cpu_counter = Counter(cpu_specs)
    sorted_cpu = sorted(cpu_counter.items())
    axes[1, 0].bar([str(c) for c, _ in sorted_cpu], [cnt for _, cnt in sorted_cpu])
    axes[1, 0].set_xlabel('CPU Cores')
    axes[1, 0].set_ylabel('Count')
    axes[1, 0].set_title('CPU Spec Distribution')
    axes[1, 0].tick_params(axis='x', rotation=45)
    
    mem_specs = [req.mem for req in flat_requests]
    mem_counter = Counter(mem_specs)
    sorted_mem = sorted(mem_counter.items())
    axes[1, 1].bar([str(m) for m, _ in sorted_mem], [cnt for _, cnt in sorted_mem])
    axes[1, 1].set_xlabel('Memory (GB)')
    axes[1, 1].set_ylabel('Count')
    axes[1, 1].set_title('Memory Spec Distribution')
    axes[1, 1].tick_params(axis='x', rotation=45)
    
    plt.tight_layout()
    plt.savefig(os.path.join(config.OUTPUT_DIR, 'request_info.png'), dpi=100, bbox_inches='tight')
    plt.close()
    
    print(f"\nAll results saved to {config.OUTPUT_DIR}")
    print("Simulation complete!")

if __name__ == "__main__":
    main()

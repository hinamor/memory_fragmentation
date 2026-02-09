"""
Visualization module for VM scheduling simulation
"""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from collections import Counter
import os
import config

def plot_request_info(all_requests, output_dir):
    """Plot request information (2x2 layout)"""
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle('Request Information', fontsize=16, fontweight='bold')
    
    # Flatten requests
    flat_requests = [req for timeslot_reqs in all_requests for req in timeslot_reqs]
    
    # Sub-plot 1: Request count per timeslot
    request_counts = [len(reqs) for reqs in all_requests]
    axes[0, 0].plot(range(len(all_requests)), request_counts, linewidth=1.5)
    axes[0, 0].set_xlabel('Timeslot')
    axes[0, 0].set_ylabel('Request Count')
    axes[0, 0].set_title('Request Count per Timeslot')
    axes[0, 0].grid(True, alpha=0.3)
    
    # Sub-plot 2: Placeholder for VM count (will be updated by main.py)
    axes[0, 1].text(0.5, 0.5, 'VM count data will be\nadded during simulation', 
                    ha='center', va='center', fontsize=12)
    axes[0, 1].set_title('VM Count per Timeslot')
    axes[0, 1].set_xlabel('Timeslot')
    axes[0, 1].set_ylabel('VM Count')
    axes[0, 1].grid(True, alpha=0.3)
    
    # Sub-plot 3: CPU spec distribution
    cpu_specs = [req.cpu for req in flat_requests]
    cpu_counter = Counter(cpu_specs)
    sorted_cpu = sorted(cpu_counter.items())
    axes[1, 0].bar([str(c) for c, _ in sorted_cpu], [cnt for _, cnt in sorted_cpu])
    axes[1, 0].set_xlabel('CPU Cores')
    axes[1, 0].set_ylabel('Count')
    axes[1, 0].set_title('CPU Spec Distribution')
    axes[1, 0].tick_params(axis='x', rotation=45)
    
    # Sub-plot 4: MEM spec distribution
    mem_specs = [req.mem for req in flat_requests]
    mem_counter = Counter(mem_specs)
    sorted_mem = sorted(mem_counter.items())
    axes[1, 1].bar([str(m) for m, _ in sorted_mem], [cnt for _, cnt in sorted_mem])
    axes[1, 1].set_xlabel('Memory (GB)')
    axes[1, 1].set_ylabel('Count')
    axes[1, 1].set_title('Memory Spec Distribution')
    axes[1, 1].tick_params(axis='x', rotation=45)
    
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, 'request_info.png'), dpi=100, bbox_inches='tight')
    plt.close()
    
    return fig, axes

def update_request_info_vm_count(vm_counts_dict, output_dir):
    """Update request_info with VM counts for all algorithms"""
    # Load the existing figure
    fig = plt.figure(figsize=(14, 10))
    fig.suptitle('Request Information', fontsize=16, fontweight='bold')
    
    # Create subplots
    ax1 = plt.subplot(2, 2, 1)
    ax2 = plt.subplot(2, 2, 2)
    ax3 = plt.subplot(2, 2, 3)
    ax4 = plt.subplot(2, 2, 4)
    
    # We need to regenerate the request info from saved data
    # For now, just update the VM count subplot
    for alg_name, vm_counts in vm_counts_dict.items():
        timeslots = range(len(vm_counts))
        ax2.plot(timeslots, vm_counts, label=alg_name, linewidth=1.5)
    
    ax2.set_xlabel('Timeslot')
    ax2.set_ylabel('VM Count')
    ax2.set_title('VM Count per Timeslot')
    ax2.legend(fontsize=8)
    ax2.grid(True, alpha=0.3)
    
    plt.tight_layout()
    # Note: This will overwrite, but we'll handle request/spec distribution elsewhere
    # For a complete solution, we'd save intermediate data

def plot_performance_timeslot(results_dict, output_dir):
    """
    Plot performance metrics per timeslot (5x3 layout)
    Row 1: CPU load distribution for each algorithm (4 subplots)
    Rows 2-5: Time series metrics
    """
    num_algorithms = len(results_dict)
    fig = plt.figure(figsize=(20, 20))
    
    large_boundary = int(config.NUM_HOSTS * config.LARGE_SPEC_HOST_RATIO)
    sub_large_boundary = large_boundary + int(config.NUM_HOSTS * config.SUB_LARGE_SPEC_HOST_RATIO)
    
    # Row 1: CPU load distribution for each algorithm (4 separate subplots)
    alg_names = list(results_dict.keys())
    for idx, alg_name in enumerate(alg_names):
        ax = plt.subplot(5, 4, idx + 1)
        
        data = results_dict[alg_name]
        # Get final timeslot host loads
        final_data = data['timeslot_data'][-1]
        host_cpu_loads = final_data['host_cpu_loads']
        host_large_cpu = final_data.get('host_large_cpu', [0] * config.NUM_HOSTS)
        host_other_cpu = [load - large for load, large in zip(host_cpu_loads, host_large_cpu)]
        
        # Plot stacked bar chart
        x = range(config.NUM_HOSTS)
        ax.bar(x, host_large_cpu, color='darkblue', label='Large Spec (64C/48C)')
        ax.bar(x, host_other_cpu, bottom=host_large_cpu, color='lightblue', label='Other Spec')
        
        # Add red dashed lines for spec matching boundaries (not for Baseline-Label)
        if 'Label' not in alg_name:
            ax.axvline(x=large_boundary, color='red', linestyle='--', linewidth=1.5)
            ax.axvline(x=sub_large_boundary, color='red', linestyle='--', linewidth=1.5)
        
        ax.set_xlabel('Host ID', fontsize=9)
        ax.set_ylabel('CPU Load (%)', fontsize=9)
        ax.set_title(f'{alg_name} - Final CPU Load', fontsize=10, fontweight='bold')
        ax.legend(fontsize=7, loc='upper left')
        ax.grid(True, alpha=0.3)
        ax.tick_params(labelsize=8)
    
    # Rows 2-5: Time series metrics (3 per row, total 11 metrics)
    metrics = [
        ('avg_cpu_load', 'Average CPU Load (%)'),
        ('avg_mem_load', 'Average Memory Load (%)'),
        ('cpu_variance', 'CPU Load Variance'),
        ('mem_variance', 'Memory Load Variance'),
        ('avg_host_fragmentation', 'Average Host Fragmentation'),
        ('avg_numa_fragmentation', 'Average NUMA Fragmentation'),
        ('rejection_rate', 'Rejection Rate (%)'),
        ('conflict_rate', 'Conflict Rate (%)'),
        ('vm_count', 'VM Count')
    ]
    
    for i, (metric_key, metric_label) in enumerate(metrics):
        # Position: row 2-5, columns 1-3 (skip row 1 which has 4 CPU load charts)
        row = (i // 3) + 2
        col = i % 3
        subplot_idx = row * 4 + col + 1
        
        ax = plt.subplot(5, 4, subplot_idx)
        
        for alg_name, data in results_dict.items():
            timeslots = [d['timeslot'] for d in data['timeslot_data']]
            
            if metric_key == 'rejection_rate':
                values = [d['rejections'] / d['request_count'] * 100 if d['request_count'] > 0 else 0 
                         for d in data['timeslot_data']]
            elif metric_key == 'conflict_rate':
                values = [d['conflicts'] / (d['conflicts'] + d['allocated']) * 100 
                         if (d['conflicts'] + d['allocated']) > 0 else 0 
                         for d in data['timeslot_data']]
            elif metric_key == 'vm_count':
                values = [d['vm_count'] for d in data['timeslot_data']]
            else:
                values = [d[metric_key] for d in data['timeslot_data']]
            
            ax.plot(timeslots, values, label=alg_name, linewidth=1.5)
        
        ax.set_xlabel('Timeslot', fontsize=9)
        ax.set_ylabel(metric_label, fontsize=9)
        ax.set_title(metric_label, fontsize=10)
        ax.legend(fontsize=7)
        ax.grid(True, alpha=0.3)
        ax.tick_params(labelsize=8)
    
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, 'performance_timeslot.png'), dpi=100, bbox_inches='tight')
    plt.close()

def plot_performance_avg(results_dict, output_dir):
    """Plot cumulative average metrics (2x4 layout)"""
    fig, axes = plt.subplots(2, 4, figsize=(20, 10))
    fig.suptitle('Cumulative Average Performance Metrics', fontsize=16, fontweight='bold')
    
    metrics = [
        ('avg_cpu_load', 'Cumulative Avg CPU Load (%)'),
        ('avg_mem_load', 'Cumulative Avg Memory Load (%)'),
        ('cpu_variance', 'Cumulative Avg CPU Variance'),
        ('mem_variance', 'Cumulative Avg Memory Variance'),
        ('avg_host_fragmentation', 'Cumulative Avg Host Fragmentation'),
        ('avg_numa_fragmentation', 'Cumulative Avg NUMA Fragmentation'),
        ('rejection_rate', 'Cumulative Avg Rejection Rate (%)'),
        ('conflict_rate', 'Cumulative Avg Conflict Rate (%)')
    ]
    
    for idx, (metric_key, metric_label) in enumerate(metrics):
        ax = axes[idx // 4, idx % 4]
        
        for alg_name, data in results_dict.items():
            timeslots = [d['timeslot'] for d in data['timeslot_data']]
            
            if metric_key == 'rejection_rate':
                values = [d['rejections'] / d['request_count'] * 100 if d['request_count'] > 0 else 0 
                         for d in data['timeslot_data']]
            elif metric_key == 'conflict_rate':
                values = [d['conflicts'] / (d['conflicts'] + d['allocated']) * 100 
                         if (d['conflicts'] + d['allocated']) > 0 else 0 
                         for d in data['timeslot_data']]
            else:
                values = [d[metric_key] for d in data['timeslot_data']]
            
            # Cumulative average
            cum_avg = np.cumsum(values) / np.arange(1, len(values) + 1)
            ax.plot(timeslots, cum_avg, label=alg_name, linewidth=1.5)
        
        ax.set_xlabel('Timeslot')
        ax.set_ylabel(metric_label)
        ax.set_title(metric_label)
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, 'performance_avg.png'), dpi=100, bbox_inches='tight')
    plt.close()

def plot_performance_all(results_dict, output_dir):
    """Plot overall performance comparison (2x4 layout)"""
    fig, axes = plt.subplots(2, 4, figsize=(20, 10))
    fig.suptitle('Overall Performance Comparison', fontsize=16, fontweight='bold')
    
    alg_names = list(results_dict.keys())
    
    metrics = [
        ('avg_cpu_load', 'Average CPU Load (%)'),
        ('avg_mem_load', 'Average Memory Load (%)'),
        ('cpu_variance', 'Average CPU Variance'),
        ('mem_variance', 'Average Memory Variance'),
        ('avg_host_fragmentation', 'Average Host Fragmentation'),
        ('avg_numa_fragmentation', 'Average NUMA Fragmentation'),
        ('rejection_rate', 'Average Rejection Rate (%)'),
        ('conflict_rate', 'Average Conflict Rate (%)')
    ]
    
    for idx, (metric_key, metric_label) in enumerate(metrics):
        ax = axes[idx // 4, idx % 4]
        
        values = []
        for alg_name in alg_names:
            data = results_dict[alg_name]
            
            if metric_key == 'rejection_rate':
                metric_values = [d['rejections'] / d['request_count'] * 100 if d['request_count'] > 0 else 0 
                                for d in data['timeslot_data']]
            elif metric_key == 'conflict_rate':
                metric_values = [d['conflicts'] / (d['conflicts'] + d['allocated']) * 100 
                                if (d['conflicts'] + d['allocated']) > 0 else 0 
                                for d in data['timeslot_data']]
            else:
                metric_values = [d[metric_key] for d in data['timeslot_data']]
            
            values.append(np.mean(metric_values))
        
        ax.bar(alg_names, values)
        ax.set_ylabel(metric_label)
        ax.set_title(metric_label)
        ax.tick_params(axis='x', rotation=45)
        ax.grid(True, alpha=0.3, axis='y')
    
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, 'performance_all.png'), dpi=100, bbox_inches='tight')
    plt.close()

def print_statistics(results_dict):
    """Print statistics for all algorithms"""
    for alg_name, data in results_dict.items():
        print(f"\n{'='*50}")
        print(f"Algorithm: {alg_name}")
        print(f"{'='*50}")
        print(f"Total Requests: {data['total_requests']}")
        print(f"Total Allocated: {data['total_allocated']}")
        print(f"Total Rejections: {data['total_rejections']}")
        print(f"Total Conflicts: {data['total_conflicts']}")
        print(f"Average Rejection Rate: {data['avg_rejection_rate']:.2f}%")
        print(f"Average Conflict Rate: {data['avg_conflict_rate']:.2f}%")
        print(f"Average CPU Load: {data['avg_cpu_load']:.2f}%")
        print(f"Average Memory Load: {data['avg_mem_load']:.2f}%")
        print(f"Average VM Lifetime: {data['avg_vm_lifetime']:.2f} timeslots")
        print(f"Average Host Fragmentation: {data['avg_host_fragmentation']:.4f}")
        print(f"Average NUMA Fragmentation: {data['avg_numa_fragmentation']:.4f}")
        print(f"{'='*50}\n")

#!/usr/bin/env python3
"""
TCP Congestion Control Analysis and Visualization
Analyzes iperf3 results and creates performance graphs
"""

import json
import os
import glob
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path

class TCPAnalyzer:
    """Analyze TCP congestion control performance"""
    
    def __init__(self, results_dir='tcp_results'):
        self.results_dir = results_dir
        self.data = {}
        
    def load_iperf_json(self, json_file):
        """Load and parse iperf3 JSON output"""
        try:
            with open(json_file, 'r') as f:
                data = json.load(f)
            return data
        except Exception as e:
            print(f"Error loading {json_file}: {e}")
            return None
    
    def extract_metrics(self, iperf_data):
        """Extract key metrics from iperf3 data"""
        if not iperf_data:
            return None
        
        try:
            intervals = iperf_data['intervals']
            end_data = iperf_data['end']
            
            # Extract per-interval data
            timestamps = []
            throughput = []  # bits/sec
            retransmits = []
            cwnd = []  # congestion window
            rtt = []  # round trip time
            
            for interval in intervals:
                stream = interval['streams'][0]
                timestamps.append(stream['end'])
                throughput.append(stream['bits_per_second'] / 1_000_000)  # Convert to Mbps
                retransmits.append(stream.get('retransmits', 0))
                
                # Try to get cwnd and rtt if available
                cwnd.append(stream.get('snd_cwnd', 0) / 1000)  # Convert to KB
                rtt.append(stream.get('rtt', 0) / 1000)  # Convert to ms
            
            # Summary statistics
            summary = {
                'avg_throughput': end_data['sum_received']['bits_per_second'] / 1_000_000,  # Mbps
                'total_retransmits': end_data['sum_sent'].get('retransmits', 0),
                'total_bytes': end_data['sum_received']['bytes'] / 1_000_000,  # MB
                'duration': end_data['sum_received']['seconds'],
                'jitter_ms': end_data['sum_received'].get('jitter_ms', 0),
                'lost_packets': end_data['sum_received'].get('lost_packets', 0),
                'lost_percent': end_data['sum_received'].get('lost_percent', 0)
            }
            
            return {
                'timestamps': timestamps,
                'throughput': throughput,
                'retransmits': retransmits,
                'cwnd': cwnd,
                'rtt': rtt,
                'summary': summary
            }
            
        except Exception as e:
            print(f"Error extracting metrics: {e}")
            return None
    
    def load_all_results(self, pattern='client_*.json'):
        """Load all result files matching pattern"""
        json_files = glob.glob(os.path.join(self.results_dir, pattern))
        
        for json_file in json_files:
            filename = os.path.basename(json_file)
            # Parse filename: client_ALGORITHM_SCENARIO_TIMESTAMP.json
            parts = filename.replace('.json', '').split('_')
            
            if len(parts) >= 3:
                algorithm = parts[1]
                scenario = parts[2]
                
                if scenario not in self.data:
                    self.data[scenario] = {}
                
                iperf_data = self.load_iperf_json(json_file)
                metrics = self.extract_metrics(iperf_data)
                
                if metrics:
                    self.data[scenario][algorithm] = metrics
                    print(f"Loaded: {algorithm} - {scenario}")
        
        return self.data
    
    def create_comparison_plots(self, scenario, output_dir='plots'):
        """Create comparison plots for a scenario"""
        if scenario not in self.data:
            print(f"No data for scenario: {scenario}")
            return
        
        os.makedirs(output_dir, exist_ok=True)
        
        scenario_data = self.data[scenario]
        algorithms = list(scenario_data.keys())
        
        # Create figure with subplots
        fig, axes = plt.subplots(2, 2, figsize=(15, 10))
        fig.suptitle(f'TCP Congestion Control Comparison - {scenario.upper()}', 
                     fontsize=16, fontweight='bold')
        
        colors = {'reno': 'blue', 'cubic': 'green', 'bbr': 'red'}
        
        # Plot 1: Throughput over time
        ax1 = axes[0, 0]
        for algo in algorithms:
            data = scenario_data[algo]
            ax1.plot(data['timestamps'], data['throughput'], 
                    label=algo.upper(), color=colors.get(algo, 'black'), 
                    linewidth=2, alpha=0.7)
        
        ax1.set_xlabel('Time (seconds)', fontsize=12)
        ax1.set_ylabel('Throughput (Mbps)', fontsize=12)
        ax1.set_title('Throughput Over Time', fontsize=14, fontweight='bold')
        ax1.legend(loc='best')
        ax1.grid(True, alpha=0.3)
        
        # Plot 2: Average throughput comparison
        ax2 = axes[0, 1]
        avg_throughputs = [scenario_data[algo]['summary']['avg_throughput'] 
                          for algo in algorithms]
        bars = ax2.bar(algorithms, avg_throughputs, 
                      color=[colors.get(algo, 'gray') for algo in algorithms],
                      alpha=0.7, edgecolor='black')
        
        ax2.set_ylabel('Average Throughput (Mbps)', fontsize=12)
        ax2.set_title('Average Throughput Comparison', fontsize=14, fontweight='bold')
        ax2.grid(True, axis='y', alpha=0.3)
        
        # Add value labels on bars
        for bar in bars:
            height = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width()/2., height,
                    f'{height:.2f}',
                    ha='center', va='bottom', fontsize=10)
        
        # Plot 3: Retransmissions over time
        ax3 = axes[1, 0]
        for algo in algorithms:
            data = scenario_data[algo]
            cumulative_retrans = np.cumsum(data['retransmits'])
            ax3.plot(data['timestamps'], cumulative_retrans,
                    label=algo.upper(), color=colors.get(algo, 'black'),
                    linewidth=2, alpha=0.7)
        
        ax3.set_xlabel('Time (seconds)', fontsize=12)
        ax3.set_ylabel('Cumulative Retransmissions', fontsize=12)
        ax3.set_title('Packet Retransmissions', fontsize=14, fontweight='bold')
        ax3.legend(loc='best')
        ax3.grid(True, alpha=0.3)
        
        # Plot 4: Summary metrics comparison
        ax4 = axes[1, 1]
        
        metrics_names = ['Throughput\n(Mbps)', 'Retransmits', 'Lost\nPackets']
        x = np.arange(len(metrics_names))
        width = 0.25
        
        for i, algo in enumerate(algorithms):
            summary = scenario_data[algo]['summary']
            metrics_values = [
                summary['avg_throughput'],
                summary['total_retransmits'],
                summary['lost_packets']
            ]
            
            offset = width * (i - 1)
            ax4.bar(x + offset, metrics_values, width, 
                   label=algo.upper(), color=colors.get(algo, 'gray'),
                   alpha=0.7, edgecolor='black')
        
        ax4.set_xticks(x)
        ax4.set_xticklabels(metrics_names, fontsize=10)
        ax4.set_ylabel('Value', fontsize=12)
        ax4.set_title('Performance Metrics Summary', fontsize=14, fontweight='bold')
        ax4.legend(loc='best')
        ax4.grid(True, axis='y', alpha=0.3)
        
        plt.tight_layout()
        
        # Save figure
        output_file = os.path.join(output_dir, f'comparison_{scenario}.png')
        plt.savefig(output_file, dpi=300, bbox_inches='tight')
        print(f"Saved plot: {output_file}")
        plt.close()
    
    def create_summary_table(self, output_file='summary_table.txt'):
        """Create text summary table of all results"""
        with open(output_file, 'w') as f:
            f.write("="*80 + "\n")
            f.write("TCP CONGESTION CONTROL COMPARATIVE ANALYSIS - SUMMARY\n")
            f.write("="*80 + "\n\n")
            
            for scenario in self.data:
                f.write(f"\nSCENARIO: {scenario.upper()}\n")
                f.write("-"*80 + "\n")
                f.write(f"{'Algorithm':<12} {'Avg Throughput':<18} {'Retransmits':<15} "
                       f"{'Lost Packets':<15} {'Duration':<10}\n")
                f.write("-"*80 + "\n")
                
                for algo in self.data[scenario]:
                    summary = self.data[scenario][algo]['summary']
                    f.write(f"{algo.upper():<12} "
                           f"{summary['avg_throughput']:>15.2f} Mbps "
                           f"{summary['total_retransmits']:>12} "
                           f"{summary['lost_packets']:>12} "
                           f"{summary['duration']:>8.2f}s\n")
                
                f.write("\n")
        
        print(f"Summary table saved to: {output_file}")
    
    def create_latex_table(self, output_file='results_table.tex'):
        """Create LaTeX table for report"""
        with open(output_file, 'w') as f:
            f.write("\\begin{table}[h]\n")
            f.write("\\centering\n")
            f.write("\\caption{TCP Congestion Control Performance Comparison}\n")
            f.write("\\begin{tabular}{|l|l|r|r|r|}\n")
            f.write("\\hline\n")
            f.write("\\textbf{Scenario} & \\textbf{Algorithm} & \\textbf{Throughput (Mbps)} & "
                   "\\textbf{Retransmits} & \\textbf{Lost \\%} \\\\\n")
            f.write("\\hline\n")
            
            for scenario in self.data:
                first_algo = True
                for algo in sorted(self.data[scenario].keys()):
                    summary = self.data[scenario][algo]['summary']
                    
                    scenario_cell = scenario.replace('_', ' ').title() if first_algo else ""
                    f.write(f"{scenario_cell} & {algo.upper()} & "
                           f"{summary['avg_throughput']:.2f} & "
                           f"{summary['total_retransmits']} & "
                           f"{summary['lost_percent']:.2f} \\\\\n")
                    
                    first_algo = False
                
                f.write("\\hline\n")
            
            f.write("\\end{tabular}\n")
            f.write("\\end{table}\n")
        
        print(f"LaTeX table saved to: {output_file}")
    
    def analyze_all(self):
        """Run complete analysis"""
        print("Loading results...")
        self.load_all_results()
        
        print("\nGenerating plots...")
        for scenario in self.data:
            self.create_comparison_plots(scenario)
        
        print("\nCreating summary table...")
        self.create_summary_table()
        
        print("\nCreating LaTeX table...")
        self.create_latex_table()
        
        print("\nAnalysis complete!")

def main():
    """Main function"""
    import sys
    
    results_dir = sys.argv[1] if len(sys.argv) > 1 else 'tcp_results'
    
    analyzer = TCPAnalyzer(results_dir)
    analyzer.analyze_all()

if __name__ == '__main__':
    main()
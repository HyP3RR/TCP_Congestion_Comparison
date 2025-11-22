#!/usr/bin/env python3
"""
PCAP Analysis for TCP Congestion Control
"""

import os
import glob
import subprocess
import pandas as pd
import matplotlib.pyplot as plt
from scapy.all import rdpcap, TCP, IP
import numpy as np

class PCAPAnalyzer:
    """Analyze PCAP files for TCP metrics"""
    
    def __init__(self, pcap_dir='tcp_results'):
        self.pcap_dir = pcap_dir
        self.results = {}
    
    def analyze_with_tshark(self, pcap_file, output_csv):
        """Use tshark to extract TCP statistics"""
        try:
            # Extract TCP stream statistics
            cmd = [
                'tshark', '-r', pcap_file,
                '-Y', 'tcp',
                '-T', 'fields',
                '-e', 'frame.time_relative',
                '-e', 'ip.src',
                '-e', 'ip.dst',
                '-e', 'tcp.srcport',
                '-e', 'tcp.dstport',
                '-e', 'tcp.len',
                '-e', 'tcp.seq',
                '-e', 'tcp.ack',
                '-e', 'tcp.window_size',
                '-e', 'tcp.analysis.retransmission',
                '-e', 'tcp.analysis.duplicate_ack',
                '-E', 'header=y',
                '-E', 'separator=,'
            ]
            
            with open(output_csv, 'w') as f:
                subprocess.run(cmd, stdout=f, stderr=subprocess.DEVNULL)
            
            print(f"Extracted TCP data to: {output_csv}")
            return output_csv
            
        except Exception as e:
            print(f"Error with tshark: {e}")
            return None
    
    def analyze_with_scapy(self, pcap_file):
        """Use scapy to analyze PCAP file"""
        try:
            print(f"Reading {pcap_file}...")
            packets = rdpcap(pcap_file)
            
            tcp_packets = [pkt for pkt in packets if TCP in pkt]
            
            if not tcp_packets:
                print(f"No TCP packets found in {pcap_file}")
                return None
            
            # Extract metrics
            timestamps = []
            seq_numbers = []
            ack_numbers = []
            window_sizes = []
            packet_lengths = []
            rtts = []
            
            # Track sent packets for RTT calculation
            sent_packets = {}
            
            for pkt in tcp_packets:
                if TCP in pkt and IP in pkt:
                    tcp_layer = pkt[TCP]
                    ip_layer = pkt[IP]
                    
                    timestamp = float(pkt.time)
                    seq = tcp_layer.seq
                    ack = tcp_layer.ack
                    window = tcp_layer.window
                    length = len(pkt)
                    
                    timestamps.append(timestamp)
                    seq_numbers.append(seq)
                    ack_numbers.append(ack)
                    window_sizes.append(window)
                    packet_lengths.append(length)
                    
                    # Simple RTT estimation
                    if tcp_layer.flags & 0x10:  # ACK flag
                        if ack in sent_packets:
                            rtt = timestamp - sent_packets[ack]
                            rtts.append(rtt * 1000)  # Convert to ms
                            del sent_packets[ack]
                    
                    if length > 0:  # Data packet
                        sent_packets[seq + length] = timestamp
            
            # Calculate statistics
            if timestamps:
                start_time = min(timestamps)
                relative_times = [t - start_time for t in timestamps]
                
                # Calculate throughput in time windows
                window_size = 1.0  # 1 second windows
                throughput_series = self.calculate_throughput(
                    relative_times, packet_lengths, window_size
                )
                
                return {
                    'timestamps': relative_times,
                    'seq_numbers': seq_numbers,
                    'ack_numbers': ack_numbers,
                    'window_sizes': window_sizes,
                    'packet_lengths': packet_lengths,
                    'rtts': rtts,
                    'throughput': throughput_series,
                    'total_packets': len(tcp_packets),
                    'avg_window': np.mean(window_sizes),
                    'avg_rtt': np.mean(rtts) if rtts else 0
                }
            
            return None
            
        except Exception as e:
            print(f"Error analyzing with scapy: {e}")
            return None
    
    def calculate_throughput(self, timestamps, lengths, window_size=1.0):
        """Calculate throughput over time windows"""
        if not timestamps:
            return []
        
        max_time = max(timestamps)
        num_windows = int(max_time / window_size) + 1
        
        throughput = []
        
        for i in range(num_windows):
            window_start = i * window_size
            window_end = window_start + window_size
            
            # Sum bytes in this window
            bytes_in_window = sum(
                length for t, length in zip(timestamps, lengths)
                if window_start <= t < window_end
            )
            
            # Convert to Mbps
            mbps = (bytes_in_window * 8) / (window_size * 1_000_000)
            throughput.append({
                'time': window_start + window_size/2,
                'throughput_mbps': mbps
            })
        
        return throughput
    
    def plot_pcap_analysis(self, pcap_file, algorithm, scenario, output_dir='plots'):
        """Create plots from PCAP analysis"""
        metrics = self.analyze_with_scapy(pcap_file)
        
        if not metrics:
            print(f"Could not analyze {pcap_file}")
            return
        
        os.makedirs(output_dir, exist_ok=True)
        
        fig, axes = plt.subplots(2, 2, figsize=(15, 10))
        fig.suptitle(f'TCP Packet Analysis - {algorithm.upper()} - {scenario}',
                     fontsize=16, fontweight='bold')
        
        # Plot 1: Sequence numbers over time
        ax1 = axes[0, 0]
        ax1.scatter(metrics['timestamps'][:1000], metrics['seq_numbers'][:1000],
                   alpha=0.5, s=1)
        ax1.set_xlabel('Time (seconds)')
        ax1.set_ylabel('Sequence Number')
        ax1.set_title('TCP Sequence Numbers')
        ax1.grid(True, alpha=0.3)
        
        # Plot 2: Window size over time
        ax2 = axes[0, 1]
        ax2.plot(metrics['timestamps'][:1000], 
                [w/1000 for w in metrics['window_sizes'][:1000]],
                linewidth=0.5)
        ax2.set_xlabel('Time (seconds)')
        ax2.set_ylabel('Window Size (KB)')
        ax2.set_title('TCP Window Size Evolution')
        ax2.grid(True, alpha=0.3)
        
        # Plot 3: Throughput
        ax3 = axes[1, 0]
        if metrics['throughput']:
            times = [t['time'] for t in metrics['throughput']]
            throughputs = [t['throughput_mbps'] for t in metrics['throughput']]
            ax3.plot(times, throughputs, linewidth=2)
        ax3.set_xlabel('Time (seconds)')
        ax3.set_ylabel('Throughput (Mbps)')
        ax3.set_title('Throughput from Packet Capture')
        ax3.grid(True, alpha=0.3)
        
        # Plot 4: RTT distribution
        ax4 = axes[1, 1]
        if metrics['rtts']:
            ax4.hist(metrics['rtts'], bins=50, alpha=0.7, edgecolor='black')
            ax4.axvline(metrics['avg_rtt'], color='red', linestyle='--',
                       label=f'Avg: {metrics["avg_rtt"]:.2f} ms')
            ax4.legend()
        ax4.set_xlabel('RTT (ms)')
        ax4.set_ylabel('Frequency')
        ax4.set_title('Round Trip Time Distribution')
        ax4.grid(True, alpha=0.3)
        
        plt.tight_layout()
        
        output_file = os.path.join(output_dir, 
                                   f'pcap_analysis_{algorithm}_{scenario}.png')
        plt.savefig(output_file, dpi=300, bbox_inches='tight')
        print(f"Saved PCAP analysis plot: {output_file}")
        plt.close()
    
    def analyze_all_pcaps(self):
        """Analyze all PCAP files in directory"""
        pcap_files = glob.glob(os.path.join(self.pcap_dir, 'capture_*.pcap'))
        
        for pcap_file in pcap_files:
            filename = os.path.basename(pcap_file)
           
            parts = filename.replace('.pcap', '').split('_')
            
            if len(parts) >= 3:
                algorithm = parts[1]
                scenario = parts[2]
                
                print(f"\nAnalyzing: {algorithm} - {scenario}")
                self.plot_pcap_analysis(pcap_file, algorithm, scenario)
    
    def export_tcp_stats(self, output_file='tcp_stats.txt'):
        """Export TCP statistics from all PCAPs"""
        pcap_files = glob.glob(os.path.join(self.pcap_dir, 'capture_*.pcap'))
        
        with open(output_file, 'w') as f:
            f.write("="*80 + "\n")
            f.write("TCP PACKET CAPTURE STATISTICS\n")
            f.write("="*80 + "\n\n")
            
            for pcap_file in pcap_files:
                filename = os.path.basename(pcap_file)
                parts = filename.replace('.pcap', '').split('_')
                
                if len(parts) >= 3:
                    algorithm = parts[1]
                    scenario = parts[2]
                    
                    metrics = self.analyze_with_scapy(pcap_file)
                    
                    if metrics:
                        f.write(f"\nFILE: {filename}\n")
                        f.write(f"Algorithm: {algorithm.upper()}\n")
                        f.write(f"Scenario: {scenario}\n")
                        f.write("-"*80 + "\n")
                        f.write(f"Total Packets: {metrics['total_packets']}\n")
                        f.write(f"Average Window Size: {metrics['avg_window']:.2f} bytes\n")
                        f.write(f"Average RTT: {metrics['avg_rtt']:.2f} ms\n")
                        f.write("\n")
        
        print(f"TCP statistics exported to: {output_file}")

def main():
    """Main function"""
    import sys
    
    pcap_dir = sys.argv[1] if len(sys.argv) > 1 else 'tcp_results'
    
    analyzer = PCAPAnalyzer(pcap_dir)
    
    print("Analyzing PCAP files...")
    analyzer.analyze_all_pcaps()
    
    print("\nExporting statistics...")
    analyzer.export_tcp_stats()
    
    print("\nPCAP analysis complete!")

if __name__ == '__main__':
    main()
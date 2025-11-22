#!/usr/bin/env python3
"""
TCP Congestion Control Comparative Analysis
Bias-free experimental framework with proper state isolation
"""

from mininet.net import Mininet
from mininet.node import Controller
from mininet.node import OVSKernelSwitch
try:
    from mininet.node import OVSSwitch
except ImportError:
    OVSSwitch = OVSKernelSwitch
from mininet.cli import CLI
from mininet.log import setLogLevel, info
from mininet.link import TCLink
import time
import sys
import os
import json
from datetime import datetime

class TCPExperiment:
    """Manages bias-free TCP congestion control experiments"""
    
    def __init__(self, output_dir='tcp_results', clean_old=False):
        self.net = None
        self.output_dir = output_dir
        self.timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        # Optionally clean old results
        if clean_old and os.path.exists(output_dir):
            info(f' Cleaning old results from {output_dir}\n')
            import shutil
            shutil.rmtree(output_dir)
        
        # Create output directory
        os.makedirs(output_dir, exist_ok=True)
        
    def create_topology(self, bandwidth=100, delay='50ms', loss=0, queue_size=1000):
        """
        Create network topology with configurable parameters
        
        Args:
            bandwidth: Link bandwidth in Mbps
            delay: Link delay (e.g., '10ms', '50ms')
            loss: Packet loss percentage (0-100)
            queue_size: Queue size in packets
        """
        info(' Creating network topology\n')
        info(f' Parameters: BW={bandwidth}Mbps, Delay={delay}, Loss={loss}%, Queue={queue_size}\n')
        
        # Try OVS first, fall back to default switch if OVS fails
        try:
            self.net = Mininet(
                controller=Controller,
                switch=OVSKernelSwitch,
                link=TCLink,
                autoSetMacs=True
            )
        except Exception as e:
            info(f' OVS failed ({e}), using default switch\n')
            self.net = Mininet(
                link=TCLink,
                autoSetMacs=True
            )
        
        info(' Adding controller\n')
        try:
            c0 = self.net.addController('c0')
        except:
            info(' No controller needed\n')
        
        info(' Adding hosts\n')
        h1 = self.net.addHost('h1', ip='10.0.0.1/24')
        h2 = self.net.addHost('h2', ip='10.0.0.2/24')
        
        info(' Adding switch\n')
        try:
            s1 = self.net.addSwitch('s1')
        except Exception as e:
            info(f' Using default switch due to: {e}\n')
            s1 = self.net.addSwitch('s1', failMode='standalone')
        
        info(' Creating links\n')
        self.net.addLink(
            h1, s1,
            cls=TCLink,
            bw=bandwidth,
            delay=delay,
            loss=loss,
            max_queue_size=queue_size
        )
        
        self.net.addLink(
            h2, s1,
            cls=TCLink,
            bw=bandwidth,
            delay=delay,
            loss=loss,
            max_queue_size=queue_size
        )
        
        return self.net
    
    def start_network(self):
        """Start the Mininet network"""
        info(' Starting network\n')
        self.net.start()
        time.sleep(2)
        info(' Testing connectivity\n')
        self.net.pingAll()
        
    def configure_tcp_algorithm(self, host, algorithm):
        """Configure TCP congestion control on a host"""
        cmd = f'sysctl -w net.ipv4.tcp_congestion_control={algorithm}'
        result = host.cmd(cmd)
        info(f' {host.name}: {result}')
        
     
        verify = host.cmd('sysctl net.ipv4.tcp_congestion_control')
        info(f' Verified: {verify}')
    
    def reset_tcp_state(self, host):
        """Reset all TCP state on a host to prevent contamination"""
      
        host.cmd('ip tcp_metrics flush all 2>/dev/null')
        
       
        host.cmd('conntrack -F 2>/dev/null')
        
        
        host.cmd('ip -s -s neigh flush all 2>/dev/null')
        
    def start_packet_capture(self, host, interface, algorithm, scenario):
        """Start tcpdump packet capture"""
        pcap_file = f'{self.output_dir}/capture_{algorithm}_{scenario}_{self.timestamp}.pcap'
        cmd = f'tcpdump -i {interface} -w {pcap_file} tcp &'
        host.cmd(cmd)
        time.sleep(1)  
        info(f' Started packet capture: {pcap_file}\n')
        return pcap_file
        
    def stop_packet_capture(self, host):
        """Stop packet capture"""
        host.cmd('killall tcpdump')
        time.sleep(1)
        
    def run_iperf_test(self, algorithm, duration=30, scenario='default'):
        """
        Run iperf3 test with specified TCP algorithm
        Ensures complete isolation between tests to prevent bias
        
        Args:
            algorithm: 'reno', 'cubic', or 'bbr'
            duration: Test duration in seconds
            scenario: Scenario name for file naming
        """
        info(f'\n{"="*60}\n')
        info(f' Running experiment: {algorithm.upper()} - {scenario}\n')
        info(f'{"="*60}\n')
        
        h1 = self.net.get('h1')
        h2 = self.net.get('h2')
        
        # kill processes
        info(' Cleaning previous test state\n')
        h1.cmd('killall -9 iperf3 2>/dev/null')
        h2.cmd('killall -9 iperf3 2>/dev/null')
        h1.cmd('killall -9 tcpdump 2>/dev/null')
        time.sleep(2)
        
        #reset tcp state (accurate results)
        info(' Resetting TCP state\n')
        self.reset_tcp_state(h1)
        self.reset_tcp_state(h2)
        
        info(f' Configuring {algorithm} on both hosts\n')
        self.configure_tcp_algorithm(h1, algorithm)
        self.configure_tcp_algorithm(h2, algorithm)
        
        # verify congestion algo
        h1_algo = h1.cmd('sysctl -n net.ipv4.tcp_congestion_control').strip()
        h2_algo = h2.cmd('sysctl -n net.ipv4.tcp_congestion_control').strip()
        
        if h1_algo != algorithm or h2_algo != algorithm:
            info(f' WARNING: Algorithm mismatch! h1={h1_algo}, h2={h2_algo}, expected={algorithm}\n')
        else:
            info(f' Confirmed: Both hosts using {algorithm}\n')

        time.sleep(2)
        
        #start pcap
        pcap_file = self.start_packet_capture(h1, 'h1-eth0', algorithm, scenario)
        

        port = 5201  # Use non-default port to avoid conflicts
        server_log = f'{self.output_dir}/server_{algorithm}_{scenario}_{self.timestamp}.log'
        
        info(' Starting iperf3 server\n')
        h2.cmd(f'iperf3 -s -p {port} --one-off > {server_log} 2>&1 &')
        time.sleep(3)  # Give server time to bind and listen
        

        server_check = h2.cmd(f'netstat -tuln | grep {port}')
        if not server_check:
            info('WARNING: Server may not be listening!\n')
        else:
            info('Server confirmed listening\n')
        
       
        client_json = f'{self.output_dir}/client_{algorithm}_{scenario}_{self.timestamp}.json'
        client_log = f'{self.output_dir}/client_{algorithm}_{scenario}_{self.timestamp}.log'
        
        info(f' Running iperf3 client for {duration} seconds...\n')
        
       
        client_cmd = (
            f'iperf3 -c {h2.IP()} -p {port} -t {duration} -i 1 '
            f'-C {algorithm} -J > {client_json} 2>&1'
        )
        
        h1.cmd(client_cmd)
        
       
        client_cmd_readable = (
            f'iperf3 -c {h2.IP()} -p {port} -t {duration} -i 1 '
            f'-C {algorithm} > {client_log} 2>&1'
        )
 
        time.sleep(2)
        h1.cmd(client_cmd_readable)
        
        #Stop server and packet capture
        info(' Stopping server and capture\n')
        h2.cmd('killall -9 iperf3')
        self.stop_packet_capture(h1)
        
        #Final cleanup and wait before next test
        h1.cmd('killall -9 iperf3 2>/dev/null')
        time.sleep(3)  # Cool-down period between tests
        
        info(f' Test completed\n')
        info(f' Results: {client_json}\n')
        info(f' PCAP: {pcap_file}\n\n')
        
        return {
            'algorithm': algorithm,
            'scenario': scenario,
            'json_file': client_json,
            'log_file': client_log,
            'pcap_file': pcap_file
        }
    
    def run_all_algorithms(self, duration=30, scenario='default'):
        """Run tests for all three algorithms in randomized order to prevent bias"""
        import random
        
        algorithms = ['reno', 'cubic', 'bbr']
        
        # Randomize order to prevent ordering bias
        random.shuffle(algorithms)
        info(f' Test order (randomized): {", ".join(algorithms)}\n')
        
        results = []
        
        for algo in algorithms:
            result = self.run_iperf_test(algo, duration, scenario)
            results.append(result)
            
            # Longer wait between different algorithms
            info(' Waiting between algorithms...\n')
            time.sleep(5)
            
        return results
    
    def run_multiple_scenarios(self):
        """Run experiments under different network conditions"""
        scenarios = [
            {
                'name': 'low_latency',
                'bandwidth': 100,
                'delay': '5ms',
                'loss': 0,
                'duration': 30
            },
            {
                'name': 'high_latency',
                'bandwidth': 100,
                'delay': '100ms',
                'loss': 0,
                'duration': 30
            },
            {
                'name': 'packet_loss',
                'bandwidth': 100,
                'delay': '20ms',
                'loss': 0,
                'duration': 30
            },
            {
                'name': 'limited_bandwidth',
                'bandwidth': 10,
                'delay': '20ms',
                'loss': 0,
                'duration': 30
            }
        ]
        
        all_results = {}
        
        for scenario in scenarios:
            info(f'\n{"#"*60}\n')
            info(f'### SCENARIO: {scenario["name"].upper()}\n')
            info(f'{"#"*60}\n\n')
            
            # Stop previous network if exists
            if self.net:
                self.net.stop()
                time.sleep(2)
            
            # Create new topology with scenario parameters
            self.create_topology(
                bandwidth=scenario['bandwidth'],
                delay=scenario['delay'],
                loss=scenario['loss']
            )
            self.start_network()
            
            # Run all algorithms with randomized order
            results = self.run_all_algorithms(
                duration=scenario['duration'],
                scenario=scenario['name']
            )
            
            all_results[scenario['name']] = results
            
        return all_results
    
    def cleanup(self):
        """Clean up network and fix permissions"""
        if self.net:
            info(' Stopping network\n')
            self.net.stop()
        
        # Fix file permissions so user can access results
        try:
            import pwd
            import grp
            # Get the user who invoked sudo
            sudo_user = os.environ.get('SUDO_USER')
            if sudo_user:
                uid = pwd.getpwnam(sudo_user).pw_uid
                gid = grp.getgrnam(sudo_user).gr_gid
                
                # Change ownership of results directory
                for root, dirs, files in os.walk(self.output_dir):
                    os.chown(root, uid, gid)
                    for d in dirs:
                        os.chown(os.path.join(root, d), uid, gid)
                    for f in files:
                        os.chown(os.path.join(root, f), uid, gid)
                
                info(f' Fixed permissions for {sudo_user}\n')
        except Exception as e:
            info(f' Could not fix permissions: {e}\n')
    
    def run_interactive(self):
        """Run interactive CLI mode"""
        CLI(self.net)

def main():
    """Main execution function"""
    setLogLevel('info')
    
    if len(sys.argv) > 1:
        mode = sys.argv[1]
    else:
        mode = 'full'
    
    experiment = TCPExperiment(output_dir='tcp_results', clean_old=True)
    
    try:
        if mode == 'interactive':
            # Interactive mode - single topology with CLI
            info(' Running in interactive mode\n')
            experiment.create_topology(bandwidth=100, delay='20ms', loss=0)
            experiment.start_network()
            info(' Type "xterm h1 h2" to open terminals\n')
            info(' Type "h1 iperf3 -s &" and "h2 iperf3 -c 10.0.0.1 -t 30"\n')
            experiment.run_interactive()
            
        elif mode == 'single':
            # Single test with one algorithm
            algorithm = sys.argv[2] if len(sys.argv) > 2 else 'cubic'
            info(f' Running single test with {algorithm}\n')
            experiment.create_topology(bandwidth=100, delay='20ms', loss=0)
            experiment.start_network()
            experiment.run_iperf_test(algorithm, duration=30, scenario='single_test')
            
        elif mode == 'compare':
            # Compare all three algorithms in 1 scenario
            info(' Running comparison of all algorithms\n')
            info(' Using HIGH LATENCY scenario to show clear differences\n')
            
         
            experiment.create_topology(
                bandwidth=100, 
                delay='100ms',  
                loss=0,
                queue_size=50  
            )
            experiment.start_network()
            results = experiment.run_all_algorithms(duration=30, scenario='comparison')
            info('\n All tests completed!\n')
            for r in results:
                info(f' {r["algorithm"]}: {r["json_file"]}\n')
                
        else:  # 'full' mode
   
            info(' Running full experiment suite\n')
            all_results = experiment.run_multiple_scenarios()
            
            # Save summary
            summary_file = f'tcp_results/experiment_summary_{experiment.timestamp}.json'
            with open(summary_file, 'w') as f:
                json.dump(all_results, f, indent=2)
            
            info(f'\n All experiments completed!\n')
            info(f' Summary saved to: {summary_file}\n')
            
    except KeyboardInterrupt:
        info('\n Experiment interrupted by user\n')
    finally:
        experiment.cleanup()

if __name__ == '__main__':
    main()
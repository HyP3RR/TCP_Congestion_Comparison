#!/bin/bash



set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging function
log() {
    echo -e "${GREEN}[$(date +'%Y-%m-%d %H:%M:%S')]${NC} $1"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1"
    exit 1
}

warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}


check_prerequisites() {
    log "Checking prerequisites..."
    
    # Check if running as root
    if [ "$EUID" -ne 0 ]; then 
        error "Please run with sudo"
    fi
    
    # Check required commands
    local required_cmds=("python3" "pip" "tcpdump" "tshark")
    for cmd in "${required_cmds[@]}"; do
        if ! command -v $cmd &> /dev/null; then
            error "$cmd is not installed"
        fi
    done
    
    # Check Mininet
    if ! python3 -c "import mininet" 2>/dev/null; then
        error "Mininet is not installed"
    fi
    
    # Check Python packages
    local python_packages=("matplotlib" "pandas" "numpy" "scapy")
    for pkg in "${python_packages[@]}"; do
        if ! python3 -c "import $pkg" 2>/dev/null; then
            warning "$pkg is not installed. Installing..."
            pip install $pkg
        fi
    done
    
    log "Prerequisites check completed successfully"
}


setup_bbr() {
    log "Setting up BBR..."
    
    # Load BBR module
    if ! lsmod | grep -q tcp_bbr; then
        modprobe tcp_bbr || warning "Could not load tcp_bbr module"
    fi
    
    # Configure sysctl
    sysctl -w net.core.default_qdisc=fq
    sysctl -w net.ipv4.tcp_available_congestion_control="reno cubic bbr"
    
    # Verify
    local available=$(sysctl net.ipv4.tcp_available_congestion_control | cut -d= -f2)
    if [[ $available == *"bbr"* ]]; then
        log "BBR enabled successfully"
    else
        error "Failed to enable BBR"
    fi
    
    info "Available algorithms: $available"
}

#Start Services
start_services() {
    log "Starting Open vSwitch..."
    
    systemctl start ovs-vswitchd.service || warning "Could not start ovs-vswitchd"
    systemctl start ovsdb-server.service || warning "Could not start ovsdb-server"
    
    sleep 2
    log "Services started"
}

#run experiment
run_experiments() {
    local mode=${1:-full}
    
    log "Running TCP experiments in $mode mode..."
    
    case $mode in
        quick)
            info "Running quick test (single scenario)..."
            python3 tcp_experiment.py compare
            ;;
        full)
            info "Running full experiment suite (all scenarios)..."
            python3 tcp_experiment.py full
            ;;
        single)
            local algo=${2:-cubic}
            info "Testing single algorithm: $algo..."
            python3 tcp_experiment.py single $algo
            ;;
        *)
            error "Unknown mode: $mode"
            ;;
    esac
    
    log "Experiments completed"
}


analyze_results() {
    log "Analyzing experimental results..."
    
    if [ ! -d "tcp_results" ]; then
        error "Results directory not found. Run experiments first."
    fi
    
    # Create plots directory
    mkdir -p plots
    
    # Run iperf analysis
    info "Analyzing iperf3 data..."
    python3 analyze_results.py tcp_results || warning "iperf analysis had issues"
    
    # Run PCAP analysis
    info "Analyzing packet captures..."
    python3 analyze_pcap.py tcp_results || warning "PCAP analysis had issues"
    
    log "Analysis completed"
}


generate_report() {
    log "Generating final report..."
    
    python3 generate_report.py tcp_results plots
    
    if [ -f "TCP_Analysis_Report.md" ]; then
        log "Report generated: TCP_Analysis_Report.md"
        
        # Try to convert to PDF if pandoc is available
        if command -v pandoc &> /dev/null; then
            info "Converting to PDF..."
            pandoc TCP_Analysis_Report.md -o TCP_Analysis_Report.pdf \
                --pdf-engine=pdflatex 2>/dev/null || warning "PDF conversion failed"
        fi
    else
        warning "Report generation had issues"
    fi
}


cleanup() {
    log "Cleaning up..."
    
    # Kill any remaining processes
    killall iperf3 2>/dev/null || true
    killall tcpdump 2>/dev/null || true
    
    # Clean Mininet
    mn -c 2>/dev/null || true
    
    log "Cleanup completed"
}


display_summary() {
    log "Experiment Summary"
    echo ""
    echo "=================================="
    echo "  TCP Analysis Complete!"
    echo "=================================="
    echo ""
    echo "Generated Files:"
    echo "  - Results: tcp_results/"
    echo "  - Plots: plots/"
    echo "  - Summary: summary_table.txt"
    echo "  - Report: TCP_Analysis_Report.md"
    [ -f "TCP_Analysis_Report.pdf" ] && echo "  - PDF: TCP_Analysis_Report.pdf"
    echo ""
    echo "Quick View:"
    
    if [ -f "summary_table.txt" ]; then
        echo ""
        head -n 20 summary_table.txt
    fi
}


show_menu() {
    echo ""
    echo "=================================="
    echo "  TCP Analysis Tool"
    echo "=================================="
    echo ""
    echo "1) Quick Test (compare 3 algorithms)"
    echo "2) Full Suite (all scenarios)"
    echo "3) Single Algorithm Test"
    echo "4) Analyze Existing Results"
    echo "5) Generate Report Only"
    echo "6) Clean All Data"
    echo "7) Exit"
    echo ""
}


main() {
    local mode=${1:-menu}
    
    # Always check prerequisites
    check_prerequisites
    setup_bbr
    start_services
    
    if [ "$mode" == "menu" ]; then
        while true; do
            show_menu
            read -p "Select option: " choice
            
            case $choice in
                1)
                    run_experiments quick
                    analyze_results
                    generate_report
                    display_summary
                    ;;
                2)
                    run_experiments full
                    analyze_results
                    generate_report
                    display_summary
                    ;;
                3)
                    read -p "Enter algorithm (reno/cubic/bbr): " algo
                    run_experiments single $algo
                    analyze_results
                    generate_report
                    display_summary
                    ;;
                4)
                    analyze_results
                    generate_report
                    display_summary
                    ;;
                5)
                    generate_report
                    ;;
                6)
                    read -p "Delete all results? (yes/no): " confirm
                    if [ "$confirm" == "yes" ]; then
                        rm -rf tcp_results plots *.txt *.md *.pdf
                        log "All data cleaned"
                    fi
                    ;;
                7)
                    cleanup
                    log "Goodbye!"
                    exit 0
                    ;;
                *)
                    error "Invalid option"
                    ;;
            esac
        done
    else
        # Direct mode execution
        run_experiments $mode
        analyze_results
        generate_report
        display_summary
    fi
    
    cleanup
}

# Handle script arguments
if [ $# -eq 0 ]; then
    main menu
else
    main "$@"
fi
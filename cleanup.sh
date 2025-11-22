#!/bin/bash


echo "=========================================="
echo "TCP Experiment Cleanup"
echo "=========================================="
echo ""


echo "The following will be deleted:"
echo ""

if [ -d "tcp_results" ]; then
    echo "Directory: tcp_results/"
    du -sh tcp_results/
    echo "  Files: $(ls tcp_results/ 2>/dev/null | wc -l)"
fi

if [ -d "plots" ]; then
    echo "Directory: plots/"
    du -sh plots/
    echo "  Files: $(ls plots/ 2>/dev/null | wc -l)"
fi

# List result files
for file in summary_table.txt tcp_stats.txt results_table.tex TCP_Analysis_Report.md TCP_Analysis_Report.pdf; do
    if [ -f "$file" ]; then
        echo "File: $file"
    fi
done

echo ""
echo "=========================================="

# Ask for confirmation
read -p "Are you sure you want to delete all results? (yes/no): " confirm

if [ "$confirm" != "yes" ]; then
    echo "Cleanup cancelled"
    exit 0
fi

echo ""
echo "Cleaning up..."

# Remove directories
if [ -d "tcp_results" ]; then
    rm -rf tcp_results
    echo "✓ Removed tcp_results/"
fi

if [ -d "plots" ]; then
    rm -rf plots
    echo "✓ Removed plots/"
fi

# Remove result files
for file in summary_table.txt tcp_stats.txt results_table.tex TCP_Analysis_Report.md TCP_Analysis_Report.pdf; do
    if [ -f "$file" ]; then
        rm -f "$file"
        echo "✓ Removed $file"
    fi
done

# Recreate directories
mkdir -p tcp_results plots
echo "✓ Recreated empty directories"

# Kill any running processes
sudo mn -c 2>/dev/null
sudo killall iperf3 2>/dev/null
sudo killall tcpdump 2>/dev/null
echo "✓ Killed any running processes"

echo ""
echo "=========================================="
echo "Cleanup complete! Ready for new experiments."
echo "=========================================="
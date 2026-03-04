#!/bin/sh
# Router health reporter — collects metrics and POSTs to dashboard.
# Install to /jffs/scripts/healthcheck.sh (written once, no flash wear).
# Data is sent over HTTP to the N5095 dashboard; nothing is written locally.

DASHBOARD_URL="http://192.168.50.180:8090/api/health"

# Load averages
read load1 load5 load15 rest < /proc/loadavg

# Memory
mem_total=$(awk '/MemTotal/{print $2}' /proc/meminfo)
mem_free=$(awk '/MemFree/{print $2}' /proc/meminfo)
mem_available=$(awk '/MemAvailable/{print $2}' /proc/meminfo)

# CPU temperature (millidegrees -> degrees)
raw_temp=$(cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null || echo 0)
cpu_temp=$(awk "BEGIN{printf \"%.1f\", $raw_temp / 1000}")

# WiFi radio temperature
wifi_temp=$(wl -i eth5 phy_tempsense 2>/dev/null | awk '{print $1}')
[ -z "$wifi_temp" ] && wifi_temp=0

# WAN interface (eth4) cumulative bytes
wan_rx=$(awk '/eth4:/{gsub(/.*:/,""); print $1}' /proc/net/dev)
wan_tx=$(awk '/eth4:/{gsub(/.*:/,""); print $9}' /proc/net/dev)

# Connected client count (unique IPs on br0 with complete ARP entries)
client_count=$(awk '/br0/{if ($3=="0x2") count++} END{print count+0}' /proc/net/arp)

# Uptime in seconds
uptime_seconds=$(awk '{printf "%d", $1}' /proc/uptime)

# POST to dashboard
curl -s -o /dev/null -X POST "$DASHBOARD_URL" \
  -H 'Content-Type: application/json' \
  -d "{
  \"load_1m\": $load1,
  \"load_5m\": $load5,
  \"load_15m\": $load15,
  \"mem_total_kb\": $mem_total,
  \"mem_free_kb\": $mem_free,
  \"mem_available_kb\": $mem_available,
  \"cpu_temp_c\": $cpu_temp,
  \"wifi_temp_c\": $wifi_temp,
  \"wan_rx_bytes\": $wan_rx,
  \"wan_tx_bytes\": $wan_tx,
  \"client_count\": $client_count,
  \"uptime_seconds\": $uptime_seconds
}"

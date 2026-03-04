# Router Health Dashboard

A lightweight monitoring dashboard for ASUS RT-AX82U routers, built with [NiceGUI](https://nicegui.io/).

## Overview

A shell script on the router collects system metrics (CPU load, memory, temperature, network throughput, connected clients) and POSTs them to this dashboard via HTTP. The dashboard stores metrics in SQLite and renders live charts with ECharts.

## Architecture

    RT-AX82U (cron) --> healthcheck.sh --> POST /api/health --> NiceGUI dashboard (SQLite)

## Quick Start

    docker compose up -d --build

The dashboard will be available at http://<host>:8090.

## Router Setup

Copy healthcheck.sh to /jffs/scripts/healthcheck.sh on the router and add a cron job:

    */1 * * * * /jffs/scripts/healthcheck.sh

Edit the DASHBOARD_URL variable in the script to point to your dashboard host.

## API

- POST /api/health - Submit a metrics payload (JSON)
- GET /api/health/latest - Retrieve the most recent metric record

## Dashboard Features

- Status cards: CPU load, memory %, CPU temp, client count, uptime
- Charts: CPU load average, memory usage, temperature, WAN throughput, connected clients
- Time range filter: 1 hour, 6 hours, 24 hours, 3 days, 7 days
- Auto-refresh: Updates every 60 seconds

## Stack

- Python 3.12 / NiceGUI 3.x
- SQLite (persisted via Docker volume)
- Apache ECharts (via NiceGUI)

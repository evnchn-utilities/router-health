from nicegui import ui, app
from fastapi import Request
from fastapi.responses import JSONResponse
import sqlite3
import os
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = os.environ.get('DB_PATH', '/data/health.db')


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = get_db()
    conn.execute('''CREATE TABLE IF NOT EXISTS metrics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TEXT NOT NULL,
        load_1m REAL,
        load_5m REAL,
        load_15m REAL,
        mem_total_kb INTEGER,
        mem_free_kb INTEGER,
        mem_available_kb INTEGER,
        cpu_temp_c REAL,
        wifi_temp_c REAL,
        wan_rx_bytes INTEGER,
        wan_tx_bytes INTEGER,
        client_count INTEGER,
        uptime_seconds INTEGER
    )''')
    conn.commit()
    conn.close()


init_db()


@app.post('/api/health')
async def receive_health(request: Request):
    data = await request.json()
    conn = get_db()
    conn.execute(
        '''INSERT INTO metrics
           (timestamp, load_1m, load_5m, load_15m,
            mem_total_kb, mem_free_kb, mem_available_kb,
            cpu_temp_c, wifi_temp_c,
            wan_rx_bytes, wan_tx_bytes,
            client_count, uptime_seconds)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (datetime.now().isoformat(),
         data.get('load_1m'), data.get('load_5m'), data.get('load_15m'),
         data.get('mem_total_kb'), data.get('mem_free_kb'), data.get('mem_available_kb'),
         data.get('cpu_temp_c'), data.get('wifi_temp_c'),
         data.get('wan_rx_bytes'), data.get('wan_tx_bytes'),
         data.get('client_count'), data.get('uptime_seconds')))
    conn.commit()
    conn.close()
    return JSONResponse({'status': 'ok'})


@app.get('/api/health/latest')
async def get_latest():
    conn = get_db()
    row = conn.execute('SELECT * FROM metrics ORDER BY id DESC LIMIT 1').fetchone()
    conn.close()
    if row:
        return JSONResponse(dict(row))
    return JSONResponse({})


def fetch_metrics(hours=24):
    conn = get_db()
    since = (datetime.now() - timedelta(hours=hours)).isoformat()
    rows = conn.execute(
        'SELECT * FROM metrics WHERE timestamp > ? ORDER BY timestamp ASC',
        (since,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def compute_throughput(rows):
    """Compute network throughput in Mbps from cumulative byte counters."""
    times, rx_mbps, tx_mbps = [], [], []
    for i in range(1, len(rows)):
        prev, curr = rows[i - 1], rows[i]
        try:
            t0 = datetime.fromisoformat(prev['timestamp'])
            t1 = datetime.fromisoformat(curr['timestamp'])
            dt = (t1 - t0).total_seconds()
            if dt <= 0:
                continue
            drx = curr['wan_rx_bytes'] - prev['wan_rx_bytes']
            dtx = curr['wan_tx_bytes'] - prev['wan_tx_bytes']
            if drx < 0 or dtx < 0:
                continue  # counter reset
            times.append(curr['timestamp'])
            rx_mbps.append(round(drx * 8 / dt / 1_000_000, 2))
            tx_mbps.append(round(dtx * 8 / dt / 1_000_000, 2))
        except (TypeError, KeyError):
            continue
    return times, rx_mbps, tx_mbps


def make_load_chart(rows):
    times = [r['timestamp'][11:16] for r in rows]
    return {
        'tooltip': {'trigger': 'axis'},
        'legend': {'data': ['1m', '5m', '15m']},
        'xAxis': {'type': 'category', 'data': times},
        'yAxis': {'type': 'value', 'name': 'Load'},
        'series': [
            {'name': '1m', 'type': 'line', 'data': [r['load_1m'] for r in rows], 'smooth': True, 'showSymbol': False},
            {'name': '5m', 'type': 'line', 'data': [r['load_5m'] for r in rows], 'smooth': True, 'showSymbol': False},
            {'name': '15m', 'type': 'line', 'data': [r['load_15m'] for r in rows], 'smooth': True, 'showSymbol': False},
        ],
    }


def make_memory_chart(rows):
    times = [r['timestamp'][11:16] for r in rows]
    mem_used_pct = []
    for r in rows:
        total = r['mem_total_kb'] or 1
        avail = r['mem_available_kb'] or 0
        mem_used_pct.append(round((total - avail) / total * 100, 1))
    return {
        'tooltip': {'trigger': 'axis', 'formatter': '{b}<br/>{a}: {c}%'},
        'xAxis': {'type': 'category', 'data': times},
        'yAxis': {'type': 'value', 'name': '%', 'max': 100},
        'series': [
            {'name': 'Memory Used', 'type': 'line', 'data': mem_used_pct, 'smooth': True, 'showSymbol': False,
             'areaStyle': {'opacity': 0.3}},
        ],
    }


def make_temp_chart(rows):
    times = [r['timestamp'][11:16] for r in rows]
    return {
        'tooltip': {'trigger': 'axis'},
        'legend': {'data': ['CPU', 'WiFi']},
        'xAxis': {'type': 'category', 'data': times},
        'yAxis': {'type': 'value', 'name': 'Celsius'},
        'series': [
            {'name': 'CPU', 'type': 'line', 'data': [r['cpu_temp_c'] for r in rows], 'smooth': True, 'showSymbol': False},
            {'name': 'WiFi', 'type': 'line', 'data': [r['wifi_temp_c'] for r in rows], 'smooth': True, 'showSymbol': False},
        ],
    }


def make_throughput_chart(rows):
    times, rx, tx = compute_throughput(rows)
    labels = [t[11:16] for t in times]
    return {
        'tooltip': {'trigger': 'axis'},
        'legend': {'data': ['Download', 'Upload']},
        'xAxis': {'type': 'category', 'data': labels},
        'yAxis': {'type': 'value', 'name': 'Mbps'},
        'series': [
            {'name': 'Download', 'type': 'line', 'data': rx, 'smooth': True, 'showSymbol': False, 'areaStyle': {'opacity': 0.2}},
            {'name': 'Upload', 'type': 'line', 'data': tx, 'smooth': True, 'showSymbol': False, 'areaStyle': {'opacity': 0.2}},
        ],
    }


def make_clients_chart(rows):
    times = [r['timestamp'][11:16] for r in rows]
    return {
        'tooltip': {'trigger': 'axis'},
        'xAxis': {'type': 'category', 'data': times},
        'yAxis': {'type': 'value', 'name': 'Clients', 'minInterval': 1},
        'series': [
            {'name': 'Clients', 'type': 'line', 'data': [r['client_count'] for r in rows], 'smooth': True,
             'showSymbol': False, 'areaStyle': {'opacity': 0.2}},
        ],
    }


@ui.page('/')
def dashboard():
    ui.dark_mode()

    with ui.header().classes('items-center justify-between'):
        ui.label('RT-AX82U Health Dashboard').classes('text-h5 font-bold')
        hours_select = ui.select(
            {1: '1 hour', 6: '6 hours', 24: '24 hours', 72: '3 days', 168: '7 days'},
            value=24, label='Time range',
        ).classes('w-36').props('dense outlined dark')

    rows = fetch_metrics(24)
    latest = rows[-1] if rows else {}

    # Status cards
    with ui.row().classes('w-full justify-center gap-4 p-4'):
        with ui.card().classes('w-44 items-center'):
            ui.label('CPU Load').classes('text-caption text-grey')
            load_label = ui.label(f"{latest.get('load_1m', '—')}").classes('text-h5 font-bold')
        with ui.card().classes('w-44 items-center'):
            ui.label('Memory').classes('text-caption text-grey')
            total = latest.get('mem_total_kb', 1) or 1
            avail = latest.get('mem_available_kb', 0) or 0
            pct = round((total - avail) / total * 100, 1) if latest else 0
            mem_label = ui.label(f"{pct}%").classes('text-h5 font-bold')
        with ui.card().classes('w-44 items-center'):
            ui.label('CPU Temp').classes('text-caption text-grey')
            temp_label = ui.label(f"{latest.get('cpu_temp_c', '—')} C").classes('text-h5 font-bold')
        with ui.card().classes('w-44 items-center'):
            ui.label('Clients').classes('text-caption text-grey')
            clients_label = ui.label(f"{latest.get('client_count', '—')}").classes('text-h5 font-bold')
        with ui.card().classes('w-44 items-center'):
            ui.label('Uptime').classes('text-caption text-grey')
            secs = latest.get('uptime_seconds', 0) or 0
            h, m = divmod(secs // 60, 60)
            d, h = divmod(h, 24)
            uptime_label = ui.label(f"{d}d {h}h {m}m").classes('text-h5 font-bold')

    # Charts
    with ui.row().classes('w-full gap-4 px-4'):
        with ui.card().classes('flex-1'):
            ui.label('CPU Load Average').classes('text-subtitle1 font-bold')
            load_chart = ui.echart(make_load_chart(rows)).classes('w-full h-64')
        with ui.card().classes('flex-1'):
            ui.label('Memory Usage').classes('text-subtitle1 font-bold')
            mem_chart = ui.echart(make_memory_chart(rows)).classes('w-full h-64')

    with ui.row().classes('w-full gap-4 px-4'):
        with ui.card().classes('flex-1'):
            ui.label('Temperature').classes('text-subtitle1 font-bold')
            temp_chart = ui.echart(make_temp_chart(rows)).classes('w-full h-64')
        with ui.card().classes('flex-1'):
            ui.label('WAN Throughput').classes('text-subtitle1 font-bold')
            throughput_chart = ui.echart(make_throughput_chart(rows)).classes('w-full h-64')

    with ui.row().classes('w-full gap-4 px-4 pb-4'):
        with ui.card().classes('flex-1'):
            ui.label('Connected Clients').classes('text-subtitle1 font-bold')
            clients_chart = ui.echart(make_clients_chart(rows)).classes('w-full h-64')

    def refresh():
        hrs = hours_select.value
        data = fetch_metrics(hrs)
        if not data:
            return
        latest = data[-1]
        # Update cards
        load_label.text = f"{latest.get('load_1m', '—')}"
        total = latest.get('mem_total_kb', 1) or 1
        avail = latest.get('mem_available_kb', 0) or 0
        mem_label.text = f"{round((total - avail) / total * 100, 1)}%"
        temp_label.text = f"{latest.get('cpu_temp_c', '—')} C"
        clients_label.text = f"{latest.get('client_count', '—')}"
        secs = latest.get('uptime_seconds', 0) or 0
        h, m = divmod(secs // 60, 60)
        d, h = divmod(h, 24)
        uptime_label.text = f"{d}d {h}h {m}m"
        # Update charts (NiceGUI 3.x: options property has no setter, mutate in place)
        for chart, maker in [
            (load_chart, make_load_chart),
            (mem_chart, make_memory_chart),
            (temp_chart, make_temp_chart),
            (throughput_chart, make_throughput_chart),
            (clients_chart, make_clients_chart),
        ]:
            chart.options.clear()
            chart.options.update(maker(data))
            chart.update()

    hours_select.on_value_change(lambda: refresh())
    ui.timer(60, refresh)

ui.run(host='0.0.0.0', port=8090, title='Router Health', reload=False)

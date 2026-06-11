from nicegui import ui, app as nicegui_app
import httpx
from datetime import datetime

API_BASE = "http://localhost:8000/api/v1"
API_KEY = "test-api-key-123"

# ── shared state ─────────────────────────────────────────────────────────────
logs_data: list[dict] = []
stats = {"total": 0, "errors": 0, "warnings": 0, "sources": set()}


async def fetch_logs(source="", level="", search=""):
    params = {"limit": 100, "offset": 0}
    if source: params["source"] = source
    if level:  params["level"]  = level
    if search: params["search"] = search
    try:
        async with httpx.AsyncClient() as c:
            r = await c.get(f"{API_BASE}/logs", params=params, timeout=5)
            return r.json().get("logs", []) if r.status_code == 200 else []
    except Exception:
        return []


async def send_log(source, level, message):
    payload = {"source": source, "level": level, "message": message}
    try:
        async with httpx.AsyncClient() as c:
            r = await c.post(f"{API_BASE}/logs", json=payload,
                             params={"api_key": API_KEY}, timeout=5)
            return r.status_code == 200
    except Exception:
        return False


LEVEL_COLOR = {
    "DEBUG":    ("bg-gray-700",   "text-gray-300"),
    "INFO":     ("bg-blue-900",   "text-blue-300"),
    "WARNING":  ("bg-yellow-900", "text-yellow-300"),
    "ERROR":    ("bg-red-900",    "text-red-300"),
    "CRITICAL": ("bg-red-950",    "text-red-200"),
}


def build_ui():
    ui.add_head_html("""
    <style>
      body { background:#0f172a; }
      .log-row { border-bottom:1px solid #1e293b; }
      .log-row:hover { background:#1e293b !important; }
    </style>
    """)

    with ui.column().classes("w-full min-h-screen bg-slate-900 text-white p-6 gap-6"):

        # ── Header ───────────────────────────────────────────────────────────
        with ui.row().classes("w-full items-center justify-between"):
            with ui.column().classes("gap-1"):
                ui.label("Log Intelligence").classes("text-3xl font-bold text-white")
                ui.label("Real-Time Log Monitoring & Anomaly Detection").classes("text-slate-400 text-sm")
            ui.badge("LIVE", color="green").classes("text-xs px-3 py-1 animate-pulse")

        # ── Stats Cards ──────────────────────────────────────────────────────
        with ui.row().classes("w-full gap-4"):
            total_card  = ui.card().classes("flex-1 bg-slate-800 border border-slate-700 rounded-xl p-4")
            error_card  = ui.card().classes("flex-1 bg-slate-800 border border-slate-700 rounded-xl p-4")
            warn_card   = ui.card().classes("flex-1 bg-slate-800 border border-slate-700 rounded-xl p-4")
            source_card = ui.card().classes("flex-1 bg-slate-800 border border-slate-700 rounded-xl p-4")

        with total_card:
            ui.label("Total Logs").classes("text-slate-400 text-xs uppercase tracking-wider")
            total_label = ui.label("0").classes("text-4xl font-bold text-white mt-1")

        with error_card:
            ui.label("Errors").classes("text-slate-400 text-xs uppercase tracking-wider")
            error_label = ui.label("0").classes("text-4xl font-bold text-red-400 mt-1")

        with warn_card:
            ui.label("Warnings").classes("text-slate-400 text-xs uppercase tracking-wider")
            warn_label = ui.label("0").classes("text-4xl font-bold text-yellow-400 mt-1")

        with source_card:
            ui.label("Active Services").classes("text-slate-400 text-xs uppercase tracking-wider")
            source_label = ui.label("0").classes("text-4xl font-bold text-blue-400 mt-1")

        # ── Send Log Form ─────────────────────────────────────────────────────
        with ui.card().classes("w-full bg-slate-800 border border-slate-700 rounded-xl p-5"):
            ui.label("Send a Log").classes("text-lg font-semibold text-white mb-3")
            with ui.row().classes("w-full gap-3 items-end flex-wrap"):
                src_input = ui.input("Service Name", placeholder="e.g. payment-service") \
                    .classes("flex-1 min-w-40")
                lvl_select = ui.select(
                    ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
                    value="INFO", label="Level"
                ).classes("w-40")
                msg_input = ui.input("Message", placeholder="Log message...") \
                    .classes("flex-1 min-w-60")

                status_label = ui.label("").classes("text-sm")

                async def on_send():
                    if not src_input.value or not msg_input.value:
                        status_label.set_text("⚠ Fill in service and message")
                        status_label.classes("text-yellow-400", remove="text-green-400 text-red-400")
                        return
                    ok = await send_log(src_input.value, lvl_select.value, msg_input.value)
                    if ok:
                        status_label.set_text("✓ Log sent!")
                        status_label.classes("text-green-400", remove="text-yellow-400 text-red-400")
                        msg_input.set_value("")
                        await refresh_logs()
                    else:
                        status_label.set_text("✗ Failed — is API running?")
                        status_label.classes("text-red-400", remove="text-yellow-400 text-green-400")

                ui.button("Send", on_click=on_send, icon="send") \
                    .classes("bg-blue-600 hover:bg-blue-500 text-white px-6")

        # ── Filters ───────────────────────────────────────────────────────────
        with ui.card().classes("w-full bg-slate-800 border border-slate-700 rounded-xl p-5"):
            ui.label("Search & Filter").classes("text-lg font-semibold text-white mb-3")
            with ui.row().classes("w-full gap-3 items-end flex-wrap"):
                f_source = ui.input("Filter by Service").classes("flex-1 min-w-40")
                f_level  = ui.select(
                    ["", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
                    value="", label="Level"
                ).classes("w-40")
                f_search = ui.input("Search message").classes("flex-1 min-w-60")

                async def on_filter():
                    await refresh_logs(f_source.value, f_level.value, f_search.value)

                ui.button("Search", on_click=on_filter, icon="search") \
                    .classes("bg-slate-600 hover:bg-slate-500 text-white px-6")
                ui.button("Clear", on_click=lambda: (
                    f_source.set_value(""), f_level.set_value(""), f_search.set_value("")
                ), icon="clear").classes("bg-slate-700 hover:bg-slate-600 text-white px-4")

        # ── Log Table ─────────────────────────────────────────────────────────
        with ui.card().classes("w-full bg-slate-800 border border-slate-700 rounded-xl p-5"):
            with ui.row().classes("w-full items-center justify-between mb-3"):
                ui.label("Live Log Feed").classes("text-lg font-semibold text-white")
                last_updated = ui.label("").classes("text-slate-500 text-xs")

            # Table header
            with ui.row().classes("w-full px-3 py-2 bg-slate-900 rounded-lg text-slate-400 text-xs uppercase tracking-wider"):
                ui.label("Time").classes("w-36")
                ui.label("Service").classes("w-40")
                ui.label("Level").classes("w-24")
                ui.label("Message").classes("flex-1")

            log_container = ui.column().classes("w-full gap-0 max-h-96 overflow-y-auto")

        # ── Footer ────────────────────────────────────────────────────────────
        ui.label("Log Intelligence SaaS • Powered by FastAPI + Redis + ClickHouse") \
            .classes("text-slate-600 text-xs text-center w-full")

    # ── Refresh logic ─────────────────────────────────────────────────────────
    async def refresh_logs(source="", level="", search=""):
        data = await fetch_logs(source, level, search)

        total  = len(data)
        errors = sum(1 for l in data if l.get("level") == "ERROR")
        warns  = sum(1 for l in data if l.get("level") == "WARNING")
        srcs   = len({l.get("source", "") for l in data if l.get("source")})

        total_label.set_text(str(total))
        error_label.set_text(str(errors))
        warn_label.set_text(str(warns))
        source_label.set_text(str(srcs))
        last_updated.set_text(f"Last updated: {datetime.now().strftime('%H:%M:%S')}")

        log_container.clear()
        with log_container:
            if not data:
                ui.label("No logs found.").classes("text-slate-500 text-sm p-4")
            for log in data:
                lvl = log.get("level", "INFO")
                bg, fg = LEVEL_COLOR.get(lvl, ("bg-slate-800", "text-slate-300"))
                ts_raw = log.get("timestamp", "")
                try:
                    ts = datetime.fromisoformat(str(ts_raw)).strftime("%H:%M:%S")
                except Exception:
                    ts = str(ts_raw)[:8]

                with ui.row().classes(f"w-full px-3 py-2 log-row rounded items-start"):
                    ui.label(ts).classes("w-36 text-slate-400 text-xs font-mono pt-1")
                    ui.label(log.get("source", "-")).classes("w-40 text-cyan-400 text-xs font-mono truncate pt-1")
                    ui.badge(lvl).classes(f"w-24 text-xs {fg} {bg} rounded px-2 py-1")
                    ui.label(log.get("message", "")).classes("flex-1 text-slate-300 text-xs break-all")

    # auto-refresh every 10s
    ui.timer(10.0, refresh_logs)
    ui.timer(0.1, refresh_logs, once=True)  # initial load

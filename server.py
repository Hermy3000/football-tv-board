"""Local Liga Portugal TV board. Serves www/ and JSON APIs."""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from api.competition import competition_response
from fetch_ondebola import load_cached, load_config, refresh, lisbon_tz
from fetch_results import load_cached_results, refresh_results

ROOT = Path(__file__).resolve().parent
WWW = ROOT / "public" if (ROOT / "public").exists() else ROOT / "www"


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WWW), **kwargs)

    def log_message(self, fmt, *args):
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    def _json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/competition":
            return self._json(*competition_response(self.path))
        if path == "/api/matches":
            data = load_cached()
            if data is None:
                return self._json({"error": "no data yet", "matches": []}, 404)
            return self._json(data)
        if path == "/api/results":
            data = load_cached_results()
            if data is None:
                return self._json({"error": "no results yet", "matches": []}, 404)
            return self._json(data)
        if path == "/api/status":
            cfg = load_config()
            data = load_cached()
            return self._json(
                {
                    "ok": True,
                    "fetched_at": data.get("fetched_at") if data else None,
                    "count": data.get("count") if data else 0,
                    "daily_refresh": f"{cfg.get('daily_refresh_hour', 8):02d}:{cfg.get('daily_refresh_minute', 0):02d}",
                    "timezone": cfg.get("timezone", "Europe/Lisbon"),
                }
            )
        return super().do_GET()

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/refresh":
            try:
                data = refresh()
                return self._json({"ok": True, **data})
            except Exception as exc:
                return self._json({"ok": False, "error": str(exc)}, 502)
        if path in ("/api/refresh-results", "/api/results") and self.command == "POST":
            try:
                data = refresh_results()
                return self._json({"ok": True, **data})
            except Exception as exc:
                return self._json({"ok": False, "error": str(exc)}, 502)
        if path == "/api/matches":
            try:
                data = refresh()
                return self._json({"ok": True, **data})
            except Exception as exc:
                return self._json({"ok": False, "error": str(exc)}, 502)
        self.send_error(404)


def seconds_until_daily(hour: int, minute: int) -> float:
    now = datetime.now(tz=lisbon_tz())
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


def daily_loop():
    cfg = load_config()
    hour = int(cfg.get("daily_refresh_hour", 8))
    minute = int(cfg.get("daily_refresh_minute", 0))
    while True:
        wait = seconds_until_daily(hour, minute)
        print(f"Next automatic fetch in {int(wait)}s (daily {hour:02d}:{minute:02d} Lisbon)")
        time.sleep(wait)
        try:
            data = refresh()
            print(f"Daily fetch ok: {data['count']} matches at {data['fetched_at']}")
        except Exception as exc:
            print(f"Daily fetch failed: {exc}")
        try:
            results = refresh_results()
            print(f"Daily results ok: {results['count']} at {results['fetched_at']}")
        except Exception as exc:
            print(f"Daily results failed: {exc}")
        time.sleep(2)


def listen_addr(cfg_host: str, cfg_port: int) -> tuple[str, int]:
    # IIS HttpPlatformHandler assigns a private port and reverse-proxies.
    platform_port = os.environ.get("HTTP_PLATFORM_PORT")
    if platform_port:
        return "127.0.0.1", int(platform_port)
    return cfg_host, int(cfg_port)


def main():
    cfg = load_config()
    host, port = listen_addr(cfg.get("host", "0.0.0.0"), cfg.get("port", 8787))
    WWW.mkdir(exist_ok=True)

    def boot_fetch():
        try:
            refresh()
            print("Initial TV fetch complete.")
        except Exception as exc:
            print(f"Initial TV fetch failed (using cache if present): {exc}")
        try:
            refresh_results()
            print("Initial results fetch complete.")
        except Exception as exc:
            print(f"Initial results fetch failed (using cache if present): {exc}")

    threading.Thread(target=boot_fetch, daemon=True).start()
    threading.Thread(target=daily_loop, daemon=True).start()
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"Liga Portugal TV board: http://{host}:{port}/")
    print("POST /api/refresh for a manual update.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("Stopping.")
        httpd.server_close()


if __name__ == "__main__":
    main()

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api._json import JsonHandler
from fetch_ondebola import load_cached, refresh


class handler(JsonHandler):
    def do_GET(self) -> None:
        self._live()

    def do_POST(self) -> None:
        self._live()

    def _live(self) -> None:
        try:
            data = refresh()
            self._send({"ok": True, **data})
        except Exception as exc:
            cached = load_cached()
            if cached:
                self._send({"ok": True, **cached})
                return
            self._send({"ok": False, "error": str(exc), "matches": []}, 502)

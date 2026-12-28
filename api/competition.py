import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api._json import JsonHandler
from competitions import COMPETITIONS
from fetch_results import fetch_competition


def competition_response(path: str) -> tuple[dict, int]:
    key = parse_qs(urlsplit(path).query).get("id", [""])[0]
    competition = COMPETITIONS.get(key)
    if not competition:
        return {"error": "Competition not found."}, 404
    try:
        return fetch_competition(competition), 200
    except (OSError, ValueError, KeyError, TypeError):
        message = "Cup matches" if "fotmob" in competition else "Standings"
        return {"error": f"{message} are temporarily unavailable."}, 502


class handler(JsonHandler):
    def do_GET(self) -> None:
        self._send(*competition_response(self.path))

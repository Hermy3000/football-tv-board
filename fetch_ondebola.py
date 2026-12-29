"""Fetch Liga Portugal kick-off times and TV channels from ondebola.com."""

from __future__ import annotations

import json
import os
import re
import html
import tempfile
import unicodedata
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore

ROOT = Path(__file__).resolve().parent
if os.environ.get("VERCEL"):
    DATA_DIR = Path(tempfile.gettempdir()) / "liga-portugal-tv"
else:
    DATA_DIR = ROOT / "data"
DATA_FILE = DATA_DIR / "matches.json"
CONFIG_FILE = ROOT / "config.json"

PT_MONTHS = {
    "jan": 1,
    "fev": 2,
    "mar": 3,
    "abr": 4,
    "mai": 5,
    "jun": 6,
    "jul": 7,
    "ago": 8,
    "set": 9,
    "out": 10,
    "nov": 11,
    "dez": 12,
}

USER_AGENT = (
    "LigaPortugalTV/1.0 (local; +https://ondebola.com; personal schedule board)"
)


def load_config() -> dict[str, Any]:
    if CONFIG_FILE.exists():
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    return {
        "source_url": "https://ondebola.com/",
        "timezone": "Europe/Lisbon",
    }


def lisbon_tz():
    if ZoneInfo is not None:
        try:
            return ZoneInfo("Europe/Lisbon")
        except Exception:
            pass
    from datetime import timezone

    return timezone(timedelta(hours=1))


def _clean(text: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"\s+", " ", text).strip(" |")


def parse_kickoff(date_cell: str, now: datetime) -> tuple[str, str | None]:
    """Return (display, iso) from 'Sab 22 Ago | 15:30 | hoje'."""
    display = _clean(date_cell).replace(" | hoje", "").replace(" hoje", "")
    m = re.search(
        r"(\d{1,2})\s+(Jan|Fev|Mar|Abr|Mai|Jun|Jul|Ago|Set|Out|Nov|Dez)\s*[|]?\s*(\d{1,2}):(\d{2})",
        display,
        re.I,
    )
    if not m:
        return display, None
    day = int(m.group(1))
    month = PT_MONTHS[m.group(2).lower()]
    hour = int(m.group(3))
    minute = int(m.group(4))
    year = now.year
    try:
        dt = datetime(year, month, day, hour, minute, tzinfo=lisbon_tz())
    except ValueError:
        return display, None
    # listings wrap the calendar year
    if dt < now - timedelta(days=60):
        dt = dt.replace(year=year + 1)
    return display, dt.isoformat()


def competition_label(extra: str) -> str | None:
    extra_l = extra.lower()
    plain = "".join(
        char for char in unicodedata.normalize("NFD", extra_l)
        if not unicodedata.combining(char)
    )
    if "futsal" in plain or "feminino" in plain:
        return None
    if any(name in plain for name in (
        "community shield", "supertaca inglesa", "supertaca de inglaterra", "supertaca inglaterra",
    )):
        return "Community Shield"
    if any(name in plain for name in (
        "supercopa de espana", "supercopa espanhola", "supertaca de espanha",
        "supertaca espanha", "supertaca espanhola", "spanish super cup",
    )):
        return "Spanish Super Cup"
    if (
        plain.strip() == "supertaca"
        or plain.startswith("supertaca,")
        or any(name in plain for name in (
            "supertaca candido", "supertaca de portugal", "supertaca portugal", "supertaca portuguesa",
        ))
    ):
        return "Supertaça"
    if "taca de portugal" in plain or "taca portugal" in plain:
        return "Taça de Portugal"
    if "taca da liga" in plain and ("ingl" in plain or "inglesa" in plain):
        return "EFL Cup"
    if "taca da liga" in plain or "allianz cup" in plain:
        return "Taça da Liga"
    if any(name in plain for name in ("fa cup", "taca de inglaterra", "taca inglaterra")):
        return "FA Cup"
    if any(name in plain for name in ("efl cup", "carabao cup", "league cup", "taca liga inglesa")):
        return "EFL Cup"
    if any(name in plain for name in ("copa del rey", "taca do rei", "taca de espanha", "taca espanha")):
        return "Copa del Rey"
    if "liga portugal 2" in extra_l or "liga 2" in extra_l:
        return None
    if "liga campeões" in extra_l or "champions league" in extra_l:
        return "Champions League"
    if "liga europa" in extra_l or "europa league" in extra_l:
        return "Europa League"
    # "Liga Espanha, J2" is matchweek 2; "Liga Espanha 2" would be Segunda
    if extra_l.startswith("liga espanha 2") or "segunda divisão" in extra_l or "segunda division" in extra_l:
        return None
    if "liga espanha" in extra_l or "la liga" in extra_l:
        return "La Liga"
    if "liga portugal" in extra_l:
        return "Liga Portugal"
    if "liga inglaterra" in extra_l or "premier league" in extra_l:
        return "Premier League"
    return None


def parse_matches(page_html: str, fetched_at: datetime) -> list[dict[str, Any]]:
    matches: list[dict[str, Any]] = []
    for gid, body in re.findall(r'<tr data-game-id="(\d+)">(.*?)</tr>', page_html, re.S):
        extra_m = re.search(r'class="extra">(.*?)</span>', body, re.S)
        extra = _clean(extra_m.group(1)) if extra_m else ""
        league = competition_label(extra)
        if not league:
            continue
        teams = [_clean(x) for x in re.findall(r'class="team">(.*?)</span>', body)]
        if len(teams) < 2:
            continue
        if teams[0].lower() == "vários":
            continue
        if teams[0].lower() == "início" and teams[1].lower() == "competição":
            continue
        date_m = re.search(r'class="col-date">(.*?)</td>', body, re.S)
        channel_m = re.search(r'class="col-channel">(.*?)</td>', body, re.S)
        date_display, kickoff_iso = parse_kickoff(date_m.group(1) if date_m else "", fetched_at)
        channel = _clean(channel_m.group(1) if channel_m else "") or "TBC"
        home, away = teams[0], teams[1]
        benfica = "benfica" in f"{home} {away}".lower()
        matches.append(
            {
                "id": gid,
                "home": home,
                "away": away,
                "league": league,
                "competition": extra,
                "date_display": date_display,
                "kickoff_iso": kickoff_iso,
                "channel": channel,
                "benfica": benfica,
                "source_url": "https://ondebola.com/",
            }
        )

    def sort_key(item: dict[str, Any]):
        iso = item.get("kickoff_iso")
        return iso or "9999"

    matches.sort(key=sort_key)
    return matches


def fetch_html(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
    return raw.decode(charset, errors="replace")


def refresh() -> dict[str, Any]:
    cfg = load_config()
    url = cfg.get("source_url") or "https://ondebola.com/"
    now = datetime.now(tz=lisbon_tz())
    page = fetch_html(url)
    matches = parse_matches(page, now)
    payload = {
        "source": url,
        "fetched_at": now.isoformat(),
        "timezone": "Europe/Lisbon",
        "count": len(matches),
        "matches": matches,
    }
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        DATA_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass
    return payload


def load_cached() -> dict[str, Any] | None:
    if not DATA_FILE.exists():
        return None
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    data = refresh()
    print(f"Fetched {data['count']} Liga Portugal matches from {data['source']}")
    for m in data["matches"]:
        flag = " *" if m["benfica"] else ""
        print(f"  {m['date_display']:22}  {m['home']} vs {m['away']:20}  {m['channel']}{flag}")

"""Competition names, source identifiers and domestic cup fixtures."""

from __future__ import annotations

import json
import re
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "public" if (ROOT / "public").exists() else ROOT / "www"
COMPETITIONS = json.loads((WEB / "competitions.json").read_text(encoding="utf-8"))

_NEXT_DATA = re.compile(r'<script\b[^>]*\bid="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
_SCORE = re.compile(r"(\d+)\s*[-–]\s*(\d+)")


def _fetch_cup_page(source: str) -> dict:
    request = urllib.request.Request(source, headers={
        "User-Agent": "Mozilla/5.0",
        "Accept": "text/html",
    })
    with urllib.request.urlopen(request, timeout=12) as response:
        page = response.read().decode("utf-8")
    data = _NEXT_DATA.search(page)
    if not data:
        raise ValueError("Cup fixture data missing")
    return json.loads(data.group(1))["props"]["pageProps"]


def _cup_matches(page: dict, league: str, source: str, now: datetime) -> list[dict]:
    matches = page["overview"]["matches"]["allMatches"]
    items = []
    for match in matches:
        item = cup_match(match, league, source, now)
        if item is not None:
            items.append(item)
    return items


def fetch_cup(competition: dict, now: datetime, *, include_previous: bool = False) -> dict:
    source = f"https://www.fotmob.com/en-GB/leagues/{competition['fotmob']}"
    league = competition["name"]
    page = _fetch_cup_page(source)
    items = _cup_matches(page, league, source, now)
    fixtures = [item for item in items if "home_score" not in item]
    results = [item for item in items if "home_score" in item]

    seasons = page.get("allAvailableSeasons") or []
    if include_previous and competition.get("previous_edition") and not results and len(seasons) > 1:
        query = urlencode({"season": seasons[1].replace("/", "-")})
        previous_url = f"{source}?{query}"
        try:
            previous = _cup_matches(_fetch_cup_page(previous_url), league, previous_url, now)
        except (OSError, ValueError, KeyError, TypeError):
            previous = []
        results = [item for item in previous if "home_score" in item and not item["live"]]

    fixtures.sort(key=lambda match: match["kickoff_iso"])
    results.sort(key=lambda match: match["kickoff_iso"], reverse=True)
    return {
        "source": source,
        "source_name": "FotMob",
        "fixtures": fixtures,
        "results": results,
    }


def cup_match(match: dict, league: str, source: str, now: datetime) -> dict | None:
    status = match.get("status") or {}
    raw_time = status.get("utcTime")
    home = (match.get("home") or {}).get("name")
    away = (match.get("away") or {}).get("name")
    if not raw_time or not home or not away or status.get("cancelled"):
        return None
    kickoff = datetime.fromisoformat(raw_time.replace("Z", "+00:00")).astimezone(now.tzinfo)
    label = (status.get("reason") or {}).get("short")
    live = bool(status.get("started") and not status.get("finished"))
    round_name = match.get("roundName") or ""
    if isinstance(round_name, int):
        round_name = f"Round {round_name}"
    item = {
        "id": f"fotmob-{match['id']}",
        "home": home,
        "away": away,
        "league": league,
        "competition": round_name,
        "date_display": kickoff.strftime("%a %d %b %H:%M"),
        "kickoff_iso": kickoff.isoformat(),
        "benfica": "benfica" in f"{home} {away}".lower(),
        "source_url": source,
    }
    if live or status.get("finished"):
        score = _SCORE.search(status.get("scoreStr") or "")
        if not score:
            return None
        item.update(home_score=score[1], away_score=score[2], status="LIVE" if live else (label or "FT"), live=live)
    elif kickoff < now:
        return None
    return item

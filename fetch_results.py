"""Fetch latest scores and kick-off times from BBC Sport scores-fixtures pages.

Google Search sports cards are JS-walled from this machine (enablejs challenge),
so the board uses BBC Sport's public results pages, which include UTC kick-off
and full-time scores for the same competitions.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from typing import Any
from urllib.error import HTTPError, URLError

from competitions import COMPETITIONS, fetch_cup
from fetch_ondebola import DATA_DIR, lisbon_tz

RESULTS_FILE = DATA_DIR / "results.json"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)

LEAGUES: list[tuple[str, str]] = [
    (competition["name"], competition["bbc"])
    for competition in COMPETITIONS.values()
    if "bbc" in competition
]
CUPS = [competition for competition in COMPETITIONS.values() if "fotmob" in competition]

_INITIAL_RE = re.compile(r'window\.__INITIAL_DATA__="((?:\\.|[^"\\])*)"')


def _fetch(url: str, timeout: int = 15) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-GB,en;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def _parse_initial(html: str) -> Any:
    m = _INITIAL_RE.search(html)
    if not m:
        return None
    return json.loads(json.loads('"' + m.group(1) + '"'))


def fetch_competition(competition: dict) -> dict:
    now = datetime.now(tz=lisbon_tz())
    if "fotmob" in competition:
        return {"kind": "cup", **fetch_cup(competition, now, include_previous=True)}

    source = f"https://www.bbc.com/sport/football/{competition['bbc']}/table"
    payload = _parse_initial(_fetch(source, timeout=12))
    rows = []
    if payload:
        for key, block in payload["data"].items():
            if not key.startswith("football-table?"):
                continue
            for tournament in block["data"]["tournaments"]:
                for stage in tournament.get("stages", []):
                    for round_data in stage.get("rounds", []):
                        for team in round_data.get("participants", []):
                            if not isinstance(team.get("points"), int) or not team.get("rank"):
                                continue
                            rows.append({
                                "rank": team["rank"],
                                "team": team["name"],
                                "played": team["matchesPlayed"],
                                "won": team["wins"],
                                "drawn": team["draws"],
                                "lost": team["losses"],
                                "difference": team["goalDifference"],
                                "points": team["points"],
                            })
    if not rows:
        raise ValueError("Standings data missing")
    rows.sort(key=lambda row: row["rank"])
    return {"kind": "standings", "source": source, "source_name": "BBC Sport", "rows": rows}


def _walk_events(obj: Any, out: list[dict[str, Any]]) -> None:
    if isinstance(obj, dict):
        if "startDateTime" in obj and isinstance(obj.get("home"), dict) and isinstance(obj.get("away"), dict):
            out.append(obj)
        for value in obj.values():
            _walk_events(value, out)
    elif isinstance(obj, list):
        for value in obj:
            _walk_events(value, out)


def _league_urls(slug: str, now: datetime) -> list[str]:
    month = now.strftime("%Y-%m")
    prev = (now.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    base = f"https://www.bbc.com/sport/football/{slug}/scores-fixtures"
    urls = [
        base,
        f"{base}/{month}?filter=results",
    ]
    # Keep last month on the home PC always; on Vercel only in the first 10 days
    # of a month, when "latest results" still live in the previous month.
    if not os.environ.get("VERCEL") or now.day <= 10:
        urls.append(f"{base}/{prev}?filter=results")
    return urls


def _kickoff(iso: str) -> tuple[str, str | None]:
    if not iso:
        return "", None
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(lisbon_tz())
    except ValueError:
        return iso, None
    return dt.strftime("%a %d %b %H:%M"), dt.isoformat()


def _normalize(ev: dict[str, Any], league: str, source_url: str) -> dict[str, Any] | None:
    status = ev.get("status") or ""
    if status not in {"PostEvent", "MidEvent"}:
        return None
    home = ev.get("home") or {}
    away = ev.get("away") or {}
    home_name = home.get("fullName") or home.get("shortName") or ""
    away_name = away.get("fullName") or away.get("shortName") or ""
    if not home_name or not away_name:
        return None
    home_score = home.get("score")
    away_score = away.get("score")
    if home_score in (None, "") or away_score in (None, ""):
        return None
    start = ev.get("startDateTime") or ""
    date_display, kickoff_iso = _kickoff(start)
    period = ev.get("periodLabel") or {}
    period_val = period.get("value") if isinstance(period, dict) else ""
    live = status == "MidEvent"
    label = "LIVE" if live else (period_val or "FT")
    eid = ev.get("id") or ev.get("eventKey") or ev.get("urn") or f"{start}|{home_name}|{away_name}"
    return {
        "id": str(eid),
        "home": home_name,
        "away": away_name,
        "home_score": str(home_score),
        "away_score": str(away_score),
        "league": league,
        "date_display": date_display,
        "kickoff_iso": kickoff_iso,
        "status": label,
        "live": live,
        "benfica": "benfica" in f"{home_name} {away_name}".lower(),
        "source_url": source_url,
    }


def _fetch_league(league: str, slug: str, now: datetime) -> list[dict[str, Any]]:
    seen: set[str] = set()
    matches: list[dict[str, Any]] = []
    for url in _league_urls(slug, now):
        try:
            html = _fetch(url)
        except (HTTPError, URLError, TimeoutError, OSError):
            continue
        payload = _parse_initial(html)
        raw: list[dict[str, Any]] = []
        _walk_events(payload, raw)
        for ev in raw:
            item = _normalize(ev, league, url.split("?")[0])
            if not item or item["id"] in seen:
                continue
            seen.add(item["id"])
            matches.append(item)
    return matches


def refresh_results() -> dict[str, Any]:
    now = datetime.now(tz=lisbon_tz())
    matches: list[dict[str, Any]] = []
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=len(LEAGUES) + len(CUPS)) as pool:
        futs = {
            pool.submit(_fetch_league, league, slug, now): league
            for league, slug in LEAGUES
        }
        cup_futures = {
            pool.submit(fetch_cup, competition, now): competition["name"]
            for competition in CUPS
        }
        for fut in as_completed(futs):
            league = futs[fut]
            try:
                matches.extend(fut.result())
            except Exception as exc:  # pragma: no cover
                errors.append(f"{league}: {exc}")
        for fut in as_completed(cup_futures):
            try:
                matches.extend(fut.result()["results"])
            except (OSError, ValueError, KeyError) as exc:
                errors.append(f"{cup_futures[fut]}: {exc}")

    matches.sort(key=lambda m: m.get("kickoff_iso") or "", reverse=True)
    cutoff = (now - timedelta(days=21)).isoformat()
    matches = [m for m in matches if (m.get("kickoff_iso") or "") >= cutoff]
    payload = {
        "source": "https://www.bbc.com/sport/football",
        "source_name": "BBC Sport",
        "fetched_at": now.isoformat(),
        "timezone": "Europe/Lisbon",
        "count": len(matches),
        "matches": matches,
        "errors": errors,
    }
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        RESULTS_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass
    return payload


def load_cached_results() -> dict[str, Any] | None:
    if not RESULTS_FILE.exists():
        return None
    return json.loads(RESULTS_FILE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    data = refresh_results()
    print(f"Fetched {data['count']} results from {data['source_name']}")
    for m in data["matches"][:20]:
        flag = " *" if m["benfica"] else ""
        print(
            f"  {m['league']:18} {m['date_display']:18} "
            f"{m['home']} {m['home_score']}-{m['away_score']} {m['away']}  {m['status']}{flag}"
        )
    if data["errors"]:
        print("errors:", data["errors"])

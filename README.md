# Football TV board

Kick-off times, TV channels, and latest results for Liga Portugal, Premier League, La Liga, Champions League, and Europa League.

- **TV listings:** [ondebola.com](https://ondebola.com/) (Portugal time)
- **Results:** [BBC Sport](https://www.bbc.com/sport/football)

## Live

- Vercel: https://football-tv-board.vercel.app/
- Results: https://football-tv-board.vercel.app/results.html

## Run locally (this PC)

```
start.bat
```

or:

```
python server.py
```

Then open http://127.0.0.1:8787/ (LAN: http://192.168.1.95:8787/).

- **Refresh data** / **Refresh results** on the page
- Automatic fetch daily at **08:00 Europe/Lisbon** while the server is running

## Layout

- `www/` and `public/` — TV board + results pages
- `fetch_ondebola.py` — scrape listings
- `fetch_results.py` — scrape scores
- `server.py` — local server
- `api/` — Vercel serverless functions

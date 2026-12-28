const statusEl = document.getElementById("status");
const metaEl = document.getElementById("meta");
const rowsEl = document.getElementById("rows");
const btn = document.getElementById("refresh");
const filtersEl = document.getElementById("filters");

let allData = { matches: [], fetched_at: null };
let competitionsByName = new Map();
let hidden = new Set();

function fmtFetched(iso) {
  if (!iso) return "never";
  try {
    return new Date(iso).toLocaleString("en-GB", {
      timeZone: "Europe/Lisbon",
      dateStyle: "medium",
      timeStyle: "short",
    }) + " Lisbon";
  } catch {
    return iso;
  }
}

function showStatus(msg, isError) {
  statusEl.hidden = !msg;
  statusEl.textContent = msg || "";
  statusEl.classList.toggle("error", Boolean(isError));
}

function renderTable() {
  const matches = allData.matches || [];
  const visible = matches.filter((m) => !hidden.has(m.league));
  metaEl.textContent = `${visible.length} of ${matches.length} results · last fetch ${fmtFetched(allData.fetched_at)}`;
  if (!visible.length) {
    rowsEl.innerHTML =
      '<tr><td class="empty" colspan="5">No results for the selected competitions.</td></tr>';
    return;
  }
  rowsEl.innerHTML = visible
    .map((m) => {
      const cls = [m.benfica ? "benfica" : "", m.live ? "live" : ""].filter(Boolean).join(" ");
      const competition = competitionsByName.get(m.league);
      const scoreCls = m.live ? "score live" : "score";
      return `<tr class="${cls}">
      <td>${escapeHtml(m.date_display)}</td>
      <td>${competition ? competitionLink(competition, true) : escapeHtml(m.league)}</td>
      <td class="match">${escapeHtml(m.home)} <span class="vs">vs</span> ${escapeHtml(m.away)}</td>
      <td class="${scoreCls}">${escapeHtml(m.home_score)}–${escapeHtml(m.away_score)}</td>
      <td class="hide-narrow">${escapeHtml(m.status || "FT")}</td>
    </tr>`;
    })
    .join("");
}

function render(data) {
  allData = data;
  renderTable();
}

async function loadJson(urls, opts) {
  const init = { cache: "no-store", method: (opts && opts.method) || "GET" };
  let lastErr = "No data yet";
  for (const url of urls) {
    try {
      const res = await fetch(url, init);
      if (!res.ok) {
        lastErr = `HTTP ${res.status}`;
        continue;
      }
      return await res.json();
    } catch (err) {
      lastErr = String(err.message || err);
    }
  }
  throw new Error(lastErr);
}

async function load() {
  const competitions = await competitionsReady;
  competitionsByName = new Map(competitions.map((competition) => [competition.name, competition]));
  hidden = renderCompetitionFilters(filtersEl, competitions, renderTable);
  render(await loadJson(["/api/results", "/data/results.json"]));
}

async function refresh() {
  btn.disabled = true;
  showStatus("Fetching latest scores…");
  try {
    const data = await loadJson(["/api/results", "/api/refresh-results"], { method: "POST" });
    if (data.ok === false) throw new Error(data.error || "Refresh failed");
    render(data);
    showStatus(`Updated ${data.count} results.`);
  } catch (err) {
    showStatus(String(err.message || err), true);
  } finally {
    btn.disabled = false;
  }
}

btn.addEventListener("click", refresh);
load().catch((err) => {
  metaEl.textContent = "No data yet";
  showStatus(String(err.message || err), true);
});

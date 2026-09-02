const statusEl = document.getElementById("status");
const metaEl = document.getElementById("meta");
const rowsEl = document.getElementById("rows");
const btn = document.getElementById("refresh");
const filtersEl = document.getElementById("filters");

const LEAGUE_ORDER = [
  "Liga Portugal",
  "Premier League",
  "La Liga",
  "Champions League",
  "Europa League",
];

const LEAGUE_CLASS = {
  "Liga Portugal": "lp",
  "Premier League": "pl",
  "La Liga": "ll",
  "Champions League": "cl",
  "Europa League": "el",
};

const STORAGE_KEY = "tvboard-filters";

let allData = { matches: [], fetched_at: null };
let enabled = new Set(LEAGUE_ORDER);

function loadFilterState(available) {
  try {
    const raw = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
    if (Array.isArray(raw) && raw.length) {
      enabled = new Set(raw.filter((name) => available.includes(name)));
      for (const name of available) {
        if (!raw.includes(name)) enabled.add(name);
      }
    }
  } catch {
    /* ignore */
  }
  if (!enabled.size) enabled = new Set(available);
}

function saveFilterState() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify([...enabled]));
}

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

function escapeHtml(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function availableLeagues(matches) {
  const present = new Set(matches.map((m) => m.league).filter(Boolean));
  const ordered = LEAGUE_ORDER.filter((name) => present.has(name));
  for (const name of present) {
    if (!ordered.includes(name)) ordered.push(name);
  }
  return ordered;
}

function renderFilters(matches) {
  const leagues = availableLeagues(matches);
  loadFilterState(leagues);
  filtersEl.innerHTML = leagues
    .map((name) => {
      const id = `f-${name.replace(/\s+/g, "-").toLowerCase()}`;
      const checked = enabled.has(name) ? "checked" : "";
      const cls = LEAGUE_CLASS[name] || "lp";
      return `<label class="filter ${cls}" for="${id}">
        <input type="checkbox" id="${id}" value="${escapeHtml(name)}" ${checked}>
        <span>${escapeHtml(name)}</span>
      </label>`;
    })
    .join("");
  filtersEl.querySelectorAll("input[type=checkbox]").forEach((box) => {
    box.addEventListener("change", () => {
      if (box.checked) enabled.add(box.value);
      else enabled.delete(box.value);
      if (![...filtersEl.querySelectorAll("input")].some((el) => el.checked)) {
        box.checked = true;
        enabled.add(box.value);
      }
      saveFilterState();
      renderTable();
    });
  });
}

function renderTable() {
  const matches = allData.matches || [];
  const visible = matches.filter((m) => enabled.has(m.league));
  metaEl.textContent = `${visible.length} of ${matches.length} results · last fetch ${fmtFetched(allData.fetched_at)}`;
  if (!visible.length) {
    rowsEl.innerHTML =
      '<tr><td class="empty" colspan="5">No results for the selected competitions.</td></tr>';
    return;
  }
  rowsEl.innerHTML = visible
    .map((m) => {
      const cls = [m.benfica ? "benfica" : "", m.live ? "live" : ""].filter(Boolean).join(" ");
      const badge = LEAGUE_CLASS[m.league] || "lp";
      const scoreCls = m.live ? "score live" : "score";
      return `<tr class="${cls}">
      <td>${escapeHtml(m.date_display)}</td>
      <td><span class="league ${badge}">${escapeHtml(m.league || "")}</span></td>
      <td class="match">${escapeHtml(m.home)} <span class="vs">vs</span> ${escapeHtml(m.away)}</td>
      <td class="${scoreCls}">${escapeHtml(m.home_score)}–${escapeHtml(m.away_score)}</td>
      <td class="hide-narrow">${escapeHtml(m.status || "FT")}</td>
    </tr>`;
    })
    .join("");
}

function render(data) {
  allData = data;
  renderFilters(data.matches || []);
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

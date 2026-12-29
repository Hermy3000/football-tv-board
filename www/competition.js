const nameEl = document.getElementById("competition-name");
const typeEl = document.getElementById("competition-type");
const statusEl = document.getElementById("competition-status");
const contentEl = document.getElementById("competition-content");
const sourceEl = document.getElementById("competition-source");
const cupDate = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Europe/Lisbon",
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

function renderStandings(rows, name) {
  const tableRows = rows.map((row) => `<tr>
    <td>${escapeHtml(row.rank)}</td>
    <th scope="row">${escapeHtml(row.team)}</th>
    <td>${escapeHtml(row.played)}</td>
    <td>${escapeHtml(row.won)}</td>
    <td>${escapeHtml(row.drawn)}</td>
    <td>${escapeHtml(row.lost)}</td>
    <td>${escapeHtml(row.difference > 0 ? "+" + row.difference : row.difference)}</td>
    <td class="points">${escapeHtml(row.points)}</td>
  </tr>`).join("");
  contentEl.innerHTML = `<div class="table-wrap">
    <table class="standings-table" aria-label="${escapeHtml(name)} standings">
      <thead><tr>
        <th scope="col" title="Position">#</th><th scope="col">Team</th>
        <th scope="col" title="Played">P</th><th scope="col" title="Won">W</th>
        <th scope="col" title="Drawn">D</th><th scope="col" title="Lost">L</th>
        <th scope="col" title="Goal difference">GD</th><th scope="col" title="Points">Pts</th>
      </tr></thead>
      <tbody>${tableRows}</tbody>
    </table>
  </div>`;
}

function cupSection(title, matches, showScores, emptyMessage) {
  const rows = matches.map((match) => `<tr${match.benfica ? ' class="benfica"' : ""}>
    <td><time datetime="${escapeHtml(match.kickoff_iso)}">${escapeHtml(cupDate.format(new Date(match.kickoff_iso)))}</time></td>
    <td class="match">${escapeHtml(match.home)} <span class="vs">vs</span> ${escapeHtml(match.away)}</td>
    <td${showScores ? ' class="score"' : ""}>${showScores
      ? `${escapeHtml(match.home_score)}–${escapeHtml(match.away_score)} <span class="vs">${escapeHtml(match.status)}</span>`
      : escapeHtml(match.competition || "—")}</td>
  </tr>`).join("");
  return `<section class="cup-section">
    <h2>${title}</h2>
    ${rows ? `<div class="table-wrap"><table class="cup-table" aria-label="${title}">
      <thead><tr><th scope="col">When</th><th scope="col">Match</th>
      <th scope="col">${showScores ? "Score" : "Round"}</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div>` : `<p class="sub">${emptyMessage}</p>`}
  </section>`;
}

async function loadCompetition() {
  const id = new URLSearchParams(location.search).get("id");
  const competition = (await competitionsReady).find((entry) => entry.id === id);
  if (!competition) throw new Error("Competition not found.");
  const isCup = Boolean(competition.fotmob);
  nameEl.textContent = competition.name;
  document.title = `${competition.name} · Football TV board`;
  typeEl.textContent = isCup ? "Knockout cup · Portugal time" : "Current standings";
  sourceEl.href = isCup
    ? `https://www.fotmob.com/en-GB/leagues/${competition.fotmob}`
    : `https://www.bbc.com/sport/football/${competition.bbc}/table`;
  sourceEl.textContent = isCup ? "View on FotMob" : "View on BBC Sport";
  sourceEl.hidden = false;
  const response = await fetch(`/api/competition?id=${encodeURIComponent(id)}`);
  if (!response.ok) throw new Error(isCup ? "Cup matches are temporarily unavailable." : "Standings are temporarily unavailable.");
  const data = await response.json();
  if (data.kind === "standings") {
    renderStandings(data.rows, competition.name);
  } else {
    contentEl.innerHTML =
      cupSection("Upcoming fixtures", data.fixtures.slice(0, 25), false, "No upcoming fixtures listed.") +
      cupSection("Recent results", data.results.slice(0, 25), true, "No results listed.");
  }
  statusEl.hidden = true;
}

loadCompetition().catch((error) => {
  statusEl.textContent = error.message;
  statusEl.classList.add("error");
});

const competitionsReady = fetch("/competitions.json").then(async (response) => {
  if (!response.ok) throw new Error("Could not load competitions.");
  return Object.entries(await response.json()).map(([id, competition]) => ({ id, ...competition }));
});

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function competitionLink(competition, badge = false) {
  const css = badge ? ` class="league ${escapeHtml(competition.style)}"` : "";
  return `<a${css} href="/competition.html?id=${encodeURIComponent(competition.id)}">${escapeHtml(competition.name)}</a>`;
}

function renderCompetitionFilters(container, competitions, onChange) {
  const storageKey = "tvboard-hidden-competitions";
  let hidden = new Set();
  try {
    const stored = JSON.parse(localStorage.getItem(storageKey));
    if (Array.isArray(stored)) hidden = new Set(stored);
  } catch {
    // Filtering still works in this tab when local storage is unavailable.
  }
  container.innerHTML = competitions.map((competition) =>
    `<span class="filter ${escapeHtml(competition.style)}">
      <input type="checkbox" value="${escapeHtml(competition.name)}"
        aria-label="Show ${escapeHtml(competition.name)} matches"
        ${hidden.has(competition.name) ? "" : "checked"}>
      ${competitionLink(competition)}
    </span>`
  ).join("");
  container.addEventListener("change", (event) => {
    const checkbox = event.target;
    if (checkbox.checked) hidden.delete(checkbox.value);
    else hidden.add(checkbox.value);
    try {
      localStorage.setItem(storageKey, JSON.stringify([...hidden]));
    } catch {
      // The current selections are already saved in memory.
    }
    onChange();
  });
  return hidden;
}

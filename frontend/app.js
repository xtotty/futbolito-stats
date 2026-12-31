const API = "/api";
let token = localStorage.getItem("token") || null;
let currentUser = null;
let currentMatchId = null;
let mode = "login";
let teamsCache = [];

const $ = (id) => document.getElementById(id);

function show(viewId) {
  document.querySelectorAll(".view").forEach((v) => v.classList.add("hidden"));
  $(viewId).classList.remove("hidden");
}

function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.add("hidden"), 3000);
}

async function api(path, options = {}, opts = {}) {
  const { timeout = 30000, retries = 2, onWait = null } = opts;
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers["Authorization"] = "Bearer " + token;
  let lastErr = new Error("No se pudo conectar con el servidor. Revisa tu internet.");
  for (let attempt = 0; attempt <= retries; attempt++) {
    if (attempt > 0 && onWait) onWait(attempt);
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);
    try {
      const res = await fetch(API + path, { ...options, headers, signal: controller.signal });
      if (res.status === 401) {
        logout();
        throw new Error("Sesión expirada, vuelve a entrar");
      }
      if ([502, 503, 504].includes(res.status)) {
        lastErr = new Error("El servidor se está despertando, espera un momento...");
      } else {
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || "Error del servidor");
        return data;
      }
    } catch (err) {
      if (err.name === "AbortError" || err instanceof TypeError) {
        lastErr = new Error("No se pudo conectar con el servidor. Revisa tu internet.");
      } else {
        throw err;
      }
    } finally {
      clearTimeout(timer);
    }
    if (attempt < retries) await new Promise((r) => setTimeout(r, 3000));
  }
  throw lastErr;
}

function logout() {
  token = null;
  currentUser = null;
  localStorage.removeItem("token");
  show("view-auth");
}

const POS_LABEL = {
  delantero: "⚡ Delantero",
  mediocampo: "🎯 Mediocampo",
  defensa: "🛡️ Defensa",
  arquero: "🧤 Arquero",
};

// ---------- Auth ----------
$("tab-login").addEventListener("click", () => setMode("login"));
$("tab-register").addEventListener("click", () => setMode("register"));

function setMode(m) {
  mode = m;
  $("tab-login").classList.toggle("active", m === "login");
  $("tab-register").classList.toggle("active", m === "register");
  $("auth-position").classList.toggle("hidden", m === "login");
  $("auth-submit").textContent = m === "login" ? "Entrar" : "Crear cuenta";
  $("auth-error").textContent = "";
}

$("form-auth").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = $("auth-name").value.trim();
  const pin = $("auth-pin").value;
  $("auth-error").textContent = "";
  try {
    let data;
    if (mode === "login") {
      data = await api("/login", {
        method: "POST",
        body: JSON.stringify({ name, pin }),
      });
    } else {
      data = await api("/register", {
        method: "POST",
        body: JSON.stringify({ name, pin, position: $("auth-position").value }),
      });
    }
    token = data.token;
    currentUser = data.user;
    localStorage.setItem("token", token);
    await enterApp();
  } catch (err) {
    $("auth-error").textContent = err.message;
  }
});

// ---------- Navegación ----------
document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const view = btn.dataset.view;
    if (view === "matches") loadMatches();
    if (view === "teams") loadTeams();
    if (view === "ranking") loadRanking();
    if (view === "home") loadHome();
    show("view-" + view);
  });
});

["btn-logout", "btn-logout-teams", "btn-logout-ranking", "btn-logout-home"].forEach(
  (id) => $(id).addEventListener("click", logout)
);

// ---------- Partidos ----------
async function loadMatches() {
  show("view-matches");
  try {
    const matches = await api("/matches");
    const list = $("match-list");
    list.innerHTML = "";
    if (!matches.length) {
      list.innerHTML =
        '<p class="hint">Todavía no hay partidos. Crea el primero! ⚽<br>Recuerda crear los equipos en la pestaña 👕.</p>';
      return;
    }
    matches.forEach((m, i) => {
      const div = document.createElement("div");
      div.className = "match-item";
      div.style.animationDelay = `${i * 0.04}s`;
      div.innerHTML = `
        <div>
          <div class="match-teams">${escapeHtml(m.team_a_name)} <span class="grad-text">vs</span> ${escapeHtml(m.team_b_name)}</div>
          <div class="match-meta">${formatDate(m.match_date)} · ${m.player_count} jugador(es)</div>
          ${m.description ? `<div class="match-desc">${escapeHtml(m.description)}</div>` : ""}
        </div>
        <div style="color:var(--dim)">›</div>`;
      div.addEventListener("click", () => openMatch(m.id));
      list.appendChild(div);
    });
  } catch (err) {
    toast(err.message);
  }
}

$("btn-new-match").addEventListener("click", async () => {
  try {
    teamsCache = await api("/teams");
    if (teamsCache.length < 2) {
      toast("Crea al menos 2 equipos primero");
      loadTeams();
      return;
    }
    fillTeamSelect($("nm-team-a"), teamsCache, 0);
    fillTeamSelect($("nm-team-b"), teamsCache, 1);
    $("nm-date").value = new Date().toISOString().slice(0, 10);
    show("view-new-match");
  } catch (err) {
    toast(err.message);
  }
});

function fillTeamSelect(sel, teams, skipIndex) {
  sel.innerHTML = "";
  teams.forEach((t, i) => {
    const opt = document.createElement("option");
    opt.value = t.id;
    opt.textContent = t.name;
    if (i === skipIndex) opt.selected = false;
    sel.appendChild(opt);
  });
  if (teams.length > 1 && skipIndex === 1) sel.selectedIndex = 1;
}

$("btn-back-matches").addEventListener("click", loadMatches);

// ---------- Historial (timeline) ----------
$("btn-timeline").addEventListener("click", loadTimeline);
$("btn-back-timeline").addEventListener("click", loadMatches);

async function loadTimeline() {
  show("view-timeline");
  try {
    const items = await api("/timeline");
    const list = $("timeline-list");
    list.innerHTML = "";
    if (!items.length) {
      list.innerHTML = '<p class="hint">Todavía no hay partidos registrados.</p>';
      return;
    }
    items.slice().reverse().forEach((m, i) => {
      const div = document.createElement("div");
      div.className = "match-item";
      div.style.animationDelay = `${i * 0.04}s`;
      const mvpNames = Object.values(m.mvps).filter(Boolean).map((v) => v.name);
      div.innerHTML = `
        <div>
          <div class="match-teams">${escapeHtml(m.team_a_name)} <span class="grad-text">vs</span> ${escapeHtml(m.team_b_name)}</div>
          <div class="match-meta">${formatDate(m.match_date)} · ${m.player_count} jugador(es)</div>
          <div class="match-meta">
            ${m.top_scorer ? `⚽ Top: ${escapeHtml(m.top_scorer.name)} (${m.top_scorer.goals})` : ""}
            ${mvpNames.length ? ` · 👑 MVP: ${mvpNames.map(escapeHtml).join(", ")}` : ""}
          </div>
          ${m.description ? `<div class="match-desc">${escapeHtml(m.description)}</div>` : ""}
        </div>
        <div style="color:var(--dim)">›</div>`;
      div.addEventListener("click", () => openMatch(m.id));
      list.appendChild(div);
    });
  } catch (err) {
    toast(err.message);
  }
}

$("form-new-match").addEventListener("submit", async (e) => {
  e.preventDefault();
  const a = Number($("nm-team-a").value);
  const b = Number($("nm-team-b").value);
  if (a === b) {
    toast("Elige dos equipos diferentes");
    return;
  }
  try {
    const m = await api("/matches", {
      method: "POST",
      body: JSON.stringify({
        match_date: $("nm-date").value,
        team_a_id: a,
        team_b_id: b,
        description: $("nm-desc").value,
      }),
    });
    $("form-new-match").reset();
    toast("Partido creado ⚽");
    openMatch(m.match.id);
  } catch (err) {
    toast(err.message);
  }
});

// ---------- Detalle de partido ----------
async function openMatch(matchId) {
  currentMatchId = matchId;
  show("view-match-detail");
  await renderMatchDetail();
}

async function renderMatchDetail() {
  try {
    const data = await api("/matches/" + currentMatchId);
    const m = data.match;
    $("detail-title").textContent = `${m.team_a_name} vs ${m.team_b_name}`;
    $("detail-info").innerHTML = `
      <strong>${formatDate(m.match_date)}</strong>
      ${m.description ? `<div class="match-desc">${escapeHtml(m.description)}</div>` : ""}`;

    const playersDiv = $("detail-players");
    playersDiv.innerHTML = "";
    if (!data.players.length) {
      playersDiv.innerHTML = '<p class="hint">Nadie anotado todavía. ¡Agregen jugadores!</p>';
    }
    data.players.forEach((p, i) => {
      const row = document.createElement("div");
      row.className = "player-row";
      row.style.animationDelay = `${i * 0.04}s`;
      const teamName = p.team === "A" ? m.team_a_name : m.team_b_name;
      row.innerHTML = `
        <span class="team-badge team-${p.team}">${escapeHtml(teamName)}</span>
        <div class="player-info">
          <div class="player-name">${escapeHtml(p.name)}</div>
          <div class="player-pos">${POS_LABEL[p.position] || p.position}</div>
        </div>
        <div class="player-stats">⚽ ${p.goals} · 🅰️ ${p.assists}</div>
        <button class="btn-remove" title="Quitar">✕</button>`;
      row.querySelector(".btn-remove").addEventListener("click", async () => {
        if (!confirm(`¿Quitar a ${p.name} del partido?`)) return;
        try {
          await api(`/matches/${currentMatchId}/players/${p.user_id}`, { method: "DELETE" });
          toast("Jugador quitado");
          await renderMatchDetail();
        } catch (err) {
          toast(err.message);
        }
      });
      playersDiv.appendChild(row);
    });

    renderMvp(data);
  } catch (err) {
    toast(err.message);
  }
}

function renderMvp(data) {
  const mvpDiv = $("detail-mvp");
  const m = data.match;
  if (!data.my_team) {
    mvpDiv.innerHTML =
      '<p class="hint" style="margin:0">Agregarte a ti mismo al partido para poder votar el MVP de tu equipo.</p>';
    return;
  }
  const teamName = data.my_team === "A" ? m.team_a_name : m.team_b_name;
  const teamPlayers = data.players.filter((p) => p.team === data.my_team);
  const voteCounts = {};
  for (const v of data.votes) voteCounts[v.voted_user_id] = v.votes;
  const officialMvp = data.mvps && data.mvps[data.my_team];

  let html = `<p class="hint" style="margin-top:0">Vota al mejor de <strong>${escapeHtml(teamName)}</strong>. Puedes cambiar tu voto.</p>`;
  for (const p of teamPlayers) {
    const votes = voteCounts[p.user_id] || 0;
    const isWinner = officialMvp && officialMvp.id === p.user_id;
    const isMyVote = data.my_vote === p.user_id;
    html += `
      <div class="mvp-item ${isWinner ? "mvp-winner" : ""}">
        <span>${isWinner ? "👑 " : ""}${escapeHtml(p.name)}${votes ? ` · ${votes} voto${votes > 1 ? "s" : ""}` : ""}</span>
        <button class="vote-btn ${isMyVote ? "voted" : ""}" data-id="${p.user_id}">
          ${isMyVote ? "✓ Mi voto" : "Votar"}
        </button>
      </div>`;
  }
  mvpDiv.innerHTML = html || '<p class="hint" style="margin:0">Sin jugadores en tu equipo todavía.</p>';

  mvpDiv.querySelectorAll(".vote-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api(`/matches/${currentMatchId}/vote`, {
          method: "POST",
          body: JSON.stringify({ voted_user_id: Number(btn.dataset.id) }),
        });
        toast("¡Voto registrado! 🗳️");
        await renderMatchDetail();
      } catch (err) {
        toast(err.message);
      }
    });
  });
}

$("btn-back-detail").addEventListener("click", loadMatches);

// ---------- Agregar jugador ----------
$("btn-add-player").addEventListener("click", async () => {
  show("view-add-player");
  try {
    const players = await api("/players");
    const sel = $("ap-user");
    sel.innerHTML = "";
    for (const p of players) {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = `${p.name}${p.team_name ? " · " + p.team_name : ""} (${POS_LABEL[p.position] || p.position})`;
      sel.appendChild(opt);
    }
    if (currentUser) sel.value = currentUser.id;
  } catch (err) {
    toast(err.message);
  }
});
$("btn-back-addplayer").addEventListener("click", () => openMatch(currentMatchId));

$("form-add-player").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api(`/matches/${currentMatchId}/players`, {
      method: "PUT",
      body: JSON.stringify({
        user_id: Number($("ap-user").value),
        team: $("ap-team").value,
        goals: Number($("ap-goals").value) || 0,
        assists: Number($("ap-assists").value) || 0,
      }),
    });
    toast("Guardado ⚽");
    openMatch(currentMatchId);
  } catch (err) {
    toast(err.message);
  }
});

// ---------- Equipos ----------
async function loadTeams() {
  show("view-teams");
  try {
    teamsCache = await api("/teams");
    const me = await api("/me");
    currentUser = me.user;

    const mySel = $("my-team-select");
    mySel.innerHTML = '<option value="">— Sin equipo —</option>';
    for (const t of teamsCache) {
      const opt = document.createElement("option");
      opt.value = t.id;
      opt.textContent = t.name;
      mySel.appendChild(opt);
    }
    mySel.value = currentUser.team_id || "";

    const list = $("team-list");
    list.innerHTML = "";
    if (!teamsCache.length) {
      list.innerHTML = '<p class="hint">Todavía no hay equipos. ¡Crea el primero!</p>';
      return;
    }
    for (const t of teamsCache) {
      const row = document.createElement("div");
      row.className = "team-row";
      const mine = t.id === currentUser.team_id;
      row.innerHTML = `
        <div class="team-emoji">👕</div>
        <div class="team-info">
          <div class="team-name">${escapeHtml(t.name)}</div>
          <div class="team-members">${t.member_count} miembro(s)</div>
        </div>
        ${mine ? '<span class="team-mine">MI EQUIPO</span>' : ""}`;
      list.appendChild(row);
    }
  } catch (err) {
    toast(err.message);
  }
}

$("my-team-select").addEventListener("change", async (e) => {
  try {
    const teamId = e.target.value ? Number(e.target.value) : null;
    const data = await api("/me/team", {
      method: "PUT",
      body: JSON.stringify({ team_id: teamId }),
    });
    currentUser = data.user;
    toast(teamId ? `¡Bienvenido a ${data.team_name}! 👕` : "Equipo quitado");
    loadTeams();
  } catch (err) {
    toast(err.message);
  }
});

$("form-new-team").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/teams", {
      method: "POST",
      body: JSON.stringify({ name: $("nt-name").value }),
    });
    $("nt-name").value = "";
    toast("Equipo creado 👕");
    loadTeams();
  } catch (err) {
    toast(err.message);
  }
});

// ---------- Ranking ----------
async function loadRanking() {
  show("view-ranking");
  try {
    const ranking = await api("/ranking");
    const list = $("ranking-list");
    list.innerHTML = "";
    ranking.forEach((p, i) => {
      const row = document.createElement("div");
      row.className = `rank-row rank-${p.rank}`;
      row.style.animationDelay = `${i * 0.04}s`;
      const medal = p.rank <= 3 ? ["🥇", "🥈", "🥉"][p.rank - 1] : p.rank;
      row.innerHTML = `
        <div class="rank-pos">${medal}</div>
        <div class="rank-info">
          <div class="rank-name">${escapeHtml(p.name)}</div>
          <div class="rank-sub">${p.team_name ? escapeHtml(p.team_name) + " · " : ""}${POS_LABEL[p.position] || p.position} · ⚽ ${p.goals} · 🅰️ ${p.assists} · ${p.matches_played} ptj</div>
        </div>
        <div class="rank-points">${p.points}</div>`;
      list.appendChild(row);
    });
  } catch (err) {
    toast(err.message);
  }
}

$("btn-history").addEventListener("click", async () => {
  show("view-history");
  try {
    const players = await api("/players");
    const sel = $("h-user");
    sel.innerHTML = "";
    for (const p of players) {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = p.name;
      sel.appendChild(opt);
    }
    await loadHistory();
  } catch (err) {
    toast(err.message);
  }
});

$("btn-back-history").addEventListener("click", loadRanking);

async function loadHistory() {
  const rows = await api("/history");
  const list = $("history-list");
  list.innerHTML = "";
  if (!rows.length) {
    list.innerHTML =
      '<p class="hint">Sin registros todavía. Agrega arriba los goles y asistencias de los partidos que ya jugaron.</p>';
    return;
  }
  for (const h of rows) {
    const row = document.createElement("div");
    row.className = "history-row";
    row.innerHTML = `
      <div class="history-info">
        <div class="history-name">${escapeHtml(h.name)}${h.mvps ? ` 👑 x${h.mvps}` : ""}</div>
        ${h.description ? `<div class="history-desc">${escapeHtml(h.description)}</div>` : ""}
      </div>
      <div class="history-stats">⚽ ${h.goals} · 🅰️ ${h.assists}</div>
      <button class="btn-remove" title="Borrar">✕</button>`;
    row.querySelector(".btn-remove").addEventListener("click", async () => {
      if (!confirm(`¿Borrar el registro de ${h.name}?`)) return;
      try {
        await api(`/history/${h.id}`, { method: "DELETE" });
        toast("Registro borrado");
        await loadHistory();
      } catch (err) {
        toast(err.message);
      }
    });
    list.appendChild(row);
  }
}

$("form-history").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/history", {
      method: "POST",
      body: JSON.stringify({
        user_id: Number($("h-user").value),
        goals: Number($("h-goals").value) || 0,
        assists: Number($("h-assists").value) || 0,
        mvps: Number($("h-mvps").value) || 0,
        description: $("h-desc").value,
      }),
    });
    $("h-goals").value = 0;
    $("h-assists").value = 0;
    $("h-mvps").value = 0;
    $("h-desc").value = "";
    toast("Stats agregadas 📜");
    await loadHistory();
  } catch (err) {
    toast(err.message);
  }
});

// ---------- Inicio ----------
function renderHome(d) {
  currentUser = d.user;
  const streakFire = d.streak >= 2 ? " 🔥".repeat(Math.min(d.streak, 3)) : "";
  $("home-card").innerHTML = `
    <div class="profile-header">
      <div class="profile-avatar">${escapeHtml(d.user.name.slice(0, 1).toUpperCase())}</div>
      <div>
        <div class="profile-name">¡Hola, ${escapeHtml(d.user.name)}! 👋</div>
        <div class="profile-team">${POS_LABEL[d.user.position] || d.user.position}${d.team_name ? " · 👕 " + escapeHtml(d.team_name) : ""}</div>
      </div>
    </div>
    <div class="profile-stats">
      <div class="stat-box"><div class="stat-value">${d.goals}</div><div class="stat-label">Goles</div></div>
      <div class="stat-box"><div class="stat-value">${d.assists}</div><div class="stat-label">Asist.</div></div>
      <div class="stat-box"><div class="stat-value">${d.points}</div><div class="stat-label">Puntos</div></div>
      <div class="stat-box"><div class="stat-value">${d.matches_played}</div><div class="stat-label">Partidos</div></div>
    </div>
    <div class="mvp-line">
      👑 MVP: <strong>${d.mvp_count}</strong>
      · Racha: <strong>${d.streak}</strong>${streakFire}
      · 🗳️ Votos: <strong>${d.votes_received}</strong>
    </div>
    <div class="mvp-line" style="margin-top:8px">
      🏆 ${d.rank ? `Vas <strong>#${d.rank}</strong> de ${d.total_players}` : "Aún sin puntos en el ranking"}${d.leader && d.rank !== 1 ? ` · Líder: <strong>${escapeHtml(d.leader.name)}</strong> (${d.leader.points} pts)` : ""}
    </div>`;
  const rec = $("home-recent");
  rec.innerHTML = "";
  if (!d.recent.length) {
    rec.innerHTML =
      '<p class="hint">Todavía no te has anotado en ningún partido. ¡Anotate en el próximo!</p>';
    return;
  }
  d.recent.forEach((r, i) => {
    const div = document.createElement("div");
    div.className = "pm-row";
    div.style.animationDelay = `${i * 0.04}s`;
    div.innerHTML = `
      <div class="pm-info">
        <div class="pm-teams">${escapeHtml(r.team_a_name)} vs ${escapeHtml(r.team_b_name)}${r.was_mvp ? " 👑" : ""}</div>
        <div class="pm-meta">${formatDate(r.match_date)} · ⚽ ${r.goals} · 🅰️ ${r.assists}</div>
      </div>
      <div style="color:var(--dim)">›</div>`;
    div.addEventListener("click", () => openMatch(r.id));
    rec.appendChild(div);
  });
}

async function loadHome() {
  show("view-home");
  try {
    renderHome(await api("/home"));
  } catch (err) {
    toast(err.message);
  }
}

// ---------- Utils ----------
function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function formatDate(iso) {
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
}

// ---------- Inicio ----------
function showLoading(msg) {
  $("btn-retry").classList.add("hidden");
  show("view-loading");
  $("splash-msg").textContent = msg;
}

function showConnError(msg) {
  show("view-loading");
  $("splash-msg").textContent = msg;
  $("btn-retry").classList.remove("hidden");
}

$("btn-retry").addEventListener("click", () => enterApp());

async function enterApp() {
  showLoading("Conectando...");
  try {
    const data = await api("/home", {}, {
      retries: 4,
      onWait: () => showLoading("Despertando el servidor, un momento..."),
    });
    show("view-home");
    renderHome(data);
  } catch (err) {
    if (!token) return;
    showConnError(err.message);
  }
}

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

if (token) enterApp();
else show("view-auth");
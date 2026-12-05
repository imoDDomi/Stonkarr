/* Frontend fuer Stonkarr (100 % lokal, CSRF-geschuetzt, keine externen CDNs) */

const state = {
  csrfToken: "",
  auth: null,
  data: null,
  selectedRunId: null,
  currentRun: null,
};

function esc(value) {
  const s = value === null || value === undefined ? "" : String(value);
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function safeUrl(url) {
  const u = String(url || "").trim();
  return u.startsWith("https://") || u.startsWith("http://") ? u : "#";
}

function pad2(n) {
  return String(n).padStart(2, "0");
}

function getAppTimezone() {
  return (state.data && state.data.settings && state.data.settings.schedule_timezone) || "Europe/Berlin";
}

function fmtDate(value) {
  const s = String(value || "").trim();
  if (!s) return "-";
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (m) return `${m[3]}-${m[2]}-${m[1]}`;
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return s;
  try {
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: getAppTimezone(),
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    }).formatToParts(d);
    const get = (t) => (parts.find((p) => p.type === t) || {}).value || "";
    return `${get("day")}-${get("month")}-${get("year")}`;
  } catch {
    return `${pad2(d.getDate())}-${pad2(d.getMonth() + 1)}-${d.getFullYear()}`;
  }
}

function fmtDateTime(value) {
  const s = String(value || "").trim();
  if (!s) return "-";
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return fmtDate(s);
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return s;
  try {
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: getAppTimezone(),
      hour: "2-digit",
      minute: "2-digit",
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour12: false,
      hourCycle: "h23",
    }).formatToParts(d);
    const get = (t) => (parts.find((p) => p.type === t) || {}).value || "";
    const hh = get("hour") === "24" ? "00" : get("hour");
    return `${hh}:${get("minute")} ${get("day")}-${get("month")}-${get("year")}`;
  } catch {
    return `${pad2(d.getHours())}:${pad2(d.getMinutes())} ${pad2(d.getDate())}-${pad2(d.getMonth() + 1)}-${d.getFullYear()}`;
  }
}

function syncThemeButtons() {
  const isLight = document.documentElement.getAttribute("data-theme") === "light";
  const label = isLight ? "Dark" : "Light";
  ["btn-theme-toggle", "btn-auth-theme"].forEach((id) => {
    const btn = document.getElementById(id);
    if (btn) btn.textContent = label;
  });
}

function toggleTheme() {
  const isLight = document.documentElement.getAttribute("data-theme") === "light";
  if (isLight) {
    document.documentElement.removeAttribute("data-theme");
    try { localStorage.setItem("stonkarr_theme", "dark"); } catch {}
  } else {
    document.documentElement.setAttribute("data-theme", "light");
    try { localStorage.setItem("stonkarr_theme", "light"); } catch {}
  }
  syncThemeButtons();
}

["btn-theme-toggle", "btn-auth-theme"].forEach((id) => {
  const btn = document.getElementById(id);
  if (btn) btn.addEventListener("click", toggleTheme);
});
syncThemeButtons();

let toastTimer = null;
function showToast(message, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.className = "toast" + (isError ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 4500);
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (state.csrfToken) {
    headers["X-CSRF-Token"] = state.csrfToken;
  }
  const res = await fetch(path, { ...options, headers });
  const body = await res.json().catch(() => ({}));
  if (res.status === 401) {
    await checkAuthAndBoot();
    throw new Error(body.error || "Bitte anmelden.");
  }
  if (!res.ok) {
    throw new Error(body.error || `HTTP ${res.status}`);
  }
  return body;
}

function statusBadge(status) {
  const map = {
    ok: ["badge-ok", "OK"],
    sent: ["badge-ok", "Gesendet"],
    warn: ["badge-warn", "Warnung"],
    error: ["badge-error", "Fehler"],
    skipped: ["badge-muted", "Offen"],
    positiv: ["badge-ok", "Positiv"],
    negativ: ["badge-error", "Negativ"],
    neutral: ["badge-muted", "Neutral"],
    unklar: ["badge-warn", "Unklar"],
  };
  const [cls, label] = map[status] || ["badge-info", status || "-"];
  return `<span class="badge ${cls}">${esc(label)}</span>`;
}

function actionBadge(action) {
  const a = String(action || "");
  if (a.includes("Verkauf")) return `<span class="badge badge-error">${esc(a)}</span>`;
  if (a.includes("Aufstockung") || a.includes("Kauf")) return `<span class="badge badge-ok">${esc(a)}</span>`;
  if (a.includes("Abwarten") || a.includes("Nicht bewertbar")) return `<span class="badge badge-warn">${esc(a)}</span>`;
  return `<span class="badge badge-muted">${esc(a)}</span>`;
}

// ---------------------------------------------------------------------------
// AUTH & BOOT
// ---------------------------------------------------------------------------

async function checkAuthAndBoot() {
  const auth = await fetch("/api/v1/auth/status").then((r) => r.json());
  state.auth = auth;
  state.csrfToken = auth.csrf_token || "";

  const authScreen = document.getElementById("auth-screen");
  const appShell = document.getElementById("app-shell");

  if (auth.require_auth && !auth.authenticated) {
    authScreen.classList.remove("hidden");
    appShell.classList.add("hidden");
    const setupWrap = document.getElementById("auth-setup-key-wrap");
    if (!auth.initialized) {
      document.getElementById("auth-title").textContent = "Ersteinrichtung – Admin anlegen";
      document.getElementById("auth-subtitle").textContent =
        `Einmal-Schluessel aus ${auth.setup_key_file || "/secrets/setup_key.txt"} eingeben und Admin-Passwort waehlen.`;
      document.getElementById("auth-submit").textContent = "Admin anlegen & anmelden";
      setupWrap.classList.remove("hidden");
    } else {
      document.getElementById("auth-title").textContent = "Stonkarr – Anmeldung";
      document.getElementById("auth-subtitle").textContent = "Privater Zugang fuer deine Unraid-Instanz.";
      document.getElementById("auth-submit").textContent = "Anmelden";
      setupWrap.classList.add("hidden");
    }
    return;
  }

  authScreen.classList.add("hidden");
  appShell.classList.remove("hidden");
  await loadState();
}

document.getElementById("auth-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errEl = document.getElementById("auth-error");
  errEl.classList.add("hidden");
  const isSetup = state.auth && !state.auth.initialized;
  const endpoint = isSetup ? "/api/v1/auth/setup" : "/api/v1/auth/login";
  try {
    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: document.getElementById("auth-user").value,
        password: document.getElementById("auth-pass").value,
        setup_key: document.getElementById("auth-setup-key").value,
        remember_me: document.getElementById("auth-remember").checked,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Anmeldung fehlgeschlagen.");
    document.getElementById("auth-pass").value = "";
    await checkAuthAndBoot();
  } catch (err) {
    errEl.textContent = err.message;
    errEl.classList.remove("hidden");
  }
});

function activateTab(tabId) {
  document.querySelectorAll(".tab").forEach((t) => {
    t.classList.toggle("active", t.dataset.tab === tabId);
  });
  document.querySelectorAll(".tab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === tabId);
  });
}

async function loadState() {
  try {
    state.data = await api("/api/v1/state");
    if (state.data.auth && state.data.auth.csrf_token) {
      state.csrfToken = state.data.auth.csrf_token;
    }
    renderHeader();
    renderRunsList();
    renderJournal();
    renderStocks();
    renderSettings();
    renderOps();
    if (!state.selectedRunId) {
      const requestedRun = Number(new URLSearchParams(window.location.search).get("run") || "0");
      if (requestedRun > 0) {
        activateTab("tab-today");
        await selectRun(requestedRun, { fallbackToFirst: true });
      } else if (state.data.runs.length > 0) {
        await selectRun(state.data.runs[0].id);
      }
    }
  } catch (err) {
    showToast(`Fehler beim Laden: ${err.message}`, true);
  }
}

function renderHeader() {
  const d = state.data;
  const usage = d.today_usage || {};
  const gReq = (usage.gemini && usage.gemini.requests_count) || 0;
  const gCap = d.settings.gemini_daily_request_cap || 8;
  const eUnits = (usage.eodhd && usage.eodhd.units_used) || 0;
  const eCap = d.settings.eodhd_daily_units_cap || 20;
  const sched = d.scheduler || {};

  document.getElementById("env-badge").textContent = d.demo_mode ? "DEMO" : `v${d.version}`;
  document.getElementById("scheduler-subtitle").textContent = sched.enabled && !d.demo_mode
    ? `Naechster Boersentags-Lauf: ${fmtDateTime(sched.next_run_local)} (${sched.timezone})`
    : "Automatischer Zeitplan pausiert (Demo-Modus oder deaktiviert)";

  const logoutBtn = d.auth && d.auth.require_auth
    ? `<button id="btn-logout" class="btn btn-secondary btn-sm" type="button">Abmelden</button>`
    : "";

  document.getElementById("header-usage").innerHTML = `
    <span class="pill">Gemini: ${gReq}/${gCap}</span>
    <span class="pill">EODHD: ${eUnits}/${eCap}</span>
    <span class="pill">Aktien: ${d.stocks.filter((s) => s.enabled).length}</span>
    ${logoutBtn}
  `;

  const lo = document.getElementById("btn-logout");
  if (lo) {
    lo.addEventListener("click", async () => {
      await fetch("/api/v1/auth/logout", { method: "POST" });
      location.reload();
    });
  }
}

// ---------------------------------------------------------------------------
// TAB 1: HEUTE
// ---------------------------------------------------------------------------

function renderRunsList() {
  const runs = state.data.runs || [];
  const wrap = document.getElementById("runs-list");
  if (!runs.length) {
    wrap.innerHTML = `<p class="muted small">Noch keine Berichte gespeichert.</p>`;
    return;
  }
  wrap.innerHTML = runs.map((r) => {
    const active = r.id === state.selectedRunId ? " active" : "";
    const trig = r.trigger_source === "scheduled" ? '<span class="badge badge-ok">Auto</span>' : "";
    const mode = r.mode === "live" ? '<span class="badge badge-info">LIVE</span>' : '<span class="badge badge-muted">DEMO</span>';
    const ts = fmtDateTime(r.created_at);
    return `
      <button class="run-item${active}" data-run-id="${r.id}" type="button">
        <div class="run-item-top">
          <span>#${r.id} ${mode} ${trig}</span>
          ${statusBadge(r.status)}
        </div>
        <div class="muted small mono">${esc(ts)}</div>
        <div class="muted small">${r.stocks_count} Aktien · ${r.evidence_count} Belege</div>
      </button>
    `;
  }).join("");

  wrap.querySelectorAll(".run-item").forEach((btn) => {
    btn.addEventListener("click", () => selectRun(Number(btn.dataset.runId)));
  });
}

async function selectRun(runId, { fallbackToFirst = false } = {}) {
  try {
    state.selectedRunId = runId;
    state.currentRun = await api(`/api/v1/runs/${runId}`);
    if (window.history && window.history.replaceState) {
      const targetUrl = new URL(window.location.href);
      targetUrl.searchParams.set("run", String(runId));
      window.history.replaceState(null, "", targetUrl.pathname + targetUrl.search);
    }
    renderRunsList();
    renderCurrentRun();
  } catch (err) {
    if (fallbackToFirst && state.data && state.data.runs && state.data.runs.length > 0) {
      showToast(`Lauf #${runId} nicht gefunden – zeige neuesten Bericht.`, true);
      await selectRun(state.data.runs[0].id, { fallbackToFirst: false });
      return;
    }
    showToast(`Bericht konnte nicht geladen werden: ${err.message}`, true);
  }
}

function renderCurrentRun() {
  const run = state.currentRun;
  const emptyEl = document.getElementById("report-empty");
  const viewEl = document.getElementById("report-view");
  if (!run) {
    emptyEl.classList.remove("hidden");
    viewEl.classList.add("hidden");
    return;
  }
  emptyEl.classList.add("hidden");
  viewEl.classList.remove("hidden");

  const rep = run.report || {};
  const macro = run.macro || {};
  const diag = (run.evidence && run.evidence.diagnostics) || {};

  const fxUsd = macro.eur_fx && macro.eur_fx.USD ? `EUR/USD: ${macro.eur_fx.USD} (${fmtDate(macro.eur_fx_date)})` : "FX: n/v";
  const benchStr = Object.entries(macro.us_benchmarks || {}).map(([k, v]) => `${k} 5T: ${v.return_5d_pct ?? "-"}%`).join(" · ");

  document.getElementById("report-header-card").innerHTML = `
    <div class="stock-card-header">
      <div>
        <h2>Bericht #${run.id} ${run.mode === "live" ? '<span class="badge badge-info">LIVE</span>' : '<span class="badge badge-muted">DEMO</span>'} ${statusBadge(run.status)}</h2>
        <div class="muted small mono">${esc(fmtDateTime(run.created_at))} · Modell: <code>${esc(run.model_used)}</code> · ${run.latency_ms} ms</div>
      </div>
      <div class="muted small" style="text-align:right">
        <div>Tokens: In ${run.input_tokens} · Out ${run.output_tokens} · Thinking ${run.thinking_tokens}</div>
        <div>Belege: ${run.evidence_count} · Paywall: ${Math.round((run.paywall_ratio || 0) * 100)} %</div>
      </div>
    </div>
    <div class="meta-strip">
      <span><strong>${esc(fxUsd)}</strong></span>
      ${benchStr ? `<span>Benchmarks: ${esc(benchStr)}</span>` : ""}
      <span>${esc(rep.mode_label || "Beobachtungsbetrieb")}</span>
    </div>
    ${rep.error ? `<p class="badge badge-error">Fehler: ${esc(rep.error)}</p>` : `<p>${esc(rep.market_regime_summary || "")}</p>`}
  `;

  const risks = rep.risk_warnings || [];
  const opp = rep.daily_opportunity_priority;

  const riskHtml = risks.length
    ? `<div class="card highlight-risk"><h3>Risiko- / Verkaufswarnungen (${risks.length})</h3>${risks.map((w) => `<div class="mt-sm"><strong>${esc(w.symbol)}</strong> ${actionBadge(w.status)} <span class="badge badge-muted">${w.evidence_score}/10</span><div class="small">${esc(w.reason)}</div></div>`).join("")}</div>`
    : `<div class="card highlight-neutral"><h3>Risiko-Warnungen</h3><p class="muted small">Keine belegten These-Brueche erkannt.</p></div>`;

  const oppHtml = opp
    ? `<div class="card highlight-opp"><h3>Tagesprioritaet (max. 1)</h3><div><strong>${esc(opp.symbol)} (${esc(opp.name)})</strong> ${actionBadge(opp.action)} <span class="badge badge-ok">${opp.evidence_score}/10</span></div><p class="small mt-sm">${esc(opp.horizon_5d_summary)}</p><p class="muted small">${esc(opp.execution_note)}</p></div>`
    : `<div class="card highlight-neutral"><h3>Tagesprioritaet (max. 1)</h3><p class="muted small"><strong>Heute keine ausreichend belegte Handlung.</strong> Enthaltung ist ein gueltiges Ergebnis.</p></div>`;

  document.getElementById("report-highlights").innerHTML = riskHtml + oppHtml;

  const issues = rep.validation_issues || [];
  const valBox = document.getElementById("report-validation-box");
  if (issues.length) {
    valBox.classList.remove("hidden");
    valBox.innerHTML = `<h3>Validierungshinweise (${issues.length})</h3><ul class="small">${issues.map((i) => `<li><strong>[${esc(i.code)}] ${esc(i.symbol)}:</strong> ${esc(i.message)}</li>`).join("")}</ul>`;
  } else {
    valBox.classList.add("hidden");
  }

  const fb = run.feedback;
  document.getElementById("fb-verdict").value = fb ? fb.verdict : "teilweise";
  document.getElementById("fb-rating").value = fb ? String(fb.rating) : "4";
  document.getElementById("fb-sources").checked = fb ? Boolean(fb.sources_relevant) : true;
  document.getElementById("fb-horizons").checked = fb ? Boolean(fb.horizons_distinct) : true;
  document.getElementById("fb-magnitude").checked = fb ? Boolean(fb.magnitude_realistic) : true;
  document.getElementById("fb-nohallu").checked = fb ? Boolean(fb.no_hallucinations) : true;
  document.getElementById("fb-notes").value = fb ? fb.notes : "";
  document.getElementById("fb-saved-hint").textContent = fb ? `Gespeichert: ${fmtDateTime(fb.updated_at)}` : "";

  const stocks = rep.stocks || [];
  document.getElementById("report-stocks").innerHTML = stocks.length
    ? stocks.map((st) => {
        const p = st.price_data || {};
        const priceLine = p.status === "ok"
          ? `${esc(p.feed || p.provider)}: ${p.latest_close} ${esc(p.currency || "")} (${esc(fmtDate(p.latest_date))}) · 1T: ${p.return_1d_pct ?? "-"}% · 5T: ${p.return_5d_pct ?? "-"}% · 20T: ${p.return_20d_pct ?? "-"}%`
          : `Kursbasis fehlt: ${esc(p.reason || "-")}`;
        const b = st.evidence_score_breakdown || {};
        const h5 = st.horizon_5d || {};
        const h20 = st.horizon_20d || {};
        const sc = st.scenarios || {};
        return `
          <div class="card">
            <div class="stock-card-header">
              <div>
                <strong>${esc(st.symbol)} – ${esc(st.name)}</strong>
                ${st.is_portfolio_holding ? '<span class="badge badge-info">Depot</span>' : '<span class="badge badge-muted">Watchlist</span>'}
                ${actionBadge(st.status)}
                <div class="muted small mt-sm">${priceLine}</div>
              </div>
              <div class="score-box">
                <div class="score-big">${st.evidence_score}/10 <span class="small muted">Belegstaerke</span></div>
                <div class="muted small">Rel ${b.event_reliability ?? 0}/2 · Oek ${b.economic_link_and_magnitude ?? 0}/2 · Neu ${b.novelty_vs_expectations ?? 0}/2 · Preis ${b.price_basis_usable ?? 0}/2</div>
              </div>
            </div>
            <div class="small">
              <ul>${(st.observed_facts || []).map((f) => `<li>${esc(f)}</li>`).join("") || "<li>Keine neuen spezifischen Fakten.</li>"}</ul>
              <p><strong>Groessenordnung:</strong> ${esc(st.magnitude_vs_company_size || "-")}</p>
            </div>
            <div class="horizon-grid">
              <div class="horizon-box">
                <h4>5 Handelstage ${statusBadge(h5.direction)}</h4>
                <div class="small"><strong>Katalysator:</strong> ${esc(h5.catalyst_summary || "-")}</div>
                <div class="small mt-sm">${esc(h5.thesis || "-")}</div>
                <div class="muted small mt-sm"><strong>Eingepreist?</strong> ${esc(h5.priced_in_assessment || "-")}</div>
              </div>
              <div class="horizon-box">
                <h4>20 Handelstage ${statusBadge(h20.direction)}</h4>
                <div class="small"><strong>Treiber:</strong> ${esc(h20.catalyst_summary || "-")}</div>
                <div class="small mt-sm">${esc(h20.thesis || "-")}</div>
                <div class="muted small mt-sm"><strong>Einordnung:</strong> ${esc(h20.priced_in_assessment || "-")}</div>
              </div>
            </div>
            <div class="small">
              <div><strong>Gegenargument:</strong> ${esc(st.strongest_counterargument || "-")}</div>
              <div class="mt-sm"><strong>These hinfaellig wenn:</strong> ${esc(st.invalidation_condition || "-")}</div>
              <div class="mt-sm muted"><strong>Szenarien:</strong> Bull: ${esc(sc.bull || "-")} | Basis: ${esc(sc.base || "-")} | Bear: ${esc(sc.bear || "-")}</div>
              ${(st.issues || []).length ? `<div class="mt-sm"><span class="badge badge-warn">Regelhinweis</span> ${esc(st.issues.join(" | "))}</div>` : ""}
            </div>
            <div class="evidence-pills">
              ${(st.cited_evidence || []).map((ev) => `
                <a class="ev-link" href="${safeUrl(ev.url)}" target="_blank" rel="noopener noreferrer">
                  <strong>${esc(ev.evidence_id)}</strong> ${esc(ev.source_name)}: ${esc(ev.title.slice(0, 70))}
                  ${ev.likely_paywall ? '<span class="badge badge-warn">Paywall</span>' : ""}
                </a>
              `).join("") || '<span class="muted small">Keine Beleg-IDs zitiert.</span>'}
            </div>
          </div>
        `;
      }).join("")
    : `<div class="card muted">Keine Aktienbewertungen enthalten.</div>`;

  const ideas = rep.new_ideas || [];
  document.getElementById("report-ideas").innerHTML = ideas.length
    ? ideas.map((idea) => `
      <div class="card">
        <strong>${esc(idea.company_name)}</strong> ${idea.ticker_hint ? `<code>${esc(idea.ticker_hint)}</code>` : ""}
        <p class="small mt-sm">${esc(idea.why_affected)}</p>
        <div class="small"><strong>5T:</strong> ${esc(idea.horizon_5d_view)} · <strong>20T:</strong> ${esc(idea.horizon_20d_view)}</div>
        <div class="muted small mt-sm"><strong>Risiko:</strong> ${esc(idea.key_risk)}</div>
      </div>
    `).join("")
    : `<div class="card muted small">Keine qualifizierten neuen Ideen ausserhalb deiner Liste im heutigen Suchraum.</div>`;

  const failed = diag.failed_sources || [];
  document.getElementById("report-diagnostics").innerHTML = `
    <div class="meta-strip">
      <span>Belege: ${diag.total_evidence ?? 0}</span>
      <span>Duplikate entfernt: ${diag.duplicates_collapsed ?? 0}</span>
      <span>Headline-only: ${Math.round((diag.headline_only_ratio || 0) * 100)} %</span>
      <span>Ausgefallene Quellen: ${failed.length}</span>
    </div>
    ${failed.length ? `<div class="small"><strong>Ausgefallen:</strong> ${failed.map((f) => `${esc(f.source)} (${esc(f.error)})`).join(", ")}</div>` : ""}
  `;
  const allEv = (run.evidence && run.evidence.evidence) || [];
  document.getElementById("report-evidence-list").innerHTML = `
    <table>
      <thead><tr><th>ID</th><th>Bezug</th><th>Quelle</th><th>Titel</th></tr></thead>
      <tbody>${allEv.map((e) => `<tr><td><code>${esc(e.evidence_id)}</code></td><td>${esc(e.related_symbol)}</td><td>${esc(e.source_name)}</td><td><a href="${safeUrl(e.url)}" target="_blank" rel="noopener noreferrer">${esc(e.title)}</a></td></tr>`).join("")}</tbody>
    </table>
  `;
  document.getElementById("report-prompt-preview").textContent = run.raw_prompt_preview || "";
}

// ---------------------------------------------------------------------------
// TAB 2: PROGNOSEJOURNAL
// ---------------------------------------------------------------------------

function renderJournal() {
  const st = state.data.forecast_stats || {};
  const h5 = st.h5d || {};
  const h20 = st.h20d || {};

  document.getElementById("journal-stats-cards").innerHTML = `
    <div class="card">
      <h3>5-Handelstage-Bilanz (Live)</h3>
      <div class="small">Archiviert: <strong>${h5.total_live_forecasts || 0}</strong> · Ausgewertet: <strong>${h5.evaluated_count || 0}</strong></div>
      <div class="small mt-sm">Richtungs-Trefferquote: <strong>${h5.hit_rate_pct !== null && h5.hit_rate_pct !== undefined ? `${h5.hit_rate_pct} %` : "noch offen"}</strong> · Ø Rendite: <strong>${h5.avg_return_pct !== null && h5.avg_return_pct !== undefined ? `${h5.avg_return_pct} %` : "-"}</strong></div>
    </div>
    <div class="card">
      <h3>20-Handelstage-Bilanz (Live)</h3>
      <div class="small">Archiviert: <strong>${h20.total_live_forecasts || 0}</strong> · Ausgewertet: <strong>${h20.evaluated_count || 0}</strong></div>
      <div class="small mt-sm">Richtungs-Trefferquote: <strong>${h20.hit_rate_pct !== null && h20.hit_rate_pct !== undefined ? `${h20.hit_rate_pct} %` : "noch offen"}</strong> · Ø Rendite: <strong>${h20.avg_return_pct !== null && h20.avg_return_pct !== undefined ? `${h20.avg_return_pct} %` : "-"}</strong></div>
    </div>
  `;

  const rows = state.data.forecasts || [];
  document.getElementById("journal-table-wrap").innerHTML = rows.length
    ? `
      <table>
        <thead><tr><th>Datum</th><th>Aktie</th><th>Horizont</th><th>Richtung</th><th>Score</th><th>Referenzkurs</th><th>Ergebnis</th></tr></thead>
        <tbody>
          ${rows.map((f) => {
            const outCell = f.outcome_return_pct !== null && f.outcome_return_pct !== undefined
              ? `<strong>${f.outcome_return_pct > 0 ? "+" : ""}${f.outcome_return_pct} %</strong> (${f.outcome_price} am ${esc(fmtDate(f.outcome_date))}) ${f.outcome_hit === 1 ? '<span class="badge badge-ok">Treffer</span>' : (f.outcome_hit === 0 ? '<span class="badge badge-error">Fehl</span>' : "")}`
              : `<span class="muted">ausstehend</span>`;
            return `
              <tr>
                <td class="small mono">${esc(fmtDateTime(f.created_at))} <span class="badge badge-muted">${esc(f.run_mode)}</span></td>
                <td><strong>${esc(f.symbol)}</strong></td>
                <td>${f.horizon_days}T</td>
                <td>${statusBadge(f.direction)}</td>
                <td>${f.evidence_score}/10</td>
                <td class="small">${f.reference_price ?? "-"} ${esc(f.reference_currency || "")}</td>
                <td class="small">${outCell}</td>
              </tr>
            `;
          }).join("")}
        </tbody>
      </table>
    `
    : `<p class="muted small">Noch keine Prognosen archiviert.</p>`;
}

// ---------------------------------------------------------------------------
// TAB 3: DEPOT & AKTIEN
// ---------------------------------------------------------------------------

function renderStocks() {
  const d = state.data;
  const proj = d.eodhd_projection || {};
  const cap = proj.daily_cap || 20;
  const eodOnly = proj.estimated_units_eod_only_with_3_ideas || 0;
  const pct = Math.min(100, Math.round((eodOnly / cap) * 100));
  const cls = eodOnly > cap ? "over" : (pct >= 80 ? "warn" : "");

  document.getElementById("stocks-budget-card").innerHTML = `
    <div class="eyebrow">API-Kontingent</div>
    <h3>Gratis-Kontingent-Vorschau</h3>
    <div class="small">
      <strong>${proj.enabled_total_stocks || 0} aktive Aktien</strong> (${proj.enabled_us_stocks || 0} gratis via Alpaca · ${proj.enabled_non_us_stocks || 0} via EODHD) ·
      EUR/USD ueber Frankfurter/EZB spart 2 Einheiten/Tag.
    </div>
    <div class="budget-bar-bg"><div class="budget-bar-fill ${cls}" style="width:${pct}%"></div></div>
    <div class="muted small mono">EODHD-Bedarf inkl. 3 neue Ideen: <strong>${eodOnly} / ${cap} Einheiten/Tag</strong></div>
  `;

  // Trade Republic Import Panel
  document.getElementById("import-dir-path").textContent = d.import_dir || "/import";
  const trOn = d.settings && d.settings.tr_import_enabled !== false && !d.demo_mode;
  document.getElementById("import-status-badge").textContent = trOn ? "Watcher aktiv (10 s)" : "Watcher pausiert";
  const history = d.import_history || [];
  document.getElementById("import-history-wrap").innerHTML = history.length
    ? `<div class="small muted">Letzter Import (<span class="mono">${esc(fmtDateTime(history[0].created_at))}</span>): ${statusBadge(history[0].status)} ${esc(history[0].summary)} ${history[0].error_message ? `<span class="badge badge-error">${esc(history[0].error_message)}</span>` : ""}</div>`
    : `<div class="small muted">Noch kein CSV-Import durchgefuehrt.</div>`;

  document.getElementById("stocks-table-wrap").innerHTML = `
    <table>
      <thead><tr><th>Aktiv</th><th>Aktie</th><th>Kurs- &amp; News-Zuordnung</th><th>Aktion</th></tr></thead>
      <tbody>
        ${(d.stocks || []).map((st) => `
          <tr>
            <td><input type="checkbox" class="toggle-stock" data-id="${st.id}" ${st.enabled ? "checked" : ""} /></td>
            <td>
              <strong>${esc(st.symbol)}</strong> – ${esc(st.name)}
              ${st.is_portfolio_holding ? '<span class="badge badge-info">Depot</span>' : '<span class="badge badge-muted">Watchlist</span>'}
              <div class="muted small">${esc(st.sector || "-")}</div>
            </td>
            <td class="small">
              ${st.alpaca_symbol ? `<span class="badge badge-ok">Alpaca: ${esc(st.alpaca_symbol)}</span>` : `<span class="badge badge-muted">EODHD: ${esc(st.eodhd_symbol || "-")}</span>`}
              ${st.sec_cik ? `<span class="badge badge-info">SEC</span>` : ""}
              <span class="muted">News: <code>${esc(st.gdelt_query || "-")}</code></span>
            </td>
            <td>
              <div class="action-group">
                <button class="btn btn-secondary btn-sm edit-stock" data-id="${st.id}" type="button">Bearbeiten</button>
                <button class="btn btn-danger btn-sm del-stock" data-id="${st.id}" type="button">Entfernen</button>
              </div>
            </td>
          </tr>
        `).join("")}
      </tbody>
    </table>
  `;

  document.querySelectorAll(".toggle-stock").forEach((cb) => {
    cb.addEventListener("change", async () => {
      await api(`/api/v1/stocks/${cb.dataset.id}/toggle`, { method: "POST", body: JSON.stringify({ enabled: cb.checked }) });
      await loadState();
    });
  });

  document.querySelectorAll(".edit-stock").forEach((btn) => {
    btn.addEventListener("click", () => {
      const st = (state.data.stocks || []).find((x) => String(x.id) === String(btn.dataset.id));
      if (!st) return;
      document.getElementById("st-edit-id").value = String(st.id);
      document.getElementById("st-symbol").value = st.symbol || "";
      document.getElementById("st-name").value = st.name || "";
      document.getElementById("st-isin").value = st.isin || "";
      document.getElementById("st-market").value = st.market || "";
      document.getElementById("st-alpaca").value = st.alpaca_symbol || "";
      document.getElementById("st-eodhd").value = st.eodhd_symbol || "";
      document.getElementById("st-sector").value = st.sector || "";
      document.getElementById("st-cik").value = st.sec_cik || "";
      document.getElementById("st-gdelt").value = st.gdelt_query || "";
      document.getElementById("st-ir").value = st.ir_feed_url || "";
      document.getElementById("st-mcap").value = st.market_cap_note || "";
      document.getElementById("st-rev").value = st.revenue_note || "";
      document.getElementById("st-earnings").value = st.next_earnings_date || "";
      document.getElementById("st-summary").value = st.business_summary || "";
      document.getElementById("st-holding").checked = Boolean(st.is_portfolio_holding);
      document.getElementById("stock-form-title").textContent = `Bearbeite: ${st.symbol} – ${st.name}`;
      document.getElementById("st-submit-btn").textContent = "Aenderungen speichern";
      document.getElementById("st-cancel-btn").classList.remove("hidden");
      document.getElementById("stock-advanced-details").open = false;
      const details = document.getElementById("stock-editor-details");
      details.open = true;
      details.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  });

  document.querySelectorAll(".del-stock").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await api(`/api/v1/stocks/${btn.dataset.id}`, { method: "DELETE" });
      await loadState();
      showToast("Aktie entfernt.");
    });
  });

  document.getElementById("sources-table-wrap").innerHTML = `
    <table>
      <thead><tr><th>Aktiv</th><th>Quelle</th><th>URL</th><th></th></tr></thead>
      <tbody>
        ${(d.sources || []).map((s) => `
          <tr>
            <td><input type="checkbox" class="toggle-src" data-id="${s.id}" ${s.enabled ? "checked" : ""} /></td>
            <td><strong>${esc(s.name)}</strong></td>
            <td class="small"><code>${esc(s.url)}</code></td>
            <td><button class="btn btn-danger btn-sm del-src" data-id="${s.id}" type="button">Entfernen</button></td>
          </tr>
        `).join("")}
      </tbody>
    </table>
  `;

  document.querySelectorAll(".toggle-src").forEach((cb) => {
    cb.addEventListener("change", async () => {
      await api(`/api/v1/sources/${cb.dataset.id}/toggle`, { method: "POST", body: JSON.stringify({ enabled: cb.checked }) });
      await loadState();
    });
  });
  document.querySelectorAll(".del-src").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await api(`/api/v1/sources/${btn.dataset.id}`, { method: "DELETE" });
      await loadState();
    });
  });
}

// ---------------------------------------------------------------------------
// TAB 4: EINSTELLUNGEN & PUSH
// ---------------------------------------------------------------------------

function renderSettings() {
  const d = state.data;
  const s = d.settings || {};

  for (const [key, info] of Object.entries(d.secrets || {})) {
    const el = document.getElementById(`status-${key}`);
    if (!el) continue;
    el.className = info.configured ? "badge badge-ok" : "badge badge-muted";
    el.textContent = info.configured ? `gespeichert (${info.masked})` : "nicht hinterlegt";
  }

  document.getElementById("set-sched-enabled").checked = Boolean(s.scheduler_enabled);
  document.getElementById("set-preset").value = s.schedule_preset || "europe_close";
  document.getElementById("set-tz").value = s.schedule_timezone || "Europe/Berlin";
  document.getElementById("set-time").value = s.schedule_time_hhmm || "17:15";
  document.getElementById("set-model").value = s.gemini_model || "gemini-3.8-flash";
  document.getElementById("set-fallback-model").value = s.gemini_fallback_model || "gemini-3.5-flash-lite";
  document.getElementById("set-thinking").value = s.gemini_thinking_level || "HIGH";
  document.getElementById("set-gemini-cap").value = s.gemini_daily_request_cap || 8;
  document.getElementById("set-eodhd-cap").value = s.eodhd_daily_units_cap || 20;
  document.getElementById("set-notify-enabled").checked = Boolean(s.notifications_enabled);
  document.getElementById("set-notify-mode").value = s.notify_mode || "daily_digest";
  document.getElementById("set-pushover-device").value = s.pushover_device || "";
  document.getElementById("set-pushover-priority").value = String(s.pushover_priority ?? 0);
  document.getElementById("set-pushover-high-action").checked = s.pushover_high_priority_on_action !== false;
  const extInput = document.getElementById("set-external-base-url");
  extInput.value = s.external_base_url || "";
  extInput.placeholder = d.external_base_url || window.location.origin;
  document.getElementById("set-tr-import-enabled").checked = s.tr_import_enabled !== false;
  document.getElementById("set-tr-disable-sold").checked = s.tr_import_disable_sold !== false;
  document.getElementById("set-tr-include-funds").checked = Boolean(s.tr_import_include_funds);

  const outbox = d.notifications || [];
  document.getElementById("outbox-table-wrap").innerHTML = outbox.length
    ? `
      <table>
        <thead><tr><th>Zeit (24h)</th><th>Kanal</th><th>Status</th><th>Nachricht / Fehler</th></tr></thead>
        <tbody>
          ${outbox.map((n) => `<tr><td class="small mono">${esc(fmtDateTime(n.created_at))}</td><td><code>${esc(n.channel)}</code></td><td>${statusBadge(n.status)}</td><td class="small">${esc(n.message_preview)} ${n.error_message ? `<span class="badge badge-error">${esc(n.error_message)}</span>` : ""}</td></tr>`).join("")}
        </tbody>
      </table>
    `
    : `<p class="muted small">Noch keine Benachrichtigungen versendet.</p>`;
}

// ---------------------------------------------------------------------------
// TAB 5: BETRIEB & BACKUPS
// ---------------------------------------------------------------------------

function renderOps() {
  const d = state.data;
  const sched = d.scheduler || {};
  document.getElementById("ops-status-cards").innerHTML = `
    <div class="card">
      <div class="eyebrow">System</div>
      <h3>Container &amp; Version</h3>
      <div class="small">Version: <strong>v${esc(d.version)}</strong> · Build: <code>${esc(d.build_sha)}</code> · DB-Schema: <strong>v${d.schema_version}</strong></div>
      <div class="small mt-sm">Umgebung: <code>${esc(d.app_env)}</code> · Auth aktiv: <strong>${d.auth && d.auth.require_auth ? "Ja" : "Nein (Lokal)"}</strong> · Import: <code>${esc(d.import_dir || "/import")}</code></div>
    </div>
    <div class="card">
      <div class="eyebrow">Automatik</div>
      <h3>Scheduler &amp; Auto-Backup</h3>
      <div class="small">Hintergrund-Scheduler: ${sched.running ? '<span class="badge badge-ok">Laeuft</span>' : '<span class="badge badge-warn">Aus</span>'} · Naechster Lauf: <strong class="mono">${esc(fmtDateTime(sched.next_run_local))}</strong></div>
      <div class="small mt-sm">Letztes Auto-Backup: <strong class="mono">${esc(sched.last_backup_date ? fmtDate(sched.last_backup_date) : "beim naechsten Tick")}</strong> ${sched.last_error ? `<span class="badge badge-error">${esc(sched.last_error)}</span>` : ""}</div>
    </div>
  `;

  const checks = d.provider_checks || [];
  document.getElementById("ops-providers-table").innerHTML = checks.length
    ? `
      <table>
        <thead><tr><th>Anbieter</th><th>Status</th><th>Latenz</th><th>Zusammenfassung</th></tr></thead>
        <tbody>${checks.map((c) => `<tr><td><code>${esc(c.provider)}</code></td><td>${statusBadge(c.status)}</td><td class="small mono">${c.latency_ms} ms</td><td class="small">${esc(c.summary)}</td></tr>`).join("")}</tbody>
      </table>
    `
    : `<p class="muted small">Noch kein Anbieter-Check ausgefuehrt.</p>`;

  const backups = d.backups || [];
  document.getElementById("backups-table-wrap").innerHTML = backups.length
    ? `
      <table>
        <thead><tr><th>Datei</th><th>Groesse</th><th>Erstellt (24h)</th></tr></thead>
        <tbody>${backups.map((b) => `<tr><td><code>${esc(b.filename)}</code></td><td class="small mono">${Math.round(b.size_bytes / 1024)} KiB</td><td class="small mono">${esc(fmtDateTime(b.modified_at))}</td></tr>`).join("")}</tbody>
      </table>
    `
    : `<p class="muted small">Noch keine Backups vorhanden.</p>`;
}

// ---------------------------------------------------------------------------
// EVENT HANDLER
// ---------------------------------------------------------------------------

document.querySelectorAll(".tab").forEach((tabBtn) => {
  tabBtn.addEventListener("click", () => activateTab(tabBtn.dataset.tab));
});

document.getElementById("set-preset").addEventListener("change", (e) => {
  if (e.target.value === "europe_close") {
    document.getElementById("set-tz").value = "Europe/Berlin";
    document.getElementById("set-time").value = "17:15";
  } else if (e.target.value === "us_close") {
    document.getElementById("set-tz").value = "America/New_York";
    document.getElementById("set-time").value = "15:45";
  }
});

async function startRun(mode) {
  const b1 = document.getElementById("btn-run-demo");
  const b2 = document.getElementById("btn-run-live");
  b1.disabled = true;
  b2.disabled = true;
  showToast(mode === "demo" ? "Starte Demo-Lauf…" : "Sammle echte Quellen & starte KI-Analyse…");
  try {
    const res = await api("/api/v1/runs", { method: "POST", body: JSON.stringify({ mode, notify: false }) });
    await loadState();
    if (res.run && res.run.id) await selectRun(res.run.id);
    showToast("Tagesbericht fertig.");
  } catch (err) {
    showToast(`Fehler: ${err.message}`, true);
  } finally {
    b1.disabled = false;
    b2.disabled = false;
  }
}

document.getElementById("btn-run-demo").addEventListener("click", () => startRun("demo"));
document.getElementById("btn-run-live").addEventListener("click", () => startRun("live"));

document.getElementById("feedback-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.selectedRunId) return;
  try {
    await api(`/api/v1/runs/${state.selectedRunId}/feedback`, {
      method: "POST",
      body: JSON.stringify({
        verdict: document.getElementById("fb-verdict").value,
        rating: Number(document.getElementById("fb-rating").value),
        sources_relevant: document.getElementById("fb-sources").checked,
        horizons_distinct: document.getElementById("fb-horizons").checked,
        magnitude_realistic: document.getElementById("fb-magnitude").checked,
        no_hallucinations: document.getElementById("fb-nohallu").checked,
        notes: document.getElementById("fb-notes").value,
      }),
    });
    await selectRun(state.selectedRunId);
    showToast("Bewertung gespeichert.");
  } catch (err) {
    showToast(`Fehler: ${err.message}`, true);
  }
});

document.getElementById("btn-eval-forecasts").addEventListener("click", async () => {
  try {
    const res = await api("/api/v1/forecasts/evaluate", { method: "POST", body: "{}" });
    await loadState();
    showToast(`${res.evaluated_count || 0} faellige Prognose(n) ausgewertet.`);
  } catch (err) {
    showToast(`Fehler: ${err.message}`, true);
  }
});

function resetStockForm() {
  document.getElementById("stock-form").reset();
  document.getElementById("st-edit-id").value = "";
  document.getElementById("st-market").value = "";
  document.getElementById("stock-advanced-details").open = false;
  document.getElementById("stock-form-title").textContent = "+ Neue Aktie hinzufuegen (nur Symbol & Name noetig)";
  document.getElementById("st-submit-btn").textContent = "Aktie speichern (Rest automatisch)";
  document.getElementById("st-cancel-btn").classList.add("hidden");
}

document.getElementById("st-cancel-btn").addEventListener("click", resetStockForm);

document.getElementById("btn-enrich-all").addEventListener("click", async () => {
  const btn = document.getElementById("btn-enrich-all");
  btn.disabled = true;
  try {
    const res = await api("/api/v1/stocks/enrich-all", { method: "POST", body: "{}" });
    await loadState();
    showToast(`${res.updated_count || 0} Aktien automatisch ergaenzt.`);
  } catch (err) {
    showToast(`Fehler: ${err.message}`, true);
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("stock-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const editId = document.getElementById("st-edit-id").value.trim();
  const advOpen = document.getElementById("stock-advanced-details").open;
  const payload = {
    symbol: document.getElementById("st-symbol").value,
    name: document.getElementById("st-name").value,
    isin: document.getElementById("st-isin").value,
    market: document.getElementById("st-market").value,
    alpaca_symbol: document.getElementById("st-alpaca").value,
    eodhd_symbol: document.getElementById("st-eodhd").value,
    sector: document.getElementById("st-sector").value,
    sec_cik: document.getElementById("st-cik").value,
    gdelt_query: document.getElementById("st-gdelt").value,
    ir_feed_url: document.getElementById("st-ir").value,
    market_cap_note: document.getElementById("st-mcap").value,
    revenue_note: document.getElementById("st-rev").value,
    next_earnings_date: document.getElementById("st-earnings").value,
    business_summary: document.getElementById("st-summary").value,
    is_portfolio_holding: document.getElementById("st-holding").checked,
    auto_resolve: Boolean(editId && !advOpen),
  };
  try {
    if (editId) {
      await api(`/api/v1/stocks/${editId}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast("Aktie aktualisiert.");
    } else {
      await api("/api/v1/stocks", { method: "POST", body: JSON.stringify(payload) });
      showToast("Aktie gespeichert & automatisch ergaenzt.");
    }
    resetStockForm();
    await loadState();
  } catch (err) {
    showToast(`Fehler: ${err.message}`, true);
  }
});

document.getElementById("source-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/v1/sources", {
      method: "POST",
      body: JSON.stringify({
        name: document.getElementById("src-name").value,
        url: document.getElementById("src-url").value,
        language: document.getElementById("src-lang").value,
      }),
    });
    e.target.reset();
    await loadState();
    showToast("RSS-Quelle gespeichert.");
  } catch (err) {
    showToast(`Fehler: ${err.message}`, true);
  }
});

document.getElementById("secrets-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/v1/secrets", {
      method: "POST",
      body: JSON.stringify({
        gemini_api_key: document.getElementById("sec-gemini").value,
        alpaca_api_key: document.getElementById("sec-alpaca-key").value,
        alpaca_api_secret: document.getElementById("sec-alpaca-sec").value,
        eodhd_api_key: document.getElementById("sec-eodhd").value,
        pushover_api_token: document.getElementById("sec-pushover-token").value,
        pushover_user_key: document.getElementById("sec-pushover-user").value,
      }),
    });
    ["sec-gemini", "sec-alpaca-key", "sec-alpaca-sec", "sec-eodhd", "sec-pushover-token", "sec-pushover-user"].forEach((id) => {
      document.getElementById(id).value = "";
    });
    await loadState();
    showToast("Schluessel sicher in /secrets/secrets.json gespeichert.");
  } catch (err) {
    showToast(`Fehler: ${err.message}`, true);
  }
});

document.getElementById("settings-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const timeVal = document.getElementById("set-time").value.trim();
  if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(timeVal)) {
    showToast("Bitte Uhrzeit im 24h-Format HH:MM eingeben (z. B. 17:15 oder 07:30).", true);
    return;
  }
  try {
    await api("/api/v1/settings", {
      method: "POST",
      body: JSON.stringify({
        scheduler_enabled: document.getElementById("set-sched-enabled").checked,
        schedule_preset: document.getElementById("set-preset").value,
        schedule_timezone: document.getElementById("set-tz").value.trim(),
        schedule_time_hhmm: timeVal,
        gemini_model: document.getElementById("set-model").value.trim(),
        gemini_fallback_model: document.getElementById("set-fallback-model").value.trim(),
        gemini_thinking_level: document.getElementById("set-thinking").value,
        gemini_daily_request_cap: Number(document.getElementById("set-gemini-cap").value),
        eodhd_daily_units_cap: Number(document.getElementById("set-eodhd-cap").value),
        notifications_enabled: document.getElementById("set-notify-enabled").checked,
        notify_mode: document.getElementById("set-notify-mode").value,
        pushover_device: document.getElementById("set-pushover-device").value.trim(),
        pushover_priority: Number(document.getElementById("set-pushover-priority").value),
        pushover_high_priority_on_action: document.getElementById("set-pushover-high-action").checked,
        external_base_url: document.getElementById("set-external-base-url").value.trim(),
        tr_import_enabled: document.getElementById("set-tr-import-enabled").checked,
        tr_import_disable_sold: document.getElementById("set-tr-disable-sold").checked,
        tr_import_include_funds: document.getElementById("set-tr-include-funds").checked,
      }),
    });
    await loadState();
    showToast("Einstellungen gespeichert.");
  } catch (err) {
    showToast(`Fehler: ${err.message}`, true);
  }
});

document.getElementById("btn-scan-import").addEventListener("click", async () => {
  const btn = document.getElementById("btn-scan-import");
  btn.disabled = true;
  try {
    const res = await api("/api/v1/import/scan", { method: "POST", body: "{}" });
    await loadState();
    if (res.processed_files > 0) {
      const first = res.results[0];
      showToast(first.ok ? first.summary : `Import-Fehler: ${first.error}`, !first.ok);
    } else {
      showToast("Keine CSV-Datei im Watch-Ordner gefunden.");
    }
  } catch (err) {
    showToast(`Import-Scan Fehler: ${err.message}`, true);
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("tr-csv-file").addEventListener("change", async (e) => {
  const input = e.target;
  const file = input.files && input.files[0];
  if (!file) return;
  try {
    const csvText = await file.text();
    const res = await api("/api/v1/import/csv", {
      method: "POST",
      body: JSON.stringify({ csv_text: csvText, filename: file.name }),
    });
    await loadState();
    showToast(res.summary || "CSV erfolgreich importiert.");
  } catch (err) {
    showToast(`CSV-Import Fehler: ${err.message}`, true);
  } finally {
    input.value = "";
  }
});

document.getElementById("btn-test-notify").addEventListener("click", async () => {
  try {
    const res = await api("/api/v1/notifications/test", { method: "POST", body: "{}" });
    await loadState();
    const first = (res.results || [])[0];
    if (first && first.status === "sent") {
      showToast(`Pushover gesendet${first.url ? ` (Link: ${first.url})` : ""}`);
    } else {
      showToast(`Pushover-Fehler: ${(first && first.error) || "Unbekannter Fehler"}`, true);
    }
  } catch (err) {
    showToast(`Pushover-Test Fehler: ${err.message}`, true);
  }
});

document.getElementById("btn-check-providers").addEventListener("click", async () => {
  const btn = document.getElementById("btn-check-providers");
  btn.disabled = true;
  showToast("Pruefe alle Anbieter…");
  try {
    await api("/api/v1/providers/check", { method: "POST", body: "{}" });
    await loadState();
    showToast("Anbieter-Check abgeschlossen.");
  } catch (err) {
    showToast(`Fehler: ${err.message}`, true);
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("btn-create-backup").addEventListener("click", async () => {
  try {
    const res = await api("/api/v1/backups", { method: "POST", body: "{}" });
    await loadState();
    showToast(`Backup erstellt: ${res.backup.filename}`);
  } catch (err) {
    showToast(`Backup-Fehler: ${err.message}`, true);
  }
});

checkAuthAndBoot();

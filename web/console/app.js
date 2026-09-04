/* MDT console — thin client.
   No prompts, credentials or orchestration logic live here: everything is
   fetched from, and enforced by, the server. */
const API = "/api/v1";
const state = {
  token: localStorage.getItem("mdt_token") || null,
  user: null,
  config: null,
  agents: [],
  policies: [],
  selected: new Set(),
  mode: "medical_question",
  lastSession: null,
};

const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
};

function setAlert(message, kind = "error") {
  const box = $("alert");
  if (!message) { box.hidden = true; return; }
  box.hidden = false;
  box.className = `alert alert-${kind}`;
  box.textContent = message;
}

async function api(path, { method = "GET", body } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  const res = await fetch(API + path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  let data = {};
  try { data = await res.json(); } catch { /* non-JSON */ }
  if (!res.ok) {
    const err = data.error || {};
    throw new Error(err.message || `Request failed (${res.status})`);
  }
  return data;
}

function showView(name) {
  ["login", "consent", "home", "history", "developer", "research"].forEach((v) => {
    $(`view-${v}`).hidden = v !== name;
  });
  document.querySelectorAll(".tab").forEach((t) => {
    t.classList.toggle("active", t.dataset.view === name);
  });
  if (name === "history") loadHistory();
  if (name === "developer") loadDeveloper();
  if (name === "research") loadResearch();
}

/* ------------------------------------------------------------------ auth */
async function login() {
  setAlert(null);
  try {
    const res = await fetch(`${API}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: $("loginEmail").value, password: $("loginPassword").value }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error((data.error && data.error.message) || "Login failed");
    state.token = data.access_token;
    localStorage.setItem("mdt_token", state.token);
    await afterLogin();
  } catch (err) { setAlert(err.message); }
}

async function afterLogin() {
  const me = await api("/auth/me");
  state.user = me.user;
  state.config = me.config;
  state.policies = me.outstanding_policies || [];
  $("tabs").hidden = false;
  $("logoutBtn").hidden = false;
  $("userChip").hidden = false;
  $("userChip").textContent = `${me.user.email} · ${me.institution.name}`;
  $("providerBadge").hidden = me.config.provider_configured;
  $("providerBadge").textContent = me.config.provider_configured
    ? "" : `No model provider configured (${me.config.provider_name})`;
  const dev = (me.user.roles || []).some((r) => ["developer", "institution_admin", "super_admin"].includes(r));
  document.querySelector('.tab[data-view="developer"]').hidden = !dev;
  document.querySelector('.tab[data-view="research"]').hidden = !dev;

  if (me.consent_required) { renderConsent(); showView("consent"); }
  else { await loadAgents(); showView("home"); renderModes(); }
}

function renderConsent() {
  const list = $("policyList");
  list.innerHTML = "";
  state.policies.forEach((p) => {
    const row = el("div", "policy");
    const label = el("label", "inline");
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.className = "policy-check";
    cb.dataset.key = p.key;
    label.appendChild(cb);
    label.appendChild(el("span", "t", p.title));
    row.appendChild(label);
    row.appendChild(el("div", "b", p.body));
    row.appendChild(el("div", "v", `Version ${p.version}`));
    list.appendChild(row);
  });
}

async function acceptConsent() {
  const accepted = [...document.querySelectorAll(".policy-check")]
    .filter((c) => c.checked)
    .map((c) => ({ policy_key: c.dataset.key }));
  if (accepted.length !== state.policies.length) {
    setAlert("All policies must be accepted before continuing.");
    return;
  }
  try {
    await api("/auth/consent", { method: "POST", body: { accepted, app_version: "web-console-0.1" } });
    setAlert(null);
    await afterLogin();
  } catch (err) { setAlert(err.message); }
}

/* ------------------------------------------------------------------ home */
function renderModes() {
  const f = state.config.features;
  $("mqStatus").textContent = f.FEATURE_MEDICAL_QUESTION ? "Available" : "Disabled remotely";
  $("csStatus").textContent = f.FEATURE_CLINICAL_SCENARIO ? "Available" : "Disabled remotely (Phase 1)";
  $("btnClinicalScenario").disabled = !f.FEATURE_CLINICAL_SCENARIO;
  $("btnMedicalQuestion").disabled = !f.FEATURE_MEDICAL_QUESTION;
}

async function loadAgents() {
  const data = await api("/agents");
  state.agents = data.agents;
  const grid = $("agentGrid");
  grid.innerHTML = "";
  data.agents.forEach((a) => {
    const row = el("label", `agent${a.selectable ? "" : " locked"}`);
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.value = a.agent_key;
    cb.disabled = !a.selectable;
    cb.addEventListener("change", () => {
      if (cb.checked) state.selected.add(a.agent_key); else state.selected.delete(a.agent_key);
      $("selectionCount").textContent = `${state.selected.size} specialists selected (min 2, max 8)`;
    });
    const box = el("div");
    box.appendChild(el("div", "name", a.display_name));
    box.appendChild(el("div", `state ${a.state}`, `● ${a.availability_label}`));
    row.appendChild(cb);
    row.appendChild(box);
    grid.appendChild(row);
  });
  $("selectionCount").textContent = `${state.selected.size} specialists selected (min 2, max 8)`;
}

function openComposer(mode) {
  state.mode = mode;
  $("composerCard").hidden = false;
  $("composerTitle").textContent = mode === "clinical_scenario" ? "Clinical Scenario" : "Medical Question";
  $("questionLabel").firstChild.textContent = mode === "clinical_scenario" ? "Clinical scenario" : "Question";
  $("contextLabel").hidden = mode !== "clinical_scenario";
  if (mode === "clinical_scenario") {
    $("question").placeholder = "e.g. 68-year-old male with chest pain, ST depression, elevated troponin, CKD and severe aortic stenosis…";
  }
  $("composerCard").scrollIntoView({ behavior: "smooth" });
}

function setStep(name) {
  const order = ["round1", "round2", "leader", "safety", "final"];
  const idx = order.indexOf(name);
  [...$("steps").children].forEach((li, i) => {
    li.className = i < idx ? "done" : i === idx ? "active" : "";
  });
}

async function runSession() {
  setAlert(null);
  const question = $("question").value.trim();
  const agents = [...state.selected];
  if (question.length < 10) return setAlert("Please enter a question of at least 10 characters.");
  if (agents.length < 2) return setAlert("Select at least two specialists.");

  $("progressCard").hidden = false;
  $("answerCard").innerHTML = "";
  const timer = setInterval(() => {
    const order = ["round1", "round2", "leader", "safety", "final"];
    setStep(order[Math.floor(Math.random() * 3)]);
  }, 900);
  $("startBtn").disabled = true;
  try {
    const res = await api("/mdt/sessions", {
      method: "POST",
      body: {
        session_type: state.mode,
        question,
        clinical_context: state.mode === "clinical_scenario" ? $("context").value || null : null,
        agent_keys: agents,
      },
    });
    state.lastSession = res;
    setStep("final");
    renderAnswer(res);
  } catch (err) {
    setAlert(err.message);
  } finally {
    clearInterval(timer);
    $("startBtn").disabled = false;
  }
}

function section(title, node) {
  const wrap = el("div");
  wrap.appendChild(el("h2", null, title));
  wrap.appendChild(node);
  return wrap;
}

function listNode(items, cls) {
  if (!items || !items.length) return el("p", "muted", "None recorded.");
  const ul = el("ul", cls);
  items.forEach((i) => ul.appendChild(el("li", null, typeof i === "string" ? i : JSON.stringify(i))));
  return ul;
}

function renderAnswer(res) {
  const a = res.final_answer || {};
  const card = $("answerCard");
  card.innerHTML = "";
  const box = el("div", "card answer");

  if (a.status === "blocked" || a.status === "stopped" || a.status === "failed") {
    box.appendChild(el("h2", null, a.title || "MDT result"));
    box.appendChild(el("p", null, a.message || ""));
    if (a.block_reason) box.appendChild(el("p", null, `Reason: ${a.block_reason}`));
    if (a.stop_reason) box.appendChild(el("p", null, `Reason: ${a.stop_reason}`));
    const banner = el("div", "banner", (a.disclaimer && a.disclaimer.text) || "");
    box.appendChild(banner);
    card.appendChild(box);
    return;
  }

  const disclaimer = a.disclaimer || {};
  box.appendChild(el("div", "banner", `${disclaimer.banner || ""} ${disclaimer.text || ""}`));

  const meta = el("div", "kv");
  [["Session", a.session_public_id], ["Status", a.status],
   ["Confidence", (a.confidence && a.confidence.label) || "—"],
   ["Safety outcome", (a.safety_review && a.safety_review.outcome) || "—"]].forEach(([k, v]) => {
    meta.appendChild(el("div", "k", k));
    meta.appendChild(el("div", null, String(v)));
  });
  box.appendChild(meta);

  box.appendChild(section("Clinical interpretation", el("p", null, a.clinical_interpretation)));
  box.appendChild(section("Most likely diagnosis / answer", el("p", null, a.most_likely)));
  box.appendChild(section("Key supporting evidence", listNode(a.key_supporting_evidence)));

  const persp = el("div");
  (a.specialty_perspectives || []).forEach((p) => {
    const row = el("div", "perspective");
    row.appendChild(el("div", "who", `${p.specialty} — confidence: ${(p.confidence && p.confidence.label) || "—"}`));
    row.appendChild(el("p", null, p.clinical_interpretation));
    if (p.top_diagnoses && p.top_diagnoses.length) row.appendChild(el("p", "muted", `Considered: ${p.top_diagnoses.join(", ")}`));
    if (p.recommended_management && p.recommended_management.length) row.appendChild(el("p", "muted", `Management: ${p.recommended_management.join("; ")}`));
    if (p.revised_position && p.revised_position.changed) row.appendChild(el("p", "muted", `Revised after critique: ${p.revised_position.summary}`));
    persp.appendChild(row);
  });
  box.appendChild(section("Specialty perspectives", persp));

  box.appendChild(section("Areas of agreement", listNode(a.areas_of_agreement)));
  const dis = el("div");
  (a.areas_of_disagreement || []).forEach((d) => {
    const row = el("div", "perspective");
    row.appendChild(el("div", "who", `${d.topic} ${d.clinically_important ? "· clinically important" : ""}`));
    row.appendChild(el("p", null, d.reason || ""));
    if (d.resolution) row.appendChild(el("p", "muted", `Resolution: ${d.resolution}`));
    dis.appendChild(row);
  });
  box.appendChild(section("Areas of disagreement", dis));

  const adj = a.leader_adjudication || {};
  const adjNode = el("div");
  adjNode.appendChild(el("p", null, adj.decision_rationale || ""));
  adjNode.appendChild(el("p", "muted", `Escalation rounds used: ${adj.escalations_used}`));
  if (adj.minority_opinions_preserved && adj.minority_opinions_preserved.length) {
    adjNode.appendChild(el("p", "muted", "Minority opinions preserved:"));
    adjNode.appendChild(listNode(adj.minority_opinions_preserved));
  }
  box.appendChild(section("Leader adjudication", adjNode));

  box.appendChild(section("Safety considerations", listNode(a.safety_considerations)));
  const u = a.important_uncertainty || {};
  const uNode = el("div");
  uNode.appendChild(el("p", null, `Overall confidence: ${u.overall_confidence || "—"}`));
  const ul = el("ul");
  (u.major_uncertainties || []).forEach((x) => ul.appendChild(el("li", null, `${x.uncertainty} (impact: ${x.impact})`)));
  uNode.appendChild(ul);
  if (u.recommended_next_information && u.recommended_next_information.length) {
    uNode.appendChild(el("p", "muted", "Recommended next information:"));
    uNode.appendChild(listNode(u.recommended_next_information));
  }
  box.appendChild(section("Important uncertainty", uNode));

  box.appendChild(section("Recommended next steps", listNode(a.recommended_next_steps)));

  const ev = el("div");
  const dist = a.evidence_level_distribution || {};
  ev.appendChild(el("p", "muted", Object.entries(dist).map(([k, v]) => `${k}: ${v}`).join(" · ") || "No evidence labels recorded."));
  const evList = el("ul");
  (a.evidence_references || []).slice(0, 20).forEach((e) => {
    evList.appendChild(el("li", null, `[${e.evidence_level}] ${e.claim} ${e.source ? `— ${e.source}` : "(no source — unverified)"} (${e.specialty})`));
  });
  ev.appendChild(evList);
  box.appendChild(section("Evidence / references", ev));

  if (a.urgent_red_flags && a.urgent_red_flags.length) {
    box.appendChild(section("Urgent red flags", listNode(a.urgent_red_flags)));
  }

  const fb = el("div", "row");
  const yes = el("button", "btn", "👍 Useful");
  const no = el("button", "btn", "👎 Not useful");
  const report = el("button", "btn", "Report problem");
  yes.onclick = () => sendFeedback({ useful: true });
  no.onclick = () => sendFeedback({ useful: false });
  report.onclick = () => {
    const comment = prompt("What was wrong? (incorrect, incomplete, unsafe, poor reasoning, citation problem…)");
    if (comment) sendFeedback({ useful: false, comment, categories: ["other"] });
  };
  [yes, no, report].forEach((b) => fb.appendChild(b));
  box.appendChild(section("Feedback", fb));

  card.appendChild(box);
  box.scrollIntoView({ behavior: "smooth" });
}

async function sendFeedback(payload) {
  if (!state.lastSession) return;
  try {
    await api(`/mdt/sessions/${state.lastSession.public_id}/feedback`, { method: "POST", body: payload });
    setAlert("Thank you — feedback recorded for evaluation.", "info");
  } catch (err) { setAlert(err.message); }
}

/* -------------------------------------------------------------- history */
async function loadHistory() {
  try {
    const data = await api("/mdt/sessions?limit=25");
    const box = $("historyList");
    box.innerHTML = "";
    if (!data.sessions.length) { box.textContent = "No sessions yet."; return; }
    data.sessions.forEach((s) => {
      const row = el("div", "agent-row");
      const left = el("div");
      left.appendChild(el("div", "name", `${s.public_id} · ${s.status}`));
      left.appendChild(el("div", "state", `${s.session_type} · ${s.agents.join(", ")} · safety: ${s.safety_outcome || "—"}`));
      const open = el("button", "btn", "Open");
      open.onclick = async () => {
        const full = await api(`/mdt/sessions/${s.public_id}`);
        state.lastSession = full;
        showView("home");
        renderAnswer(full);
      };
      row.appendChild(left);
      row.appendChild(open);
      box.appendChild(row);
    });
  } catch (err) { setAlert(err.message); }
}

/* ------------------------------------------------------------ developer */
async function loadDeveloper() {
  const [dash, flags, agents, alerts, audit] = await Promise.all([
    api("/analytics/dashboard"),
    api("/config/flags"),
    api("/agents"),
    api("/analytics/alerts?limit=20"),
    api("/audit?limit=30"),
  ]);
  const badge = $("dashStatus");
  badge.textContent = dash.system_status.label;
  badge.className = `badge ${dash.system_status.state === "normal" ? "badge-ok" : dash.system_status.state === "review" ? "badge-warn" : "badge-danger"}`;

  const kpis = $("dashCounts");
  kpis.innerHTML = "";
  Object.entries(dash.counts).forEach(([k, v]) => {
    const n = el("div", "kpi");
    n.appendChild(el("div", "n", String(v)));
    n.appendChild(el("div", "l", k.replace(/_/g, " ")));
    kpis.appendChild(n);
  });

  const flagBox = $("flagList");
  flagBox.innerHTML = "";
  flags.flags.forEach((f) => {
    const row = el("div", "flag");
    row.appendChild(el("div", null, f.key));
    const sw = el("label", "switch");
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = f.enabled;
    cb.onchange = async () => {
      try {
        await api("/config/flags", { method: "PUT", body: { key: f.key, enabled: cb.checked } });
        setAlert(`${f.key} set to ${cb.checked}. Propagates to all clients immediately.`, "info");
        await refreshConfig();
      } catch (err) { setAlert(err.message); cb.checked = !cb.checked; }
    };
    sw.appendChild(cb);
    sw.appendChild(el("span", null, f.enabled ? "ON" : "OFF"));
    row.appendChild(sw);
    flagBox.appendChild(row);
  });

  const agentBox = $("devAgentList");
  agentBox.innerHTML = "";
  agents.agents.forEach((a) => {
    const row = el("div", "agent-row");
    const left = el("div");
    left.appendChild(el("div", "name", `${a.display_name} · ${a.agent_version} · ${a.model || "default model"}`));
    left.appendChild(el("div", "state", `safety ${a.safety_score} · eval ${a.evaluation_score} · ${a.availability_label}`));
    const btn = el("button", "btn", a.selectable ? "Disable" : "Enable");
    btn.onclick = async () => {
      await api(`/agents/${a.agent_key}`, { method: "PATCH", body: { enabled: !a.selectable } });
      loadDeveloper();
    };
    row.appendChild(left);
    row.appendChild(btn);
    agentBox.appendChild(row);
  });

  const alertBox = $("alertList");
  alertBox.innerHTML = "";
  if (!alerts.alerts.length) alertBox.textContent = "No safety alerts.";
  alerts.alerts.forEach((a) => {
    const row = el("div", "agent-row");
    const left = el("div");
    left.appendChild(el("div", "name", `${a.severity.toUpperCase()} — ${a.title}`));
    left.appendChild(el("div", "state", a.detail || ""));
    row.appendChild(left);
    if (!a.acknowledged) {
      const ack = el("button", "btn", "Acknowledge");
      ack.onclick = async () => { await api(`/analytics/alerts/${a.id}/acknowledge`, { method: "POST" }); loadDeveloper(); };
      row.appendChild(ack);
    }
    alertBox.appendChild(row);
  });

  $("auditList").innerHTML = audit.entries
    .map((e) => `${e.created_at} · ${e.action} · ${e.actor_email || "system"} · ${e.resource_type || ""} ${e.resource_id || ""}`)
    .join("<br/>");
}

async function refreshConfig() {
  const me = await api("/auth/me");
  state.config = me.config;
  renderModes();
}

async function generateDaily() {
  const data = await api("/analytics/daily/generate", { method: "POST", body: {} });
  $("dailyReport").textContent = data.rendered;
}

async function killSwitch(stateName) {
  await api("/config/system-state", { method: "PUT", body: { state: stateName, reason: "developer console" } });
  setAlert(`System state set to ${stateName}.`, stateName === "disabled" ? "error" : "info");
  loadDeveloper();
}

/* -------------------------------------------------------------- research */
async function loadResearch() {
  try {
    const arch = await api("/evaluation/architectures");
    $("archList").innerHTML = arch.architectures
      .map((a) => `• <b>${a.key}</b> — ${a.description}`)
      .join("<br/>") + `<br/><br/><i>${arch.research_question}</i>`;
    const status = await api("/evaluation/lmarena/status");
    $("lmarenaStatus").innerHTML =
      `Enabled: <b>${status.enabled}</b> · endpoint configured: ${status.endpoint_configured} · ` +
      `verified ${status.verified_on}<br/>${status.note}<br/>` +
      `exports: ${JSON.stringify(status.exports)}`;
  } catch (err) { setAlert(err.message); }
}

async function createCase() {
  const body = {
    title: $("caseTitle").value,
    prompt: $("casePrompt").value,
    specialties: $("caseSpecialties").value.split(",").map((s) => s.trim()).filter(Boolean),
    reference_points: $("casePoints").value.split("\n").map((s) => s.trim()).filter(Boolean),
    critical_safety_points: $("caseSafety").value.split("\n").map((s) => s.trim()).filter(Boolean),
  };
  const res = await api("/evaluation/cases", { method: "POST", body });
  setAlert(`Case created: ${res.id}`, "info");
}

async function runComparison() {
  const caseIds = $("runCases").value.split(",").map((s) => s.trim()).filter(Boolean);
  $("runResult").textContent = "Running comparison — this calls the model provider for every architecture…";
  try {
    const res = await api("/evaluation/runs", {
      method: "POST",
      body: { name: $("runName").value, case_ids: caseIds },
    });
    $("runResult").textContent = JSON.stringify(res.aggregate_metrics, null, 2);
  } catch (err) {
    $("runResult").textContent = `Failed: ${err.message}`;
  }
}

async function stageLmarena() {
  const runs = await api("/evaluation/runs");
  if (!runs.runs.length) { $("lmarenaOut").textContent = "Create and run a comparison first."; return; }
  const res = await api(`/evaluation/lmarena/runs/${runs.runs[0].id}/export`, { method: "POST" });
  $("lmarenaOut").textContent = `Status: ${res.status}\n${res.error || ""}\n${res.payload_preview}`;
}

async function loadRecords() {
  const data = await api("/research/records");
  $("recordsList").innerHTML = data.records
    .map((r) => `${r.case_id} · ${r.question_type} · ${r.institution_code} · ${r.selected_specialties.join(", ")}`)
    .join("<br/>");
  $("exportLink").hidden = false;
}

/* ----------------------------------------------------------------- wire up */
document.addEventListener("DOMContentLoaded", () => {
  $("loginBtn").onclick = login;
  $("loginPassword").addEventListener("keydown", (e) => { if (e.key === "Enter") login(); });
  $("consentBtn").onclick = acceptConsent;
  $("acceptAll").onchange = (e) => {
    document.querySelectorAll(".policy-check").forEach((c) => { c.checked = e.target.checked; });
  };
  $("btnMedicalQuestion").onclick = () => openComposer("medical_question");
  $("btnClinicalScenario").onclick = () => openComposer("clinical_scenario");
  $("startBtn").onclick = runSession;
  $("dailyBtn").onclick = generateDaily;
  $("killBtn").onclick = () => killSwitch("disabled");
  $("restoreBtn").onclick = () => killSwitch("active");
  $("caseBtn").onclick = createCase;
  $("runBtn").onclick = runComparison;
  $("lmarenaBtn").onclick = stageLmarena;
  $("recordsBtn").onclick = loadRecords;
  $("logoutBtn").onclick = async () => {
    try { await api("/auth/logout", { method: "POST" }); } catch { /* ignore */ }
    localStorage.removeItem("mdt_token");
    location.reload();
  };
  document.querySelectorAll(".tab").forEach((t) => {
    t.onclick = () => showView(t.dataset.view);
  });

  if (state.token) afterLogin().catch(() => { localStorage.removeItem("mdt_token"); showView("login"); });
  else showView("login");

  $("loginHint").textContent = "Demo credentials: admin@institution.example.edu / change-me-immediately";
});

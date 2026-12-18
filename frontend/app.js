// Frontend minimal BioMed-ID (démonstration). Aucune dépendance externe.
// Jamais de gabarit ni de photo renvoyés par le serveur : on n'affiche que des
// décisions « non confirmées » et des métadonnées.
"use strict";

let TOKEN = null;
let PARTIAL = null;
let ROLE = null;

const out = (data) => { document.getElementById("out").textContent =
  typeof data === "string" ? data : JSON.stringify(data, null, 2); };

function secHeaders(extra = {}) {
  const h = { "X-Request-Id": crypto.randomUUID(), "X-Timestamp": String(Date.now() / 1000), ...extra };
  if (TOKEN) h["Authorization"] = "Bearer " + TOKEN;
  return h;
}

async function call(url, { method = "GET", headers = {}, body = null } = {}) {
  const res = await fetch(url, { method, headers, body });
  let data; try { data = await res.json(); } catch { data = { status: res.status }; }
  out(data);
  return { ok: res.ok, status: res.status, data };
}

// --- Authentification ---
async function startLogin() {
  const staff_id = document.getElementById("staff_id").value;
  const password = document.getElementById("password").value;
  const r = await call("/auth/login", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ staff_id, password }) });
  if (r.ok) { PARTIAL = r.data.partial_token; }
}

async function verifyMfa() {
  const code = document.getElementById("totp").value;
  const r = await fetch("/auth/mfa/verify", {
    method: "POST", headers: { "Content-Type": "application/json", "Authorization": "Bearer " + PARTIAL },
    body: JSON.stringify({ code }) });
  const data = await r.json(); out(data);
  if (r.ok) { TOKEN = data.token; document.getElementById("session").textContent = "connecté ✓"; }
}

// --- Enrôlement ---
async function enroll() {
  const fd = new FormData();
  fd.append("consent", document.getElementById("consent").checked ? "true" : "false");
  fd.append("notice_version", document.getElementById("notice_version").value || "v1");
  fd.append("vital_alerts", document.getElementById("vital_alerts").value || "");
  const face = document.getElementById("enr_face").files[0];
  const finger = document.getElementById("enr_finger").files[0];
  if (face) fd.append("face", face);
  if (finger) fd.append("fingerprint", finger);
  await call("/enrollments", { method: "POST", headers: secHeaders(), body: fd });
}

// --- Urgence ---
async function emergencySearch() {
  const fd = new FormData();
  fd.append("case_id", document.getElementById("em_case").value);
  fd.append("authorization_id", document.getElementById("em_auth").value);
  const face = document.getElementById("em_face").files[0];
  const finger = document.getElementById("em_finger").files[0];
  if (face) fd.append("face", face);
  if (finger) fd.append("fingerprint", finger);
  await call("/emergencies/search", { method: "POST", headers: secHeaders(), body: fd });
}

// --- Médecin ---
async function authorize() {
  const body = JSON.stringify({
    case_id: document.getElementById("doc_case").value,
    medical_reason: document.getElementById("doc_reason").value,
    agent_id: document.getElementById("doc_agent").value || null });
  await call("/emergencies/authorizations", {
    method: "POST", headers: secHeaders({ "Content-Type": "application/json" }), body });
}

async function summaryAccess() {
  const caseId = document.getElementById("doc_case").value;
  const body = JSON.stringify({
    candidate_id: document.getElementById("doc_candidate").value,
    reason: document.getElementById("doc_reason").value || "nécessité vitale" });
  await call(`/emergencies/${encodeURIComponent(caseId)}/summary-access`, {
    method: "POST", headers: secHeaders({ "Content-Type": "application/json" }), body });
}

async function readSummary() {
  const caseId = document.getElementById("doc_case").value;
  const fd = new FormData();
  fd.append("candidate_id", document.getElementById("doc_candidate").value);
  const grant = prompt("grant_id (renvoyé par la décision 2) :");
  fd.append("grant_id", grant || "");
  await call(`/emergencies/${encodeURIComponent(caseId)}/summary`, {
    method: "POST", headers: secHeaders(), body: fd });
}

async function manualIdentity() {
  const caseId = document.getElementById("doc_case").value;
  const fd = new FormData();
  fd.append("label", document.getElementById("doc_label").value);
  await call(`/emergencies/${encodeURIComponent(caseId)}/temporary-identity`, {
    method: "POST", headers: secHeaders(), body: fd });
}

// --- Administrateur ---
async function staffStatus() {
  const staffId = document.getElementById("adm_staff").value;
  const body = JSON.stringify({ status: document.getElementById("adm_status").value });
  await call(`/staff/${encodeURIComponent(staffId)}/status`, {
    method: "PATCH", headers: secHeaders({ "Content-Type": "application/json" }), body });
}

async function referenceLifecycle() {
  const patient = document.getElementById("adm_patient").value;
  const action = document.getElementById("adm_action").value;
  await call(`/patients/${encodeURIComponent(patient)}/references/${action}`, {
    method: "POST", headers: secHeaders() });
}

// --- Auditeur ---
async function readAudit() {
  await call("/audit/events", { headers: secHeaders() });
}

// --- Onglets ---
document.querySelectorAll(".tabs button").forEach((b) => {
  b.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => (t.style.display = "none"));
    document.getElementById(b.dataset.tab).style.display = "block";
  });
});
document.querySelectorAll(".tab").forEach((t, i) => (t.style.display = i === 0 ? "block" : "none"));

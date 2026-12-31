"""FastAPI application entrypoint for LabelCompliance."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse

from app.api.v1.admin import router as admin_router
from app.api.v1.auth import router as auth_router
from app.api.v1.documents import router as documents_router
from app.api.v1.inspections import router as inspections_router
from app.api.v1.profile import router as profile_router

app = FastAPI(title="Food Label Verifier", version="0.1.0")
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(inspections_router)
app.include_router(documents_router)
app.include_router(profile_router)

_ADMIN_HTML_PATH = Path(__file__).resolve().parent / "admin" / "dashboard.html"

_UI_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>LabelCompliance Demo</title>
  <style>
    :root { --bg:#0f172a; --card:#1e293b; --muted:#94a3b8; --text:#f8fafc; --border:#334155; --accent:#38bdf8; }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); }
    .wrap { max-width: 1140px; margin: 0 auto; padding: 22px; }
    header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 18px; border-bottom: 1px solid var(--border); padding-bottom: 12px; }
    h1 { margin: 0; font-size: 1.3rem; }
    .sub { color: var(--muted); font-size: 0.85rem; margin-top: 3px; }
    a { color: var(--accent); text-decoration: none; font-size: 0.88rem; }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 18px; }
    @media (max-width: 860px) { .grid { grid-template-columns: 1fr; } }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px; }
    .card h2 { margin: 0 0 10px; font-size: 1.02rem; }
    label { display: block; font-size: 0.8rem; color: var(--muted); margin: 9px 0 4px; }
    input[type="text"], input[type="number"], input[type="file"], select {
      width: 100%; padding: 7px 9px; border-radius: 6px; border: 1px solid var(--border);
      background: #0f172a; color: var(--text); font-size: 0.88rem;
    }
    .chips { display: flex; flex-wrap: wrap; gap: 6px 12px; background: #0f172a; border: 1px solid var(--border); border-radius: 6px; padding: 8px 10px; max-height: 110px; overflow-y: auto; }
    .chip { display: inline-flex; align-items: center; gap: 5px; font-size: 0.8rem; color: var(--text); margin: 0; cursor: pointer; }
    .chip input { width: auto; margin: 0; }
    .chk { display: flex; align-items: center; gap: 8px; margin-top: 9px; font-size: 0.82rem; color: var(--muted); cursor: pointer; }
    .chk input { width: auto; }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .btn-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; align-items: center; }
    button, .btn-link {
      background: var(--accent); color: #0f172a; border: none; padding: 8px 13px;
      border-radius: 6px; font-weight: 600; cursor: pointer; font-size: 0.86rem; display: inline-block;
    }
    button.secondary, .btn-link.secondary { background: #334155; color: var(--text); }
    button:disabled { opacity: 0.55; cursor: not-allowed; }
    .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 10px; }
    .stat { background: #0f172a; border: 1px solid var(--border); border-radius: 8px; padding: 8px; text-align: center; }
    .stat .num { font-size: 1.15rem; font-weight: 700; }
    .stat .lbl { font-size: 0.72rem; color: var(--muted); }
    .adv-box { background: #0f172a; border: 1px solid var(--border); border-radius: 8px; padding: 12px; margin-bottom: 14px; font-size: 0.86rem; }
    .src-box { background: #0f172a; border: 1px solid var(--border); border-radius: 8px; padding: 12px; margin-top: 14px; font-size: 0.82rem; }
    table { width: 100%; border-collapse: collapse; font-size: 0.83rem; margin-top: 8px; }
    th, td { text-align: left; padding: 7px 8px; border-bottom: 1px solid var(--border); vertical-align: top; }
    th { color: var(--muted); font-weight: 600; }
    .badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 0.72rem; font-weight: 700; }
    .COMPLIANT, .SUITABLE { background: #064e3b; color: #6ee7b7; }
    .NON_COMPLIANT, .AVOID { background: #7f1d1d; color: #fca5a5; }
    .NEEDS_REVIEW, .CAUTION, .VERIFY_MANUALLY { background: #78350f; color: #fcd34d; }
    .NOT_APPLICABLE, .NO_PROFILE { background: #334155; color: #cbd5e1; }
    .err { background: #7f1d1d; color: #fecaca; padding: 9px 11px; border-radius: 6px; margin-top: 10px; font-size: 0.84rem; }
    .ok-msg { color: #6ee7b7; font-size: 0.8rem; margin-left: 6px; }
    .cite-links { margin-top: 4px; font-size: 0.76rem; }
    .cite-links a { margin-right: 10px; }
  </style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>LabelCompliance — Quick Demo UI</h1>
      <div class="sub">Test Editable Health Profile &bull; Hybrid Advisory &bull; Dual Gov/Drive Citations &bull; PDF Report</div>
    </div>
    <div><a href="/docs" target="_blank">Swagger Docs &rarr;</a></div>
  </header>

  <div class="grid">
    <!-- Left Card: Inspection + Lookup -->
    <div class="card">
      <h2>1. Run Inspection or Load Saved Scan</h2>
      <form id="inspectForm">
        <label>Package Photos (front, back, nutrition, side...)</label>
        <input type="file" id="filesInput" accept="image/*" multiple required />

        <label>View Names (comma-separated)</label>
        <input type="text" id="viewsInput" value="front,side1,side2,side3" />

        <div class="row">
          <div>
            <label>Product Name (optional)</label>
            <input type="text" id="productName" placeholder="Auto-detect from label" />
          </div>
          <div>
            <label>Category</label>
            <select id="productCategory">
              <option value="packaged_food" selected>packaged_food</option>
              <option value="dairy">dairy</option>
              <option value="edible_oil">edible_oil</option>
              <option value="infant_food">infant_food</option>
            </select>
          </div>
        </div>

        <label class="chk">
          <input type="checkbox" id="useLlmAdvisory" checked />
          Enable Tier-2 Gemini nuance on Personal Advisory (falls back to Tier-1 rules automatically)
        </label>

        <div class="btn-row">
          <button type="submit" id="runBtn">Run Inspection</button>
        </div>
      </form>

      <hr style="border:0; border-top:1px solid var(--border); margin:14px 0;" />

      <label>Load Past Inspection by ID (Zero Vision API Calls)</label>
      <div class="row">
        <input type="number" id="lookupId" value="13" min="1" />
        <div class="btn-row" style="margin-top:0;">
          <button type="button" class="secondary" onclick="loadInspection(false)">Load</button>
          <button type="button" class="secondary" onclick="loadInspection(true)" title="Re-run personal advisory with current profile">Recompute Fit</button>
        </div>
      </div>
      <div id="formError" class="err" style="display:none;"></div>
    </div>

    <!-- Right Card: Editable User Health Profile + Corpus Stats -->
    <div class="card">
      <h2>2. Editable Health Profile (Personalization)</h2>
      <div class="row">
        <div>
          <label>User ID (sent as X-User-Id)</label>
          <input type="text" id="userIdInput" value="demo_user_1" />
        </div>
        <div>
          <label>Dietary Preference</label>
          <select id="dietSelect"><option value="any">any</option></select>
        </div>
      </div>

      <label>Common Allergens (scrollable)</label>
      <div id="allergenChips" class="chips"></div>

      <label>Health Conditions (scrollable)</label>
      <div id="conditionChips" class="chips"></div>

      <div class="row">
        <div>
          <label>Other Allergies (comma-separated)</label>
          <input type="text" id="otherAllergies" placeholder="e.g. sesame, mustard" />
        </div>
        <div>
          <label>Custom Avoid Ingredients</label>
          <input type="text" id="customAvoid" placeholder="e.g. palm oil, msg" />
        </div>
      </div>

      <label>Other Health Notes (free text for Tier-2 advisor)</label>
      <input type="text" id="otherHealthNotes" placeholder="e.g. PCOS, avoid high sugar" />

      <div class="btn-row">
        <button type="button" onclick="saveProfile()">Save / Update Profile</button>
        <button type="button" class="secondary" onclick="loadProfile()">Reload Saved</button>
        <button type="button" class="secondary" onclick="clearProfile()">Clear Profile</button>
        <span id="profileStatus" class="ok-msg"></span>
      </div>

      <div class="stats" id="covStats" style="margin-top:14px;">
        <div class="stat"><div class="num" id="sVerified">-</div><div class="lbl">Verified Clauses</div></div>
        <div class="stat"><div class="num" id="sCovered">-</div><div class="lbl">Covered</div></div>
        <div class="stat"><div class="num" id="sNonAct">-</div><div class="lbl">Non-Actionable</div></div>
        <div class="stat"><div class="num" id="sUncovered">-</div><div class="lbl">Uncovered</div></div>
      </div>
    </div>
  </div>

  <!-- Results Card -->
  <div class="card" id="resultCard" style="display:none;">
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
      <h2 id="resultHeader" style="margin:0;">Inspection Results</h2>
      <a id="pdfDownloadBtn" class="btn-link" href="#" target="_blank">Download PDF Report</a>
    </div>

    <div class="adv-box" id="advisoryBox" style="margin-top:12px;"></div>

    <table>
      <thead>
        <tr>
          <th>Status</th>
          <th>Rule Code</th>
          <th>Observed</th>
          <th>Expected / Rationale &amp; Citations</th>
        </tr>
      </thead>
      <tbody id="findingsBody"></tbody>
    </table>

    <div class="src-box" id="sourcesBox"></div>
  </div>
</div>

<script>
function esc(v) {
  if (v === null || v === undefined) return "";
  return String(v).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}

function userHeaders() {
  const uid = document.getElementById("userIdInput").value.trim();
  return uid ? { "X-User-Id": uid } : {};
}

document.getElementById("filesInput").addEventListener("change", (e) => {
  const files = Array.from(e.target.files || []);
  if (files.length) {
    document.getElementById("viewsInput").value = files.map(f => f.name.replace(/\.[^.]+$/, "")).join(",");
  }
});

async function initOptionsAndCoverage() {
  try {
    const optRes = await fetch("/api/v1/profile/options");
    if (optRes.ok) {
      const opts = await optRes.json();
      const dietSel = document.getElementById("dietSelect");
      dietSel.innerHTML = (opts.dietary_preferences || []).map(d =>
        `<option value="${esc(d.code)}">${esc(d.code)} — ${esc(d.label)}</option>`
      ).join("");

      document.getElementById("allergenChips").innerHTML = (opts.allergens || []).map(a =>
        `<label class="chip"><input type="checkbox" name="allergen" value="${esc(a.code)}" /> ${esc(a.label)}</label>`
      ).join("");

      document.getElementById("conditionChips").innerHTML = (opts.health_conditions || []).map(c =>
        `<label class="chip"><input type="checkbox" name="condition" value="${esc(c.code)}" /> ${esc(c.label)}</label>`
      ).join("");
      await loadProfile();
    }
  } catch (_) {}

  try {
    const covRes = await fetch("/api/v1/coverage");
    if (covRes.ok) {
      const c = await covRes.json();
      document.getElementById("sVerified").textContent = c.verified_clauses;
      document.getElementById("sCovered").textContent = c.covered;
      document.getElementById("sNonAct").textContent = c.non_actionable;
      document.getElementById("sUncovered").textContent = c.uncovered;
    }
  } catch (_) {}
}

async function loadProfile() {
  const st = document.getElementById("profileStatus");
  const res = await fetch("/api/v1/profile", { headers: userHeaders() });
  if (!res.ok) return;
  const p = await res.json();
  document.getElementById("dietSelect").value = p.dietary_preference || "any";
  const aSet = new Set(p.allergens || []);
  document.querySelectorAll('input[name="allergen"]').forEach(el => { el.checked = aSet.has(el.value); });
  const cSet = new Set(p.health_conditions || []);
  document.querySelectorAll('input[name="condition"]').forEach(el => { el.checked = cSet.has(el.value); });
  document.getElementById("customAvoid").value = (p.custom_avoid_list || []).join(", ");
  document.getElementById("otherAllergies").value = p.other_allergies || "";
  document.getElementById("otherHealthNotes").value = p.other_health_notes || "";
  st.textContent = p.profile_completed ? "Profile loaded" : "New profile (not saved yet)";
}

async function saveProfile() {
  const st = document.getElementById("profileStatus");
  const allergens = Array.from(document.querySelectorAll('input[name="allergen"]:checked')).map(el => el.value);
  const health_conditions = Array.from(document.querySelectorAll('input[name="condition"]:checked')).map(el => el.value);
  const custom_avoid_list = document.getElementById("customAvoid").value.split(",").map(s => s.trim()).filter(Boolean);
  const body = {
    dietary_preference: document.getElementById("dietSelect").value,
    allergens,
    health_conditions,
    custom_avoid_list,
    other_allergies: document.getElementById("otherAllergies").value.trim() || null,
    other_health_notes: document.getElementById("otherHealthNotes").value.trim() || null,
    consent_accepted: true,
  };
  const res = await fetch("/api/v1/profile", {
    method: "PUT",
    headers: { "Content-Type": "application/json", ...userHeaders() },
    body: JSON.stringify(body),
  });
  st.textContent = res.ok ? "Saved! Click 'Recompute Fit' on any loaded scan." : "Error saving profile";
}

async function clearProfile() {
  const st = document.getElementById("profileStatus");
  const res = await fetch("/api/v1/profile", { method: "DELETE", headers: userHeaders() });
  if (res.ok) {
    await loadProfile();
    st.textContent = "Profile cleared";
  }
}

function renderInspection(data) {
  document.getElementById("resultCard").style.display = "block";
  document.getElementById("resultHeader").innerHTML =
    `Inspection #${esc(data.inspection_id)} &mdash; ${esc(data.product_name || "Unnamed Product")} ` +
    `<span class="badge ${esc(data.overall_status)}">${esc(data.overall_status)}</span>`;

  const useLlm = document.getElementById("useLlmAdvisory").checked ? "true" : "false";
  document.getElementById("pdfDownloadBtn").href =
    `/api/v1/inspections/${encodeURIComponent(data.inspection_id)}/report.pdf?recompute_advisory=true&use_llm_advisory=${useLlm}`;

  const adv = data.personal_advisory || {};
  const fit = adv.overall_fit || "NO_PROFILE";
  const alertsHtml = (adv.alerts || []).map(a =>
    `<li><strong>[${esc(a.type)}]</strong> ${esc(a.message)} <em>(${esc(a.source || "tier1")})</em></li>`
  ).join("");
  document.getElementById("advisoryBox").innerHTML =
    `<div><strong>Personal Advisory Fit:</strong> <span class="badge ${esc(fit)}">${esc(fit)}</span> ` +
    `<span style="color:#94a3b8;">(mode: ${esc(adv.advisor_mode || "none")})</span></div>` +
    `<div style="margin-top:6px;">${esc(adv.summary || "")}</div>` +
    (alertsHtml ? `<ul style="margin:6px 0 6px 18px; padding:0;">${alertsHtml}</ul>` : "") +
    `<div style="color:#94a3b8; font-size:0.76rem; margin-top:6px;">${esc(adv.disclaimer || "")}</div>`;

  document.getElementById("findingsBody").innerHTML = (data.findings || []).map(f => {
    const cit = f.citation;
    let citHtml = "";
    if (cit) {
      const label = `${esc(cit.document_title)} &bull; Sec. ${esc(cit.cite || "-")}` + (cit.page_start ? ` (p. ${esc(cit.page_start)})` : "");
      citHtml = `<div class="cite-links"><strong>${label}:</strong> ` +
        `<a href="${esc(cit.smart_open_url)}" target="_blank">Open Page (Auto-Failover)</a>` +
        (cit.official_url ? `<a href="${esc(cit.official_url)}" target="_blank">Official Govt</a>` : "") +
        (cit.mirror_url ? `<a href="${esc(cit.mirror_url)}" target="_blank">Drive Copy</a>` : "") +
        `</div>`;
    }
    return `<tr>
      <td><span class="badge ${esc(f.status)}">${esc(f.status)}</span></td>
      <td><code>${esc(f.rule_code || "RULE")}</code></td>
      <td>${esc(f.observed_value ?? "None")}</td>
      <td><strong>${esc(f.expected_rule)}</strong><br/><span style="color:#94a3b8;">${esc(f.rationale)}</span>${citHtml}</td>
    </tr>`;
  }).join("");

  const srcs = data.legal_sources || [];
  document.getElementById("sourcesBox").innerHTML = `<strong>Legal Sources &amp; Verification Links</strong>` +
    (srcs.length ? "<ul>" + srcs.map(s =>
      `<li><strong>${esc(s.title)}</strong> — ` +
      (s.official_url ? `<a href="${esc(s.official_url)}" target="_blank">Official PDF</a> &bull; ` : "") +
      (s.mirror_url ? `<a href="${esc(s.mirror_url)}" target="_blank">Google Drive Backup</a> &bull; ` : "") +
      `<a href="${esc(s.smart_open_url)}" target="_blank">Smart Open</a></li>`
    ).join("") + "</ul>" : "<div>No linked documents.</div>");
}

async function loadInspection(recompute) {
  const id = document.getElementById("lookupId").value;
  if (!id) return;
  const errBox = document.getElementById("formError");
  errBox.style.display = "none";
  const useLlm = document.getElementById("useLlmAdvisory").checked ? "true" : "false";
  const url = `/api/v1/inspections/${encodeURIComponent(id)}?recompute_advisory=${recompute ? "true" : "false"}&use_llm_advisory=${useLlm}`;
  const res = await fetch(url, { headers: userHeaders() });
  if (!res.ok) {
    errBox.textContent = `Inspection #${id} not found.`;
    errBox.style.display = "block";
    return;
  }
  renderInspection(await res.json());
}

document.getElementById("inspectForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("runBtn");
  const errBox = document.getElementById("formError");
  errBox.style.display = "none";
  const files = document.getElementById("filesInput").files;
  if (!files || !files.length) return;

  const fd = new FormData();
  for (const f of files) fd.append("files", f);
  fd.append("views", document.getElementById("viewsInput").value);
  const pName = document.getElementById("productName").value.trim();
  if (pName) fd.append("product_name", pName);
  fd.append("product_category", document.getElementById("productCategory").value);
  fd.append("use_llm_advisory", document.getElementById("useLlmAdvisory").checked ? "true" : "false");

  btn.disabled = true;
  btn.textContent = "Running Inspection...";
  try {
    const res = await fetch("/api/v1/inspections", { method: "POST", headers: userHeaders(), body: fd });
    const body = await res.json();
    if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail));
    document.getElementById("lookupId").value = body.inspection_id;
    renderInspection(body);
  } catch (err) {
    errBox.textContent = err.message;
    errBox.style.display = "block";
  } finally {
    btn.disabled = false;
    btn.textContent = "Run Inspection";
  }
});

initOptionsAndCoverage();
</script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index() -> str:
    """Serve local demonstration UI for inspections, editable health profile, citations, and PDF report."""
    return _UI_HTML


@app.get("/admin", response_class=HTMLResponse, include_in_schema=False)
async def admin_console() -> FileResponse:
    """Serve the structured LabelCompliance Web Admin Console."""
    return FileResponse(_ADMIN_HTML_PATH, media_type="text/html")


@app.get("/health")
async def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok"}
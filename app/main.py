"""FastAPI application entrypoint for LabelCompliance."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app.api.v1.inspections import router as inspections_router

app = FastAPI(title="Food Label Verifier", version="0.1.0")
app.include_router(inspections_router)

_UI_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Food Label Verifier</title>
  <style>
    :root { --bg:#0f172a; --card:#1e293b; --muted:#94a3b8; --text:#f8fafc; --border:#334155; --accent:#38bdf8; }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); }
    .wrap { max-width: 1100px; margin: 0 auto; padding: 24px; }
    header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; border-bottom: 1px solid var(--border); padding-bottom: 14px; }
    h1 { margin: 0; font-size: 1.35rem; }
    .sub { color: var(--muted); font-size: 0.88rem; margin-top: 4px; }
    a { color: var(--accent); text-decoration: none; font-size: 0.9rem; }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-bottom: 20px; }
    @media (max-width: 820px) { .grid { grid-template-columns: 1fr; } }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 18px; }
    .card h2 { margin: 0 0 12px; font-size: 1.05rem; }
    label { display: block; font-size: 0.82rem; color: var(--muted); margin: 10px 0 4px; }
    input[type="text"], input[type="number"], input[type="file"], select { width: 100%; padding: 8px 10px; border-radius: 6px; border: 1px solid var(--border); background: #0f172a; color: var(--text); font-size: 0.9rem; }
    .chk { display: flex; align-items: center; gap: 8px; margin-top: 10px; font-size: 0.84rem; color: var(--muted); cursor: pointer; }
    .chk input { width: auto; }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    button { margin-top: 14px; background: var(--accent); color: #0f172a; border: none; padding: 9px 14px; border-radius: 6px; font-weight: 600; cursor: pointer; font-size: 0.9rem; }
    button.secondary { background: #334155; color: var(--text); margin-left: 8px; }
    button:disabled { opacity: 0.55; cursor: not-allowed; }
    .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 12px; }
    .stat { background: #0f172a; border: 1px solid var(--border); border-radius: 8px; padding: 10px; text-align: center; }
    .stat .num { font-size: 1.25rem; font-weight: 700; }
    .stat .lbl { font-size: 0.75rem; color: var(--muted); }
    table { width: 100%; border-collapse: collapse; font-size: 0.85rem; margin-top: 10px; }
    th, td { text-align: left; padding: 8px; border-bottom: 1px solid var(--border); vertical-align: top; }
    th { color: var(--muted); font-weight: 600; }
    .badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 0.74rem; font-weight: 700; }
    .COMPLIANT { background: #064e3b; color: #6ee7b7; }
    .NON_COMPLIANT { background: #7f1d1d; color: #fca5a5; }
    .NEEDS_REVIEW { background: #78350f; color: #fcd34d; }
    .NOT_APPLICABLE { background: #334155; color: #cbd5e1; }
    .err { background: #7f1d1d; color: #fecaca; padding: 10px; border-radius: 6px; margin-top: 10px; font-size: 0.85rem; }
    .cite-box { margin-top: 6px; padding: 6px 8px; background: #0f172a; border-left: 3px solid var(--accent); font-size: 0.78rem; color: #cbd5e1; }
  </style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Food Label Verifier</h1>
      <div class="sub">Citation-Grounded Compliance Verification &bull; FSSAI &amp; Legal Metrology</div>
    </div>
    <div><a href="/docs" target="_blank">API Docs &rarr;</a></div>
  </header>

  <div class="grid">
    <div class="card">
      <h2>1. Run Multi-View Label Inspection</h2>
      <form id="inspectForm">
        <label>Package Photos (front, side1, side2, side3...)</label>
        <input type="file" id="filesInput" accept="image/*" multiple required />

        <label>View Names (comma-separated, auto-filled from filenames)</label>
        <input type="text" id="viewsInput" value="front,side1,side2,side3" />

        <div class="row">
          <div>
            <label>Product Name (optional)</label>
            <input type="text" id="productName" placeholder="Auto-detect from label" />
          </div>
          <div>
            <label>Product Category</label>
            <select id="productCategory">
              <option value="packaged_food" selected>packaged_food</option>
              <option value="dairy">dairy</option>
              <option value="edible_oil">edible_oil</option>
              <option value="infant_food">infant_food</option>
            </select>
          </div>
        </div>

        <div class="row">
          <div>
            <label>Single-Ingredient Food?</label>
            <select id="singleIngredient">
              <option value="">Auto-detect</option>
              <option value="true">Yes (e.g., plain milk)</option>
              <option value="false">No (multi-ingredient)</option>
            </select>
          </div>
          <div>
            <label>PDP Area in cm&sup2; (optional)</label>
            <input type="number" step="0.1" id="pdpArea" placeholder="e.g. 120" />
          </div>
        </div>

        <label class="chk">
          <input type="checkbox" id="bypassGate" />
          Bypass image quality gate (allow borderline blur/glare photos)
        </label>

        <button type="submit" id="runBtn">Run Inspection</button>
      </form>
      <div id="formError" class="err" style="display:none;"></div>
    </div>

    <div class="card">
      <h2>2. Corpus Coverage &amp; Stored Inspections</h2>
      <div class="stats" id="covStats">
        <div class="stat"><div class="num" id="sVerified">-</div><div class="lbl">Verified Clauses</div></div>
        <div class="stat"><div class="num" id="sCovered">-</div><div class="lbl">Covered</div></div>
        <div class="stat"><div class="num" id="sNonAct">-</div><div class="lbl">Non-Actionable</div></div>
        <div class="stat"><div class="num" id="sUncovered">-</div><div class="lbl">Uncovered</div></div>
      </div>
      <div id="docBreakdown" style="font-size:0.8rem; color:var(--muted); margin-bottom:14px;"></div>

      <label>Load Past Inspection by ID (Zero API Calls)</label>
      <div class="row">
        <input type="number" id="lookupId" value="6" min="1" />
        <button type="button" class="secondary" style="margin-top:0;" onclick="loadInspection()">Load Inspection</button>
      </div>
    </div>
  </div>

  <div class="card" id="resultCard" style="display:none;">
    <h2 id="resultHeader">Inspection Results</h2>
    <table>
      <thead>
        <tr>
          <th>Status</th>
          <th>Rule Code</th>
          <th>Observed</th>
          <th>Expected / Rationale &amp; Related Clauses</th>
        </tr>
      </thead>
      <tbody id="findingsBody"></tbody>
    </table>
  </div>
</div>

<script>
function esc(v) {
  if (v === null || v === undefined) return "";
  return String(v).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}

document.getElementById("filesInput").addEventListener("change", (e) => {
  const files = Array.from(e.target.files || []);
  if (!files.length) return;
  const names = files.map(f => f.name.replace(/\.[^.]+$/, ""));
  document.getElementById("viewsInput").value = names.join(",");
});

async function loadCoverage() {
  try {
    const res = await fetch("/api/v1/coverage");
    if (!res.ok) return;
    const data = await res.json();
    document.getElementById("sVerified").textContent = data.verified_clauses;
    document.getElementById("sCovered").textContent = data.covered;
    document.getElementById("sNonAct").textContent = data.non_actionable;
    document.getElementById("sUncovered").textContent = data.uncovered;
    const docs = (data.documents || []).map(d =>
      `${esc(d.title)}: ${d.covered}/${d.verified} covered`
    ).join(" &bull; ");
    document.getElementById("docBreakdown").innerHTML = docs;
  } catch (_) {}
}

function renderInspection(data) {
  const card = document.getElementById("resultCard");
  card.style.display = "block";
  document.getElementById("resultHeader").innerHTML =
    `Inspection #${esc(data.inspection_id)} &mdash; ${esc(data.product_name || "Unnamed Product")} ` +
    `<span class="badge ${esc(data.overall_status)}">${esc(data.overall_status)}</span>`;

  const tbody = document.getElementById("findingsBody");
  tbody.innerHTML = (data.findings || []).map(f => {
    const rel = (f.evidence && Array.isArray(f.evidence.related_clauses)) ? f.evidence.related_clauses : [];
    const relHtml = rel.length ? `<div class="cite-box"><strong>Related Clauses (pgvector):</strong><br/>` +
      rel.map(r => `[${esc(r.doc_title)} &sect; ${esc(r.cite)}] ${esc(r.excerpt)}...`).join("<br/>") +
      `</div>` : "";
    return `<tr>
      <td><span class="badge ${esc(f.status)}">${esc(f.status)}</span></td>
      <td><code>${esc(f.rule_code || "RULE")}</code></td>
      <td>${esc(f.observed_value ?? "None")}</td>
      <td><strong>${esc(f.expected_rule)}</strong><br/><span style="color:#94a3b8;">${esc(f.rationale)}</span>${relHtml}</td>
    </tr>`;
  }).join("");
}

async function loadInspection() {
  const id = document.getElementById("lookupId").value;
  if (!id) return;
  const errBox = document.getElementById("formError");
  errBox.style.display = "none";
  const res = await fetch(`/api/v1/inspections/${encodeURIComponent(id)}`);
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
  const single = document.getElementById("singleIngredient").value;
  if (single) fd.append("is_single_ingredient", single);
  const pdp = document.getElementById("pdpArea").value;
  if (pdp) fd.append("pdp_area_cm2", pdp);
  fd.append("bypass_quality_gate", document.getElementById("bypassGate").checked ? "true" : "false");

  btn.disabled = true;
  btn.textContent = "Running Multi-View Extraction & Evaluation...";
  try {
    const res = await fetch("/api/v1/inspections", { method: "POST", body: fd });
    const body = await res.json();
    if (!res.ok) {
      const msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      throw new Error(msg || "Inspection failed");
    }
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

loadCoverage();
</script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index() -> str:
    """Serve local-first web UI for multi-view inspection and coverage lookup."""
    return _UI_HTML


@app.get("/health")
async def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok"}
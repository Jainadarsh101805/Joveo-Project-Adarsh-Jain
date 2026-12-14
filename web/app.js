/* Talent Market Scout — SSE Client, Visual LangGraph, SVG Charts, Proof Vault & Offer Slider */

const state = {
  threadId: null,
  isRunning: false,
  stats: null,
  brief: null,
  selectedChoices: new Set(),
  planDraft: null,
};

const els = {
  appLayout: document.getElementById("app-layout"),
  sidebarCollapse: document.getElementById("sidebar-collapse"),
  mobileMenuBtn: document.getElementById("mobile-menu-btn"),
  sidebarProofBtn: document.getElementById("sidebar-proof-btn"),
  sidebarProofCount: document.getElementById("sidebar-proof-count"),
  themeToggle: document.getElementById("theme-toggle"),
  themeToggleLabel: document.getElementById("theme-toggle-label"),
  pageScout: document.getElementById("page-scout"),
  pageBenchmarks: document.getElementById("page-benchmarks"),
  pageBangalore: document.getElementById("page-bangalore"),
  pageTexas: document.getElementById("page-texas"),
  bangaloreMount: document.getElementById("bangalore-mount"),
  texasMount: document.getElementById("texas-mount"),
  topbarContextPill: document.getElementById("topbar-context-pill"),
  statusDot: document.getElementById("status-dot"),
  requestForm: document.getElementById("request-form"),
  roleInput: document.getElementById("input-role"),
  locationInput: document.getElementById("input-location"),
  seniorityInput: document.getElementById("input-seniority"),
  modeInput: document.getElementById("input-mode"),
  currencyInput: document.getElementById("input-currency"),
  autoApproveInput: document.getElementById("input-auto-approve"),
  runStatusPill: document.getElementById("run-status-pill"),
  logStrip: document.getElementById("log-strip"),
  clarifyScreen: document.getElementById("screen-clarify"),
  clarifyQuestions: document.getElementById("clarify-questions"),
  clarifyForm: document.getElementById("clarify-form"),
  clarifyInput: document.getElementById("clarify-input"),
  planScreen: document.getElementById("screen-plan-approval"),
  planTitleChips: document.getElementById("plan-title-chips"),
  planNewTitle: document.getElementById("plan-new-title"),
  planAddTitle: document.getElementById("plan-add-title"),
  planDays: document.getElementById("plan-days"),
  planTarget: document.getElementById("plan-target"),
  planApproveBtn: document.getElementById("plan-approve-btn"),
  errorScreen: document.getElementById("screen-error"),
  errorMessage: document.getElementById("error-message"),
  briefScreen: document.getElementById("screen-brief"),
  briefTitle: document.getElementById("brief-title"),
  outlookBadge: document.getElementById("outlook-badge"),
  outlookReason: document.getElementById("outlook-reason"),
  briefSummary: document.getElementById("brief-summary"),
  kpiGrid: document.getElementById("kpi-grid"),
  payConfidencePill: document.getElementById("pay-confidence-pill"),
  payContent: document.getElementById("pay-content"),
  offerSliderWrap: document.getElementById("offer-slider-wrap"),
  offerSlider: document.getElementById("offer-slider"),
  offerSliderValue: document.getElementById("offer-slider-value"),
  offerPercentileResult: document.getElementById("offer-percentile-result"),
  donutCharts: document.getElementById("donut-charts"),
  skillsCoveragePill: document.getElementById("skills-coverage-pill"),
  skillsBars: document.getElementById("skills-bars"),
  employersBars: document.getElementById("employers-bars"),
  insightsList: document.getElementById("insights-list"),
  recommendationsBox: document.getElementById("recommendations-box"),
  runNotesList: document.getElementById("run-notes-list"),
  tableFilter: document.getElementById("table-filter"),
  tableBody: document.getElementById("postings-table-body"),
  exportMd: document.getElementById("export-md"),
  exportJson: document.getElementById("export-json"),
  evidenceRing: document.getElementById("evidence-ring"),
  evidencePreview: document.getElementById("evidence-preview"),
  proofLauncher: document.getElementById("proof-launcher"),
  proofLauncherCount: document.getElementById("proof-launcher-count"),
  copilotLauncher: document.getElementById("copilot-launcher"),
  copilotDrawer: document.getElementById("copilot-drawer"),
  copilotClose: document.getElementById("copilot-close"),
  copilotMessages: document.getElementById("copilot-messages"),
  copilotForm: document.getElementById("copilot-form"),
  copilotInput: document.getElementById("copilot-input"),
  copilotMic: document.getElementById("copilot-mic"),
  evidenceDrawer: document.getElementById("evidence-drawer"),
  drawerTitle: document.getElementById("drawer-title"),
  drawerBody: document.getElementById("drawer-body"),
  drawerClose: document.getElementById("drawer-close"),
};

const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const coarsePointer = window.matchMedia("(pointer: coarse)").matches;
const effectsEnabled = !reducedMotion && !coarsePointer;

// Sidebar & Page Switching
function switchPage(pageName) {
  const pages = {
    scout: els.pageScout,
    benchmarks: els.pageBenchmarks,
    bangalore: els.pageBangalore,
    texas: els.pageTexas,
  };
  Object.entries(pages).forEach(([key, el]) => {
    if (el) el.hidden = key !== pageName;
  });
  document.querySelectorAll(".side-nav-btn[data-page], .navbar-links [data-page-jump]").forEach((btn) => {
    const target = btn.dataset.page || btn.dataset.pageJump;
    btn.classList.toggle("active", target === pageName);
  });
  if (els.topbarContextPill) {
    const labels = {
      scout: "VIEW: SCOUT WORKSPACE",
      benchmarks: "VIEW: BENCHMARKS & GRAPHS",
      bangalore: "VIEW: BANGALORE (IN) · DATA ANALYST · INR",
      texas: "VIEW: AUSTIN, TX (US) · SOFTWARE ENGINEER · USD",
    };
    els.topbarContextPill.textContent = labels[pageName] || "VIEW: SCOUT";
  }
  els.appLayout.classList.remove("mobile-open");

  if (pageName === "bangalore") loadMarketPage("data_analyst_bangalore", els.bangaloreMount);
  if (pageName === "texas") loadMarketPage("engineer_texas", els.texasMount);
}

document.querySelectorAll(".side-nav-btn[data-page], [data-page-jump]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const target = btn.dataset.page || btn.dataset.pageJump;
    if (target) switchPage(target);
  });
});

if (els.sidebarCollapse) {
  els.sidebarCollapse.addEventListener("click", () => {
    els.appLayout.classList.toggle("sidebar-collapsed");
  });
}

if (els.mobileMenuBtn) {
  els.mobileMenuBtn.addEventListener("click", () => {
    els.appLayout.classList.toggle("mobile-open");
  });
}

if (els.sidebarProofBtn) {
  els.sidebarProofBtn.addEventListener("click", () => {
    els.proofLauncher.click();
  });
}

// Theme Toggle
els.themeToggle.addEventListener("click", () => {
  const html = document.documentElement;
  const next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
  html.setAttribute("data-theme", next);
  if (els.themeToggleLabel) {
    els.themeToggleLabel.textContent = next === "dark" ? "Light Export Theme" : "Dark Obsidian Theme";
  }
});

// Preset Pills
document.querySelectorAll(".preset-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    els.roleInput.value = btn.dataset.role || "";
    els.locationInput.value = btn.dataset.location || "";
  });
});

// Sample Buttons in Navbar (Instant Showcase)
async function loadSampleIntoDashboard(sampleName, scrollToBrief = false) {
  try {
    const res = await fetch(`/api/samples/${sampleName}`);
    if (!res.ok) throw new Error("Could not load sample.");
    const data = await res.json();
    state.threadId = null;
    state.brief = data.brief;
    state.stats = data.stats || {};
    els.clarifyScreen.hidden = true;
    els.planScreen.hidden = true;
    els.errorScreen.hidden = true;
    setRunning(false, `SAMPLE · ${sampleName.toUpperCase()}`);
    switchPage("scout");
    renderBrief();
    if (scrollToBrief) {
      els.briefScreen.scrollIntoView({ behavior: "smooth" });
    }
  } catch (err) {
    els.errorScreen.hidden = false;
    els.errorMessage.textContent = err.message;
  }
}

document.querySelectorAll(".nav-sample-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    if (btn.dataset.sample) loadSampleIntoDashboard(btn.dataset.sample, true);
  });
});

// Flight Recorder Helpers (updates both SVG graph and node pills)
function resetRecorder() {
  els.clarifyScreen.hidden = true;
  els.planScreen.hidden = true;
  els.errorScreen.hidden = true;
  els.briefScreen.hidden = true;
  els.evidenceDrawer.hidden = true;
  els.logStrip.hidden = false;
  els.logStrip.innerHTML = "";
  document.querySelectorAll(".graph-node, .lg-node").forEach((el) => {
    el.classList.remove("active", "done");
  });
}

function markNode(nodeName, logLines = []) {
  document.querySelectorAll(".graph-node.active, .lg-node.active").forEach((el) => {
    el.classList.remove("active");
    el.classList.add("done");
  });
  document.querySelectorAll(`[data-node="${nodeName}"]`).forEach((el) => {
    el.classList.add("active");
  });

  logLines.forEach((line) => {
    const div = document.createElement("div");
    div.textContent = `> ${line}`;
    els.logStrip.appendChild(div);
  });
  els.logStrip.scrollTop = els.logStrip.scrollHeight;
}

function setRunning(running, label) {
  state.isRunning = running;
  els.statusDot.classList.toggle("running", running);
  els.runStatusPill.textContent = label;
}

// SSE Stream Reader
async function streamSSE(url, payload) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok || !res.body) throw new Error(`Server error (${res.status})`);

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() || "";

    for (const part of parts) {
      let eventName = "message";
      let dataStr = "";
      for (const line of part.split("\n")) {
        if (line.startsWith("event: ")) eventName = line.slice(7).trim();
        else if (line.startsWith("data: ")) dataStr += line.slice(6);
      }
      if (dataStr) handleSSEEvent(eventName, JSON.parse(dataStr));
    }
  }
}

function handleSSEEvent(event, data) {
  if (event === "started") {
    state.threadId = data.thread_id;
    setRunning(true, "RUNNING");
  } else if (event === "node") {
    markNode(data.node, data.run_log || []);
  } else if (event === "interrupt") {
    state.threadId = data.thread_id;
    const payload = data.payload || {};
    if (payload.type === "approve_plan") {
      setRunning(false, "PAUSED · PLAN");
      markNode("approve_plan", ["Paused for search plan approval"]);
      renderPlanApproval(payload.search_plan || {});
    } else {
      setRunning(false, "PAUSED · CLARIFY");
      markNode("ask_user", ["Paused for human clarification"]);
      renderClarify(payload);
    }
  } else if (event === "complete") {
    state.threadId = data.thread_id;
    state.stats = data.stats || {};
    state.brief = data.brief || {};
    document.querySelectorAll(".graph-node.active, .lg-node.active").forEach((el) => {
      el.classList.remove("active");
      el.classList.add("done");
    });
    setRunning(false, "COMPLETE");
    renderBrief();
  } else if (event === "error") {
    setRunning(false, "ERROR");
    els.errorScreen.hidden = false;
    els.errorMessage.textContent = data.message || "Unexpected error";
  }
}

els.requestForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  resetRecorder();
  setRunning(true, "CONNECTING");
  try {
    await streamSSE("/api/runs", {
      role: els.roleInput.value.trim(),
      location: els.locationInput.value.trim(),
      seniority: els.seniorityInput.value || null,
      work_mode: els.modeInput.value || null,
      currency: els.currencyInput.value || null,
      auto_approve_plan: els.autoApproveInput ? els.autoApproveInput.checked : false,
    });
  } catch (err) {
    setRunning(false, "ERROR");
    els.errorScreen.hidden = false;
    els.errorMessage.textContent = err.message;
  }
});

// Clarify Screen
function renderClarify(payload) {
  els.clarifyScreen.hidden = false;
  els.clarifyQuestions.innerHTML = "";
  state.selectedChoices.clear();
  els.clarifyInput.value = "";

  (payload.questions || []).forEach((q) => {
    const card = document.createElement("div");
    card.className = "clarify-q-card";
    const p = document.createElement("p");
    p.className = "clarify-q-text";
    p.textContent = q.question;
    card.appendChild(p);

    const chips = document.createElement("div");
    chips.className = "clarify-chips";
    (q.choices || []).forEach((choice) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip";
      btn.textContent = choice;
      btn.addEventListener("click", () => {
        if (state.selectedChoices.has(choice)) {
          state.selectedChoices.delete(choice);
          btn.classList.remove("selected");
        } else {
          state.selectedChoices.add(choice);
          btn.classList.add("selected");
        }
        els.clarifyInput.value = Array.from(state.selectedChoices).join(", ");
      });
      chips.appendChild(btn);
    });
    card.appendChild(chips);
    els.clarifyQuestions.appendChild(card);
  });
}

els.clarifyForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.threadId) return;
  const answer = els.clarifyInput.value.trim();
  if (!answer) return;
  els.clarifyScreen.hidden = true;
  setRunning(true, "RESUMING");
  try {
    await streamSSE(`/api/runs/${state.threadId}/resume`, { answer });
  } catch (err) {
    setRunning(false, "ERROR");
    els.errorScreen.hidden = false;
    els.errorMessage.textContent = err.message;
  }
});

// Plan Approval Screen
function renderPlanTitleChips() {
  els.planTitleChips.innerHTML = "";
  (state.planDraft.titles || []).forEach((title, idx) => {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "chip selected";
    chip.textContent = `${title} ×`;
    chip.addEventListener("click", () => {
      if (state.planDraft.titles.length <= 1) return;
      state.planDraft.titles.splice(idx, 1);
      renderPlanTitleChips();
    });
    els.planTitleChips.appendChild(chip);
  });
}

function renderPlanApproval(plan) {
  state.planDraft = {
    titles: [...(plan.titles || [])],
    location: plan.location || "",
    days: plan.days || 30,
    target_count: plan.target_count || 50,
  };
  els.planDays.value = String(state.planDraft.days);
  els.planTarget.value = String(state.planDraft.target_count);
  els.planNewTitle.value = "";
  renderPlanTitleChips();
  els.planScreen.hidden = false;
}

els.planAddTitle.addEventListener("click", () => {
  const val = els.planNewTitle.value.trim();
  if (!val || !state.planDraft) return;
  if (!state.planDraft.titles.includes(val)) {
    state.planDraft.titles.push(val);
    renderPlanTitleChips();
  }
  els.planNewTitle.value = "";
});

els.planApproveBtn.addEventListener("click", async () => {
  if (!state.threadId || !state.planDraft) return;
  state.planDraft.days = Number(els.planDays.value) || 30;
  state.planDraft.target_count = Number(els.planTarget.value) || 50;
  els.planScreen.hidden = true;
  setRunning(true, "FETCHING");
  try {
    await streamSSE(`/api/runs/${state.threadId}/resume`, { answer: state.planDraft });
  } catch (err) {
    setRunning(false, "ERROR");
    els.errorScreen.hidden = false;
    els.errorMessage.textContent = err.message;
  }
});

// Evidence Lens & Popup Proof Vault
function getPostingsByIds(ids) {
  const lookup = (state.stats && state.stats.posting_lookup) || {};
  return (ids || []).map((id) => lookup[id]).filter(Boolean);
}

function attachEvidenceTrigger(el, title, postingIds) {
  const showPreview = (x, y) => {
    const posts = getPostingsByIds(postingIds).slice(0, 3);
    if (!posts.length) return;
    els.evidencePreview.innerHTML = `
      <div class="eyebrow">PROOF PREVIEW (${postingIds.length} POSTINGS)</div>
      ${posts.map((p) => `<div><strong>${escapeHtml(p.title)}</strong> · ${escapeHtml(p.company)}</div>`).join("")}
    `;
    els.evidencePreview.style.left = `${Math.min(x + 18, window.innerWidth - 360)}px`;
    els.evidencePreview.style.top = `${Math.min(y + 18, window.innerHeight - 160)}px`;
    els.evidencePreview.hidden = false;
  };

  el.addEventListener("mouseenter", (e) => {
    if (effectsEnabled) els.evidenceRing.classList.add("visible");
    showPreview(e.clientX, e.clientY);
  });
  el.addEventListener("mousemove", (e) => {
    if (!els.evidencePreview.hidden) {
      els.evidencePreview.style.left = `${Math.min(e.clientX + 18, window.innerWidth - 360)}px`;
      els.evidencePreview.style.top = `${Math.min(e.clientY + 18, window.innerHeight - 160)}px`;
    }
  });
  el.addEventListener("mouseleave", () => {
    els.evidenceRing.classList.remove("visible");
    els.evidencePreview.hidden = true;
  });
  el.addEventListener("focus", () => {
    const rect = el.getBoundingClientRect();
    showPreview(rect.left, rect.bottom);
  });
  el.addEventListener("blur", () => { els.evidencePreview.hidden = true; });
  el.addEventListener("click", () => openProofDrawer(title, postingIds));
}

function openProofDrawer(title, postingIds) {
  const posts = getPostingsByIds(postingIds);
  els.drawerTitle.textContent = `${title} (${posts.length} postings)`;
  els.drawerBody.innerHTML = posts.length
    ? posts.map((p) => `
      <article class="posting-card">
        <strong>${escapeHtml(p.title)}</strong>
        <div class="muted">${escapeHtml(p.company)} · ${escapeHtml(p.location)}</div>
        <p>${escapeHtml(p.description || "")}</p>
        ${p.redirect_url ? `<a href="${escapeHtml(p.redirect_url)}" target="_blank" rel="noopener">Open on Adzuna ↗</a>` : ""}
      </article>`).join("")
    : `<p class="muted">Individual posting snippets are available on live runs (sample summaries store aggregate IDs).</p>`;
  els.evidenceDrawer.hidden = false;
}

els.drawerClose.addEventListener("click", () => {
  els.evidenceDrawer.hidden = true;
});

els.proofLauncher.addEventListener("click", async () => {
  if (!els.evidenceDrawer.hidden) {
    els.evidenceDrawer.hidden = true;
    return;
  }
  if (!state.stats || !state.stats.posting_lookup || !Object.keys(state.stats.posting_lookup).length) {
    await hydrateDefaultProofVault();
  }
  const allIds = (state.stats && state.stats.all_posting_ids) || Object.keys((state.stats && state.stats.posting_lookup) || {});
  openProofDrawer("Analysed Adzuna Postings", allIds);
});

async function hydrateDefaultProofVault() {
  try {
    const res = await fetch("/api/proof-vault");
    if (!res.ok) return;
    const data = await res.json();
    state.stats = state.stats || {};
    state.stats.all_posting_ids = data.all_posting_ids || [];
    state.stats.posting_lookup = data.posting_lookup || {};
    const cnt = String(data.count || 0);
    els.proofLauncherCount.textContent = cnt;
    if (els.sidebarProofCount) els.sidebarProofCount.textContent = cnt;
  } catch {
    // non-blocking
  }
}

hydrateDefaultProofVault();

window.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !els.evidenceDrawer.hidden) {
    els.evidenceDrawer.hidden = true;
  }
});

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// SVG Donut Chart Builder
function renderDonutSVG(segments) {
  const total = segments.reduce((acc, s) => acc + s.value, 0) || 1;
  const radius = 34;
  const circ = 2 * Math.PI * radius;
  let offset = 0;

  const circles = segments.map((seg) => {
    const dash = (seg.value / total) * circ;
    const html = `<circle cx="44" cy="44" r="${radius}" fill="none" stroke="${seg.color}" stroke-width="12" stroke-dasharray="${dash} ${circ - dash}" stroke-dashoffset="${-offset}" />`;
    offset += dash;
    return html;
  }).join("");

  const legend = segments.map((seg) => `
    <div class="legend-row">
      <span class="legend-swatch" style="background:${seg.color}"></span>
      <span>${escapeHtml(seg.label)}: <strong>${seg.value}</strong></span>
    </div>
  `).join("");

  return `
    <div class="donut-card">
      <svg width="88" height="88" viewBox="0 0 88 88" aria-hidden="true">
        <g transform="rotate(-90 44 44)">${circles}</g>
      </svg>
      <div class="donut-legend">${legend}</div>
    </div>
  `;
}

// Render Brief + Charts + Table
function renderBrief() {
  const brief = state.brief || {};
  const stats = state.stats || {};
  const salary = stats.salary || {};
  const allIds = stats.all_posting_ids || [];

  els.briefScreen.hidden = false;
  const cleanedTotal = String(stats.cleaned_count ?? 0);
  els.proofLauncherCount.textContent = cleanedTotal;
  if (els.sidebarProofCount) els.sidebarProofCount.textContent = cleanedTotal;
  els.briefTitle.textContent = `${(brief.recommendations && brief.recommendations.title) || "Talent"} — Market Brief`;
  els.outlookReason.textContent = brief.outlook_reason || "";
  els.briefSummary.textContent = brief.summary || "";

  const outlook = brief.outlook || "Competitive";
  els.outlookBadge.textContent = outlook;
  els.outlookBadge.className = "pill " + (
    outlook === "Favourable" ? "pill-emerald" :
    outlook === "Hard to fill" ? "pill-copper" :
    outlook === "Insufficient data" ? "pill-amber" : "pill-neutral"
  );

  // Export links (only when threadId exists, else direct download from client JSON)
  if (state.threadId) {
    els.exportMd.href = `/api/runs/${state.threadId}/export?format=md`;
    els.exportJson.href = `/api/runs/${state.threadId}/export?format=json`;
    els.exportMd.hidden = false;
    els.exportJson.hidden = false;
  } else {
    els.exportMd.hidden = true;
    els.exportJson.hidden = true;
  }

  // KPIs
  els.kpiGrid.innerHTML = "";
  const kpis = [
    { label: "ADZUNA TOTAL MATCHES", value: stats.total_matching_count ?? 0, ids: allIds },
    { label: "CLEANED POSTINGS", value: stats.cleaned_count ?? 0, ids: allIds },
    { label: "DISTINCT EMPLOYERS", value: stats.distinct_employers ?? 0, ids: allIds },
    {
      label: `MEDIAN ANNUAL (${salary.currency || "USD"})`,
      value: salary.median != null ? Math.round(salary.median).toLocaleString() : "N/A",
      ids: salary.posting_ids || [],
    },
  ];
  kpis.forEach((k) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "kpi-box";
    btn.innerHTML = `<span class="kpi-label">${escapeHtml(k.label)}</span><span class="kpi-value">${escapeHtml(String(k.value))}</span>`;
    attachEvidenceTrigger(btn, k.label, k.ids);
    els.kpiGrid.appendChild(btn);
  });

  // Pay & Offer Slider
  const payConf = salary.confidence || "Low";
  els.payConfidencePill.textContent = salary.median != null ? `${payConf} (n=${salary.disclosed_count})` : "Thin data";
  els.payConfidencePill.className = `pill ${payConf === "High" ? "pill-emerald" : payConf === "Medium" ? "pill-neutral" : "pill-amber"}`;

  if (salary.median != null) {
    const cur = salary.currency || "USD";
    els.payContent.innerHTML = `
      <div class="pay-band-bar">
        <div class="pay-numbers">
          <span>P25: ${cur} ${Math.round(salary.p25).toLocaleString()}</span>
          <strong>Median: ${cur} ${Math.round(salary.median).toLocaleString()}</strong>
          <span>P75: ${cur} ${Math.round(salary.p75).toLocaleString()}</span>
        </div>
        <div class="pay-track"><div class="pay-fill"></div></div>
      </div>
      <p class="muted">Based on ${salary.disclosed_count} disclosed salaries (${salary.predicted_excluded_count || 0} predicted excluded).</p>
    `;
    const minVal = Math.max(1000, Math.round(salary.p25 * 0.7));
    const maxVal = Math.round(salary.p75 * 1.3);
    els.offerSlider.min = String(minVal);
    els.offerSlider.max = String(maxVal);
    els.offerSlider.value = String(Math.round(salary.median));
    els.offerSliderWrap.hidden = false;

    const updateSlider = () => {
      const offer = Number(els.offerSlider.value);
      els.offerSliderValue.textContent = `${cur} ${offer.toLocaleString()}`;
      const lookup = stats.posting_lookup || {};
      const disclosed = (salary.posting_ids || [])
        .map((id) => lookup[id])
        .filter(Boolean)
        .map((p) => (p.salary_min != null && p.salary_max != null ? (p.salary_min + p.salary_max) / 2 : p.salary_min ?? p.salary_max ?? 0))
        .filter((v) => v > 0);
      let pct = 50;
      if (disclosed.length) {
        pct = Math.round((disclosed.filter((v) => offer > v).length / disclosed.length) * 100);
      } else if (offer >= salary.p75) pct = 75;
      else if (offer >= salary.median) pct = 50;
      else if (offer >= salary.p25) pct = 25;
      else pct = 10;
      els.offerPercentileResult.textContent = `This offer is above ~${pct}% of disclosed salaries (n=${salary.disclosed_count}).`;
    };
    els.offerSlider.oninput = updateSlider;
    updateSlider();
  } else {
    els.offerSliderWrap.hidden = true;
    els.payContent.innerHTML = `<p class="muted">Not enough disclosed salary data (${salary.disclosed_count || 0} disclosed; ${salary.predicted_excluded_count || 0} predicted excluded).</p>`;
  }

  // Donut / Pie Charts
  const cleaned = stats.cleaned_count || 0;
  const disclosedCount = salary.disclosed_count || 0;
  const predictedCount = salary.predicted_excluded_count || 0;
  const undisclosedCount = Math.max(0, cleaned - disclosedCount - predictedCount);
  const staleCount = stats.stale_over_30d_count || 0;
  const freshCount = Math.max(0, cleaned - staleCount);

  els.donutCharts.innerHTML =
    renderDonutSVG([
      { label: "Disclosed Pay", value: disclosedCount, color: "var(--accent)" },
      { label: "Predicted Excluded", value: predictedCount, color: "var(--amber)" },
      { label: "No Pay Listed", value: undisclosedCount, color: "var(--muted)" },
    ]) +
    renderDonutSVG([
      { label: "Fresh ≤30d", value: freshCount, color: "var(--accent)" },
      { label: "Older >30d", value: staleCount, color: "var(--copper)" },
    ]);

  // Skills Bar Chart
  els.skillsCoveragePill.textContent = `Visible in ${stats.skills_visible_count || 0} of ${cleaned}`;
  els.skillsBars.innerHTML = "";
  const topSkills = stats.top_skills || [];
  if (!topSkills.length) {
    els.skillsBars.innerHTML = `<p class="muted">Not enough skill detail in Adzuna snippets.</p>`;
  } else {
    topSkills.forEach((sk) => {
      const row = document.createElement("button");
      row.type = "button";
      row.className = "skill-row";
      row.innerHTML = `
        <div class="skill-row-head">
          <strong>${escapeHtml(sk.name)}</strong>
          <span>${sk.count}/${sk.denominator} (${sk.share_pct}%)</span>
        </div>
        <div class="skill-track"><div class="skill-fill" style="width:${Math.min(100, sk.share_pct)}%"></div></div>
      `;
      attachEvidenceTrigger(row, `Skill: ${sk.name}`, sk.posting_ids || []);
      els.skillsBars.appendChild(row);
    });
  }

  // Employers Bar Chart
  els.employersBars.innerHTML = "";
  const topEmployers = stats.top_employers || [];
  if (!topEmployers.length) {
    els.employersBars.innerHTML = `<p class="muted">No distinct employer breakdown available.</p>`;
  } else {
    const maxEmp = Math.max(...topEmployers.map((e) => e.count || 1), 1);
    topEmployers.forEach((emp) => {
      const row = document.createElement("button");
      row.type = "button";
      row.className = "skill-row";
      const pct = Math.round(((emp.count || 0) / maxEmp) * 100);
      row.innerHTML = `
        <div class="skill-row-head">
          <strong>${escapeHtml(emp.name)}</strong>
          <span>${emp.count} posting(s)</span>
        </div>
        <div class="skill-track"><div class="skill-fill employer-fill" style="width:${pct}%"></div></div>
      `;
      attachEvidenceTrigger(row, `Employer: ${emp.name}`, emp.posting_ids || []);
      els.employersBars.appendChild(row);
    });
  }

  // Insights
  els.insightsList.innerHTML = "";
  (brief.insights || []).forEach((ins) => {
    const li = document.createElement("li");
    li.className = "insight-item";
    const confClass = ins.confidence === "High" ? "pill-emerald" : ins.confidence === "Medium" ? "pill-neutral" : "pill-amber";
    li.innerHTML = `<span class="pill ${confClass}">${escapeHtml(ins.confidence)} · n=${ins.n}</span> <p>${escapeHtml(ins.text)}</p>`;
    const proofBtn = document.createElement("button");
    proofBtn.type = "button";
    proofBtn.className = "proof-trigger";
    proofBtn.textContent = `Show proof (${(ins.posting_ids || []).length})`;
    attachEvidenceTrigger(proofBtn, "Insight Evidence", ins.posting_ids || []);
    li.appendChild(proofBtn);
    els.insightsList.appendChild(li);
  });

  // Recommendations & Run Notes
  const rec = brief.recommendations || {};
  els.recommendationsBox.innerHTML = `
    <p><strong>Suggested Title:</strong> ${escapeHtml(rec.title || "")}</p>
    <p><strong>Salary Band:</strong> ${escapeHtml(rec.salary_band || "")}</p>
    <p><strong>Lead Skills:</strong> ${escapeHtml((rec.top_skills || []).join(", ") || "Not enough data")}</p>
  `;
  els.runNotesList.innerHTML = (brief.run_notes || []).map((n) => `<li>${escapeHtml(n)}</li>`).join("");

  // Postings Data Table
  renderPostingsTable("");
}

function renderPostingsTable(query) {
  const lookup = (state.stats && state.stats.posting_lookup) || {};
  const rows = Object.values(lookup);
  const q = (query || "").toLowerCase().trim();
  const filtered = q
    ? rows.filter((p) => `${p.title} ${p.company} ${p.location}`.toLowerCase().includes(q))
    : rows;

  if (!filtered.length) {
    els.tableBody.innerHTML = `<tr><td colspan="5" class="muted">Run a live search to inspect individual Adzuna postings in this table.</td></tr>`;
    return;
  }

  els.tableBody.innerHTML = filtered.slice(0, 60).map((p) => {
    let pay = "Not disclosed";
    if (p.salary_is_predicted) pay = "Predicted (excluded)";
    else if (p.salary_min != null || p.salary_max != null) {
      pay = `${p.currency || ""} ${p.salary_min ?? ""}–${p.salary_max ?? ""}`;
    }
    return `
      <tr>
        <td><strong>${escapeHtml(p.title)}</strong></td>
        <td>${escapeHtml(p.company)}</td>
        <td>${escapeHtml(p.location)}</td>
        <td>${escapeHtml(pay)}</td>
        <td>${p.redirect_url ? `<a href="${escapeHtml(p.redirect_url)}" target="_blank" rel="noopener">Adzuna ↗</a>` : "—"}</td>
      </tr>
    `;
  }).join("");
}

els.tableFilter.addEventListener("input", (e) => renderPostingsTable(e.target.value));

// Load Bangalore vs Austin, TX Comparison Graph & Table on Home Page
async function loadMarketComparison() {
  const svg = document.getElementById("comparison-bar-svg");
  const tbody = document.getElementById("comparison-table-body");
  if (!svg || !tbody) return;

  try {
    const [resIn, resUs] = await Promise.all([
      fetch("/api/samples/data_analyst_bangalore"),
      fetch("/api/samples/engineer_texas"),
    ]);
    if (!resIn.ok || !resUs.ok) return;
    const inData = await resIn.json();
    const usData = await resUs.json();

    const sIn = inData.stats || {};
    const sUs = usData.stats || {};
    const bIn = inData.brief || {};
    const bUs = usData.brief || {};

    // Grouped Bar Chart (normalized to each metric's max for clean visual scale)
    const groups = [
      { label: "Matches", v1: sIn.total_matching_count || 0, v2: sUs.total_matching_count || 0 },
      { label: "Cleaned", v1: sIn.cleaned_count || 0, v2: sUs.cleaned_count || 0 },
      { label: "Employers", v1: sIn.distinct_employers || 0, v2: sUs.distinct_employers || 0 },
      { label: "Skills Vis.", v1: sIn.skills_visible_count || 0, v2: sUs.skills_visible_count || 0 },
      { label: "Disclosed Pay", v1: (sIn.salary && sIn.salary.disclosed_count) || 0, v2: (sUs.salary && sUs.salary.disclosed_count) || 0 },
    ];

    const maxChartHeight = 135;
    const baseY = 175;
    let svgHtml = `<line x1="20" y1="${baseY}" x2="500" y2="${baseY}" stroke="var(--border)" stroke-width="1.5" />`;

    groups.forEach((g, idx) => {
      const gx = 36 + idx * 95;
      const localMax = Math.max(g.v1, g.v2, 1);
      const h1 = Math.max(6, Math.round((g.v1 / localMax) * maxChartHeight));
      const h2 = Math.max(6, Math.round((g.v2 / localMax) * maxChartHeight));

      svgHtml += `
        <rect x="${gx}" y="${baseY - h1}" width="24" height="${h1}" rx="4" fill="var(--accent)" />
        <text x="${gx + 12}" y="${baseY - h1 - 5}" text-anchor="middle" fill="var(--accent)" font-size="9" font-family="var(--font-mono)">${g.v1}</text>
        <rect x="${gx + 28}" y="${baseY - h2}" width="24" height="${h2}" rx="4" fill="var(--copper)" />
        <text x="${gx + 40}" y="${baseY - h2 - 5}" text-anchor="middle" fill="var(--copper)" font-size="9" font-family="var(--font-mono)">${g.v2}</text>
        <text x="${gx + 26}" y="${baseY + 18}" text-anchor="middle" fill="var(--muted)" font-size="9.5" font-family="var(--font-mono)">${g.label}</text>
      `;
    });
    svg.innerHTML = svgHtml;

    // Side-by-side differences table
    const salIn = sIn.salary || {};
    const salUs = sUs.salary || {};
    const topIn = (sIn.top_skills || []).slice(0, 3).map((s) => s.name).join(", ");
    const topUs = (sUs.top_skills || []).slice(0, 3).map((s) => s.name).join(", ");

    const rows = [
      ["Clarify Pause", "Skipped (clear role & city)", "Paused Round 1 -> Austin, TX"],
      ["Total Adzuna Matches", String(sIn.total_matching_count ?? 0), String(sUs.total_matching_count ?? 0)],
      ["Cleaned / Employers", `${sIn.cleaned_count ?? 0} / ${sIn.distinct_employers ?? 0}`, `${sUs.cleaned_count ?? 0} / ${sUs.distinct_employers ?? 0}`],
      ["Median Annual Pay", salIn.median ? `INR ${Math.round(salIn.median).toLocaleString()} (n=${salIn.disclosed_count})` : "Not enough data", salUs.median ? `USD ${Math.round(salUs.median).toLocaleString()} (n=${salUs.disclosed_count})` : "Not enough data"],
      ["Predicted Excluded", String(salIn.predicted_excluded_count ?? 0), String(salUs.predicted_excluded_count ?? 0)],
      ["Top 3 Skills", topIn || "—", topUs || "—"],
      ["Hiring Outlook", bIn.outlook || "—", bUs.outlook || "—"],
    ];

    tbody.innerHTML = rows.map((r) => `
      <tr>
        <td><strong>${escapeHtml(r[0])}</strong></td>
        <td>${escapeHtml(r[1])}</td>
        <td>${escapeHtml(r[2])}</td>
      </tr>
    `).join("");
  } catch {
    // Comparison is non-blocking if samples are absent
  }
}

loadMarketComparison();

// Dedicated Market Page Renderer (reuses Donut, Bar, Pay & Table components)
async function loadMarketPage(sampleName, mountEl) {
  if (!mountEl) return;
  mountEl.innerHTML = `<div class="card"><p class="muted">Loading ${escapeHtml(sampleName)} stats...</p></div>`;
  try {
    const res = await fetch(`/api/samples/${sampleName}`);
    if (!res.ok) throw new Error("Sample unavailable.");
    const data = await res.json();
    const brief = data.brief || {};
    const stats = data.stats || {};
    state.stats = stats;
    state.brief = brief;
    const cleaned = stats.cleaned_count ?? 0;
    els.proofLauncherCount.textContent = String(cleaned);
    if (els.sidebarProofCount) els.sidebarProofCount.textContent = String(cleaned);

    const salary = stats.salary || {};
    const cur = salary.currency || "USD";
    const outlook = brief.outlook || "Competitive";
    const outlookCls = outlook === "Favourable" ? "pill-emerald" : outlook === "Hard to fill" ? "pill-copper" : "pill-neutral";

    const disclosedCount = salary.disclosed_count || 0;
    const predictedCount = salary.predicted_excluded_count || 0;
    const undisclosedCount = Math.max(0, cleaned - disclosedCount - predictedCount);
    const staleCount = stats.stale_over_30d_count || 0;
    const freshCount = Math.max(0, cleaned - staleCount);

    const topSkills = stats.top_skills || [];
    const topEmployers = stats.top_employers || [];
    const maxEmp = Math.max(...topEmployers.map((e) => e.count || 1), 1);
    const postings = Object.values(stats.posting_lookup || {}).slice(0, 25);

    const isTexas = sampleName === "engineer_texas";
    const diffBanner = isTexas
      ? `
        <div class="market-banner texas-accent">
          <div class="eyebrow">AUSTIN, TX VS BANGALORE · KEY DIFFERENCES</div>
          <strong>Ambiguous request ("Engineer, Texas") paused at Round 1 and resumed on the same thread.</strong>
          <div class="delta-pills">
            <span class="pill pill-copper">+894 more Adzuna matches (1,091 vs 197)</span>
            <span class="pill pill-amber">44 predicted salaries excluded</span>
            <span class="pill pill-neutral">USD 188,000 median (n=5)</span>
            <span class="pill pill-neutral">Top: C++, Java, Python</span>
          </div>
        </div>
      `
      : `
        <div class="market-banner">
          <div class="eyebrow">BANGALORE VS AUSTIN, TX · KEY DIFFERENCES</div>
          <strong>Clear request ("Data Analyst, Bangalore") skipped the clarify pause and went straight through.</strong>
          <div class="delta-pills">
            <span class="pill pill-emerald">+38 more employers (64 vs 26)</span>
            <span class="pill pill-emerald">0 predicted salaries excluded</span>
            <span class="pill pill-neutral">INR 1,450,000 median (n=7)</span>
            <span class="pill pill-neutral">Top: ETL, SQL, Spark</span>
          </div>
        </div>
      `;

    mountEl.innerHTML = `
      ${diffBanner}
      <div class="card spotlight-card">
        <div class="brief-hero-top">
          <div>
            <div class="eyebrow">MARKET SNAPSHOT</div>
            <h2 class="brief-heading">${escapeHtml((brief.recommendations && brief.recommendations.title) || sampleName)}</h2>
          </div>
          <span class="pill ${outlookCls}">${escapeHtml(outlook)}</span>
        </div>
        <p class="outlook-reason">${escapeHtml(brief.outlook_reason || "")}</p>
        <p class="brief-summary">${escapeHtml(brief.summary || "")}</p>
        <div class="kpi-grid">
          <div class="kpi-box"><span class="kpi-label">ADZUNA MATCHES</span><span class="kpi-value">${stats.total_matching_count ?? 0}</span></div>
          <div class="kpi-box"><span class="kpi-label">CLEANED POSTINGS</span><span class="kpi-value">${cleaned}</span></div>
          <div class="kpi-box"><span class="kpi-label">DISTINCT EMPLOYERS</span><span class="kpi-value">${stats.distinct_employers ?? 0}</span></div>
          <div class="kpi-box"><span class="kpi-label">MEDIAN ANNUAL (${escapeHtml(cur)})</span><span class="kpi-value">${salary.median != null ? Math.round(salary.median).toLocaleString() : "N/A"}</span></div>
        </div>
      </div>

      <div class="brief-columns">
        <div class="card spotlight-card">
          <div class="eyebrow">COMPENSATION</div>
          <h3 class="section-title">Disclosed Annual Pay (${escapeHtml(cur)})</h3>
          ${salary.median != null ? `
            <div class="pay-band-bar">
              <div class="pay-numbers">
                <span>P25: ${cur} ${Math.round(salary.p25).toLocaleString()}</span>
                <strong>Median: ${cur} ${Math.round(salary.median).toLocaleString()}</strong>
                <span>P75: ${cur} ${Math.round(salary.p75).toLocaleString()}</span>
              </div>
              <div class="pay-track"><div class="pay-fill"></div></div>
            </div>
            <p class="muted">Based on ${disclosedCount} disclosed salaries (${predictedCount} predicted excluded).</p>
          ` : `<p class="muted">Not enough disclosed salary data.</p>`}
        </div>
        <div class="card spotlight-card">
          <div class="eyebrow">BREAKDOWN · DONUT CHARTS</div>
          <h3 class="section-title">Pay Transparency &amp; Freshness</h3>
          <div class="donut-grid">
            ${renderDonutSVG([
              { label: "Disclosed Pay", value: disclosedCount, color: "var(--accent)" },
              { label: "Predicted Excluded", value: predictedCount, color: "var(--amber)" },
              { label: "No Pay Listed", value: undisclosedCount, color: "var(--muted)" },
            ])}
            ${renderDonutSVG([
              { label: "Fresh ≤30d", value: freshCount, color: "var(--accent)" },
              { label: "Older >30d", value: staleCount, color: "var(--copper)" },
            ])}
          </div>
        </div>
      </div>

      <div class="brief-columns">
        <div class="card spotlight-card">
          <div class="eyebrow">SKILLS BAR CHART</div>
          <h3 class="section-title">Top Requested Skills (${stats.skills_visible_count || 0}/${cleaned} visible)</h3>
          <div class="skills-bars">
            ${topSkills.map((sk) => `
              <div class="skill-row">
                <div class="skill-row-head"><strong>${escapeHtml(sk.name)}</strong><span>${sk.count}/${sk.denominator} (${sk.share_pct}%)</span></div>
                <div class="skill-track"><div class="skill-fill" style="width:${Math.min(100, sk.share_pct)}%"></div></div>
              </div>
            `).join("")}
          </div>
        </div>
        <div class="card spotlight-card">
          <div class="eyebrow">EMPLOYERS BAR CHART</div>
          <h3 class="section-title">Top Hiring Employers</h3>
          <div class="skills-bars">
            ${topEmployers.map((emp) => `
              <div class="skill-row">
                <div class="skill-row-head"><strong>${escapeHtml(emp.name)}</strong><span>${emp.count} posting(s)</span></div>
                <div class="skill-track"><div class="skill-fill employer-fill" style="width:${Math.round(((emp.count || 0) / maxEmp) * 100)}%"></div></div>
              </div>
            `).join("")}
          </div>
        </div>
      </div>

      <div class="card spotlight-card">
        <div class="eyebrow">SAMPLE POSTINGS LEDGER (FIRST ${postings.length})</div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Title</th><th>Company</th><th>Location</th><th>Pay</th><th>Link</th></tr></thead>
            <tbody>
              ${postings.map((p) => {
                let pay = "Not disclosed";
                if (p.salary_is_predicted) pay = "Predicted (excluded)";
                else if (p.salary_min != null || p.salary_max != null) pay = `${p.currency || ""} ${p.salary_min ?? ""}–${p.salary_max ?? ""}`;
                return `<tr><td><strong>${escapeHtml(p.title)}</strong></td><td>${escapeHtml(p.company)}</td><td>${escapeHtml(p.location)}</td><td>${escapeHtml(pay)}</td><td>${p.redirect_url ? `<a href="${escapeHtml(p.redirect_url)}" target="_blank" rel="noopener">Adzuna ↗</a>` : "—"}</td></tr>`;
              }).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  } catch (err) {
    mountEl.innerHTML = `<div class="card error-card"><p>${escapeHtml(err.message)}</p></div>`;
  }
}

// Scout Copilot (Website-Wide AI Bot: Voice + Text)
function appendCopilotMsg(text, who) {
  const div = document.createElement("div");
  div.className = `copilot-msg ${who}`;
  div.textContent = text;
  els.copilotMessages.appendChild(div);
  els.copilotMessages.scrollTop = els.copilotMessages.scrollHeight;
}

async function sendCopilotCommand(message) {
  const clean = (message || "").trim();
  if (!clean) return;
  appendCopilotMsg(clean, "user");
  els.copilotInput.value = "";

  try {
    const res = await fetch("/api/copilot", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: clean,
        current_page: !els.pageBenchmarks.hidden ? "benchmarks" : !els.pageBangalore.hidden ? "bangalore" : !els.pageTexas.hidden ? "texas" : "scout",
        active_summary: state.brief ? state.brief.summary : null,
      }),
    });
    const data = await res.json();
    appendCopilotMsg(data.reply || "Done.", "bot");

    if (data.action_type === "navigate" && data.target_page) {
      switchPage(data.target_page);
    } else if (data.action_type === "open_proof") {
      if (els.evidenceDrawer.hidden) els.proofLauncher.click();
    } else if (data.action_type === "run_scout" && data.role && data.location) {
      switchPage("scout");
      els.roleInput.value = data.role;
      els.locationInput.value = data.location;
      els.requestForm.dispatchEvent(new Event("submit", { cancelable: true }));
    }
  } catch {
    appendCopilotMsg("Could not reach Copilot endpoint.", "bot");
  }
}

els.copilotLauncher.addEventListener("click", () => {
  els.copilotDrawer.hidden = !els.copilotDrawer.hidden;
});
els.copilotClose.addEventListener("click", () => {
  els.copilotDrawer.hidden = true;
});
els.copilotForm.addEventListener("submit", (e) => {
  e.preventDefault();
  sendCopilotCommand(els.copilotInput.value);
});
document.querySelectorAll(".copilot-quick").forEach((btn) => {
  btn.addEventListener("click", () => sendCopilotCommand(btn.dataset.msg || ""));
});

// Web Speech API Voice Input
const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
if (SpeechRec && els.copilotMic) {
  const rec = new SpeechRec();
  rec.lang = "en-US";
  rec.interimResults = false;
  els.copilotMic.addEventListener("click", () => {
    els.copilotMic.classList.add("mic-active");
    rec.start();
  });
  rec.onresult = (e) => {
    els.copilotMic.classList.remove("mic-active");
    const transcript = e.results[0] && e.results[0][0] ? e.results[0][0].transcript : "";
    if (transcript) sendCopilotCommand(transcript);
  };
  rec.onerror = () => els.copilotMic.classList.remove("mic-active");
  rec.onend = () => els.copilotMic.classList.remove("mic-active");
} else if (els.copilotMic) {
  els.copilotMic.hidden = true;
}

// Cursor Effects
if (effectsEnabled) {
  window.addEventListener("mousemove", (e) => {
    els.evidenceRing.style.left = `${e.clientX}px`;
    els.evidenceRing.style.top = `${e.clientY}px`;
  });

  document.querySelectorAll(".spotlight-card").forEach((card) => {
    card.addEventListener("mousemove", (e) => {
      const rect = card.getBoundingClientRect();
      card.style.setProperty("--mx", `${e.clientX - rect.left}px`);
      card.style.setProperty("--my", `${e.clientY - rect.top}px`);
    });
  });

  document.querySelectorAll(".btn-magnetic").forEach((btn) => {
    btn.addEventListener("mousemove", (e) => {
      const rect = btn.getBoundingClientRect();
      const dx = (e.clientX - (rect.left + rect.width / 2)) * 0.22;
      const dy = (e.clientY - (rect.top + rect.height / 2)) * 0.22;
      btn.style.transform = `translate(${dx}px, ${dy}px)`;
    });
    btn.addEventListener("mouseleave", () => { btn.style.transform = ""; });
  });

  window.addEventListener("click", (e) => {
    if (!state.isRunning) return;
    const ripple = document.createElement("span");
    ripple.className = "radar-ripple";
    ripple.style.left = `${e.clientX}px`;
    ripple.style.top = `${e.clientY}px`;
    document.body.appendChild(ripple);
    setTimeout(() => ripple.remove(), 800);
  });
}

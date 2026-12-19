const bootMessages = [
  "Loading the ZeroGuard interface...",
  "Preparing the code analysis workspace...",
  "Connecting to the local analysis API...",
  "System ready.",
];

const API_BASE_URL = (window.ZEROGUARD_API_BASE_URL || "https://zeroguard-backend.vercel.app/api/v1").replace(/\/$/, "");
const INVALID_INPUT_MESSAGE = "Invalid input: Please enter valid source code in one of the 6 supported languages (Python, JavaScript, Java, C, C++, or PHP).";
const LOCAL_SCAN_STATS_KEY = "zeroguard.insights.daily.v1";
let latestAnalysis = null;
let latestCode = "";
let lastScanVersion = null;
let refreshQueued = false;
let scanChannel;
let insightsRefreshInFlight = null;
 
let bootIdx = 0;
const bootStatus = document.getElementById("boot-status");
const bootInterval = setInterval(() => {
  bootIdx++;
  if (bootIdx < bootMessages.length) {
    bootStatus.textContent = bootMessages[bootIdx];
  } else {
    clearInterval(bootInterval);
  }
}, 450);
 
window.addEventListener("load", () => {
  setTimeout(() => {
    const boot = document.getElementById("boot-screen");
    const app  = document.getElementById("app");
    boot.classList.add("fade-out");
    setTimeout(() => {
      boot.style.display = "none";
      app.classList.remove("hidden");
      initApp();
    }, 650);
  }, 2600);
});
 
function initApp() {
  initNavigation();
  initDropZone();
  initAnalyzer();
  initAlerts();
  initInsights();
  initModelLab();
  initExplainability();
  initReport();
  document.querySelector(".scan-counter").onclick = () => switchPage("reports");
  initSidebar();
  animatePerformanceBars();
  loadLatestScan();
  refreshSystemStatus();
  window.setInterval(refreshSystemStatus, 15000);
 
  const d = document.getElementById("report-date");
  if (d) d.textContent = new Date().toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" });
 
  refreshInsights({ force: true });
}

function updateScanCounter(data) {
  const el = document.getElementById("scan-count");
  if (!el) return;
  el.title = "View saved reports";
  el.textContent = Number(data?.total_scans || 0).toLocaleString();
}

function updateHistoryRiskStatus(data = {}) {
  const el = document.getElementById("history-risk-status");
  if (!el) return;
  const total = Number(data.total_scans || 0);
  const risky = Number(data.risky_count || 0);
  el.textContent = total === 0 ? "NO SCANS" : `${risky} RISKY`;
}

function readLocalScanDays() {
  try {
    const parsed = JSON.parse(localStorage.getItem(LOCAL_SCAN_STATS_KEY) || "{}");
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
  } catch {
    return {};
  }
}

function recordLocalScan(result) {
  try {
    const days = readLocalScanDays();
    const day = new Date().toISOString().slice(0, 10);
    const entry = days[day] || {
      total_scans: 0, risky_count: 0, safe_count: 0, risk_score_sum: 0,
      severity_counts: {critical: 0, high: 0, medium: 0, low: 0}, issue_type_counts: {},
    };
    entry.total_scans += 1;
    if (result.risk_label === "risky") entry.risky_count += 1;
    else entry.safe_count += 1;
    entry.risk_score_sum += Number(result.risk_score || 0);
    const severity = String(result.severity || "").toLowerCase();
    if (Object.hasOwn(entry.severity_counts, severity)) entry.severity_counts[severity] += 1;
    for (const issue of result.explanations || []) {
      const name = String(issue.feature || "").split(":")[0].trim();
      if (name) entry.issue_type_counts[name] = (entry.issue_type_counts[name] || 0) + 1;
    }
    days[day] = entry;
    for (const oldDay of Object.keys(days).sort().slice(0, -30)) delete days[oldDay];
    localStorage.setItem(LOCAL_SCAN_STATS_KEY, JSON.stringify(days));
  } catch {
    // Private browsing or disabled storage should not interrupt code analysis.
  }
}

function mergeLocalScanInsights(data = {}) {
  if (Number(data.total_scans || 0) > 0) return {...data, insights_source: "backend"};
  const days = readLocalScanDays();
  const allLabels = Object.keys(days).sort();
  const entries = allLabels.map((label) => ({label, ...days[label]}));
  const timeline = entries.slice(-7);
  const total = entries.reduce((sum, item) => sum + Number(item.total_scans || 0), 0);
  if (!total) return {...data, insights_source: "empty"};
  const severity = {critical: 0, high: 0, medium: 0, low: 0};
  const issueTypes = {};
  let risky = 0, safe = 0, riskScoreSum = 0;
  for (const item of entries) {
    risky += Number(item.risky_count || 0);
    safe += Number(item.safe_count || 0);
    riskScoreSum += Number(item.risk_score_sum || 0);
    for (const key of Object.keys(severity)) severity[key] += Number(item.severity_counts?.[key] || 0);
    for (const [key, count] of Object.entries(item.issue_type_counts || {})) issueTypes[key] = (issueTypes[key] || 0) + count;
  }
  return {
    ...data, total_scans: total, risky_count: risky, safe_count: safe,
    average_risk_score: riskScoreSum / total, severity_counts: severity,
    issue_type_counts: issueTypes, timeline: timeline.map(({label, severity_counts = {}}) => ({label, ...severity_counts})),
    insights_source: "browser",
  };
}

async function refreshSystemStatus() {
  const label = document.getElementById("system-status-label");
  const dot = document.getElementById("system-status-dot");
  try {
    const response = await fetch(`${API_BASE_URL}/health`);
    if (!response.ok) throw new Error(`Health API returned ${response.status}`);
    if (label) label.textContent = "Analysis API online";
    if (dot) dot.classList.remove("offline");
  } catch (error) {
    if (label) label.textContent = "Analysis API offline";
    if (dot) dot.classList.add("offline");
  }
}

async function loadLatestScan() {
  try {
    const response = await fetch(`${API_BASE_URL}/scans/latest`);
    if (!response.ok) return;
    const data = await response.json();
    if (!data.scan || latestAnalysis || selectedReport) return;
    latestAnalysis = data.scan;
    updateExplainabilityFromAnalysis(latestAnalysis);
    updateReportFromAnalysis(latestAnalysis);
  } catch (error) {
    // The API status indicator reports connectivity; keep expected offline fetches out of DevTools.
  }
}
 
function initNavigation() {
  const items = document.querySelectorAll(".nav-item");
  items.forEach((item) => {
    item.addEventListener("click", (e) => {
      e.preventDefault();
      switchPage(item.dataset.page);
    });
  });
}

document.addEventListener("click", (event) => {
  const item = event.target.closest(".nav-item");
  if (!item) return;
  event.preventDefault();
  switchPage(item.dataset.page);
}, true);

function switchPage(pg) {
  const items = document.querySelectorAll(".nav-item");
  const pages = document.querySelectorAll(".page");
  const title = document.getElementById("page-title");
  const pageTitles = {
    dashboard: "Dashboard",
    insights: "Data Insights",
    modellab: "Model Lab",
    alerts: "Security Alerts",
    explainability: "Explainability",
    reports: "AI Reports",
  };

  items.forEach((i) => i.classList.toggle("active", i.dataset.page === pg));
  pages.forEach((p) => {
    p.classList.add("hidden");
    p.classList.remove("active");
  });

  const target = document.getElementById("page-" + pg);
  if (target) {
    target.classList.remove("hidden");
    target.classList.add("active");
  }
  if (title) title.textContent = pageTitles[pg] || pg;

  if (window.innerWidth <= 768) {
    document.getElementById("sidebar")?.classList.remove("open");
    document.querySelector(".sidebar-overlay")?.classList.remove("active");
  }

  if (pg === "insights") {
    refreshInsights({ force: true });
    loadPerformance();
  }
  if (pg === "modellab") refreshModelLab();
  if (pg === "reports") loadArchive();
  if (pg === "alerts") refreshInsights({ force: true });
  if (pg === "explainability") {
    triggerExplainCharts();
    animateSHAP();
  }
}

window.switchPage = switchPage;
 
function initSidebar() {
  const hamburger = document.getElementById("hamburger");
  const sidebar = document.getElementById("sidebar");
 
  // Create overlay
  const overlay = document.createElement("div");
  overlay.className = "sidebar-overlay";
  document.body.appendChild(overlay);
 
  hamburger.addEventListener("click", () => {
    sidebar.classList.toggle("open");
    overlay.classList.toggle("active");
  });
  overlay.addEventListener("click", () => {
    sidebar.classList.remove("open");
    overlay.classList.remove("active");
  });
}
 
function initDropZone() {
  const zone = document.getElementById("drop-zone");
  const input = document.getElementById("file-input");
  const editor = document.getElementById("code-editor");
  const filename = document.getElementById("editor-filename");
  const langBadge = document.getElementById("editor-lang");
 
  const langMap = { c: "C", py: "Python", js: "JavaScript", java: "Java", php: "PHP", cpp: "C++", h: "C Header" };

  editor.addEventListener("input", () => {
    const detected = detectLanguageFromCode(editor.value);
    if (detected) {
      langBadge.textContent = ({ python: "Python", javascript: "JavaScript", java: "Java", php: "PHP", c: "C", cpp: "C++" })[detected] || detected;
    }
  });
 
  zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("dragover"); });
  zone.addEventListener("dragleave", () => zone.classList.remove("dragover"));
  zone.addEventListener("drop", (e) => {
    e.preventDefault();
    zone.classList.remove("dragover");
    const file = e.dataTransfer.files[0];
    if (file) loadFile(file);
  });
 
  input.addEventListener("change", () => { if (input.files[0]) loadFile(input.files[0]); });
 
  document.getElementById("paste-btn").addEventListener("click", () => { editor.focus(); });
  document.getElementById("sample-btn").addEventListener("click", () => {
    editor.value = SAMPLE_CODE;
    filename.textContent = "sample_vuln.c";
    langBadge.textContent = "C";
  });
 
  function loadFile(file) {
    const ext = file.name.split(".").pop().toLowerCase();
    filename.textContent = file.name;
    langBadge.textContent = langMap[ext] || ext.toUpperCase();
    const reader = new FileReader();
    reader.onload = (e) => { editor.value = e.target.result; };
    reader.readAsText(file);
  }
}
 
const SCAN_LOGS = [
  ["$", "Initializing scan engine...", ""],
  ["$", "Extracting static code features...", ""],
  ["$", "Checking for risky code patterns...", ""],
  ["$", "Applying ML model (ZeroGuard-v3.1)...", ""],
  ["!", "WARNING: Unsafe function detected — strcpy()", "warn"],
  ["!", "WARNING: No bounds checking on user input", "warn"],
  ["$", "Cross-referencing CVE database...", ""],
  ["!", "MATCH: CVE-2024-0031 — Stack Buffer Overflow (CVSS 9.8)", "err"],
  ["$", "Checking rule evidence...", ""],
  ["$", "Generating vulnerability report...", ""],
  ["✓", "Analysis complete.", ""],
];

SCAN_LOGS.length = 0;
SCAN_LOGS.push(
  ["$", "Initializing scan engine...", ""],
  ["$", "Extracting static code features...", ""],
  ["$", "Checking for risky code patterns...", ""],
    ["$", "Sending snippet to the local analysis API...", ""],
  ["$", "Applying explainable risk model...", ""],
  ["$", "Generating remediation guidance...", ""],
  ["OK", "Analysis complete.", ""],
);
 
function initAnalyzer() {
  const btn = document.getElementById("analyze-btn");
  document.getElementById("code-editor")?.addEventListener("input", () => showEditorValidationError(""));
  btn.addEventListener("click", () => {
    const code = document.getElementById("code-editor").value.trim();
    const language = getSelectedLanguage(code);
    const error = validateEditorInput(code, language);
    showEditorValidationError(error);
    if (error) { flashError(btn); return; }
    runAnalysis(code);
  });
}

function validateEditorInput(code, language) {
  const source = String(code || "").trim();
  const idents = source.match(/[A-Za-z_$][A-Za-z0-9_$]*/g) || [];
  if (!new Set(["python", "javascript", "java", "c", "cpp", "php"]).has(language) ||
      /^[\d\s.+-]+$/.test(source) ||
      (idents.length === 1 && source === idents[0])) return INVALID_INPUT_MESSAGE;
  return "";
}

function showEditorValidationError(message) {
  const error = document.getElementById("editor-validation-error");
  if (!error) return;
  error.textContent = message;
  error.classList.toggle("hidden", !message);
}
 
function flashError(btn) {
  btn.style.borderColor = "var(--neon-red)";
  btn.style.color = "var(--neon-red)";
  setTimeout(() => { btn.style.borderColor = ""; btn.style.color = ""; }, 1200);
}
 
function runAnalysis(code) {
  document.getElementById("results-idle").classList.add("hidden");
  const scanning = document.getElementById("results-scanning");
  scanning.classList.remove("hidden", "scan-error");
  scanning.querySelector(".scan-animation")?.classList.remove("hidden");
  document.getElementById("results-done").classList.add("hidden");
  document.getElementById("result-badge").classList.add("hidden");
 
  const terminal = document.getElementById("terminal-output");
  terminal.innerHTML = "";

  runBackendAnalysis(code, terminal);
}

async function runBackendAnalysis(code, terminal) {
  const startedAt = performance.now();
  try {
    for (const [prompt, msg, cls] of SCAN_LOGS) {
      appendTerminalLine(terminal, prompt, msg, cls);
      await delay(150);
    }

    const response = await fetch(`${API_BASE_URL}/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        code,
        language: getSelectedLanguage(code),
        filename: document.getElementById("editor-filename").textContent || "snippet",
      }),
    });

    if (!response.ok) {
      if (response.status === 422) {
        showEditorValidationError(INVALID_INPUT_MESSAGE);
        document.getElementById("results-scanning").classList.add("hidden");
        document.getElementById("results-idle").classList.remove("hidden");
        return;
      }
      const message = await response.text();
      const scanning = document.getElementById("results-scanning");
      scanning.classList.remove("hidden");
      scanning.classList.add("scan-error");
      scanning.querySelector(".scan-animation")?.classList.add("hidden");
      if (response.status >= 500) {
        appendTerminalLine(terminal, "!", `Backend error (HTTP ${response.status}). The server responded but could not complete analysis. Check the Vercel function logs. ${message}`, "err");
      } else {
        appendTerminalLine(terminal, "!", `Request rejected (HTTP ${response.status}). ${message}`, "err");
      }
      return;
    }

    const result = await response.json();
    latestAnalysis = result;
    latestCode = code;
    recordLocalScan(result);
    const elapsedSeconds = ((performance.now() - startedAt) / 1000).toFixed(2);
    showResults(code, result, elapsedSeconds);
    refreshInsights({force: true});
  } catch (error) {
    const scanning = document.getElementById("results-scanning");
    scanning.classList.remove("hidden");
    scanning.classList.add("scan-error");
    scanning.querySelector(".scan-animation")?.classList.add("hidden");
    if (error instanceof TypeError) {
      appendTerminalLine(terminal, "!", `Network/CORS error connecting to ${API_BASE_URL}. Check the backend health URL and allow the deployed frontend origin in CORS. Browser details may be available in DevTools.`, "err");
    } else if (error?.name === "TimeoutError" || error?.name === "AbortError") {
      appendTerminalLine(terminal, "!", "The analysis request timed out. The backend may be cold-starting or the function may have exceeded its execution limit.", "err");
    } else {
      appendTerminalLine(terminal, "!", `Analysis failed: ${error.message}`, "err");
    }
  }
}

function appendTerminalLine(terminal, prompt, msg, cls) {
  const line = document.createElement("p");
  line.className = "term-line" + (cls ? " " + cls : "");
  line.innerHTML = `<span class="term-prompt">${escHtml(prompt)}</span> ${escHtml(msg)}`;
  terminal.appendChild(line);
  terminal.scrollTop = terminal.scrollHeight;
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function getSelectedLanguage(code = "") {
  const badge = (document.getElementById("editor-lang").textContent || "").toLowerCase();
  const filename = (document.getElementById("editor-filename").textContent || "").toLowerCase();
  const detected = detectLanguageFromCode(code);
  if (detected) return detected;
  const ext = filename.split(".").pop();
  const byExt = { py: "python", c: "c", h: "c", cpp: "cpp", cc: "cpp", cxx: "cpp", js: "javascript", java: "java", php: "php" };
  if (byExt[ext]) return byExt[ext];
  if (badge.includes("python")) return "python";
  if (badge.includes("c++")) return "cpp";
  if (badge === "c" || badge.includes("header")) return "c";
  if (badge.includes("javascript")) return "javascript";
  if (badge.includes("java")) return "java";
  if (badge.includes("php")) return "php";
  return "unknown";
}

function detectLanguageFromCode(code) {
  if (/^\s*(?:from\s+[\w.]+\s+import\b|import\s+[\w.]+|def\s+\w+\s*\(|@\w+(?:\.\w+)*\s*\(|if\s+__name__\s*==)/m.test(code)) return "python";
  if (/<\?php|\$_(?:GET|POST|REQUEST)\b/.test(code)) return "php";
  if (/\b(?:public\s+)?class\s+\w+|\bSystem\.out\.|\bpublic\s+static\s+void\s+main\s*\(/.test(code)) return "java";
  if (/^\s*#\s*include\s*[<"]|\bint\s+main\s*\(|\bvoid\s+\w+\s*\([^)]*\)\s*\{/m.test(code)) return /\bstd::|#include\s*<\w+>/m.test(code) && /\bstd::/.test(code) ? "cpp" : "c";
  if (/\b(?:const|let|var)\s+\w+\s*=|\bfunction\s+\w+\s*\(|\bconsole\.log\s*\(|=>/.test(code)) return "javascript";
  return "";
}
 
function showResults(code, result, scanSeconds) {
  document.getElementById("results-scanning").classList.add("hidden");
  document.getElementById("results-done").classList.remove("hidden");
 
  const lines = code.split("\n");
  const vulnLines = backendRiskLines(code, result);
  const isVulnerable = result.risk_label === "risky";
  const riskScore = Number(((result.risk_score || 0) * 100).toFixed(2));
 
  document.getElementById("m-lines").textContent = lines.length;
  document.getElementById("m-vulns").textContent = result.explanations ? result.explanations.length : vulnLines.length;
  document.getElementById("m-time").textContent = scanSeconds + "s";
 
  animateDial(riskScore);
 
  const badge = document.getElementById("verdict-badge");
  badge.className = "verdict-badge " + (isVulnerable ? "vulnerable" : "safe");
  badge.textContent = isVulnerable ? result.severity.toUpperCase() : "SAFE";
 
  const rb = document.getElementById("result-badge");
  rb.className = "result-badge " + (isVulnerable ? "vulnerable" : "safe");
  rb.textContent = isVulnerable ? "RISKY" : "SAFE";
  rb.classList.remove("hidden");
 
  showExplanation(result, isVulnerable);
  const notice = document.getElementById("scan-alert");
  notice.hidden = !isVulnerable;
  if (isVulnerable) {
    const first = result.explanations?.[0];
    notice.textContent = "New alert · " + (first?.title || formatFindingName(first?.feature)) + " · View alerts →";
    notice.onclick = () => {
      document.getElementById("alert-search").value = "";
      document.querySelector('#page-alerts [data-filter="all"]').click();
      switchPage("alerts");
    };
  }
 
  showHighlightedCode(code, vulnLines);
  latestAnalysis = result;
  latestCode = code;
  updateExplainabilityFromAnalysis(result);
  archiveRequest++;
  scanChannel?.postMessage("scan-saved");
  updateReportFromAnalysis(result);
  refreshInsights({ force: true });
}
 
function animateDial(score) {
  const arc = document.getElementById("dial-arc");
  const scoreEl = document.getElementById("dial-score");
  scoreEl.textContent = score + "%";
  const totalLen = 251;
  const target = totalLen * (1 - score / 100);
  let current = totalLen;
  const step = () => {
    current -= (totalLen - target) / 40;
    if (current <= target) current = target;
    arc.setAttribute("stroke-dashoffset", current.toFixed(2));
    if (current > target) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
 
function backendRiskLines(code, result) {
  const lines = code.split("\n");
  const found = [];
  const seen = new Set();
  (result.explanations || []).forEach((item) => {
    const match = String(item.evidence || "").match(/line\s+(\d+)/i);
    const lineNum = Number(item.line || match?.[1]);
    if (!lineNum || seen.has(lineNum)) return;
    seen.add(lineNum);
    found.push({
      lineNum,
      code: lines[lineNum - 1] || "",
      label: item.feature || "Risk indicator",
      severity: item.severity === "critical" || item.severity === "high" ? "red" : "yellow",
    });
  });
  return found;
}

function percent(value) {
  return value == null ? "Unavailable" : Number((value * 100).toFixed(2)) + "%";
}

const REVIEW_TESTS = {
  optional_validation: "Check zero and negative inputs with assertions disabled. Both must still be rejected.",
  payment_error_accepted: "Try an invalid amount. The invoice should remain unpaid.",
  unsigned_underflow: "Try subtracting one more unit than is available. Stock should remain unchanged.",
  integer_overflow: "Test the maximum supported total and the first value above it. Reject out-of-range results.",
  capacity_boundary: "Check requests for one less than, exactly, and one more than the remaining seats.",
  duplicate_refund: "Repeat a receipt ID. The total should include the refund exactly once.",
  negative_total: "Verify that a negative quantity cannot reduce the amount due.",
  string_amounts: "Add the strings 1200 and 50. Expect 1250 cents after conversion."
};

function reviewAdvice(language) {
  return ({
    python: "Check invalid inputs, exception paths and behavior with assertions disabled.",
    javascript: "Check number conversion, empty values and rejected promises.",
    java: "Test arithmetic limits, null values and exception handling.",
    c: "Check signed and unsigned arithmetic, lengths and boundary conditions.",
    cpp: "Test empty containers, numeric limits and exact-capacity requests.",
    php: "Check type conversion, duplicate transactions and invalid input."
  })[language] || "Check invalid inputs and boundary conditions.";
}

function findingDetails(result, includeFix) {
  const items = result.explanations || [];
  if (result.metadata?.summary_only) return "<p>The earlier server saved a summary only. Source lines and recommendations are unavailable.</p>";
  if (!items.length) return '<p>No specific issue was identified in this ' + escHtml(result.language) +
    ' scan. A low score does not prove correctness.</p><p>' + escHtml(reviewAdvice(result.language)) + '</p>';
  return items.map((item,index) => {
    const title = item.title || formatFindingName(item.feature);
    const test = REVIEW_TESTS[String(item.feature).split(":")[1]];
    return `<article class="zg-finding">
      <small>${index+1} · ${escHtml(item.severity.toUpperCase())}${item.line ? ' · Line '+Number(item.line) : ''}</small>
      <h4>${escHtml(title)}</h4>
      <p>${escHtml(item.evidence)}</p>
      ${includeFix ? '<p><strong>Suggested fix</strong> · '+escHtml(item.recommendation)+'</p>' : ''}
      ${test ? '<p><strong>Verify</strong> · '+escHtml(test)+'</p>' : ''}
    </article>`;
  }).join("");
}

function modelComparison(ml) {
  if (!ml?.predictions?.length) return "";
  const rows = ml.predictions.length > 1
    ? [...ml.predictions, {...ml, model: "Combined ML score"}] : ml.predictions;
  return `<section class="zg-comparison"><strong>Model predictions for this scan</strong>
    ${rows.map(row => `<div>${escHtml(row.model)}${row.weight != null ? " · weight " + percent(row.weight) : ""}<b>${(100 * row.risk_score).toFixed(2)}% · ${row.risk_label === "risky" ? "Risky" : "Safe"}</b></div>
      <span class="${row.risk_label === "risky" ? "flagged" : ""}"><i style="width:${100 * row.risk_score}%"></i></span>`).join("")}
    <p>ML labels use a 50% cutoff. The final scan compares the higher of the rule score and the weighted ML score against the review threshold.</p></section>`;
}

function scoreDetails(result) {
  const m = result.metadata || {};
  const risky = result.risk_label === "risky";
  const score = percent(result.risk_score);
  if (m.summary_only) return `<div class="zg-score ${risky ? "flagged" : ""}"><b>${score}</b>
    <strong>${risky ? "Risky" : "Safe"} · Summary only</strong></div>`;
  const threshold = m.risk_threshold;
  const explanation = threshold == null ? "" :
    `The score ${risky ? "meets or exceeds" : "is below"} the ${percent(threshold)} review threshold.`;
  return `<div class="zg-score ${risky ? "flagged" : ""}">
    <b>${score}</b><div><strong>${risky ? "Risky" : "Safe"} · ${escHtml(result.severity)}</strong>
    <p>${explanation}</p></div></div>
    <div class="zg-meter"><span style="width:${Number(result.risk_score)*100}%"></span>
    ${threshold != null ? '<i style="left:'+Number(threshold)*100+'%"></i>' : ''}</div>
    <p>Rules ${percent(m.static_prediction?.risk_score)} · Model ${percent(m.ml_prediction?.risk_score)}</p>
    <p>${m.ml_prediction ? "The higher score determines the verdict." : "Only the rule score was available."} Severity reflects the strongest finding on flagged scans.</p>${modelComparison(m.ml_prediction)}`;
}

function showExplanation(result) {
  document.getElementById("explanation-panel").style.display = "";
  document.getElementById("exp-content").innerHTML = scoreDetails(result) + findingDetails(result, true);
}

function showHighlightedCode(code, vulnLines) {
  const container = document.getElementById("risky-code");
  const vulnNums = new Set(vulnLines.map(v => v.lineNum));
  const lines = code.split("\n");
 
  const snippetLines = vulnLines.length > 0
    ? lines.map((line,i)=>({line,origIdx:i+1})).filter((_, i) => {
        const ln = i + 1;
        return vulnNums.has(ln) || vulnNums.has(ln - 1) || vulnNums.has(ln + 1);
      }).map(({line,origIdx}) => {
        const vl = vulnLines.find(v => v.lineNum === origIdx);
        const cls = vl ? (vl.severity === "red" ? "highlight-red" : "highlight-yellow") : "";
        return `<div class="code-line ${cls}"><span class="line-num">${origIdx}</span><span class="line-code">${escHtml(line)}</span></div>`;
      })
    : [`<div class="code-line"><span class="line-num">—</span><span class="line-code" style="color:var(--neon-green)">No specific source line identified.</span></div>`];
 
  container.innerHTML = snippetLines.join("");
}
 
function escHtml(str) {
  return String(str ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}

function formatFindingName(value) {
  return String(value || "Risk indicator")
    .replace(/^logic:/, "")
    .replace(/^dangerous_call:/, "")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}
 
window.REALTIME_ALERTS = [];
 
let riskTotal = 0;
let alertRevision = 0;
let alertSource = "Loading saved alerts…";

function initAlerts() {
  const sync = () => refreshInsights({force: true});
  if ("BroadcastChannel" in window) {
    scanChannel = new BroadcastChannel("zeroguard-scans");
    scanChannel.onmessage = event => {
      if (event.data === "scan-saved") sync();
    };
  }
  window.addEventListener("online", sync);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) sync();
  });
  window.setInterval(() => {
    if (!document.hidden) refreshInsights();
  }, 3000);
  const pills = document.querySelectorAll("#page-alerts .pill");
  const refresh = () => renderAlerts(getFilteredAlerts());
  pills.forEach(pill => pill.addEventListener("click", () => {
    pills.forEach(other => other.classList.toggle("active", other === pill));
    refresh();
  }));
  document.getElementById("alert-search").addEventListener("input", refresh);
  refresh();
}

async function refreshAlertArchive(data) {
  const revision = ++alertRevision;
  riskTotal = Number(data.risky_count || 0);
  document.getElementById("alerts-count").textContent = riskTotal.toLocaleString();
  if (document.getElementById("page-alerts").classList.contains("hidden")) return;
  const rows = [];
  try {
    let offset = 0;
    while (offset < data.total_scans && rows.length < riskTotal) {
      const response = await fetch(API_BASE_URL + "/scans?limit=50&offset=" + offset, {cache:"no-store", signal:AbortSignal.timeout(10000)});
      if (!response.ok) throw Error("No archive");
      const page = await response.json();
      if (revision !== alertRevision) return;
      rows.push(...page.scans.filter(scan => scan.risk_label === "risky"));
      offset += page.scans.length;
      if (!page.more || !page.scans.length) break;
    }
    alertSource = rows.length < riskTotal ? "Older scans lack individual records." : "";
    renderRealtimeAlerts(rows);
  } catch {
    if (revision !== alertRevision) return;
    alertSource = "Archive unavailable. Showing recent risky scans only.";
    renderRealtimeAlerts(data.recent_alerts || []);
  }
}

function renderAlerts(data) {
  const list = document.getElementById("alerts-list");
  const alerts = Array.isArray(data) ? data : [];
  const available = window.REALTIME_ALERTS.length;
  document.getElementById("alert-status").textContent =
    `Showing ${alerts.length} of ${available} available alerts · ${riskTotal} risky scans in total. ${alertSource}`;
  if (!alerts.length) {
    list.textContent = available ? "No matches. Try All or clear your search."
      : riskTotal ? "No individual alerts available." : "No risky scans recorded.";
    return;
  }
  const expanded = new Set(Array.from(list.querySelectorAll("details[open]"), d => d.dataset.scan));
  list.innerHTML = alerts.map((a, i) => `
    <details class="zg-alert" data-scan="${escHtml(a.date)}" ${expanded.has(a.date) ? "open" : ""}>
    <summary class="alert-item">
      <div class="alert-severity ${a.level}">${a.icon}</div>
      <div class="alert-body">
        <div class="alert-file">${escHtml(a.file)}</div>
        <div class="alert-desc">${escHtml(a.type)} — ${escHtml(a.desc)}</div>
      </div>
      <div class="alert-meta">
        <span class="level-badge ${a.level}">${a.level.toUpperCase()}</span>
        <span class="alert-time">${a.time} · Details ▾</span>
      </div>
    </summary>
    <div class="zg-alert-content">${escHtml(new Date(a.date).toLocaleString())}
      ${a.scan.explanations?.length ? findingDetails(a.scan,true) : "<p>Only a summary was saved. Rescan for line details.</p>"}
    </div></details>
  `).join("");
}
 
let timelineChart = null;
let typesChart = null;
let modelAccuracyChart = null;
let modelPrecisionRecallChart = null;
let modelEvaluation = null;

function initInsights() {
  animatePerformanceBars();
}

function initModelLab() {
  const exportBtn = document.getElementById("export-evaluation-btn");
  if (exportBtn) exportBtn.addEventListener("click", exportModelEvaluationCsv);
}
 
async function refreshInsights({force = false} = {}) {
  if (insightsRefreshInFlight) {
    refreshQueued ||= force;
    return insightsRefreshInFlight;
  }
  const status = document.getElementById("alert-live");
  insightsRefreshInFlight = (async () => {
    const response = await fetch(API_BASE_URL + "/insights", {
      cache: "no-store", signal: AbortSignal.timeout(10000)
    });
    if (!response.ok) throw Error("Insights unavailable");
    const data = mergeLocalScanInsights(await response.json());
    const version = [data.total_scans, data.risky_count, data.recent_alerts?.[0]?.scanned_at].join("|");
    status.textContent = "Live";
    status.classList.remove("offline");
    if (!force && version === lastScanVersion) return;
    lastScanVersion = version;
    updateScanCounter(data);
    updateHistoryRiskStatus(data);
    const archive = refreshAlertArchive(data);
    try {
      renderTimelineChart(data.timeline || []);
      renderTypesChart(data.issue_type_counts || {});
      updateInsightStats(data);


    } catch (error) {
      console.warn("Chart refresh failed", error);
    }
    await archive;
    if (alertSource.startsWith("Archive unavailable")) lastScanVersion = null;
  })();
  try {
    await insightsRefreshInFlight;
  } catch {
    lastScanVersion = null;
    status.textContent = "Disconnected · retrying";
    status.classList.add("offline");
    document.getElementById("alert-status").textContent = "Updates paused. Showing the last available results.";
    document.getElementById("scan-count").title = "History unavailable.";
  } finally {
    insightsRefreshInFlight = null;
    if (refreshQueued) {
      refreshQueued = false;
      refreshInsights({force:true});
    }
  }
}

function renderRealtimeAlerts(alerts) {
  const source = Array.isArray(alerts) ? alerts : [];
  const mapped = source.filter(item => item.risk_label === "risky").map((item) => ({
    scan: item, date: item.scanned_at,
    file: item.filename || "snippet",
    type: item.explanations?.[0]?.title || formatFindingName(item.top_issue || "risk"),
    level: item.severity || "low",
    time: formatRelativeTime(item.scanned_at),
    icon: item.severity === "critical" ? "!" : "i",
    desc: `${Math.round((item.risk_score || 0) * 100)}% risk, ${item.issue_count || 0} issue(s), ${item.language}`,
  }));
  window.REALTIME_ALERTS = mapped;
  renderAlerts(getFilteredAlerts());
}

function getFilteredAlerts() {
  const activeFilter = document.querySelector("#page-alerts .pill.active")?.dataset.filter || "all";
  const query = document.getElementById("alert-search")?.value.toLowerCase() || "";
  return (window.REALTIME_ALERTS || []).filter((alert) => {
    const matchesFilter = activeFilter === "all" || alert.level === activeFilter;
    const matchesSearch = !query ||
      alert.level.includes(query) ||
      alert.file.toLowerCase().includes(query) ||
      alert.type.toLowerCase().includes(query) ||
      alert.desc.toLowerCase().includes(query);
    return matchesFilter && matchesSearch;
  });
}

function formatRelativeTime(iso) {
  const scanned = new Date(iso).getTime();
  if (!Number.isFinite(scanned)) return "just now";
  const seconds = Math.max(0, Math.floor((Date.now() - scanned) / 1000));
  if (seconds < 60) return `${seconds}s ago`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  return `${Math.floor(minutes / 60)} hr ago`;
}

function chartDefaults() {
  return {
    responsive: true,
    plugins: {
      legend: { labels: { color: "#6e8aab", font: { family: "'JetBrains Mono'" } } },
    },
    scales: {
      x: { ticks: { color: "#3d5875" }, grid: { color: "rgba(17,34,64,0.8)" } },
      y: { ticks: { color: "#3d5875" }, grid: { color: "rgba(17,34,64,0.8)" } },
    },
  };
}
 
function renderTimelineChart(timeline = []) {
  const ctx = document.getElementById("chart-timeline");
  if (!ctx) return;
  const hasScans = timeline.some((item) => [item.critical, item.high, item.medium, item.low].some((count) => Number(count || 0) > 0));
  const empty = document.getElementById("timeline-empty");
  ctx.hidden = !hasScans;
  if (empty) empty.hidden = hasScans;
  if (!hasScans) return;
  const labels = timeline.map((item) => item.label);
  const config = {
    type: "line",
    data: {
      labels: labels.length ? labels : ["No scans yet"],
      datasets: [
        {
          label: "Critical",
          data: timeline.length ? timeline.map((item) => item.critical || 0) : [0],
          borderColor: "#ff3366", backgroundColor: "rgba(255,51,102,0.1)",
          tension: 0.4, fill: true, borderWidth: 2,
        },
        {
          label: "High",
          data: timeline.length ? timeline.map((item) => item.high || 0) : [0],
          borderColor: "#ff9900", backgroundColor: "rgba(255,153,0,0.08)",
          tension: 0.4, fill: true, borderWidth: 2,
        },
        {
          label: "Medium",
          data: timeline.length ? timeline.map((item) => item.medium || 0) : [0],
          borderColor: "#00cfff", backgroundColor: "rgba(0,207,255,0.07)",
          tension: 0.4, fill: true, borderWidth: 2,
        },
      ],
    },
    options: chartDefaults(),
  };
  if (timelineChart) {
    timelineChart.data = config.data;
    timelineChart.update();
  } else if (typeof Chart === "undefined") {
    renderFallbackTimelineHtml(ctx, config.data);
  } else {
    timelineChart = new Chart(ctx, config);
  }
}
 
function renderTypesChart(issueCounts = {}) {
  const ctx = document.getElementById("chart-types");
  if (!ctx) return;
  const entries = Object.entries(issueCounts).filter(([,n])=>n>0).sort((a,b)=>b[1]-a[1]);
  const total = entries.reduce((sum,[,n])=>sum+n,0);
  const colors = ["#00cfff","#ad93ff","#ffcb47","#ff6588","#36dab2","#ff994d","#7eabff","#e998d8"];
  const labels = entries.map(([key])=>formatFindingName(key).replace(/^Ml /,"ML "));
  const list = document.getElementById("finding-counts");
  list.innerHTML = entries.map(([,n],i)=>{
    const share = 100*n/total;
    return `<div class="finding-count" style="--series:${colors[i%colors.length]}">
      <span>${escHtml(labels[i])}</span><strong>${n}</strong><span>${Number(share.toFixed(1))}%</span>
      <div><i style="width:${share}%"></i></div>
    </div>`;
  }).join("") || "<p>Run a code scan to populate findings.</p>";
  ctx.parentElement.hidden = !total || typeof Chart === "undefined";
  if (ctx.parentElement.hidden) return;
  const data = {labels,datasets:[{data:entries.map(([,n])=>n),backgroundColor:colors,borderColor:"#080f1f",borderWidth:2}]};
  if (typesChart) {
    typesChart.data = data;
    typesChart.update();
  } else {
    typesChart = new Chart(ctx, {type:"doughnut", data, options:{
      responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}
    }});
  }
}

async function refreshModelLab() {
  try {
    const response = await fetch(`${API_BASE_URL}/ml/experiments`);
    if (!response.ok) throw new Error(`Model metrics returned ${response.status}`);
    const data = await response.json();
    const trained = (data.metrics || []).filter((item) => item.status === "trained");
    renderModelAccuracyChart(trained);
    renderModelPrecisionRecallChart(trained);
    renderModelSummary(data, trained);
    updatePerformanceMetrics(data);
    renderAugmentationSummary(data);
    await refreshModelEvaluation();
  } catch (error) {
    const summary = document.getElementById("model-summary");
    if (summary) summary.innerHTML = `<div class="model-note">Model metrics are unavailable. Start the backend and train the models first.</div>`;
  }
}

async function refreshModelEvaluation() {
  const summary = document.getElementById("evaluation-summary");
  const tbody = document.getElementById("evaluation-cases-body");
  const exportBtn = document.getElementById("export-evaluation-btn");
  if (!summary || !tbody) return;
  try {
    const response = await fetch(`${API_BASE_URL}/ml/evaluation`);
    if (!response.ok) throw new Error(`Evaluation cases returned ${response.status}`);
    modelEvaluation = await response.json();
    const cases = modelEvaluation.cases || [];
    summary.textContent = modelEvaluation.total_test_cases > 0
      ? `${modelEvaluation.reconstructed ? "Reconstructed split · " : ""}${modelEvaluation.model} · ${modelEvaluation.total_errors.toLocaleString()} actual errors across ${modelEvaluation.total_test_cases.toLocaleString()} held-out cases. Showing ${cases.length} error and reference cases${modelEvaluation.errors_truncated ? "; error list capped at 200" : ""}.`
      : "Individual test predictions are unavailable for this model.";
    tbody.replaceChildren();
    if (!cases.length) {
      const row = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = 7;
      cell.textContent = "No rows to export. Aggregate metrics may still be available.";
      row.append(cell);
      tbody.append(row);
    } else {
      for (const item of cases) {
        const row = document.createElement("tr");
        const values = [item.case_id, item.language, item.true_label, item.predicted_label,
          `${(Number(item.predicted_probability || 0) * 100).toFixed(1)}%`, item.error_type || "—"];
        for (const value of values) {
          const cell = document.createElement("td");
          cell.textContent = value;
          if (value === "FN" || value === "FP") cell.className = "evaluation-error";
          row.append(cell);
        }
        const codeCell = document.createElement("td");
        const code = document.createElement("code");
        code.textContent = item.code_snippet || "";
        codeCell.append(code);
        row.append(codeCell);
        tbody.append(row);
      }
    }
    if (exportBtn) exportBtn.disabled = !cases.length;
  } catch (error) {
    modelEvaluation = null;
    summary.textContent = "Held-out evaluation cases are unavailable. Train a model first, then refresh Model Lab.";
    tbody.replaceChildren();
    if (exportBtn) exportBtn.disabled = true;
  }
}

function exportModelEvaluationCsv() {
  const cases = modelEvaluation?.cases || [];
  if (!cases.length) return;
  const headers = ["case_id", "language", "true_label", "predicted_label", "predicted_probability", "error_type", "code_snippet"];
  const csvCell = (value) => `"${String(value ?? "").replace(/"/g, '""')}"`;
  const rows = [headers, ...cases.map((item) => headers.map((key) => item[key] ?? ""))];
  const blob = new Blob([rows.map((row) => row.map(csvCell).join(",")).join("\r\n")], { type: "text/csv;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "zeroguard-heldout-evaluation.csv";
  link.click();
  URL.revokeObjectURL(link.href);
}

function comparisonOptions(showLegend) {
  return {
    responsive:true, maintainAspectRatio:false, indexAxis:"y",
    plugins:{ legend:{display:showLegend, labels:{color:"#c1d7ef"}} },
    scales:{ x:{min:0,max:100,ticks:{color:"#a7c1de",callback:v=>v+"%"}},
             y:{ticks:{color:"#c1d7ef",autoSkip:false,callback:function(v) {
               return this.getLabelForValue(v).split(" ");
             }}} }
  };
}

function renderModelAccuracyChart(metrics = []) {
  const ctx = document.getElementById("chart-model-accuracy");
  if (!ctx) return;
  const labels = metrics.map((item) => item.model);
  const values = metrics.map((item) => Number((item.accuracy * 100).toFixed(2)));
  const config = {
    type: "bar",
    data: {
      labels,
      datasets: [{
        label: "Accuracy %",
        data: values,
        backgroundColor: ["#00cfff", "#9d7fff", "#ffcc00", "#ff3366", "#00ff88"],
        borderRadius: 6,
      }],
    },
    options: comparisonOptions(false),
  };
  if (modelAccuracyChart) {
    modelAccuracyChart.data = config.data;
    modelAccuracyChart.update();
  } else if (typeof Chart !== "undefined") {
    modelAccuracyChart = new Chart(ctx, config);
  } else {
    renderModelMetricFallback(ctx, labels, values, "Accuracy");
  }
}

function renderModelPrecisionRecallChart(metrics = []) {
  const ctx = document.getElementById("chart-model-pr");
  if (!ctx) return;
  const labels = metrics.map((item) => item.model);
  const config = {
    type: "bar",
    data: {
      labels,
      datasets: [
        { label: "Precision", data: metrics.map((item) => Number((item.precision * 100).toFixed(2))), backgroundColor: "#9d7fff", borderRadius: 5 },
        { label: "Recall", data: metrics.map((item) => Number((item.recall * 100).toFixed(2))), backgroundColor: "#00ff88", borderRadius: 5 },
      ],
    },
    options: comparisonOptions(true),
  };
  if (modelPrecisionRecallChart) {
    modelPrecisionRecallChart.data = config.data;
    modelPrecisionRecallChart.update();
  } else if (typeof Chart !== "undefined") {
    modelPrecisionRecallChart = new Chart(ctx, config);
  } else {
    renderModelMetricFallback(ctx, labels, metrics.map((item) => Number((item.precision * 100).toFixed(2))), "Precision");
  }
}

function renderModelMetricFallback(canvas, labels, values, label) {
  canvas.style.display = "none";
  let box = canvas.parentElement.querySelector(".zg-model-fallback");
  if (!box) {
    box = document.createElement("div");
    box.className = "zg-model-fallback model-summary";
    canvas.parentElement.appendChild(box);
  }
  box.innerHTML = labels.map((name, index) => `
    <div class="model-summary-row"><span>${escHtml(name)}</span><strong>${label}: ${values[index] || 0}%</strong></div>
  `).join("") || `<div class="model-note">No trained model metrics available.</div>`;
}

function renderModelSummary(data, metrics = []) {
  const box = document.getElementById("model-summary");
  if (!box) return;
  const best = data.best_model || "not trained";
  const bestMetric = metrics.find((item) => item.model === best);
  const trainedAt = data.trained_at ? new Date(data.trained_at).toLocaleDateString() : "Unknown";
  const summaryNote = data.summary_source === "saved_benchmark"
    ? `Showing saved MegaVul benchmark metrics from ${escHtml(trainedAt)}. This deployment has summary data only; model weights and held-out examples are not loaded.`
    : "Metrics use a held-out split of the selected labeled dataset. Small datasets are for demonstration only.";
  box.innerHTML = `
    <div class="model-summary-row"><span>Last recorded run</span><strong>${escHtml(trainedAt)}</strong></div>
    <div class="model-summary-row"><span>Dataset size</span><strong>${Number(data.dataset_size || 0).toLocaleString()}</strong></div>
    <div class="model-summary-row"><span>Training rows</span><strong>${Number(data.train_size || 0).toLocaleString()}</strong></div>
    <div class="model-summary-row"><span>Testing rows</span><strong>${Number(data.test_size || 0).toLocaleString()}</strong></div>
    <div class="model-summary-row"><span>Best model</span><strong>${escHtml(best)}</strong></div>
    <div class="model-summary-row"><span>Best individual accuracy</span><strong>${bestMetric ? `${(bestMetric.accuracy * 100).toFixed(2)}%` : "N/A"}</strong></div>
    <div class="model-note">${summaryNote}</div>
  `;
}

function renderAugmentationSummary(data) {
  const box = document.getElementById("augmentation-summary");
  if (!box) return;
  const notes = data.augmentation_notes || [];
  const codebert = (data.transformer_status || {}).codebert || "not checked";
  box.innerHTML = `
    ${notes.length ? notes.map((note) => `<div class="model-note">${escHtml(note)}</div>`).join("") : `<div class="model-note">No GAN-style augmentation was used in the latest training run.</div>`}
    <div class="model-note">CodeBERT status: ${escHtml(codebert)}</div>
    <div class="model-note">Metrics update after a successful MegaVul training run is committed and the backend redeploys.</div>
  `;
}

function fallbackBox(canvas, className) {
  canvas.style.display = "none";
  let box = canvas.parentElement.querySelector("." + className);
  if (!box) {
    box = document.createElement("div");
    box.className = className;
    canvas.parentElement.appendChild(box);
  }
  box.style.cssText = "display:flex;flex-direction:column;gap:10px;padding:12px 4px 4px";
  return box;
}

function renderFallbackTimelineHtml(canvas, data) {
  const box = fallbackBox(canvas, "zg-fallback-timeline");
  const max = Math.max(1, ...data.datasets.flatMap((set) => set.data));
  box.innerHTML = data.labels.map((label, index) => {
    const critical = data.datasets[0].data[index] || 0;
    const high = data.datasets[1].data[index] || 0;
    const medium = data.datasets[2].data[index] || 0;
    const total = critical + high + medium;
    const width = Math.max(4, Math.round((total / max) * 100));
    return `
      <div style="display:grid;grid-template-columns:80px 1fr 36px;align-items:center;gap:10px;font-family:var(--font-mono);font-size:.72rem;color:var(--text-muted)">
        <span>${escHtml(String(label).slice(5))}</span>
        <div style="height:10px;background:#081225;border:1px solid var(--border);border-radius:999px;overflow:hidden">
          <div style="height:100%;width:${width}%;background:linear-gradient(90deg,#ff3366,#ff9900,#00cfff)"></div>
        </div>
        <span>${total}</span>
      </div>
    `;
  }).join("");
}

function animatePerformanceBars() {
  document.querySelectorAll(".perf-bar").forEach((bar) => {
    const val = parseFloat(bar.dataset.val);
    setTimeout(() => { bar.style.width = val + "%"; }, 200);
  });
}

function updateInsightStats(data) {
  const stats = document.querySelectorAll("#page-insights .stat-item");
  const values = [
    data.total_scans || 0,
    data.risky_count || 0,
    data.severity_counts?.critical || 0,
    data.safe_count || 0,
  ];
  stats.forEach((item, index) => {
    const num = item.querySelector(".stat-num");
    if (num) num.textContent = Number(values[index] || 0).toLocaleString();
  });
  const note = document.getElementById("insight-scan-note");
  if (note) {
    note.textContent = data.insights_source === "browser"
      ? "These counts cover up to 30 days in this browser. Code and filenames are not stored; full shared history needs persistent backend storage."
      : data.insights_source === "empty"
        ? "No scans recorded yet. Run a code scan to populate Insights."
        : "Showing scans available in backend history.";
  }
}

async function loadPerformance() {
  try {
    const response = await fetch(API_BASE_URL + "/ml/experiments", {cache:"no-store"});
    if (!response.ok) throw Error();
    updatePerformanceMetrics(await response.json());
  } catch {
    updatePerformanceMetrics({});
  }
}

function updatePerformanceMetrics(data) {
  const trained = (data.metrics || []).filter(row => row.status === "trained");
  const best = trained.find(row => row.model === data.best_model);
  document.getElementById("performance-source").textContent = best
    ? best.model + " · " + Number(data.test_size).toLocaleString() + " held-out cases"
    : "No held-out metrics available.";
  const keys = ["f1_score","accuracy","precision","recall","roc_auc"];
  document.querySelectorAll("#page-insights .perf-item").forEach((item,index) => {
    const value = best?.[keys[index]];
    const bar = item.querySelector(".perf-bar");
    bar.dataset.val = String((value ?? 0)*100);
    bar.style.width = bar.dataset.val + "%";
    item.querySelector(".perf-val").textContent = value == null ? "—" : percent(value);
  });
  const comparisonTable = trained.length ?
    '<table><thead><tr><th>Model</th><th>Scan status</th><th>Accuracy</th><th>Precision</th><th>Recall</th><th>F1</th><th>ROC AUC</th></tr></thead><tbody>' +
    trained.map(m => '<tr><th>'+escHtml(m.model)+'</th><td>'+(data.active_models?.includes(m.model) ? 'Active' : 'Metrics only')+'</td>'+["accuracy","precision","recall","f1_score","roc_auc"].map(k =>
      '<td>'+percent(m[k])+'</td>').join("")+'</tr>').join("")+'</tbody></table>' : "";
  document.getElementById("metric-values").innerHTML = comparisonTable;
  document.getElementById("insight-model-values").innerHTML = comparisonTable || "No trained model metrics available.";
}

let explainDone = false;


function initExplainability() {
  updateExplainabilityFromAnalysis(latestAnalysis);
}

function triggerExplainCharts() {
  if (explainDone) return;
  explainDone = true;
  setTimeout(renderFeatureChart, 100);
}
 
function renderFeatureChart() {
  const box = document.getElementById("chart-features");
  const features = getExplainabilityFeatures();
  if (!features.length) {
    box.textContent = latestAnalysis ? "No positive feature values recorded." : "Run a scan to see measured features.";
    return;
  }
  box.innerHTML = features.map(({label, value}) =>
    `<div style="display:flex;justify-content:space-between;gap:10px;padding:8px 0">
      <span>${escHtml(label)}</span><b class="accent">${value}</b></div>`).join("") +
    '<p style="color:var(--text-muted)">These values describe the code. They are separate from the risk percentage.</p>';
}

function animateSHAP() {
  const shap = document.getElementById("shap-bars");
  if (!shap) return;
  const features = getExplainabilityContributions();
  if (!features.length) {
    shap.innerHTML = `<div style="color:var(--text-dim);font-family:var(--font-mono);font-size:.78rem;text-align:center;padding:20px">No rule weights available for this scan.</div>`;
    return;
  }
  shap.innerHTML = features.map(f => `
    <div class="shap-item">
      <span class="shap-label">${f.label}</span>
      <div class="shap-bar-wrap"><div class="shap-bar ${f.cls}" style="width:0%" data-w="${f.pct}%"></div></div>
      <span class="shap-val">${f.val}</span>
    </div>
  `).join("");
  setTimeout(() => {
    shap.querySelectorAll(".shap-bar").forEach(b => { b.style.width = b.dataset.w; });
  }, 200);
}

function updateExplainabilityFromAnalysis(result) {
  const models = document.getElementById("explain-models");
  models.innerHTML = modelComparison(result?.metadata?.ml_prediction);
  if (result && !models.innerHTML) {
    models.textContent = "This scan has no individual model scores. Run a new scan to compare models.";
  }
  updateReasoningBlocks(result);
  renderFeatureChart();
  animateSHAP();
}

function updateReasoningBlocks(result) {
  const container = document.querySelector("#page-explainability .reasoning-blocks");
  if (!container) return;
  const explanations = groupedFindings(result);
  if (!explanations.length) {
    container.innerHTML = `
      <div class="reason-block medium">
        <div class="reason-icon">i</div>
        <div class="reason-body">
          <h4>${result ? "No specific finding" : "No scan selected"}</h4>
          <p>${result ? escHtml(reviewAdvice(result.language)) : "Scan a file to see findings."}</p>
        </div>
      </div>
    `;
    return;
  }
  container.innerHTML = explanations.map((item) => `
    <div class="reason-block ${escHtml(item.severity)}">
      <div class="reason-icon">${item.severity === "critical" ? "!" : "i"}</div>
      <div class="reason-body">
        <h4>${escHtml(item.title || formatFindingName(item.feature))}</h4>
        <p>${escHtml(item.evidence)} Recommendation: ${escHtml(item.recommendation)}</p>
      </div>
    </div>
  `).join("");
}

function getExplainabilityFeatures() {
  const features = latestAnalysis?.top_features || [];
  return features.slice(0, 7).map((item) => ({
    label: formatFindingName(item.name || "feature"),
    value: Number(item.value || 0),
  })).filter((item) => item.value > 0);
}

function groupedFindings(result) {
  const groups = new Map();
  for (const item of result?.explanations || []) {
    const reason = item.evidence.replace(/\s*\(line \d+\)$/, "");
    const key = JSON.stringify([item.feature, reason, item.recommendation, item.severity, item.contribution]);
    if (!groups.has(key)) groups.set(key, {...item, evidence:reason, lines:new Set()});
    const line = item.line || Number(item.evidence.match(/\(line (\d+)\)/)?.[1]);
    if (line) groups.get(key).lines.add(line);
  }
  return Array.from(groups.values(), item => ({
    ...item, evidence:item.evidence + (item.lines.size ? " (lines " + [...item.lines].join(", ") + ")" : "")
  }));
}

function getExplainabilityContributions() {
  const explanations = groupedFindings(latestAnalysis).filter(x=>x.feature !== "ml_model_risk_signal");
  return explanations.map((item) => {
    const pct = Math.min(100, Math.max(5, Math.round(Math.abs(Number(item.contribution || 0)) * 100)));
    return {
      label: escHtml(item.title || formatFindingName(item.feature)),
      val: `${Number(item.contribution || 0) >= 0 ? "+" : "-"}${Math.abs(Number(item.contribution || 0)).toFixed(2)}`,
      pct,
      cls: Number(item.contribution || 0) >= 0 ? "shap-pos" : "shap-neg",
    };
  });
}
 
let archiveOffset = 0;
let archiveRequest = 0;
let selectedReport;
function updateReportFromAnalysis(result) {
  selectedReport = result;
  const meta = result.metadata || {};
  const date = result.scanned_at || meta.scanned_at;
  document.getElementById("report-id").textContent = meta.scan_id ? "ZG-" + meta.scan_id.slice(0,10) : "Legacy scan";
  document.getElementById("report-date").textContent = date ? new Date(date).toLocaleString() : "Unavailable";
  document.getElementById("report-severity").textContent = result.severity.toUpperCase();
  document.getElementById("report-severity").style.color = result.risk_label === "safe" ? "var(--neon-green)" : "var(--neon-red)";
  document.getElementById("report-summary").innerHTML =
    `<strong>${escHtml(result.filename || "Pasted snippet")} · ${escHtml(result.language)}</strong>
    <p>${escHtml(meta.line_count ?? "Unknown")} lines · ${result.explanations.length} findings · ${escHtml(meta.model || "Local analyzer")}</p>` + scoreDetails(result);
  document.getElementById("report-exploit").innerHTML = findingDetails(result, false);
  if (meta.summary_only) {
    document.getElementById("report-summary").innerHTML = scoreDetails(result) +
      escHtml(result.filename || "Snippet") + " · " + escHtml(result.language) + " · " +
      Number(result.issue_count) + " findings · " + escHtml(formatFindingName(result.top_issue));
    document.getElementById("report-fixes").textContent = "No remediation details were retained.";
    document.getElementById("secure-code").textContent = "Rescan the original file for a full report.";
    document.getElementById("save-report").disabled = false;
    return;
  }
  const steps = [...new Set(result.explanations.map(x=>x.recommendation))];
  if (!steps.length) steps.push(reviewAdvice(result.language));
  document.getElementById("report-fixes").innerHTML = steps.map((step,i) =>
    `<div class="fix-step"><div class="step-num">${i+1}</div><div class="step-text">${escHtml(step)}</div></div>`).join("");
  const fix = result.remediation || {};
  document.getElementById("secure-code").textContent = [
    fix.patch_template || fix.secure_pattern || fix.summary,
    "Review changes and repeat the original test. Compare both behavior and findings.",
    meta.remediation_provider === "gemini" ? "AI suggestions can be incorrect. Verify before using them." : ""
  ].filter(Boolean).join("\n\n");
  document.getElementById("save-report").disabled = false;
}

async function loadArchive(offset=0) {
  const id = ++archiveRequest;
  const select = document.getElementById("saved-scans");
  const status = document.getElementById("archive-status");
  try {
    const response = await fetch(API_BASE_URL + "/scans?limit=20&offset=" + offset, {cache:"no-store", signal:AbortSignal.timeout(10000)});
    if (!response.ok) throw Error();
    const {scans,more} = await response.json();
    if (id !== archiveRequest) return;
    archiveOffset = offset;
    select.replaceChildren();
    scans.forEach((s,i) => select.add(new Option(
      [new Date(s.scanned_at).toLocaleString(),s.language,s.filename || "Snippet",percent(s.risk_score),s.risk_label].join(" · "), i)));
    select.disabled = !scans.length;
    select.onchange = () => updateReportFromAnalysis(scans[select.selectedIndex]);
    document.getElementById("older").disabled = !more;
    document.getElementById("newer").disabled = !offset;
    status.textContent = scans.length ? "Scans " + (offset+1) + "–" + (offset+scans.length) + " · newest first" : "No saved reports yet";
    if (scans.length) updateReportFromAnalysis(scans[0]);
    if (scans.some(s=>s.metadata?.summary_only)) status.textContent += " · Older scans may have only summary data.";
  } catch {
    if (id === archiveRequest) status.textContent = "Archive unavailable. Restart the updated local API to browse saved reports.";
  }
}

function initReport() {
  document.getElementById("report-summary").textContent = "Scan a file to generate a report.";
  document.getElementById("older").onclick = () => loadArchive(archiveOffset+20);
  document.getElementById("newer").onclick = () => loadArchive(Math.max(0,archiveOffset-20));
  document.getElementById("save-report").onclick = () => {
    if (!selectedReport) return;
    const text = "ZeroGuard scan report\n" + document.querySelector(".report-meta").innerText +
                 "\n\n" + document.getElementById("report-body").innerText;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([text],{type:"text/plain;charset=utf-8"}));
    link.download = document.getElementById("report-id").textContent + ".txt";
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  };
}

const SAMPLE_CODE = `#include <stdio.h>
#include <string.h>
#include <stdlib.h>
 
/* VULNERABLE CODE — FOR DEMONSTRATION ONLY */
 
void processInput(char *input) {
    char buffer[64];
    strcpy(buffer, input);  // CWE-121: Buffer Overflow
    printf(buffer);         // CWE-134: Format String Vuln
    system(buffer);         // CWE-78: Command Injection
}
 
int authenticate(char *user, char *pass) {
    char query[128];
    sprintf(query, "SELECT * FROM users WHERE user='%s' AND pass='%s'", user, pass);
    // CWE-89: SQL Injection — unsanitized input in query
    return db_execute(query);
}
 
char* getUserData(int id) {
    char *buf = malloc(32);
    // Missing: free(buf) — CWE-401: Memory Leak
    gets(buf);  // CWE-120: Buffer Overflow via gets()
    return buf;
}
 
int main(int argc, char *argv[]) {
    if (argc > 1) {
        processInput(argv[1]);
        authenticate(argv[2], argv[3]);
    }
    return 0;
}`;
 

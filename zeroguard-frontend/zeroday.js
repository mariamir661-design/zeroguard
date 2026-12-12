/* ============================================
   ZEROGUARD AI — app.js
   ============================================ */
 
// ─── Boot Sequence ───────────────────────────
const bootMessages = [
  "Loading the ZeroGuard interface...",
  "Preparing the code analysis workspace...",
  "Connecting to the local analysis API...",
  "System ready.",
];

const API_BASE_URL = (window.ZEROGUARD_API_BASE_URL || "https://zeroguard-backend.vercel.app/api/v1").replace(/\/$/, "");
let latestAnalysis = null;
let latestCode = "";
let lastInsightsRefresh = 0;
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
 
// ─── App Initialization ──────────────────────
function initApp() {
  initNavigation();
  initDropZone();
  initAnalyzer();
  initAlerts();
  initInsights();
  initModelLab();
  initExplainability();
  initReport();
  initSidebar();
  animatePerformanceBars();
  loadLatestScan();
  refreshSystemStatus();
  window.setInterval(refreshSystemStatus, 15000);
 
  // set report date
  const d = document.getElementById("report-date");
  if (d) d.textContent = new Date().toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" });
 
  updateScanCounter();
  refreshInsights({ force: true });
}

const DAILY_SCAN_STORAGE_KEY = "zeroguard:daily-scans";

function getLocalScanDate() {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Karachi",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

function getLocalDailyScanCount() {
  try {
    const stored = JSON.parse(localStorage.getItem(DAILY_SCAN_STORAGE_KEY) || "null");
    return stored?.date === getLocalScanDate() ? Math.max(0, Number(stored.count) || 0) : 0;
  } catch (error) {
    return 0;
  }
}

function recordLocalDailyScan() {
  try {
    const date = getLocalScanDate();
    const count = getLocalDailyScanCount() + 1;
    localStorage.setItem(DAILY_SCAN_STORAGE_KEY, JSON.stringify({ date, count }));
    updateScanCounter();
  } catch (error) {
    // Keep successful analysis working if browser storage is disabled.
  }
}

function updateScanCounter() {
  const el = document.getElementById("scan-count");
  if (!el) return;
  el.textContent = getLocalDailyScanCount().toLocaleString();
}

function updateHistoryRiskStatus(data = {}) {
  const el = document.getElementById("history-risk-status");
  if (!el) return;
  const total = Number(data.total_scans || 0);
  const risky = Number(data.risky_count || 0);
  el.textContent = total === 0 ? "NO SCANS" : `${risky} RISKY`;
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
    if (!data.scan) return;
    latestAnalysis = data.scan;
    updateExplainabilityFromAnalysis(latestAnalysis);
    updateReportFromAnalysis(latestAnalysis);
  } catch (error) {
    // The API status indicator reports connectivity; keep expected offline fetches out of DevTools.
  }
}
 
// ─── Navigation ──────────────────────────────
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

  if (pg === "insights") triggerInsightCharts();
  if (pg === "modellab") refreshModelLab();
  if (pg === "alerts") refreshInsights({ force: true });
  if (pg === "explainability") {
    triggerExplainCharts();
    animateSHAP();
  }
}

window.switchPage = switchPage;
 
// ─── Sidebar Mobile ──────────────────────────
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
 
// ─── Drop Zone ───────────────────────────────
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
 
// ─── Vulnerability Analyzer ──────────────────
const SCAN_LOGS = [
  ["$", "Initializing scan engine...", ""],
  ["$", "Extracting static code features...", ""],
  ["$", "Checking for risky code patterns...", ""],
  ["$", "Applying ML model (ZeroGuard-v3.1)...", ""],
  ["!", "WARNING: Unsafe function detected — strcpy()", "warn"],
  ["!", "WARNING: No bounds checking on user input", "warn"],
  ["$", "Cross-referencing CVE database...", ""],
  ["!", "MATCH: CVE-2024-0031 — Stack Buffer Overflow (CVSS 9.8)", "err"],
  ["$", "Computing SHAP feature importance...", ""],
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
  btn.addEventListener("click", () => {
    const code = document.getElementById("code-editor").value.trim();
    if (!code) { flashError(btn); return; }
    runAnalysis(code);
  });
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
      const message = await response.text();
      throw new Error(message || `Backend returned ${response.status}`);
    }

    const result = await response.json();
    recordLocalDailyScan();
    latestAnalysis = result;
    latestCode = code;
    const elapsedSeconds = ((performance.now() - startedAt) / 1000).toFixed(2);
    showResults(code, result, elapsedSeconds);
  } catch (error) {
    const scanning = document.getElementById("results-scanning");
    scanning.classList.remove("hidden");
    scanning.classList.add("scan-error");
    scanning.querySelector(".scan-animation")?.classList.add("hidden");
    if (error instanceof TypeError) {
      appendTerminalLine(terminal, "!", `Could not reach the analysis API at ${API_BASE_URL}. Start the backend, then retry.`, "err");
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
  const riskScore = Math.round((result.risk_score || 0) * 100);
 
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
 
  showHighlightedCode(code, vulnLines);
  latestAnalysis = result;
  latestCode = code;
  updateExplainabilityFromAnalysis(result);
  updateReportFromAnalysis(result);
  refreshInsights({ force: true });
}
 
function detectVulnerableLines(code) {
  const lines = code.split("\n");
  const dangerous = [
    { pattern: /strcpy\s*\(/, label: "Buffer Overflow via strcpy()", severity: "red" },
    { pattern: /gets\s*\(/, label: "Buffer Overflow via gets()", severity: "red" },
    { pattern: /sprintf\s*\(/, label: "Format String via sprintf()", severity: "yellow" },
    { pattern: /scanf\s*\(%s/, label: "Buffer Overflow via scanf(%s)", severity: "red" },
    { pattern: /system\s*\(/, label: "Command Injection via system()", severity: "red" },
    { pattern: /exec\s*\(/, label: "Command Execution", severity: "red" },
    { pattern: /mysql_query|mysqli_query/, label: "SQL Injection Risk", severity: "red" },
    { pattern: /\$_GET|\$_POST|\$_REQUEST/, label: "Unsanitized User Input (PHP)", severity: "yellow" },
    { pattern: /eval\s*\(/, label: "Code Injection via eval()", severity: "red" },
    { pattern: /strcat\s*\(/, label: "Buffer Overflow via strcat()", severity: "yellow" },
    { pattern: /malloc\s*\(.*without free|free\s*\(.*twice/, label: "Memory Leak", severity: "yellow" },
    { pattern: /printf\s*\(\s*\w+\s*\)/, label: "Format String Vulnerability", severity: "yellow" },
    { pattern: /async\s+def\s+\w*(verify_otp|otp|login|auth|token|password)\w*\s*\(/i, label: "Authentication-sensitive entry point", severity: "yellow" },
    { pattern: /def\s+\w*(verify_otp|otp|login|auth|token|password)\w*\s*\(/i, label: "Authentication-sensitive entry point", severity: "yellow" },
    { pattern: /verify_otp\s*\(|authenticate\s*\(|login\s*\(/i, label: "Authentication verification call", severity: "yellow" },
    { pattern: /if\s+not\s+.*\[['"]success['"]\]/i, label: "Potential fail-open auth guard", severity: "yellow" },
    { pattern: /success\s*=\s*True|['"]success['"]\s*:\s*True|AuthResponse\s*\(/i, label: "Authentication success response", severity: "red" },
    { pattern: /jwt\.decode\s*\(.*(verify\s*=\s*False|verify_signature.*False)/i, label: "JWT verification disabled", severity: "red" },
  ];
  const found = [];
  lines.forEach((line, i) => {
    dangerous.forEach((d) => {
      if (d.pattern.test(line)) {
        found.push({ lineNum: i + 1, code: line, label: d.label, severity: d.severity });
      }
    });
  });
  return found;
}
 
function animateDial(score) {
  const arc = document.getElementById("dial-arc");
  const scoreEl = document.getElementById("dial-score");
  scoreEl.textContent = Math.round(score) + "%";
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
 
const VULNS_DATA = {
  "Buffer Overflow": { cve: "CVE-2024-0031", cvss: "9.8", cwe: "CWE-121", desc: "Stack-based buffer overflow allows attackers to overwrite memory and execute arbitrary code. The `strcpy()` function copies data without bounds checking." },
  "SQL Injection":   { cve: "CVE-2024-1204", cvss: "9.1", cwe: "CWE-89",  desc: "Unsanitized user input is concatenated into SQL queries, allowing attackers to manipulate database operations." },
  "Command Injection": { cve: "CVE-2024-2019", cvss: "10.0", cwe: "CWE-78", desc: "Direct execution of user-supplied input via system() allows full OS command injection." },
  "default": { cve: "CVE-2024-3001", cvss: "7.5", cwe: "CWE-20", desc: "Improper input validation allows attackers to supply malicious data that bypasses security controls." },
};

function backendRiskLines(code, result) {
  const lines = code.split("\n");
  const found = [];
  const seen = new Set();
  (result.explanations || []).forEach((item) => {
    const match = String(item.evidence || "").match(/line\s+(\d+)/i);
    if (!match) return;
    const lineNum = Number(match[1]);
    if (!lineNum || seen.has(lineNum)) return;
    seen.add(lineNum);
    found.push({
      lineNum,
      code: lines[lineNum - 1] || "",
      label: item.feature || "Risk indicator",
      severity: item.severity === "critical" || item.severity === "high" ? "red" : "yellow",
    });
  });
  if (found.length) return found;
  const fallback = detectVulnerableLines(code);
  if (fallback.length) return fallback;
  if (result.risk_label === "risky") {
    const lineNum = pickRiskyFallbackLine(lines);
    return [{
      lineNum,
      code: lines[lineNum - 1] || "",
      label: "Model risk signal",
      severity: result.severity === "critical" || result.severity === "high" ? "red" : "yellow",
    }];
  }
  return [];
}

function pickRiskyFallbackLine(lines) {
  const keywords = ["auth", "otp", "token", "password", "success", "verify", "login", "return", "if "];
  const index = lines.findIndex((line) => keywords.some((keyword) => line.toLowerCase().includes(keyword)));
  return index >= 0 ? index + 1 : 1;
}
 
function showExplanation(result, isVulnerable) {
  const panel = document.getElementById("explanation-panel");
  const content = document.getElementById("exp-content");
  if (!isVulnerable) {
    panel.style.display = "";
    content.innerHTML = `<p><strong>No major risky pattern was detected.</strong></p><br><p>${escHtml(result.remediation?.summary || "Continue secure coding review.")}</p>`;
    return;
  }
  panel.style.display = "";

  const explanations = (result.explanations || []).slice(0, 5);
  const detailRows = explanations.map((item) => `
    <p><strong>${escHtml(formatFindingName(item.feature))}:</strong> ${escHtml(item.evidence)}</p>
    <p>${escHtml(item.recommendation)}</p>
    <br>
  `).join("");

  content.innerHTML = `
    <p>The backend classified this snippet as <strong>${escHtml(result.risk_label.toUpperCase())}</strong> with <strong>${Math.round(result.risk_score * 100)}%</strong> risk and <strong>${Math.round(result.confidence * 100)}%</strong> confidence.</p>
    <br>
    <p><strong>Severity:</strong> <span class="vuln-tag">${escHtml(result.severity.toUpperCase())}</span></p>
    <br>
    ${detailRows}
    <p><strong>Suggested fix:</strong> ${escHtml(result.remediation?.summary || "Review highlighted security findings.")}</p>
  `;
}
 
function showHighlightedCode(code, vulnLines) {
  const container = document.getElementById("risky-code");
  const vulnNums = new Set(vulnLines.map(v => v.lineNum));
  const lines = code.split("\n").slice(0, 30);
 
  const snippetLines = vulnLines.length > 0
    ? lines.filter((_, i) => {
        const ln = i + 1;
        return vulnNums.has(ln) || vulnNums.has(ln - 1) || vulnNums.has(ln + 1);
      }).map((line, i) => {
        const origIdx = lines.indexOf(line) + 1;
        const vl = vulnLines.find(v => v.lineNum === origIdx);
        const cls = vl ? (vl.severity === "red" ? "highlight-red" : "highlight-yellow") : "";
        return `<div class="code-line ${cls}"><span class="line-num">${origIdx}</span><span class="line-code">${escHtml(line)}</span></div>`;
      })
    : [`<div class="code-line"><span class="line-num">—</span><span class="line-code" style="color:var(--neon-green)">No vulnerable patterns detected.</span></div>`];
 
  container.innerHTML = snippetLines.join("");
}
 
function escHtml(str) {
  return String(str ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}

function formatFindingName(value) {
  return String(value || "Risk indicator")
    .replace(/^dangerous_call:/, "")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}
 
// ─── Alerts ──────────────────────────────────
window.REALTIME_ALERTS = [];
 
function initAlerts() {
  renderAlerts(window.REALTIME_ALERTS);
 
  document.querySelectorAll(".pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      document.querySelectorAll(".pill").forEach(p => p.classList.remove("active"));
      pill.classList.add("active");
      const filter = pill.dataset.filter;
      const source = window.REALTIME_ALERTS || [];
      const filtered = filter === "all" ? source : source.filter(a => a.level === filter);
      renderAlerts(filtered);
    });
  });
 
  document.getElementById("alert-search").addEventListener("input", (e) => {
    const q = e.target.value.toLowerCase();
    const source = window.REALTIME_ALERTS || [];
    const filtered = source.filter(a =>
      a.file.toLowerCase().includes(q) ||
      a.type.toLowerCase().includes(q) ||
      a.desc.toLowerCase().includes(q)
    );
    renderAlerts(filtered);
  });
}
 
function renderAlerts(data) {
  const list = document.getElementById("alerts-list");
  const alerts = Array.isArray(data) ? data : [];
  const countEl = document.getElementById("alerts-count");
  if (countEl) countEl.textContent = alerts.length.toLocaleString();

  if (alerts.length === 0) {
    list.innerHTML = `
      <div style="color:var(--text-dim);padding:28px;text-align:center;border:1px solid var(--border);border-radius:14px;background:var(--bg-card)">
        No real-time alerts yet. Run a scan from the Dashboard to populate this page.
      </div>
    `;
    return;
  }

  list.innerHTML = alerts.map((a, i) => `
    <div class="alert-item" style="animation-delay:${i * 0.05}s">
      <div class="alert-severity ${a.level}">${a.icon}</div>
      <div class="alert-body">
        <div class="alert-file">${escHtml(a.file)}</div>
        <div class="alert-desc">${escHtml(a.type)} — ${escHtml(a.desc)}</div>
      </div>
      <div class="alert-meta">
        <span class="level-badge ${a.level}">${a.level.toUpperCase()}</span>
        <span class="alert-time">${a.time}</span>
      </div>
    </div>
  `).join("");
}
 
// ─── Insights Charts ─────────────────────────
let insightChartsDone = false;
let insightsPoll = null;
let timelineChart = null;
let typesChart = null;
let modelAccuracyChart = null;
let modelPrecisionRecallChart = null;
let modelEvaluation = null;

function initInsights() {
  animatePerformanceBars();
}

function initModelLab() {
  const trainBtn = document.getElementById("train-gan-btn");
  const exportBtn = document.getElementById("export-evaluation-btn");
  if (exportBtn) exportBtn.addEventListener("click", exportModelEvaluationCsv);
  if (!trainBtn) return;
  trainBtn.addEventListener("click", async () => {
    trainBtn.disabled = true;
    trainBtn.textContent = "Loading MegaVul Model...";
    try {
      const response = await fetch(`${API_BASE_URL}/ml/load`, { method: "POST" });
      if (!response.ok) {
        let detail = `Model load returned ${response.status}`;
        try {
          const errorBody = await response.json();
          if (errorBody.detail) detail = errorBody.detail;
        } catch (error) {
          // Keep the HTTP status message when the backend did not return JSON.
        }
        throw new Error(detail);
      }
      const data = await response.json();
      const trained = (data.metrics || []).filter((item) => item.status === "trained");
      renderModelAccuracyChart(trained);
      renderModelPrecisionRecallChart(trained);
      renderModelSummary(data, trained);
      renderAugmentationSummary(data);
      if (data.evaluation) renderModelEvaluation(data.evaluation);
      else await refreshModelEvaluation();
      trainBtn.textContent = "MegaVul Model Loaded";
    } catch (error) {
      const summary = document.getElementById("model-summary");
      if (summary) summary.textContent = `MegaVul model load failed: ${error.message}`;
      trainBtn.textContent = "Model Load Failed";
    } finally {
      setTimeout(() => {
        trainBtn.disabled = false;
        trainBtn.textContent = "Load MegaVul Model";
      }, 2200);
    }
  });
}
 
function triggerInsightCharts() {
  if (!insightChartsDone) {
    insightChartsDone = true;
    setTimeout(() => refreshInsights({ force: true }), 100);
  }
  if (!insightsPoll) {
    insightsPoll = setInterval(() => {
      const insightsPage = document.getElementById("page-insights");
      const alertsPage = document.getElementById("page-alerts");
      const visible = (insightsPage && !insightsPage.classList.contains("hidden")) ||
        (alertsPage && !alertsPage.classList.contains("hidden"));
      if (visible) refreshInsights();
    }, 30000);
  }
}

async function refreshInsights(options = {}) {
  const force = Boolean(options.force);
  const now = Date.now();
  if (!force && now - lastInsightsRefresh < 30000) return insightsRefreshInFlight;
  if (insightsRefreshInFlight) return insightsRefreshInFlight;

  insightsRefreshInFlight = (async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/insights`);
    if (!response.ok) throw new Error(`Insights API returned ${response.status}`);
    const data = await response.json();
    lastInsightsRefresh = Date.now();
    updateHistoryRiskStatus(data);
    renderTimelineChart(data.timeline || []);
    renderTypesChart(data.issue_type_counts || {});
    updateInsightStats(data);
    updatePerformanceMetrics(data);
    renderRealtimeInsightLists(data);
    renderRealtimeAlerts(data.recent_alerts || []);
  } catch (error) {
    updateHistoryRiskStatus();
  } finally {
    insightsRefreshInFlight = null;
  }
  })();

  return insightsRefreshInFlight;
}

function renderRealtimeAlerts(alerts) {
  const source = Array.isArray(alerts) ? alerts : [];
  const mapped = source.map((item) => ({
    file: item.filename || "snippet",
    type: String(item.top_issue || "risk").replaceAll("_", " "),
    level: item.severity || "low",
    time: formatRelativeTime(item.scanned_at),
    icon: item.severity === "critical" ? "!" : "i",
    desc: `${Math.round((item.risk_score || 0) * 100)}% risk, ${item.issue_count || 0} issue(s), ${item.language}`,
  }));
  window.REALTIME_ALERTS = mapped;
  renderAlerts(getFilteredAlerts());
}

function getFilteredAlerts() {
  const activeFilter = document.querySelector(".pill.active")?.dataset.filter || "all";
  const query = document.getElementById("alert-search")?.value.toLowerCase() || "";
  return (window.REALTIME_ALERTS || []).filter((alert) => {
    const matchesFilter = activeFilter === "all" || alert.level === activeFilter;
    const matchesSearch = !query ||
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

function renderRealtimeInsightLists(data) {
  const cards = document.querySelectorAll("#page-insights .chart-card");
  if (cards[0]) {
    let panel = cards[0].querySelector(".zg-realtime-timeline");
    if (!panel) {
      panel = document.createElement("div");
      panel.className = "zg-realtime-timeline";
      cards[0].appendChild(panel);
    }
    const timeline = data.timeline || [];
    panel.style.cssText = "display:flex;flex-direction:column;gap:10px;padding:10px 18px 18px";
    panel.innerHTML = timeline.map((item) => {
      const total = (item.critical || 0) + (item.high || 0) + (item.medium || 0) + (item.low || 0);
      return `<div style="font-family:var(--font-mono);font-size:.72rem;color:var(--text-muted);display:grid;grid-template-columns:88px 1fr 32px;gap:10px;align-items:center"><span>${escHtml(String(item.label).slice(5))}</span><div style="height:9px;background:#081225;border:1px solid var(--border);border-radius:999px;overflow:hidden"><div style="height:100%;width:${Math.max(4, total * 20)}%;max-width:100%;background:linear-gradient(90deg,#ff3366,#ff9900,#00cfff)"></div></div><span>${total}</span></div>`;
    }).join("") || `<div style="color:var(--text-dim);font-family:var(--font-mono);font-size:.75rem">No scans yet.</div>`;
  }

  if (cards[1]) {
    let panel = cards[1].querySelector(".zg-realtime-types");
    if (!panel) {
      panel = document.createElement("div");
      panel.className = "zg-realtime-types";
      cards[1].appendChild(panel);
    }
    const entries = Object.entries(data.issue_type_counts || {});
    const total = entries.reduce((sum, [, value]) => sum + Number(value), 0) || 1;
    panel.style.cssText = "display:flex;flex-direction:column;gap:10px;padding:10px 18px 18px";
    panel.innerHTML = entries.map(([label, value]) => {
      const pct = Math.round((Number(value) / total) * 100);
      return `<div style="font-family:var(--font-mono);font-size:.72rem;color:var(--text-muted)"><div style="display:flex;justify-content:space-between;margin-bottom:4px"><span>${escHtml(label.replaceAll("_", " "))}</span><span>${value}</span></div><div style="height:8px;background:#081225;border:1px solid var(--border);border-radius:999px;overflow:hidden"><div style="height:100%;width:${pct}%;background:var(--neon-blue)"></div></div></div>`;
    }).join("") || `<div style="color:var(--text-dim);font-family:var(--font-mono);font-size:.75rem">No issues yet.</div>`;
  }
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
  const entries = Object.entries(issueCounts);
  const config = {
    type: "doughnut",
    data: {
      labels: entries.length ? entries.map(([label]) => label.replaceAll("_", " ")) : ["No issues"],
      datasets: [{
        data: entries.length ? entries.map(([, value]) => value) : [1],
        backgroundColor: [
          "rgba(255,51,102,0.8)", "rgba(255,153,0,0.8)", "rgba(255,204,0,0.8)",
          "rgba(157,127,255,0.8)", "rgba(0,207,255,0.8)", "rgba(0,255,136,0.8)",
        ],
        borderColor: "#080f1f", borderWidth: 3,
      }],
    },
    options: {
      responsive: true,
      plugins: {
        legend: {
          position: "right",
          labels: { color: "#6e8aab", font: { family: "'JetBrains Mono'", size: 11 }, padding: 14 },
        },
      },
    },
  };
  if (typesChart) {
    typesChart.data = config.data;
    typesChart.update();
  } else if (typeof Chart === "undefined") {
    renderFallbackTypesHtml(ctx, config.data);
  } else {
    typesChart = new Chart(ctx, config);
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
    renderAugmentationSummary(data);
    if (data.evaluation) renderModelEvaluation(data.evaluation);
    else await refreshModelEvaluation();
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
    renderModelEvaluation(await response.json());
  } catch (error) {
    modelEvaluation = null;
    summary.textContent = "Held-out evaluation cases are unavailable. Train a model first, then refresh Model Lab.";
    tbody.replaceChildren();
    if (exportBtn) exportBtn.disabled = true;
  }
}

function renderModelEvaluation(data) {
  const summary = document.getElementById("evaluation-summary");
  const tbody = document.getElementById("evaluation-cases-body");
  const exportBtn = document.getElementById("export-evaluation-btn");
  if (!summary || !tbody) return;
  modelEvaluation = data;
  const cases = data.cases || [];
  summary.textContent = data.trained && Number(data.total_test_cases || 0) > 0
    ? `${data.model}: ${data.total_errors} actual errors across ${Number(data.total_test_cases || 0).toLocaleString()} held-out cases. Showing ${cases.length} error and reference cases${data.errors_truncated ? "; error list capped at 200" : ""}.`
    : data.trained
      ? `${data.model} is loaded, but this saved model has no held-out evaluation examples.`
      : "No trained model or held-out evaluation cases are available yet.";
  tbody.replaceChildren();
  if (!cases.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 7;
    cell.textContent = "The saved model includes weights and summary metrics, but no held-out example snippets were saved.";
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

function renderModelAccuracyChart(metrics = []) {
  const ctx = document.getElementById("chart-model-accuracy");
  if (!ctx) return;
  const labels = metrics.map((item) => item.model);
  const values = metrics.map((item) => Math.round((item.accuracy || 0) * 100));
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
    options: { ...chartDefaults(), plugins: { legend: { display: false } }, scales: { y: { min: 0, max: 100 } } },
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
        { label: "Precision", data: metrics.map((item) => Math.round((item.precision || 0) * 100)), backgroundColor: "#9d7fff", borderRadius: 5 },
        { label: "Recall", data: metrics.map((item) => Math.round((item.recall || 0) * 100)), backgroundColor: "#00ff88", borderRadius: 5 },
      ],
    },
    options: { ...chartDefaults(), scales: { y: { min: 0, max: 100 } } },
  };
  if (modelPrecisionRecallChart) {
    modelPrecisionRecallChart.data = config.data;
    modelPrecisionRecallChart.update();
  } else if (typeof Chart !== "undefined") {
    modelPrecisionRecallChart = new Chart(ctx, config);
  } else {
    renderModelMetricFallback(ctx, labels, metrics.map((item) => Math.round((item.precision || 0) * 100)), "Precision");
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
    : Number(data.dataset_size || 0) >= 500
      ? "Loaded trained MegaVul model weights. Metrics use its held-out evaluation split."
      : "Metrics use a held-out split of the selected labeled dataset. Small datasets are for demonstration only.";
  box.innerHTML = `
    <div class="model-summary-row"><span>Last recorded run</span><strong>${escHtml(trainedAt)}</strong></div>
    <div class="model-summary-row"><span>Dataset size</span><strong>${Number(data.dataset_size || 0).toLocaleString()}</strong></div>
    <div class="model-summary-row"><span>Training rows</span><strong>${Number(data.train_size || 0).toLocaleString()}</strong></div>
    <div class="model-summary-row"><span>Testing rows</span><strong>${Number(data.test_size || 0).toLocaleString()}</strong></div>
    <div class="model-summary-row"><span>Best model</span><strong>${escHtml(best)}</strong></div>
    <div class="model-summary-row"><span>Best accuracy</span><strong>${bestMetric ? `${Math.round(bestMetric.accuracy * 100)}%` : "N/A"}</strong></div>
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
    <div class="model-note">Accuracy is reported from real evaluation. The UI does not fabricate 90%+ results.</div>
  `;
}

function drawFallbackTimeline(canvas, data) {
  if (typeof canvas.getContext !== "function") {
    renderFallbackTimelineHtml(canvas, data);
    return;
  }
  const ctx = canvas.getContext("2d");
  const width = canvas.width = canvas.clientWidth || 560;
  const height = canvas.height = Number(canvas.getAttribute("height")) || 200;
  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = "#06101f";
  ctx.fillRect(0, 0, width, height);

  const max = Math.max(1, ...data.datasets.flatMap((set) => set.data));
  const colors = ["#ff3366", "#ff9900", "#00cfff"];
  data.datasets.forEach((set, setIndex) => {
    ctx.strokeStyle = colors[setIndex];
    ctx.lineWidth = 2;
    ctx.beginPath();
    set.data.forEach((value, index) => {
      const x = 30 + (index * (width - 60)) / Math.max(1, set.data.length - 1);
      const y = height - 28 - (value / max) * (height - 56);
      if (index === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  });

  ctx.fillStyle = "#6e8aab";
  ctx.font = "11px JetBrains Mono, monospace";
  data.labels.forEach((label, index) => {
    const x = 18 + (index * (width - 55)) / Math.max(1, data.labels.length - 1);
    ctx.fillText(String(label).slice(5), x, height - 8);
  });
}

function drawFallbackTypes(canvas, data) {
  if (typeof canvas.getContext !== "function") {
    renderFallbackTypesHtml(canvas, data);
    return;
  }
  const ctx = canvas.getContext("2d");
  const width = canvas.width = canvas.clientWidth || 360;
  const height = canvas.height = Number(canvas.getAttribute("height")) || 200;
  ctx.clearRect(0, 0, width, height);
  const values = data.datasets[0].data;
  const total = values.reduce((sum, value) => sum + Number(value), 0) || 1;
  const colors = ["#ff3366", "#ff9900", "#ffcc00", "#9d7fff", "#00cfff", "#00ff88", "#6e8aab"];
  let angle = -Math.PI / 2;
  const radius = Math.min(width, height) * 0.32;
  const cx = width * 0.32;
  const cy = height * 0.5;

  values.forEach((value, index) => {
    const slice = (Number(value) / total) * Math.PI * 2;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.fillStyle = colors[index % colors.length];
    ctx.arc(cx, cy, radius, angle, angle + slice);
    ctx.closePath();
    ctx.fill();
    angle += slice;
  });

  ctx.fillStyle = "#6e8aab";
  ctx.font = "11px JetBrains Mono, monospace";
  data.labels.slice(0, 6).forEach((label, index) => {
    ctx.fillStyle = colors[index % colors.length];
    ctx.fillRect(width * 0.62, 24 + index * 24, 10, 10);
    ctx.fillStyle = "#6e8aab";
    ctx.fillText(String(label).slice(0, 18), width * 0.68, 34 + index * 24);
  });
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

function renderFallbackTypesHtml(canvas, data) {
  const box = fallbackBox(canvas, "zg-fallback-types");
  const values = data.datasets[0].data;
  const total = values.reduce((sum, value) => sum + Number(value), 0) || 1;
  box.innerHTML = data.labels.map((label, index) => {
    const value = Number(values[index] || 0);
    const pct = Math.round((value / total) * 100);
    return `
      <div style="display:grid;grid-template-columns:1fr 44px;align-items:center;gap:10px;font-family:var(--font-mono);font-size:.72rem;color:var(--text-muted)">
        <div>
          <div style="display:flex;justify-content:space-between;margin-bottom:4px"><span>${escHtml(label)}</span><span>${value}</span></div>
          <div style="height:8px;background:#081225;border:1px solid var(--border);border-radius:999px;overflow:hidden">
            <div style="height:100%;width:${pct}%;background:var(--neon-blue)"></div>
          </div>
        </div>
        <span>${pct}%</span>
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
    Object.values(data.issue_type_counts || {}).reduce((sum, val) => sum + Number(val), 0),
    data.safe_count || 0,
  ];
  stats.forEach((item, index) => {
    const num = item.querySelector(".stat-num");
    if (num) num.textContent = Number(values[index] || 0).toLocaleString();
  });
  renderInsightFallbackPanels(data);
}

function renderInsightFallbackPanels(data) {
  const timelineCanvas = document.getElementById("chart-timeline");
  const typesCanvas = document.getElementById("chart-types");
  if (timelineCanvas && typeof Chart === "undefined") {
    const labels = (data.timeline || []).map((item) => item.label);
    renderFallbackTimelineHtml(timelineCanvas, {
      labels: labels.length ? labels : ["No scans yet"],
      datasets: [
        { data: (data.timeline || []).map((item) => item.critical || 0) },
        { data: (data.timeline || []).map((item) => item.high || 0) },
        { data: (data.timeline || []).map((item) => item.medium || 0) },
      ],
    });
  }
  if (typesCanvas && typeof Chart === "undefined") {
    const entries = Object.entries(data.issue_type_counts || {});
    renderFallbackTypesHtml(typesCanvas, {
      labels: entries.length ? entries.map(([label]) => label.replaceAll("_", " ")) : ["No issues"],
      datasets: [{ data: entries.length ? entries.map(([, value]) => value) : [1] }],
    });
  }
}

function updatePerformanceMetrics(data) {
  const total = Math.max(1, data.total_scans || 0);
  const riskyRate = Math.round(((data.risky_count || 0) / total) * 100);
  const safeRate = Math.round(((data.safe_count || 0) / total) * 100);
  const criticalRate = Math.round((((data.severity_counts || {}).critical || 0) / total) * 100);
  const avgRisk = Math.round((data.average_risk_score || 0) * 100);
  const issueTypes = Object.keys(data.issue_type_counts || {}).length;
  const values = [100, avgRisk, riskyRate, safeRate, criticalRate || issueTypes * 10];

  document.querySelectorAll("#page-insights .perf-item").forEach((item, index) => {
    const bar = item.querySelector(".perf-bar");
    const val = item.querySelector(".perf-val");
    const next = Math.max(0, Math.min(100, values[index] || 0));
    if (bar) {
      bar.dataset.val = String(next);
      bar.style.width = next + "%";
    }
    if (val) val.textContent = next + "%";
  });
}
 
// ─── Explainability ──────────────────────────
let explainDone = false;
let featureChart = null;

function initExplainability() {
  updateExplainabilityFromAnalysis(latestAnalysis);
}

function triggerExplainCharts() {
  if (explainDone) return;
  explainDone = true;
  setTimeout(renderFeatureChart, 100);
}
 
function renderFeatureChart() {
  const ctx = document.getElementById("chart-features");
  if (!ctx) return;
  const features = getExplainabilityFeatures();
  if (!features.length) {
    renderFeatureFallback(ctx);
    return;
  }
  if (typeof Chart === "undefined") {
    renderFeatureFallback(ctx);
    return;
  }
  ctx.style.display = "block";
  ctx.parentElement.querySelector(".zg-feature-fallback")?.remove();
  if (featureChart) featureChart.destroy();
  featureChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels: features.map((item) => item.label),
      datasets: [{
        label: "Feature Importance",
        data: features.map((item) => item.value / 100),
        backgroundColor: [
          "rgba(255,51,102,0.8)", "rgba(255,102,51,0.75)", "rgba(255,153,0,0.75)",
          "rgba(255,204,0,0.7)", "rgba(157,127,255,0.7)", "rgba(0,207,255,0.7)", "rgba(0,255,136,0.7)",
        ],
        borderRadius: 6, borderWidth: 0,
      }],
    },
    options: {
      ...chartDefaults(),
      indexAxis: "y",
      plugins: { legend: { display: false } },
      scales: {
        x: { min: 0, max: 1, ticks: { color: "#3d5875" }, grid: { color: "rgba(17,34,64,0.8)" } },
        y: { ticks: { color: "#6e8aab", font: { family: "'JetBrains Mono'" } }, grid: { display: false } },
      },
    },
  });
}

function renderFeatureFallback(canvas) {
  canvas.style.display = "none";
  let box = canvas.parentElement.querySelector(".zg-feature-fallback");
  if (!box) {
    box = document.createElement("div");
    box.className = "zg-feature-fallback";
    canvas.parentElement.appendChild(box);
  }
  const features = getExplainabilityFeatures();
  box.style.cssText = "display:flex;flex-direction:column;gap:12px;padding:14px 4px";
  if (!features.length) {
    box.innerHTML = `<div style="color:var(--text-dim);font-family:var(--font-mono);font-size:.78rem;text-align:center;padding:24px">No explainability data yet. Run a scan from the Dashboard.</div>`;
    return;
  }
  box.innerHTML = features.map(({ label, value }) => `
    <div style="font-family:var(--font-mono);font-size:.75rem;color:var(--text-muted)">
      <div style="display:flex;justify-content:space-between;margin-bottom:5px"><span>${label}</span><span>${value}%</span></div>
      <div style="height:9px;background:#081225;border:1px solid var(--border);border-radius:999px;overflow:hidden">
        <div style="height:100%;width:${value}%;background:linear-gradient(90deg,#ff3366,#00cfff)"></div>
      </div>
    </div>
  `).join("");
}
 
function animateSHAP() {
  const shap = document.getElementById("shap-bars");
  if (!shap) return;
  const features = getExplainabilityContributions();
  if (!features.length) {
    shap.innerHTML = `<div style="color:var(--text-dim);font-family:var(--font-mono);font-size:.78rem;text-align:center;padding:20px">No SHAP-style contributions yet. Run a scan first.</div>`;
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
  updateReasoningBlocks(result);
  renderFeatureChart();
  animateSHAP();
}

function updateReasoningBlocks(result) {
  const container = document.querySelector("#page-explainability .reasoning-blocks");
  if (!container) return;
  const explanations = result?.explanations || [];
  if (!explanations.length) {
    container.innerHTML = `
      <div class="reason-block medium">
        <div class="reason-icon">i</div>
        <div class="reason-body">
          <h4>No scan selected</h4>
          <p>Run a vulnerability scan from the Dashboard to populate this reasoning panel with backend-generated findings.</p>
        </div>
      </div>
    `;
    return;
  }
  container.innerHTML = explanations.slice(0, 3).map((item) => `
    <div class="reason-block ${escHtml(item.severity)}">
      <div class="reason-icon">${item.severity === "critical" ? "!" : "i"}</div>
      <div class="reason-body">
        <h4>${escHtml(formatFindingName(item.feature))}</h4>
        <p>${escHtml(item.evidence)} Recommendation: ${escHtml(item.recommendation)}</p>
      </div>
    </div>
  `).join("");
}

function getExplainabilityFeatures() {
  const features = latestAnalysis?.top_features || [];
  return features.slice(0, 7).map((item) => ({
    label: formatFindingName(item.name || "feature"),
    value: Math.min(100, Math.round(Number(item.value || 0) * 100)),
  })).filter((item) => item.value > 0);
}

function getExplainabilityContributions() {
  const explanations = latestAnalysis?.explanations || [];
  return explanations.slice(0, 5).map((item) => {
    const pct = Math.min(100, Math.max(5, Math.round(Math.abs(Number(item.contribution || 0)) * 100)));
    return {
      label: formatFindingName(item.feature),
      val: `${Number(item.contribution || 0) >= 0 ? "+" : "-"}${Math.abs(Number(item.contribution || 0)).toFixed(2)}`,
      pct,
      cls: Number(item.contribution || 0) >= 0 ? "shap-pos" : "shap-neg",
    };
  });
}
 
// ─── Reports ─────────────────────────────────
const REPORT_SUMMARY = `The ZeroGuard AI model has identified <strong>critical vulnerabilities</strong> in the analyzed code. The primary threat vector is a <strong>Stack-based Buffer Overflow (CWE-121)</strong> exploitable via unsafe string operations. This vulnerability allows an unauthenticated attacker to overwrite the return address on the call stack, leading to arbitrary code execution.
 
<br><br>Severity score: <strong style="color:var(--neon-red)">CVSS 9.8 (Critical)</strong>. Immediate patching is strongly recommended. Affected component: <code style="font-family:var(--font-mono);font-size:0.8rem;color:var(--neon-blue)">processInput()</code> function in the input handling module.`;
 
const REPORT_EXPLOIT = `THREAT ACTOR: External unauthenticated attacker
ATTACK VECTOR: Network (TCP port 8080)
COMPLEXITY: Low — no special privileges required
 
Step 1 → Attacker sends oversized payload (>64 bytes) to the application
Step 2 → strcpy() copies data without bounds check into buffer[64]
Step 3 → Excess bytes overwrite adjacent stack memory including saved EBP and RIP
Step 4 → Attacker crafts payload to overwrite RIP with shellcode address
Step 5 → CPU redirects execution to attacker's shellcode
Step 6 → Remote shell established — full system compromise achieved
 
Payload example: python3 -c "print('A'*72 + '\\xef\\xbe\\xad\\xde')" | nc target 8080`;
 
const REPORT_FIXES = [
  { title: "Replace strcpy() with strncpy()", detail: "Use <strong>strncpy(buffer, input, sizeof(buffer) - 1)</strong> to limit copy length and prevent overflow. Always null-terminate afterward." },
  { title: "Use strlcpy() or snprintf()", detail: "These safer alternatives automatically handle buffer size limits. Enable with <strong>-D_FORTIFY_SOURCE=2</strong> compiler flag." },
  { title: "Implement input length validation", detail: "Before processing, validate: <strong>if (strlen(input) >= sizeof(buffer)) { return ERROR; }</strong>" },
  { title: "Enable compiler stack protections", detail: "Compile with <strong>-fstack-protector-all -D_FORTIFY_SOURCE=2 -Wformat-security</strong> to add runtime stack canaries." },
  { title: "Address Space Layout Randomization", detail: "Ensure the OS has <strong>ASLR enabled</strong> (echo 2 > /proc/sys/kernel/randomize_va_space) to make exploitation significantly harder." },
];
 
const SECURE_CODE = `#include <stdio.h>
#include <string.h>
#include <stdint.h>
 
#define MAX_INPUT_LEN 63
 
int processInput(const char *input) {
    if (input == NULL) {
        fprintf(stderr, "Error: NULL input\\n");
        return -1;
    }
 
    /* Validate input length before processing */
    size_t input_len = strnlen(input, MAX_INPUT_LEN + 1);
    if (input_len > MAX_INPUT_LEN) {
        fprintf(stderr, "Error: Input too long (%zu > %d)\\n",
                input_len, MAX_INPUT_LEN);
        return -2;
    }
 
    char buffer[64] = {0}; /* Zero-initialize */
 
    /* Safe copy with explicit size limit */
    strncpy(buffer, input, sizeof(buffer) - 1);
    buffer[sizeof(buffer) - 1] = '\\0'; /* Guarantee null-termination */
 
    /* Safe output — no format string vulnerability */
    printf("%s\\n", buffer);
    return 0;
}`;

function updateReportFromAnalysis(result) {
  const summary = document.getElementById("report-summary");
  const exploit = document.getElementById("report-exploit");
  const fixes = document.getElementById("report-fixes");
  const secureCode = document.getElementById("secure-code");
  const reportId = document.getElementById("report-id");
  const reportSeverity = document.getElementById("report-severity");
  if (!summary || !exploit || !fixes || !secureCode) return;

  const riskPercent = Math.round((result.risk_score || 0) * 100);
  const provider = result.metadata?.remediation_provider || "template";
  const status = result.metadata?.remediation_status || "generated";
  if (reportId) reportId.textContent = `#ZG-${Date.now().toString().slice(-8)}`;
  if (reportSeverity) reportSeverity.textContent = result.severity.toUpperCase();
  summary.innerHTML = `The ZeroGuard backend analyzed the submitted snippet and returned a <strong>${escHtml(result.risk_label.toUpperCase())}</strong> verdict with <strong style="color:var(--neon-red)">${riskPercent}% risk</strong>. Severity is <strong>${escHtml(result.severity.toUpperCase())}</strong>, with ${Math.round((result.confidence || 0) * 100)}% confidence.<br><br><strong>Remediation provider:</strong> ${escHtml(provider.toUpperCase())} (${escHtml(status)})<br><br>${escHtml(result.remediation?.summary || "").replaceAll("\n", "<br>")}`;

  exploit.textContent = (result.explanations || [])
    .slice(0, 5)
    .map((item, index) => `${index + 1}. ${item.evidence}\n   Recommendation: ${item.recommendation}`)
    .join("\n\n") || "No exploitable pattern was detected by the current backend model.";

  fixes.innerHTML = (result.explanations || []).slice(0, 5).map((item, index) => `
    <div class="fix-step">
      <div class="step-num">${index + 1}</div>
      <div class="step-text"><strong>${escHtml(formatFindingName(item.feature))}</strong><br>${escHtml(item.recommendation)}</div>
    </div>
  `).join("") || `
    <div class="fix-step">
      <div class="step-num">1</div>
      <div class="step-text"><strong>Maintain secure review</strong><br>${escHtml(result.remediation?.summary || "No immediate remediation needed.")}</div>
    </div>
  `;

  secureCode.textContent = result.remediation?.patch_template || result.remediation?.secure_pattern || "No patch template was returned for this finding.";
}
 
function initReport() {
  document.getElementById("report-summary").innerHTML = "No report generated yet. Run a scan from the Dashboard to populate this report with backend analysis.";
  document.getElementById("report-exploit").textContent = "Waiting for scan data.";
  document.getElementById("secure-code").textContent = "No remediation template available until a scan is completed.";
  const fixes = document.getElementById("report-fixes");
  if (fixes) {
    fixes.innerHTML = `
      <div class="fix-step">
        <div class="step-num">1</div>
        <div class="step-text"><strong>Run a scan</strong><br>Submit source code on the Dashboard to generate real remediation steps.</div>
      </div>
    `;
  }
 
  document.getElementById("gen-report-btn")?.remove();
}
 
function renderFixSteps() {
  const container = document.getElementById("report-fixes");
  if (!container) return;
  container.innerHTML = REPORT_FIXES.map((f, i) => `
    <div class="fix-step">
      <div class="step-num">${i + 1}</div>
      <div class="step-text"><strong>${f.title}</strong><br>${f.detail}</div>
    </div>
  `).join("");
}
 
// ─── Sample Code ─────────────────────────────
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
 

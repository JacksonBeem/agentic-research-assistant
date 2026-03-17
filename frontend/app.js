const AGENTS = [
  { key: "web_scout", label: "Web Scout", glyph: "⌕" },
  { key: "deep_reader", label: "Deep Reader", glyph: "▣" },
  { key: "academic_finder", label: "Academic Finder", glyph: "∆" },
  { key: "tech_analyst", label: "Tech Analyst", glyph: "λ" },
  { key: "fact_checker", label: "Fact Checker", glyph: "✓" },
  { key: "trend_spotter", label: "Trend Spotter", glyph: "↗" },
  { key: "competitive_mapper", label: "Competitive Mapper", glyph: "⟁" },
  { key: "report_writer", label: "Report Writer", glyph: "✎" },
  { key: "citation_manager", label: "Citation Manager", glyph: "§" },
];

const AppState = {
  IDLE: "IDLE",
  RUNNING: "RUNNING",
  COMPLETE: "COMPLETE",
  ERROR: "ERROR",
};

const app = {
  state: AppState.IDLE,
  selectedAudience: "both",
  activeTab: "technical",
  jobId: "",
  reports: { technical: "", executive: "" },
  eventSource: null,
  completedAgents: new Set(),
};

const elements = {
  topicInput: document.getElementById("topic-input"),
  runBtn: document.getElementById("run-btn"),
  audienceBtns: document.querySelectorAll(".audience-btn"),
  errorBanner: document.getElementById("error-banner"),
  progressPanel: document.getElementById("progress-panel"),
  resultsPanel: document.getElementById("results-panel"),
  agentsList: document.getElementById("agents-list"),
  progressCount: document.getElementById("progress-count"),
  progressFill: document.getElementById("progress-fill"),
  markdownPreview: document.getElementById("markdown-preview"),
  tabTechnical: document.getElementById("tab-technical"),
  tabExecutive: document.getElementById("tab-executive"),
  downloadBtns: document.querySelectorAll(".download-btn"),
};

const agentRowMap = new Map();

function setState(nextState) {
  app.state = nextState;
  elements.runBtn.disabled = nextState === AppState.RUNNING;

  if (nextState === AppState.IDLE) {
    elements.progressPanel.classList.add("hidden");
    elements.resultsPanel.classList.add("hidden");
  }

  if (nextState === AppState.RUNNING) {
    elements.progressPanel.classList.remove("hidden");
    elements.resultsPanel.classList.add("hidden");
  }

  if (nextState === AppState.COMPLETE) {
    elements.progressPanel.classList.remove("hidden");
    elements.resultsPanel.classList.remove("hidden");
  }
}

function showError(message) {
  elements.errorBanner.textContent = message;
  elements.errorBanner.classList.remove("hidden");
}

function clearError() {
  elements.errorBanner.textContent = "";
  elements.errorBanner.classList.add("hidden");
}

function createAgentRows() {
  elements.agentsList.innerHTML = "";
  agentRowMap.clear();
  app.completedAgents.clear();
  updateProgress();

  AGENTS.forEach((agent) => {
    const row = document.createElement("div");
    row.className = "agent-row";
    row.dataset.agent = agent.key;

    const glyph = document.createElement("div");
    glyph.className = "agent-glyph";
    glyph.textContent = agent.glyph;

    const name = document.createElement("div");
    name.className = "agent-name";
    name.textContent = agent.label;

    const status = document.createElement("div");
    status.className = "status-pill status-waiting";
    status.textContent = "WAITING";

    const summary = document.createElement("div");
    summary.className = "agent-summary";
    summary.textContent = "";

    row.append(glyph, name, status, summary);
    elements.agentsList.appendChild(row);
    agentRowMap.set(agent.key, { row, status, summary });
  });
}

function updateProgress() {
  const completedCount = app.completedAgents.size;
  elements.progressCount.textContent = String(completedCount);
  const percent = (completedCount / AGENTS.length) * 100;
  elements.progressFill.style.width = `${percent}%`;
}

function setAgentStatus(agentKey, status, summary) {
  const rowRef = agentRowMap.get(agentKey);
  if (!rowRef) {
    return;
  }

  rowRef.row.classList.remove("running");
  rowRef.status.classList.remove("status-waiting", "status-running", "status-done", "status-error");

  if (status === "started") {
    rowRef.row.classList.add("running");
    rowRef.status.classList.add("status-running");
    rowRef.status.textContent = "RUNNING";
  } else if (status === "completed") {
    rowRef.status.classList.add("status-done");
    rowRef.status.textContent = "DONE";
    app.completedAgents.add(agentKey);
    updateProgress();
  } else if (status === "error") {
    rowRef.status.classList.add("status-error");
    rowRef.status.textContent = "ERROR";
  } else {
    rowRef.status.classList.add("status-waiting");
    rowRef.status.textContent = "WAITING";
  }

  if (summary) {
    rowRef.summary.textContent = summary;
  }
}

async function submitResearch() {
  clearError();
  const topic = elements.topicInput.value.trim();
  if (topic.length < 10) {
    showError("Please provide at least 10 characters in your research brief.");
    return;
  }

  createAgentRows();
  setState(AppState.RUNNING);

  try {
    const response = await fetch("/api/research", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ topic, audience: app.selectedAudience }),
    });

    if (!response.ok) {
      const err = await response.text();
      throw new Error(err || "Failed to start research job.");
    }

    const data = await response.json();
    app.jobId = data.job_id;
    startStreaming(app.jobId);
  } catch (error) {
    setState(AppState.ERROR);
    showError(error.message || "Unable to start research job.");
  }
}

function startStreaming(jobId) {
  if (app.eventSource) {
    app.eventSource.close();
  }

  const streamUrl = `/api/research/${jobId}/stream`;
  app.eventSource = new EventSource(streamUrl);

  app.eventSource.onmessage = (evt) => {
    if (!evt.data || evt.data === "ping") {
      return;
    }
    try {
      const payload = JSON.parse(evt.data);
      const agent = payload.agent;
      const status = payload.status;
      const summary = payload.summary || "";
      if (agentRowMap.has(agent)) {
        setAgentStatus(agent, status, summary);
      }
    } catch (error) {
      console.error("SSE payload parse error:", error);
    }
  };

  app.eventSource.onerror = () => {
    if (app.eventSource && app.eventSource.readyState === EventSource.CLOSED) {
      checkCompletion(jobId);
    }
  };
}

async function checkCompletion(jobId) {
  try {
    const statusRes = await fetch(`/api/research/${jobId}`);
    if (!statusRes.ok) {
      throw new Error("Failed to fetch job status.");
    }

    const statusData = await statusRes.json();
    if (!statusData.completed) {
      setTimeout(() => checkCompletion(jobId), 1200);
      return;
    }

    if (statusData.status === "error") {
      setState(AppState.ERROR);
      showError(statusData.error || "Research failed.");
      return;
    }

    const [technicalReport, executiveReport] = await Promise.all([
      fetch(`/api/research/${jobId}/report/technical`).then((r) => r.text()),
      fetch(`/api/research/${jobId}/report/executive`).then((r) => r.text()),
    ]);

    app.reports.technical = technicalReport;
    app.reports.executive = executiveReport;
    app.activeTab = "technical";
    renderActiveTab();
    setState(AppState.COMPLETE);
  } catch (error) {
    setState(AppState.ERROR);
    showError(error.message || "Failed while checking completion.");
  } finally {
    if (app.eventSource) {
      app.eventSource.close();
      app.eventSource = null;
    }
  }
}

function renderMarkdown(text) {
  elements.markdownPreview.innerHTML = marked.parse(text || "");
}

function renderActiveTab() {
  const isTechnical = app.activeTab === "technical";
  elements.tabTechnical.classList.toggle("active", isTechnical);
  elements.tabExecutive.classList.toggle("active", !isTechnical);
  const markdown = isTechnical ? app.reports.technical : app.reports.executive;
  renderMarkdown(markdown);
}

function downloadFile(jobId, format, audience) {
  window.location.href = `/api/research/${jobId}/download/${format}/${audience}`;
}

function bindEvents() {
  elements.runBtn.addEventListener("click", submitResearch);

  elements.topicInput.addEventListener("keydown", (evt) => {
    const isSubmitHotkey = (evt.ctrlKey || evt.metaKey) && evt.key === "Enter";
    if (isSubmitHotkey) {
      evt.preventDefault();
      submitResearch();
    }
  });

  elements.audienceBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      elements.audienceBtns.forEach((item) => item.classList.remove("active"));
      btn.classList.add("active");
      app.selectedAudience = btn.dataset.audience;
    });
  });

  elements.tabTechnical.addEventListener("click", () => {
    app.activeTab = "technical";
    renderActiveTab();
  });
  elements.tabExecutive.addEventListener("click", () => {
    app.activeTab = "executive";
    renderActiveTab();
  });

  elements.downloadBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!app.jobId) {
        return;
      }
      downloadFile(app.jobId, btn.dataset.format, btn.dataset.audience);
    });
  });
}

function init() {
  setState(AppState.IDLE);
  createAgentRows();
  bindEvents();
}

init();

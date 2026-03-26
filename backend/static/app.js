const state = {
  file: null,
  validation: null,
  runId: null,
  pollHandle: null,
  results: null,
};

const fileInput = document.getElementById("file-input");
const analyzeBtn = document.getElementById("analyze-btn");
const startBtn = document.getElementById("start-btn");
const detailBtn = document.getElementById("detail-btn");
const fileMeta = document.getElementById("file-meta");
const summaryGrid = document.getElementById("summary-grid");
const insightPanel = document.getElementById("insight-panel");
const timeline = document.getElementById("timeline");
const logList = document.getElementById("log-list");
const diagnosticList = document.getElementById("diagnostic-list");
const kpiGrid = document.getElementById("kpi-grid");
const progressLabel = document.getElementById("progress-label");
const progressFraction = document.getElementById("progress-fraction");
const progressBarFill = document.getElementById("progress-bar-fill");
const zipLink = document.getElementById("zip-link");
const reportLink = document.getElementById("report-link");
const confirmDialog = document.getElementById("confirm-dialog");
const confirmCopy = document.getElementById("confirm-copy");
const confirmStartBtn = document.getElementById("confirm-start-btn");
const workerCount = document.getElementById("worker-count");

fileInput.addEventListener("change", () => {
  const [file] = fileInput.files;
  state.file = file || null;
  fileMeta.textContent = file ? `${file.name} - ${formatBytes(file.size)}` : "Sin archivo seleccionado.";
});

analyzeBtn.addEventListener("click", async () => {
  if (!state.file) {
    window.alert("Selecciona un archivo antes de analizar.");
    return;
  }

  const formData = new FormData();
  formData.append("file", state.file);
  setBusy(analyzeBtn, true, "Analizando...");

  try {
    const response = await fetch("/validate", {
      method: "POST",
      body: formData,
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "No se pudo validar el archivo");
    }
    state.validation = data;
    renderValidation(data);
  } catch (error) {
    window.alert(error.message);
  } finally {
    setBusy(analyzeBtn, false, "Analizar archivo");
  }
});

startBtn.addEventListener("click", () => {
  if (!state.validation) {
    return;
  }
  confirmCopy.textContent = `Vas a iniciar la descarga de ${state.validation.unique_keys} comprobantes del periodo ${state.validation.period_label}.`;
  confirmDialog.showModal();
});

confirmStartBtn.addEventListener("click", async (event) => {
  event.preventDefault();
  if (!state.file || !state.validation) {
    confirmDialog.close();
    return;
  }

  const contentB64 = await fileToBase64(state.file);
  setBusy(confirmStartBtn, true, "Iniciando...");

  try {
    const response = await fetch("/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        filename: state.file.name,
        content_b64: contentB64,
        workers: Number(workerCount.value),
      }),
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "No se pudo iniciar la corrida");
    }
    state.runId = data.run_id;
    confirmDialog.close();
    startPolling();
  } catch (error) {
    window.alert(error.message);
  } finally {
    setBusy(confirmStartBtn, false, "Iniciar descarga");
  }
});

detailBtn.addEventListener("click", () => {
  if (!state.results) {
    return;
  }
  const report = state.results.documents
    .map((doc) => `${doc.clave_acceso} - ${doc.classification_final || "sin_clasificar"} - ${doc.status}`)
    .join("\n");
  window.alert(report || "No hay detalle disponible todavia.");
});

function renderValidation(data) {
  summaryGrid.classList.remove("empty");
  summaryGrid.innerHTML = "";
  [
    ["Filas detectadas", data.total_rows],
    ["Claves validas", data.valid_keys],
    ["Claves unicas", data.unique_keys],
    ["Mes detectado", data.dominant_month || "-"],
    ["Ano detectado", data.dominant_year || "-"],
    ["Total a descargar", data.unique_keys],
  ].forEach(([label, value]) => {
    summaryGrid.appendChild(card(label, value));
  });

  insightPanel.innerHTML = "";
  data.dominant_insight.forEach((message) => {
    const item = document.createElement("div");
    item.className = "insight-chip";
    item.textContent = message;
    insightPanel.appendChild(item);
  });
  startBtn.disabled = false;
  fileMeta.textContent = `${data.filename} - ${data.encoding} - ${data.delimiter}`;
}

function startPolling() {
  if (state.pollHandle) {
    clearInterval(state.pollHandle);
  }
  fetchRunData();
  state.pollHandle = window.setInterval(fetchRunData, 1800);
}

async function fetchRunData() {
  if (!state.runId) {
    return;
  }

  const [progressResponse, resultsResponse] = await Promise.all([
    fetch(`/progress/${state.runId}`),
    fetch(`/results/${state.runId}`),
  ]);
  const progress = await progressResponse.json();
  const results = await resultsResponse.json();
  state.results = results;

  renderProgress(progress);
  renderResults(results);

  if (progress.status === "FINISHED" && state.pollHandle) {
    clearInterval(state.pollHandle);
    state.pollHandle = null;
  }
}

function renderProgress(progress) {
  progressLabel.textContent = progress.status === "FINISHED" ? "Corrida finalizada" : "Corrida en ejecucion";
  progressFraction.textContent = `${progress.completed} / ${progress.total}`;
  progressBarFill.style.width = `${progress.progress_percent}%`;

  timeline.innerHTML = "";
  progress.timeline.forEach((step) => {
    const item = document.createElement("div");
    item.className = `timeline-item ${step.done ? "done" : ""}`;
    item.innerHTML = `<strong>${step.label}</strong><small>${step.done ? "Completo" : "Pendiente"}</small>`;
    timeline.appendChild(item);
  });

  logList.innerHTML = "";
  progress.logs.forEach((entry) => {
    const item = document.createElement("div");
    item.className = "log-item";
    item.dataset.level = entry.level;
    item.innerHTML = `
      <strong>${entry.stage}</strong>
      <span>${entry.message}</span>
      <small>${entry.created_at}${entry.clave_acceso ? ` - ${entry.clave_acceso}` : ""}</small>
    `;
    logList.appendChild(item);
  });
}

function renderResults(results) {
  diagnosticList.innerHTML = "";
  results.insights.forEach((text) => {
    const item = document.createElement("div");
    item.className = "diagnostic-item";
    item.innerHTML = `<span>${text}</span>`;
    diagnosticList.appendChild(item);
  });

  kpiGrid.innerHTML = "";
  [
    ["XML guardados", results.summary.xml_guardados],
    ["Incidencias SRI", results.summary.sin_datos_sri + results.summary.no_autorizadas + results.summary.anuladas],
    ["Errores tecnicos", results.summary.errores_transporte + results.summary.errores_parsing],
    ["RIDE generados", results.documents.filter((doc) => doc.ride_generated).length],
    ["XSD validos", results.documents.filter((doc) => doc.xsd_valid).length],
  ].forEach(([label, value]) => {
    kpiGrid.appendChild(card(label, value, "kpi-card"));
  });

  detailBtn.disabled = false;

  if (results.artifacts.zip_available) {
    zipLink.classList.remove("disabled");
    zipLink.href = `/download-zip/${results.run_id}`;
  }
  if (results.artifacts.report_available) {
    reportLink.classList.remove("disabled");
    reportLink.href = `/download-report/${results.run_id}`;
  }
}

function card(label, value, className = "metric-card") {
  const item = document.createElement("div");
  item.className = className;
  item.innerHTML = `<span>${label}</span><strong>${value}</strong>`;
  return item;
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
}

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const [, encoded] = String(reader.result).split(",");
      resolve(encoded);
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

function setBusy(element, busy, label) {
  element.disabled = busy;
  element.textContent = label;
}

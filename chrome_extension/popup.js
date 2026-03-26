const pageStatus = document.getElementById("pageStatus");
const rowCount = document.getElementById("rowCount");
const xmlCount = document.getElementById("xmlCount");
const pdfCount = document.getElementById("pdfCount");
const paginationStatus = document.getElementById("paginationStatus");
const runStatus = document.getElementById("runStatus");
const runMessage = document.getElementById("runMessage");
const progressBar = document.getElementById("progressBar");
const progressText = document.getElementById("progressText");
const pageText = document.getElementById("pageText");

const downloadType = document.getElementById("downloadType");
const delayMs = document.getElementById("delayMs");
const includePagination = document.getElementById("includePagination");
const skipDownloaded = document.getElementById("skipDownloaded");

const refreshButton = document.getElementById("refreshButton");
const startButton = document.getElementById("startButton");
const stopButton = document.getElementById("stopButton");
let pollingTimer = null;

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab;
}

async function sendToActiveTab(message) {
  const tab = await getActiveTab();
  if (!tab?.id) {
    throw new Error("No se encontro una pestana activa.");
  }

  return chrome.tabs.sendMessage(tab.id, message);
}

function setBadge(element, type, text) {
  element.className = `badge ${type}`;
  element.textContent = text;
}

function syncPolling(isRunning) {
  if (isRunning) {
    if (!pollingTimer) {
      pollingTimer = window.setInterval(refreshStatus, 1500);
    }
    return;
  }

  if (pollingTimer) {
    window.clearInterval(pollingTimer);
    pollingTimer = null;
  }
}

function renderIdleStatus(status) {
  if (!status?.ok) {
    setBadge(pageStatus, "badge-danger", "No compatible");
    setBadge(runStatus, "badge-danger", "No disponible");
    rowCount.textContent = "-";
    xmlCount.textContent = "-";
    pdfCount.textContent = "-";
    paginationStatus.textContent = "-";
    progressBar.style.width = "0%";
    progressText.textContent = "0 / 0";
    pageText.textContent = "Pagina 0";
    runMessage.textContent = status?.message || "Abre la pagina de comprobantes recibidos del SRI.";
    startButton.disabled = true;
    stopButton.disabled = true;
    syncPolling(false);
    return;
  }

  setBadge(pageStatus, "badge-ok", "Lista");
  rowCount.textContent = String(status.visibleRowCount);
  xmlCount.textContent = String(status.visibleXmlCount);
  pdfCount.textContent = String(status.visiblePdfCount);
  paginationStatus.textContent = status.hasNextPage ? "Con siguiente" : "Sin siguiente";

  if (status.isRunning) {
    const total = status.progress.total || 0;
    const completed = status.progress.completed || 0;
    const percent = total > 0 ? Math.round((completed / total) * 100) : 0;
    setBadge(runStatus, "badge-busy", "Descargando");
    runMessage.textContent = status.message || "Procesando descargas.";
    progressBar.style.width = `${percent}%`;
    progressText.textContent = `${completed} / ${total}`;
    pageText.textContent = `Pagina ${status.progress.page || 1}`;
  } else {
    setBadge(runStatus, "badge-muted", "En espera");
    runMessage.textContent = status.message || "Listo para iniciar.";
    progressBar.style.width = "0%";
    progressText.textContent = "0 / 0";
    pageText.textContent = `Pagina ${status.progress.page || 1}`;
  }

  startButton.disabled = false;
  stopButton.disabled = !status.isRunning;
  syncPolling(status.isRunning);
}

async function refreshStatus() {
  try {
    const status = await sendToActiveTab({ type: "SRI_GET_STATUS" });
    renderIdleStatus(status);
  } catch (error) {
    renderIdleStatus({
      ok: false,
      message: "No pude hablar con la pagina. Si acabas de instalar la extension, recarga la pestana del SRI."
    });
  }
}

async function startRun() {
  startButton.disabled = true;

  try {
    const response = await sendToActiveTab({
      type: "SRI_START_DOWNLOAD",
      payload: {
        downloadType: downloadType.value,
        delayMs: Number(delayMs.value) || 1800,
        includePagination: includePagination.checked,
        skipDownloaded: skipDownloaded.checked
      }
    });

    renderIdleStatus(response);
  } catch (error) {
    setBadge(runStatus, "badge-danger", "Error");
    runMessage.textContent = "No se pudo iniciar la automatizacion.";
    startButton.disabled = false;
    syncPolling(false);
  }
}

async function stopRun() {
  try {
    const response = await sendToActiveTab({ type: "SRI_STOP_DOWNLOAD" });
    renderIdleStatus(response);
  } catch (error) {
    setBadge(runStatus, "badge-danger", "Error");
    runMessage.textContent = "No se pudo detener la automatizacion.";
  }
}

refreshButton.addEventListener("click", refreshStatus);
startButton.addEventListener("click", startRun);
stopButton.addEventListener("click", stopRun);

refreshStatus();

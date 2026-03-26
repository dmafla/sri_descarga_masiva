(function () {
  const state = {
    isRunning: false,
    shouldStop: false,
    progress: {
      completed: 0,
      total: 0,
      page: 1
    },
    message: "Listo para iniciar.",
    visitedKeys: new Set()
  };

  function sleep(ms) {
    return new Promise((resolve) => window.setTimeout(resolve, ms));
  }

  function isVisible(element) {
    if (!element) {
      return false;
    }

    const style = window.getComputedStyle(element);
    const rect = element.getBoundingClientRect();
    return (
      style.display !== "none" &&
      style.visibility !== "hidden" &&
      rect.width > 0 &&
      rect.height > 0
    );
  }

  function getRows() {
    return Array.from(document.querySelectorAll("tr")).filter((row) => {
      if (!isVisible(row)) {
        return false;
      }

      const xmlLink = row.querySelector('a[id$="lnkXml"]');
      const pdfLink = row.querySelector('a[id$="lnkPdf"]');
      return Boolean(xmlLink || pdfLink);
    });
  }

  function getRowEntries() {
    return getRows().map((row, index) => {
      const xmlLink = row.querySelector('a[id$="lnkXml"]');
      const pdfLink = row.querySelector('a[id$="lnkPdf"]');
      const keyCell = row.querySelector('a[href*="clave"], td:nth-child(4), td:nth-child(5)');
      const rawKey = keyCell?.textContent?.trim() || `fila-${index + 1}`;

      return {
        row,
        rowIndex: index,
        key: rawKey.replace(/\s+/g, " "),
        xmlLink,
        pdfLink
      };
    });
  }

  function getNextPageButton() {
    const candidates = Array.from(document.querySelectorAll('span[id$="_ds_next"], a[id$="_ds_next"]'));
    const button = candidates.find((candidate) => {
      if (!isVisible(candidate)) {
        return false;
      }

      return candidate.id.includes("tablaCompRecibidos");
    }) || candidates.find(isVisible);

    if (!button) {
      return null;
    }

    const disabled =
      button.classList.contains("rf-ds-dis") ||
      button.getAttribute("aria-disabled") === "true";

    return disabled ? null : button;
  }

  function getCurrentPageNumber() {
    const marker = Array.from(document.querySelectorAll("span, strong, td")).find((element) => {
      if (!isVisible(element)) {
        return false;
      }

      return /^\(\d+\s+of\s+\d+\)$/i.test(element.textContent.trim());
    });

    if (!marker) {
      return state.progress.page || 1;
    }

    const match = marker.textContent.trim().match(/^\((\d+)\s+of\s+\d+\)$/i);
    return match ? Number(match[1]) : state.progress.page || 1;
  }

  function getStatus() {
    const entries = getRowEntries();
    const visibleXmlCount = entries.filter((entry) => entry.xmlLink).length;
    const visiblePdfCount = entries.filter((entry) => entry.pdfLink).length;

    return {
      ok: location.href.includes("comprobantesRecibidos.jsf"),
      isRunning: state.isRunning,
      visibleRowCount: entries.length,
      visibleXmlCount,
      visiblePdfCount,
      hasNextPage: Boolean(getNextPageButton()),
      progress: { ...state.progress },
      message: state.message
    };
  }

  function buildTasks(entries, options) {
    const tasks = [];

    for (const entry of entries) {
      if (options.downloadType === "xml" || options.downloadType === "both") {
        if (entry.xmlLink) {
          tasks.push({
            type: "xml",
            key: `${entry.key}|xml`,
            link: entry.xmlLink,
            displayKey: entry.key
          });
        }
      }

      if (options.downloadType === "pdf" || options.downloadType === "both") {
        if (entry.pdfLink) {
          tasks.push({
            type: "pdf",
            key: `${entry.key}|pdf`,
            link: entry.pdfLink,
            displayKey: entry.key
          });
        }
      }
    }

    return tasks;
  }

  async function waitForTableRefresh(previousSignature, timeoutMs) {
    const start = Date.now();

    while (Date.now() - start < timeoutMs) {
      const currentSignature = getRowEntries()
        .map((entry) => `${entry.key}-${entry.rowIndex}`)
        .join("|");

      if (currentSignature && currentSignature !== previousSignature) {
        return true;
      }

      await sleep(250);
    }

    return false;
  }

  async function goToNextPage(delayMs) {
    const button = getNextPageButton();
    if (!button) {
      return false;
    }

    const previousSignature = getRowEntries()
      .map((entry) => `${entry.key}-${entry.rowIndex}`)
      .join("|");

    button.click();
    await sleep(delayMs);
    await waitForTableRefresh(previousSignature, Math.max(5000, delayMs * 4));
    state.progress.page = getCurrentPageNumber();
    return true;
  }

  async function runDownload(options) {
    if (state.isRunning) {
      return getStatus();
    }

    state.isRunning = true;
    state.shouldStop = false;
    state.progress = { completed: 0, total: 0, page: getCurrentPageNumber() };
    state.message = "Preparando la descarga.";

    if (!options.skipDownloaded) {
      state.visitedKeys.clear();
    }

    try {
      let pageCounter = 0;

      while (!state.shouldStop) {
        pageCounter += 1;
        state.progress.page = getCurrentPageNumber() || pageCounter;

        const tasks = buildTasks(getRowEntries(), options).filter((task) => {
          if (!options.skipDownloaded) {
            return true;
          }

          return !state.visitedKeys.has(task.key);
        });

        state.progress.total += tasks.length;

        if (tasks.length === 0) {
          state.message = options.includePagination
            ? "No hay nuevos enlaces en esta pagina."
            : "No se encontraron enlaces descargables.";
        }

        for (const task of tasks) {
          if (state.shouldStop) {
            break;
          }

          state.message = `Descargando ${task.type.toUpperCase()} de ${task.displayKey}`;
          state.visitedKeys.add(task.key);
          task.link.click();
          state.progress.completed += 1;
          await sleep(options.delayMs);
        }

        if (state.shouldStop || !options.includePagination) {
          break;
        }

        state.message = "Buscando la siguiente pagina.";
        const moved = await goToNextPage(options.delayMs);
        if (!moved) {
          break;
        }
      }

      state.message = state.shouldStop
        ? "Automatizacion detenida por el usuario."
        : "Automatizacion finalizada.";
    } catch (error) {
      state.message = `Error durante la automatizacion: ${error.message}`;
    } finally {
      state.isRunning = false;
      state.shouldStop = false;
    }

    return getStatus();
  }

  function stopDownload() {
    state.shouldStop = true;
    state.message = "Deteniendo automatizacion...";
    return getStatus();
  }

  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (!message?.type) {
      return false;
    }

    if (message.type === "SRI_GET_STATUS") {
      sendResponse(getStatus());
      return false;
    }

    if (message.type === "SRI_STOP_DOWNLOAD") {
      sendResponse(stopDownload());
      return false;
    }

    if (message.type === "SRI_START_DOWNLOAD") {
      runDownload({
        downloadType: message.payload?.downloadType || "xml",
        delayMs: Math.max(500, Number(message.payload?.delayMs) || 1800),
        includePagination: Boolean(message.payload?.includePagination),
        skipDownloaded: Boolean(message.payload?.skipDownloaded)
      });
      sendResponse(getStatus());
      return false;
    }

    return false;
  });
})();

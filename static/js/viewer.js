(() => {
  const AskPDF = window.AskPDF;
  const { state, els, pdfjsLib, MIN_ZOOM, MAX_ZOOM } = AskPDF;

  AskPDF.resetResults = function resetResults() {
    state.result = null;
    els.resultMeta.textContent = "Generate a summary to see results here.";
    els.summaryText.textContent = "";
    els.takeaways.innerHTML = "";
    els.takeawaysBlock.classList.add("hidden");
    els.copyBtn.disabled = true;
    els.exportTxt.disabled = true;
    els.exportPdf.disabled = true;
    state.openCitations = new Set();
    AskPDF.renderChat([]);
    AskPDF.setChatReady(false, "Preparing this document for questions…");
  };

  AskPDF.renderMeta = function renderMeta() {
    const doc = state.document;
    els.pageTotal.textContent = `/ ${doc.pageCount}`;
    els.pageInput.max = String(doc.pageCount);
  };

  AskPDF.renderPagePicker = function renderPagePicker() {
    els.pagePicker.innerHTML = "";
    if (!state.document) return;
    for (let page = 1; page <= state.document.pageCount; page += 1) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "page-chip" + (state.selectedPages.has(page) ? " active" : "");
      chip.textContent = String(page);
      chip.addEventListener("click", () => {
        if (state.selectedPages.has(page)) state.selectedPages.delete(page);
        else state.selectedPages.add(page);
        chip.classList.toggle("active", state.selectedPages.has(page));
        AskPDF.saveSession();
      });
      els.pagePicker.appendChild(chip);
    }
  };

  function updatePageText() {
    const page = state.document?.pages.find((item) => item.page === state.page);
    els.pageText.textContent = page?.text || "No selectable text on this page.";
  }

  function clampZoom(value) {
    const zoom = Number(value);
    if (!Number.isFinite(zoom)) return 1;
    return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Math.round(zoom * 10) / 10));
  }

  AskPDF.updateZoomUi = function updateZoomUi() {
    const percent = Math.round(state.zoom * 100);
    els.zoomLabel.textContent = `${percent}%`;
    els.zoomOut.disabled = state.zoom <= MIN_ZOOM;
    els.zoomIn.disabled = state.zoom >= MAX_ZOOM;
    els.zoomFit.disabled = state.zoom === 1;
  };

  AskPDF.setZoom = function setZoom(value, rerender = true) {
    state.zoom = clampZoom(value);
    AskPDF.updateZoomUi();
    AskPDF.saveSession();
    if (rerender && state.pdf) AskPDF.renderPdfPage();
  };

  AskPDF.renderPdfPage = async function renderPdfPage() {
    if (!state.pdf) return;
    if (state.rendering) {
      state.renderQueued = true;
      return;
    }
    state.rendering = true;
    try {
      const page = await state.pdf.getPage(state.page);
      const wrap = els.canvas.parentElement;
      const base = page.getViewport({ scale: 1 });
      const fitScale = Math.max(0.6, Math.min(1.35, (wrap.clientWidth - 32) / base.width));
      const viewport = page.getViewport({ scale: fitScale * state.zoom });
      const context = els.canvas.getContext("2d");
      els.canvas.width = viewport.width;
      els.canvas.height = viewport.height;
      await page.render({ canvasContext: context, viewport }).promise;
      els.pageInput.value = String(state.page);
      els.prevPage.disabled = state.page <= 1;
      els.nextPage.disabled = state.page >= state.document.pageCount;
      updatePageText();
      AskPDF.updateZoomUi();
    } finally {
      state.rendering = false;
      AskPDF.syncPanelHeights();
      if (state.renderQueued) {
        state.renderQueued = false;
        AskPDF.renderPdfPage();
      }
    }
  };

  AskPDF.goToPage = async function goToPage(page) {
    if (!state.document) return;
    state.page = Math.min(state.document.pageCount, Math.max(1, page));
    AskPDF.saveSession();
    await AskPDF.renderPdfPage();
  };

  AskPDF.loadPreviewFromBlob = async function loadPreviewFromBlob(blob) {
    const buffer = await blob.arrayBuffer();
    try {
      state.pdf = await pdfjsLib.getDocument({ data: buffer }).promise;
    } catch (error) {
      throw new Error("This PDF could not be previewed. It may be invalid or corrupted.");
    }
    await AskPDF.renderPdfPage();
  };

  AskPDF.applyLength = function applyLength(length) {
    state.length = length || "medium";
    document.querySelectorAll("#length-toggle button").forEach((item) => {
      item.classList.toggle("active", item.dataset.length === state.length);
    });
  };

  AskPDF.applyScope = function applyScope(scope) {
    const value = scope || "document";
    const input = document.querySelector(`input[name="scope"][value="${value}"]`);
    if (input) input.checked = true;
    els.pagePicker.classList.toggle("hidden", value !== "pages");
  };

  AskPDF.renderResult = function renderResult(result) {
    state.result = result;
    const scopeLabel =
      result.scope === "all"
        ? "all uploaded PDFs"
        : result.scope === "document"
          ? "this document"
          : result.scope === "page"
            ? `page ${result.pages[0]}`
            : `pages ${result.pages.join(", ")}`;
    const engineLabel = result.engine === "gemini" ? "Gemini" : "local";
    const modeLabel = result.mode === "chunked" ? ` · chunked (${result.chunkCount || "?"} parts)` : "";
    const wordsLabel = result.generatedWordCount ? ` · ${result.generatedWordCount} words` : "";
    els.resultMeta.textContent = `${result.length} summary of ${scopeLabel} · ${engineLabel}${modeLabel}${wordsLabel}`;
    els.summaryText.textContent = result.summary;
    els.takeaways.innerHTML = result.takeaways.map((item) => `<li>${AskPDF.escapeHtml(item)}</li>`).join("");
    els.takeawaysBlock.classList.toggle("hidden", result.takeaways.length === 0);
    els.copyBtn.disabled = false;
    els.exportTxt.disabled = false;
    els.exportPdf.disabled = false;
    AskPDF.syncPanelHeights();
  };

  AskPDF.waitForSummary = async function waitForSummary() {
    const watchId = state.watchId;
    const docId = state.document?.id;
    state.polling = true;
    AskPDF.setBusy(true);
    const started = Date.now();
    try {
      while (state.watchId === watchId && state.document?.id === docId && state.polling) {
        const data = await AskPDF.parseJson(await fetch(`/api/documents/${docId}/progress`));
        const progress = data.progress || {};
        AskPDF.renderProgress(progress);
        if (progress.status === "done" && progress.result) {
          AskPDF.renderResult(progress.result);
          AskPDF.renderProgress(null);
          return;
        }
        if (progress.status === "error") {
          AskPDF.renderProgress(null);
          throw new Error(progress.error || progress.message || "Summary generation failed.");
        }
        if (progress.status === "idle") {
          AskPDF.renderProgress(null);
          return;
        }
        if (Date.now() - started > 30 * 60 * 1000) {
          AskPDF.renderProgress(null);
          throw new Error("The summary was interrupted. Please generate it again.");
        }
        await AskPDF.sleep(450);
      }
    } finally {
      if (state.watchId === watchId) {
        state.polling = false;
        AskPDF.setBusy(false);
      }
    }
  };

  AskPDF.generateSummary = async function generateSummary() {
    if (!state.document) return;
    AskPDF.hideBanner();
    const scope = AskPDF.currentScope();
    const payload = { scope, length: state.length };
    if (scope === "page") payload.page = state.page;
    if (scope === "pages") {
      payload.pages = Array.from(state.selectedPages).sort((a, b) => a - b);
      if (!payload.pages.length) {
        AskPDF.showBanner("Select at least one page to summarize.");
        return;
      }
    }

    AskPDF.saveSession();
    AskPDF.setBusy(true);
    AskPDF.renderProgress({ status: "running", message: "Starting summary…", current: 0, total: 1 });
    try {
      const response = await fetch(`/api/documents/${state.document.id}/summarize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      await AskPDF.parseJson(response);
      await AskPDF.waitForSummary();
    } catch (error) {
      AskPDF.renderProgress(null);
      AskPDF.showBanner(error.message);
      AskPDF.setBusy(false);
    }
  };

  AskPDF.exportSummary = async function exportSummary(format) {
    if (!state.document || !state.result) return;
    try {
      const response = await fetch(`/api/documents/${state.document.id}/export`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ format }),
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.error || "Export failed.");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      const stem = state.result.scope === "all"
        ? "all-pdfs"
        : state.document.filename.replace(/\.pdf$/i, "");
      link.href = url;
      link.download = `${stem}-summary.${format}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      AskPDF.showBanner(error.message);
    }
  };
})();

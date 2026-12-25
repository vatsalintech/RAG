(() => {
  const pdfjsLib = window.pdfjsLib;
  pdfjsLib.GlobalWorkerOptions.workerSrc = "/static/vendor/pdf.worker.min.js";

  const STORAGE_KEY = "pdf-summarizer-session";
  const state = {
    document: null,
    pdf: null,
    page: 1,
    length: "medium",
    selectedPages: new Set(),
    result: null,
    rendering: false,
    polling: false,
    ragPolling: false,
    asking: false,
  };

  const els = {
    banner: document.getElementById("banner"),
    empty: document.getElementById("empty-state"),
    workspace: document.getElementById("workspace"),
    dropzone: document.getElementById("dropzone"),
    fileInput: document.getElementById("file-input"),
    browseBtn: document.getElementById("browse-btn"),
    removeBtn: document.getElementById("remove-btn"),
    metaFilename: document.getElementById("meta-filename"),
    metaSize: document.getElementById("meta-size"),
    metaPages: document.getElementById("meta-pages"),
    metaWords: document.getElementById("meta-words"),
    pagePicker: document.getElementById("page-picker"),
    summarizeBtn: document.getElementById("summarize-btn"),
    progressWrap: document.getElementById("progress-wrap"),
    progressText: document.getElementById("progress-text"),
    progressFill: document.getElementById("progress-fill"),
    prevPage: document.getElementById("prev-page"),
    nextPage: document.getElementById("next-page"),
    pageInput: document.getElementById("page-input"),
    pageTotal: document.getElementById("page-total"),
    canvas: document.getElementById("pdf-canvas"),
    pageText: document.getElementById("page-text"),
    resultMeta: document.getElementById("result-meta"),
    summaryText: document.getElementById("summary-text"),
    takeawaysBlock: document.getElementById("takeaways-block"),
    takeaways: document.getElementById("takeaways"),
    copyBtn: document.getElementById("copy-btn"),
    exportTxt: document.getElementById("export-txt"),
    exportPdf: document.getElementById("export-pdf"),
    ragStatus: document.getElementById("rag-status"),
    chatLog: document.getElementById("chat-log"),
    chatForm: document.getElementById("chat-form"),
    chatInput: document.getElementById("chat-input"),
    chatSend: document.getElementById("chat-send"),
  };

  function showBanner(message, ok = false) {
    els.banner.textContent = message;
    els.banner.classList.toggle("ok", ok);
    els.banner.classList.remove("hidden");
  }

  function hideBanner() {
    els.banner.classList.add("hidden");
    els.banner.textContent = "";
  }

  function currentScope() {
    return document.querySelector('input[name="scope"]:checked').value;
  }

  function saveSession() {
    if (!state.document) {
      localStorage.removeItem(STORAGE_KEY);
      return;
    }
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        id: state.document.id,
        page: state.page,
        length: state.length,
        scope: currentScope(),
        selectedPages: Array.from(state.selectedPages).sort((a, b) => a - b),
      })
    );
  }

  function setBusy(isBusy) {
    els.summarizeBtn.disabled = isBusy;
    els.summarizeBtn.textContent = isBusy ? "Summarizing…" : "Generate summary";
  }

  function renderProgress(progress) {
    if (!progress || !progress.status || progress.status === "idle" || progress.status === "done") {
      els.progressWrap.classList.add("hidden");
      return;
    }
    els.progressWrap.classList.remove("hidden");
    els.progressText.textContent = progress.message || "Summarizing…";
    const total = Math.max(Number(progress.total) || 1, 1);
    const current = Math.min(Math.max(Number(progress.current) || 0, 0), total);
    const percent = progress.status === "retrying" ? Math.max(12, (current / total) * 100) : (current / total) * 100;
    els.progressFill.style.width = `${Math.max(8, percent)}%`;
  }

  async function parseJson(response) {
    const data = await response.json().catch(() => ({}));
    if (!response.ok || data.ok === false) {
      throw new Error(data.error || "Something went wrong. Please try again.");
    }
    return data;
  }

  function resetResults() {
    state.result = null;
    els.resultMeta.textContent = "Generate a summary to see results here.";
    els.summaryText.textContent = "";
    els.takeaways.innerHTML = "";
    els.takeawaysBlock.classList.add("hidden");
    els.copyBtn.disabled = true;
    els.exportTxt.disabled = true;
    els.exportPdf.disabled = true;
    renderChat([]);
    setChatReady(false, "Preparing this document for questions…");
  }

  function setChatReady(isReady, message) {
    els.chatInput.disabled = !isReady || state.asking;
    els.chatSend.disabled = !isReady || state.asking;
    els.ragStatus.textContent = message;
  }

  function renderChat(history) {
    const items = history || [];
    if (!items.length) {
      els.chatLog.innerHTML = '<p class="muted">Ask a question about the uploaded PDF.</p>';
      return;
    }
    els.chatLog.innerHTML = items.map((item) => {
      const pages = item.pages?.length ? `Pages ${item.pages.join(", ")}` : "";
      const confidence = item.confidence?.label ? `Confidence: ${item.confidence.label}` : "";
      const meta = [pages, confidence].filter(Boolean).join(" · ");
      const citations = (item.citations || []).map((citation) => (
        `<p class="chat-sources">p. ${citation.page}: ${escapeHtml(citation.quote || "")}</p>`
      )).join("");
      const conflicts = (item.contradictions || []).map((conflict) => (
        `<p class="chat-sources">Conflict: ${escapeHtml(conflict.detail || "")}</p>`
      )).join("");
      const details = `${meta ? `<p class="chat-sources">${escapeHtml(meta)}</p>` : ""}${citations}${conflicts}`;
      return `<div class="chat-msg ${item.role === "user" ? "user" : "assistant"}">${escapeHtml(item.text)}${details}</div>`;
    }).join("");
    els.chatLog.scrollTop = els.chatLog.scrollHeight;
  }

  function applyRagState(document) {
    const status = document?.ragStatus || "pending";
    if (status === "ready") {
      setChatReady(true, "Ready for questions");
      return;
    }
    if (status === "error") {
      setChatReady(false, document.ragError || "Questions are unavailable for this PDF.");
      return;
    }
    setChatReady(false, "Preparing this document for questions…");
  }

  async function waitForRag() {
    if (!state.document || state.ragPolling) return;
    state.ragPolling = true;
    try {
      while (state.document) {
        const response = await fetch(`/api/documents/${state.document.id}`);
        const data = await parseJson(response);
        state.document = data.document;
        applyRagState(state.document);
        renderChat(state.document.chatHistory || []);
        if (state.document.ragStatus === "ready" || state.document.ragStatus === "error") {
          return;
        }
        await sleep(700);
      }
    } catch (error) {
      setChatReady(false, error.message);
    } finally {
      state.ragPolling = false;
    }
  }

  async function askQuestion(event) {
    event.preventDefault();
    if (!state.document || state.asking) return;
    const question = els.chatInput.value.trim();
    if (!question) return;
    hideBanner();
    state.asking = true;
    setChatReady(false, "Looking through the PDF…");
    try {
      const response = await fetch(`/api/documents/${state.document.id}/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      const data = await parseJson(response);
      els.chatInput.value = "";
      renderChat(data.chatHistory || []);
      setChatReady(true, "Ready for questions");
    } catch (error) {
      showBanner(error.message);
      applyRagState(state.document);
    } finally {
      state.asking = false;
      if (state.document?.ragStatus === "ready") {
        setChatReady(true, "Ready for questions");
      }
    }
  }

  function renderMeta() {
    const doc = state.document;
    els.metaFilename.textContent = doc.filename;
    els.metaSize.textContent = doc.sizeLabel;
    els.metaPages.textContent = String(doc.pageCount);
    els.metaWords.textContent = String(doc.totalWords);
    els.pageTotal.textContent = `/ ${doc.pageCount}`;
    els.pageInput.max = String(doc.pageCount);
  }

  function renderPagePicker() {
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
        saveSession();
      });
      els.pagePicker.appendChild(chip);
    }
  }

  function updatePageText() {
    const page = state.document?.pages.find((item) => item.page === state.page);
    els.pageText.textContent = page?.text || "No selectable text on this page.";
  }

  async function renderPdfPage() {
    if (!state.pdf || state.rendering) return;
    state.rendering = true;
    try {
      const page = await state.pdf.getPage(state.page);
      const wrap = els.canvas.parentElement;
      const base = page.getViewport({ scale: 1 });
      const scale = Math.min(1.35, (wrap.clientWidth - 32) / base.width);
      const viewport = page.getViewport({ scale: Math.max(scale, 0.6) });
      const context = els.canvas.getContext("2d");
      els.canvas.width = viewport.width;
      els.canvas.height = viewport.height;
      await page.render({ canvasContext: context, viewport }).promise;
      els.pageInput.value = String(state.page);
      els.prevPage.disabled = state.page <= 1;
      els.nextPage.disabled = state.page >= state.document.pageCount;
      updatePageText();
    } finally {
      state.rendering = false;
    }
  }

  async function goToPage(page) {
    if (!state.document) return;
    const next = Math.min(state.document.pageCount, Math.max(1, page));
    state.page = next;
    saveSession();
    await renderPdfPage();
  }

  function showWorkspace() {
    els.empty.classList.add("hidden");
    els.workspace.classList.remove("hidden");
  }

  function showEmpty() {
    els.workspace.classList.add("hidden");
    els.empty.classList.remove("hidden");
  }

  async function loadPreviewFromBlob(blob) {
    const buffer = await blob.arrayBuffer();
    try {
      state.pdf = await pdfjsLib.getDocument({ data: buffer }).promise;
    } catch (error) {
      throw new Error("This PDF could not be previewed. It may be invalid or corrupted.");
    }
    await renderPdfPage();
  }

  async function loadPreview(file) {
    await loadPreviewFromBlob(file);
  }

  function applyLength(length) {
    state.length = length || "medium";
    document.querySelectorAll("#length-toggle button").forEach((item) => {
      item.classList.toggle("active", item.dataset.length === state.length);
    });
  }

  function applyScope(scope) {
    const value = scope || "document";
    const input = document.querySelector(`input[name="scope"][value="${value}"]`);
    if (input) input.checked = true;
    els.pagePicker.classList.toggle("hidden", value !== "pages");
  }

  async function uploadFile(file) {
    hideBanner();
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      showBanner("Only PDF files are supported. Please upload a .pdf file.");
      return;
    }

    const form = new FormData();
    form.append("file", file);

    try {
      const response = await fetch("/api/documents", { method: "POST", body: form });
      const data = await parseJson(response);
      if (state.document) {
        await fetch(`/api/documents/${state.document.id}`, { method: "DELETE" }).catch(() => {});
      }
      state.document = data.document;
      state.page = 1;
      state.selectedPages = new Set([1]);
      applyLength("medium");
      applyScope("document");
      resetResults();
      renderMeta();
      renderPagePicker();
      showWorkspace();
      applyRagState(state.document);
      renderChat(state.document.chatHistory || []);
      await loadPreview(file);
      saveSession();
      showBanner(`Loaded ${data.document.filename} · ${data.document.pageCount} pages`, true);
      waitForRag();
    } catch (error) {
      showBanner(error.message);
    }
  }

  async function removeDocument() {
    hideBanner();
    if (state.document) {
      await fetch(`/api/documents/${state.document.id}`, { method: "DELETE" }).catch(() => {});
    }
    state.document = null;
    state.pdf = null;
    state.page = 1;
    state.selectedPages = new Set();
    resetResults();
    renderProgress(null);
    setBusy(false);
    state.ragPolling = false;
    state.asking = false;
    els.fileInput.value = "";
    saveSession();
    showEmpty();
  }

  function renderResult(result) {
    state.result = result;
    const scopeLabel =
      result.scope === "document"
        ? "entire document"
        : result.scope === "page"
          ? `page ${result.pages[0]}`
          : `pages ${result.pages.join(", ")}`;
    const engineLabel = result.engine === "gemini" ? "Gemini" : "local";
    const modeLabel =
      result.mode === "chunked"
        ? ` · chunked (${result.chunkCount || "?"} parts)`
        : "";
    const wordsLabel = result.generatedWordCount
      ? ` · ${result.generatedWordCount} words`
      : "";
    els.resultMeta.textContent = `${result.length} summary of ${scopeLabel} · ${engineLabel}${modeLabel}${wordsLabel}`;
    els.summaryText.textContent = result.summary;
    els.takeaways.innerHTML = result.takeaways.map((item) => `<li>${escapeHtml(item)}</li>`).join("");
    els.takeawaysBlock.classList.toggle("hidden", result.takeaways.length === 0);
    els.copyBtn.disabled = false;
    els.exportTxt.disabled = false;
    els.exportPdf.disabled = false;
  }

  function escapeHtml(value) {
    return String(value)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  async function waitForSummary() {
    state.polling = true;
    setBusy(true);
    const started = Date.now();
    try {
      while (state.document && state.polling) {
        const response = await fetch(`/api/documents/${state.document.id}/progress`);
        const data = await parseJson(response);
        const progress = data.progress || {};
        renderProgress(progress);
        if (progress.status === "done" && progress.result) {
          renderResult(progress.result);
          renderProgress(null);
          return;
        }
        if (progress.status === "error") {
          renderProgress(null);
          throw new Error(progress.error || progress.message || "Summary generation failed.");
        }
        if (progress.status === "idle") {
          renderProgress(null);
          return;
        }
        if (Date.now() - started > 15 * 60 * 1000) {
          renderProgress(null);
          throw new Error("The summary was interrupted. Please generate it again.");
        }
        await sleep(450);
      }
    } finally {
      state.polling = false;
      setBusy(false);
    }
  }

  async function generateSummary() {
    if (!state.document) return;
    hideBanner();
    const scope = currentScope();
    const payload = { scope, length: state.length };
    if (scope === "page") payload.page = state.page;
    if (scope === "pages") {
      payload.pages = Array.from(state.selectedPages).sort((a, b) => a - b);
      if (!payload.pages.length) {
        showBanner("Select at least one page to summarize.");
        return;
      }
    }

    saveSession();
    setBusy(true);
    renderProgress({ status: "running", message: "Starting summary…", current: 0, total: 1 });
    try {
      const response = await fetch(`/api/documents/${state.document.id}/summarize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      await parseJson(response);
      await waitForSummary();
    } catch (error) {
      renderProgress(null);
      showBanner(error.message);
      setBusy(false);
    }
  }

  async function exportSummary(format) {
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
      const stem = state.document.filename.replace(/\.pdf$/i, "");
      link.href = url;
      link.download = `${stem}-summary.${format}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      showBanner(error.message);
    }
  }

  async function restoreSession() {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return;
    let saved;
    try {
      saved = JSON.parse(raw);
    } catch (error) {
      localStorage.removeItem(STORAGE_KEY);
      return;
    }
    if (!saved?.id) return;

    try {
      const metaResponse = await fetch(`/api/documents/${saved.id}`);
      const meta = await parseJson(metaResponse);
      const fileResponse = await fetch(`/api/documents/${saved.id}/file`);
      if (!fileResponse.ok) {
        throw new Error("This document is no longer available. Please upload the PDF again.");
      }
      const blob = await fileResponse.blob();
      state.document = meta.document;
      state.page = Math.min(Math.max(Number(saved.page) || 1, 1), meta.document.pageCount);
      state.selectedPages = new Set(saved.selectedPages?.length ? saved.selectedPages : [1]);
      applyLength(saved.length);
      applyScope(saved.scope);
      resetResults();
      renderMeta();
      renderPagePicker();
      showWorkspace();
      if (meta.document.lastResult) {
        renderResult(meta.document.lastResult);
      }
      applyRagState(meta.document);
      renderChat(meta.document.chatHistory || []);
      if (meta.document.ragStatus !== "ready" && meta.document.ragStatus !== "error") {
        waitForRag();
      }
      const progress = meta.document.progress;
      if (progress && progress.status === "error") {
        showBanner(progress.error || progress.message || "The summary was interrupted. Please generate it again.");
      }
      try {
        await loadPreviewFromBlob(blob);
      } catch (previewError) {
        showBanner(previewError.message);
      }
      if (progress && (progress.status === "running" || progress.status === "retrying")) {
        hideBanner();
        await waitForSummary();
      }
      saveSession();
    } catch (error) {
      localStorage.removeItem(STORAGE_KEY);
      showEmpty();
    }
  }

  function bindDropzone() {
    els.browseBtn.addEventListener("click", (event) => {
      event.stopPropagation();
      els.fileInput.click();
    });
    els.dropzone.addEventListener("click", () => els.fileInput.click());
    els.dropzone.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        els.fileInput.click();
      }
    });
    els.fileInput.addEventListener("change", () => uploadFile(els.fileInput.files[0]));
    ["dragenter", "dragover"].forEach((name) => {
      els.dropzone.addEventListener(name, (event) => {
        event.preventDefault();
        els.dropzone.classList.add("dragover");
      });
    });
    ["dragleave", "drop"].forEach((name) => {
      els.dropzone.addEventListener(name, (event) => {
        event.preventDefault();
        els.dropzone.classList.remove("dragover");
      });
    });
    els.dropzone.addEventListener("drop", (event) => {
      const file = event.dataTransfer.files[0];
      uploadFile(file);
    });
  }

  function bindWorkspace() {
    els.removeBtn.addEventListener("click", removeDocument);
    els.prevPage.addEventListener("click", () => goToPage(state.page - 1));
    els.nextPage.addEventListener("click", () => goToPage(state.page + 1));
    els.pageInput.addEventListener("change", () => goToPage(Number(els.pageInput.value) || 1));
    els.summarizeBtn.addEventListener("click", generateSummary);
    els.copyBtn.addEventListener("click", async () => {
      if (!state.result) return;
      await navigator.clipboard.writeText(state.result.summary);
      showBanner("Summary copied to the clipboard.", true);
    });
    els.exportTxt.addEventListener("click", () => exportSummary("txt"));
    els.exportPdf.addEventListener("click", () => exportSummary("pdf"));
    els.chatForm.addEventListener("submit", askQuestion);

    document.querySelectorAll('input[name="scope"]').forEach((input) => {
      input.addEventListener("change", () => {
        els.pagePicker.classList.toggle("hidden", currentScope() !== "pages");
        saveSession();
      });
    });

    document.querySelectorAll("#length-toggle button").forEach((button) => {
      button.addEventListener("click", () => {
        applyLength(button.dataset.length);
        saveSession();
      });
    });

    window.addEventListener("keydown", (event) => {
      if (!state.document) return;
      const tag = (event.target && event.target.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (event.key === "ArrowLeft") goToPage(state.page - 1);
      if (event.key === "ArrowRight") goToPage(state.page + 1);
    });
    window.addEventListener("resize", () => {
      if (state.pdf) renderPdfPage();
    });
  }

  bindDropzone();
  bindWorkspace();
  restoreSession();
})();

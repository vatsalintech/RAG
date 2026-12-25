(() => {
  const pdfjsLib = window.pdfjsLib;
  pdfjsLib.GlobalWorkerOptions.workerSrc = "/static/vendor/pdf.worker.min.js";

  const STORAGE_KEY = "pdf-summarizer-session";
  const MAX_FILES = 20;
  const state = {
    document: null,
    library: [],
    pdf: null,
    page: 1,
    length: "medium",
    selectedPages: new Set(),
    result: null,
    rendering: false,
    polling: false,
    ragPolling: false,
    asking: false,
    watchId: 0,
  };

  const els = {
    banner: document.getElementById("banner"),
    empty: document.getElementById("empty-state"),
    workspace: document.getElementById("workspace"),
    dropzone: document.getElementById("dropzone"),
    fileInput: document.getElementById("file-input"),
    addFileInput: document.getElementById("add-file-input"),
    browseBtn: document.getElementById("browse-btn"),
    addFilesBtn: document.getElementById("add-files-btn"),
    removeBtn: document.getElementById("remove-btn"),
    clearBtn: document.getElementById("clear-btn"),
    fileList: document.getElementById("file-list"),
    docCount: document.getElementById("doc-count"),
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

  function nextWatch() {
    state.watchId += 1;
    state.polling = false;
    state.ragPolling = false;
    return state.watchId;
  }

  function saveSession() {
    if (!state.library.length) {
      localStorage.removeItem(STORAGE_KEY);
      return;
    }
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        ids: state.library.map((item) => item.id),
        id: state.document?.id || state.library[0].id,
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
      els.chatLog.innerHTML = '<p class="muted">Ask a question about the selected PDF.</p>';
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

  function upsertLibrary(summary) {
    const index = state.library.findIndex((item) => item.id === summary.id);
    if (index >= 0) state.library[index] = { ...state.library[index], ...summary };
    else state.library.push(summary);
  }

  function renderLibrary() {
    els.docCount.textContent = `${state.library.length} / ${MAX_FILES}`;
    els.addFilesBtn.disabled = state.library.length >= MAX_FILES;
    els.fileList.innerHTML = "";
    state.library.forEach((item) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "file-item" + (state.document?.id === item.id ? " active" : "");
      const pageLabel = item.pageCount === 1 ? "1 page" : `${item.pageCount} pages`;
      button.innerHTML = `${escapeHtml(item.filename)}<span>${pageLabel} · ${escapeHtml(item.sizeLabel)}</span>`;
      button.addEventListener("click", () => {
        if (state.document?.id !== item.id) selectDocument(item.id);
      });
      els.fileList.appendChild(button);
    });
  }

  async function waitForRag() {
    if (!state.document || state.ragPolling) return;
    const watchId = state.watchId;
    const docId = state.document.id;
    state.ragPolling = true;
    try {
      while (state.watchId === watchId && state.document?.id === docId) {
        const response = await fetch(`/api/documents/${docId}`);
        const data = await parseJson(response);
        if (state.watchId !== watchId || state.document?.id !== docId) return;
        state.document = data.document;
        upsertLibrary(data.document);
        applyRagState(state.document);
        renderChat(state.document.chatHistory || []);
        renderLibrary();
        if (state.document.ragStatus === "ready" || state.document.ragStatus === "error") {
          return;
        }
        await sleep(700);
      }
    } catch (error) {
      if (state.watchId === watchId) setChatReady(false, error.message);
    } finally {
      if (state.watchId === watchId) state.ragPolling = false;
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

  function remainingSlots() {
    return Math.max(MAX_FILES - state.library.length, 0);
  }

  function pdfFiles(fileList) {
    return Array.from(fileList || []).filter((file) => file.name.toLowerCase().endsWith(".pdf"));
  }

  async function openDocument(docId, options = {}) {
    const watchId = nextWatch();
    const metaResponse = await fetch(`/api/documents/${docId}`);
    const meta = await parseJson(metaResponse);
    const fileResponse = await fetch(`/api/documents/${docId}/file`);
    if (!fileResponse.ok) {
      throw new Error("This document is no longer available. Please upload the PDF again.");
    }
    const blob = await fileResponse.blob();
    if (state.watchId !== watchId) return;

    state.document = meta.document;
    upsertLibrary(meta.document);
    state.page = Math.min(Math.max(Number(options.page) || 1, 1), meta.document.pageCount);
    state.selectedPages = new Set(options.selectedPages?.length ? options.selectedPages : [1]);
    applyLength(options.length || "medium");
    applyScope(options.scope || "document");
    resetResults();
    renderMeta();
    renderPagePicker();
    renderLibrary();
    showWorkspace();
    if ((options.scope || "document") === "all" && meta.document.libraryResult) {
      renderResult(meta.document.libraryResult);
    } else if (meta.document.lastResult) {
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
  }

  async function selectDocument(docId) {
    hideBanner();
    try {
      await openDocument(docId);
    } catch (error) {
      showBanner(error.message);
    }
  }

  async function uploadFiles(fileList) {
    hideBanner();
    const files = pdfFiles(fileList);
    if (!files.length) {
      showBanner("Only PDF files are supported. Please upload .pdf files.");
      return;
    }

    const remaining = remainingSlots();
    if (remaining <= 0) {
      showBanner("You can upload up to 20 PDFs. Remove a file before adding another.");
      return;
    }
    if (files.length > remaining) {
      showBanner(`You can upload up to 20 PDFs. You can add ${remaining} more file${remaining === 1 ? "" : "s"}.`);
      return;
    }

    const form = new FormData();
    files.forEach((file) => form.append("files", file));

    try {
      const response = await fetch("/api/documents", { method: "POST", body: form });
      const data = await parseJson(response);
      const created = data.documents || (data.document ? [data.document] : []);
      state.library = data.library || state.library;
      created.forEach((document) => upsertLibrary(document));
      const firstId = created[0]?.id;
      if (firstId) {
        await openDocument(firstId);
      } else {
        renderLibrary();
      }
      const failed = (data.errors || []).map((item) => item.filename).filter(Boolean);
      const loadedLabel = created.length === 1
        ? `Loaded ${created[0].filename} · ${created[0].pageCount} pages`
        : `Loaded ${created.length} PDFs`;
      if (failed.length) {
        showBanner(`${loadedLabel}. Could not add: ${failed.join(", ")}`);
      } else {
        showBanner(loadedLabel, true);
      }
    } catch (error) {
      showBanner(error.message);
    } finally {
      els.fileInput.value = "";
      els.addFileInput.value = "";
    }
  }

  async function removeDocument() {
    hideBanner();
    if (!state.document) return;
    const removedId = state.document.id;
    await fetch(`/api/documents/${removedId}`, { method: "DELETE" }).catch(() => {});
    state.library = state.library.filter((item) => item.id !== removedId);
    if (!state.library.length) {
      await resetWorkspace();
      return;
    }
    renderLibrary();
    await selectDocument(state.library[0].id);
  }

  async function clearDocuments() {
    hideBanner();
    const ids = state.library.map((item) => item.id);
    await Promise.all(ids.map((id) => fetch(`/api/documents/${id}`, { method: "DELETE" }).catch(() => {})));
    await resetWorkspace();
  }

  async function resetWorkspace() {
    nextWatch();
    state.document = null;
    state.library = [];
    state.pdf = null;
    state.page = 1;
    state.selectedPages = new Set();
    resetResults();
    renderProgress(null);
    setBusy(false);
    state.asking = false;
    els.fileInput.value = "";
    els.addFileInput.value = "";
    renderLibrary();
    saveSession();
    showEmpty();
  }

  function renderResult(result) {
    state.result = result;
    const scopeLabel =
      result.scope === "all"
        ? "all uploaded PDFs"
        : result.scope === "document"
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
    const watchId = state.watchId;
    const docId = state.document?.id;
    state.polling = true;
    setBusy(true);
    const started = Date.now();
    try {
      while (state.watchId === watchId && state.document?.id === docId && state.polling) {
        const response = await fetch(`/api/documents/${docId}/progress`);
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
        if (Date.now() - started > 30 * 60 * 1000) {
          renderProgress(null);
          throw new Error("The summary was interrupted. Please generate it again.");
        }
        await sleep(450);
      }
    } finally {
      if (state.watchId === watchId) {
        state.polling = false;
        setBusy(false);
      }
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
      showBanner(error.message);
    }
  }

  async function restoreSession() {
    const raw = localStorage.getItem(STORAGE_KEY);
    let saved = null;
    if (raw) {
      try {
        saved = JSON.parse(raw);
      } catch (error) {
        localStorage.removeItem(STORAGE_KEY);
      }
    }

    try {
      const listed = await parseJson(await fetch("/api/documents"));
      const available = listed.documents || [];
      if (!available.length) {
        localStorage.removeItem(STORAGE_KEY);
        return;
      }
      const savedIds = saved?.ids?.length ? saved.ids : (saved?.id ? [saved.id] : []);
      const ordered = [];
      savedIds.forEach((id) => {
        const match = available.find((item) => item.id === id);
        if (match) ordered.push(match);
      });
      available.forEach((item) => {
        if (!ordered.some((entry) => entry.id === item.id)) ordered.push(item);
      });
      state.library = ordered.slice(0, MAX_FILES);
      const activeId = (saved?.id && state.library.some((item) => item.id === saved.id))
        ? saved.id
        : state.library[0].id;
      await openDocument(activeId, {
        page: saved?.id === activeId ? saved.page : 1,
        length: saved?.length,
        scope: saved?.scope,
        selectedPages: saved?.id === activeId ? saved.selectedPages : [1],
      });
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
    els.fileInput.addEventListener("change", () => uploadFiles(els.fileInput.files));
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
      uploadFiles(event.dataTransfer.files);
    });
  }

  function bindWorkspace() {
    els.addFilesBtn.addEventListener("click", () => {
      if (state.library.length >= MAX_FILES) {
        showBanner("You can upload up to 20 PDFs. Remove a file before adding another.");
        return;
      }
      els.addFileInput.click();
    });
    els.addFileInput.addEventListener("change", () => uploadFiles(els.addFileInput.files));
    els.removeBtn.addEventListener("click", removeDocument);
    els.clearBtn.addEventListener("click", clearDocuments);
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
        if (currentScope() === "all" && state.document?.libraryResult) {
          renderResult(state.document.libraryResult);
        }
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

(() => {
  const AskPDF = (window.AskPDF = window.AskPDF || {});

  const pdfjsLib = window.pdfjsLib;
  pdfjsLib.GlobalWorkerOptions.workerSrc = "/static/vendor/pdf.worker.min.js";

  AskPDF.pdfjsLib = pdfjsLib;
  AskPDF.STORAGE_KEY = "askpdf-session";
  AskPDF.MAX_FILES = 20;
  AskPDF.MIN_ZOOM = 0.5;
  AskPDF.MAX_ZOOM = 3;
  AskPDF.ZOOM_STEP = 0.1;

  AskPDF.state = {
    document: null,
    library: [],
    pdf: null,
    page: 1,
    zoom: 1,
    length: "medium",
    selectedPages: new Set(),
    result: null,
    rendering: false,
    renderQueued: false,
    polling: false,
    ragPolling: false,
    asking: false,
    watchId: 0,
    chatOpen: false,
    chatScope: "document",
    chatHistory: [],
    libraryChatHistory: [],
    openCitations: new Set(),
    openDocInfo: new Set(),
  };

  AskPDF.els = {
    banner: document.getElementById("banner"),
    empty: document.getElementById("empty-state"),
    workspace: document.getElementById("workspace"),
    dropzone: document.getElementById("dropzone"),
    fileInput: document.getElementById("file-input"),
    addFileInput: document.getElementById("add-file-input"),
    browseBtn: document.getElementById("browse-btn"),
    addFilesBtn: document.getElementById("add-files-btn"),
    clearBtn: document.getElementById("clear-btn"),
    fileList: document.getElementById("file-list"),
    docCount: document.getElementById("doc-count"),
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
    zoomOut: document.getElementById("zoom-out"),
    zoomIn: document.getElementById("zoom-in"),
    zoomFit: document.getElementById("zoom-fit"),
    zoomLabel: document.getElementById("zoom-label"),
    pageText: document.getElementById("page-text"),
    resultMeta: document.getElementById("result-meta"),
    summaryText: document.getElementById("summary-text"),
    takeawaysBlock: document.getElementById("takeaways-block"),
    takeaways: document.getElementById("takeaways"),
    copyBtn: document.getElementById("copy-btn"),
    exportTxt: document.getElementById("export-txt"),
    exportPdf: document.getElementById("export-pdf"),
    ragStatus: document.getElementById("rag-status"),
    chatTitle: document.getElementById("chat-title"),
    chatScopeToggle: document.getElementById("chat-scope-toggle"),
    chatLog: document.getElementById("chat-log"),
    chatForm: document.getElementById("chat-form"),
    chatInput: document.getElementById("chat-input"),
    chatSend: document.getElementById("chat-send"),
    openChatBtn: document.getElementById("open-chat-btn"),
    closeChatBtn: document.getElementById("close-chat-btn"),
    clearChatBtn: document.getElementById("clear-chat-btn"),
    chatDrawer: document.getElementById("chat-drawer"),
    viewerPanel: document.getElementById("viewer-panel"),
    resultsPanel: document.getElementById("results-panel"),
  };

  AskPDF.showBanner = function showBanner(message, ok = false) {
    AskPDF.els.banner.textContent = message;
    AskPDF.els.banner.classList.toggle("ok", ok);
    AskPDF.els.banner.classList.remove("hidden");
  };

  AskPDF.hideBanner = function hideBanner() {
    AskPDF.els.banner.classList.add("hidden");
    AskPDF.els.banner.textContent = "";
  };

  AskPDF.currentScope = function currentScope() {
    return document.querySelector('input[name="scope"]:checked').value;
  };

  AskPDF.nextWatch = function nextWatch() {
    AskPDF.state.watchId += 1;
    AskPDF.state.polling = false;
    AskPDF.state.ragPolling = false;
    return AskPDF.state.watchId;
  };

  AskPDF.saveSession = function saveSession() {
    const { state } = AskPDF;
    if (!state.library.length) {
      localStorage.removeItem(AskPDF.STORAGE_KEY);
      return;
    }
    localStorage.setItem(
      AskPDF.STORAGE_KEY,
      JSON.stringify({
        ids: state.library.map((item) => item.id),
        id: state.document?.id || state.library[0].id,
        page: state.page,
        zoom: state.zoom,
        length: state.length,
        scope: AskPDF.currentScope(),
        chatScope: state.chatScope,
        selectedPages: Array.from(state.selectedPages).sort((a, b) => a - b),
      })
    );
  };

  AskPDF.setBusy = function setBusy(isBusy) {
    AskPDF.els.summarizeBtn.disabled = isBusy;
    AskPDF.els.summarizeBtn.textContent = isBusy ? "Summarizing…" : "Generate summary";
  };

  AskPDF.renderProgress = function renderProgress(progress) {
    const { els } = AskPDF;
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
  };

  AskPDF.parseJson = async function parseJson(response) {
    const data = await response.json().catch(() => ({}));
    if (!response.ok || data.ok === false) {
      throw new Error(data.error || "Something went wrong. Please try again.");
    }
    return data;
  };

  AskPDF.syncPanelHeights = function syncPanelHeights() {
    const { els } = AskPDF;
    if (!els.viewerPanel || !els.resultsPanel || els.workspace.classList.contains("hidden")) return;
    const height = Math.round(els.viewerPanel.getBoundingClientRect().height);
    if (height > 0) els.resultsPanel.style.height = `${height}px`;
  };

  AskPDF.upsertLibrary = function upsertLibrary(summary) {
    const { state } = AskPDF;
    const index = state.library.findIndex((item) => item.id === summary.id);
    if (index >= 0) state.library[index] = { ...state.library[index], ...summary };
    else state.library.push(summary);
  };

  AskPDF.escapeHtml = function escapeHtml(value) {
    return String(value)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  };

  AskPDF.sleep = function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  };
})();

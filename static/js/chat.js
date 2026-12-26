(() => {
  const AskPDF = window.AskPDF;
  const { state, els } = AskPDF;

  AskPDF.updateClearChatBtn = function updateClearChatBtn() {
    els.clearChatBtn.disabled = state.asking || !(state.chatHistory || []).length;
  };

  AskPDF.setChatOpen = function setChatOpen(isOpen) {
    state.chatOpen = Boolean(isOpen);
    els.chatDrawer.classList.toggle("hidden", !state.chatOpen);
    els.openChatBtn.setAttribute("aria-expanded", String(state.chatOpen));
    AskPDF.syncPanelHeights();
    if (state.chatOpen && !els.chatInput.disabled) {
      els.chatInput.focus();
    }
  };

  AskPDF.setChatReady = function setChatReady(isReady, message) {
    els.chatInput.disabled = !isReady || state.asking;
    els.chatSend.disabled = !isReady || state.asking;
    els.ragStatus.textContent = message;
    AskPDF.updateClearChatBtn();
  };

  AskPDF.activeChatHistory = function activeChatHistory() {
    if (state.chatScope === "all") return state.libraryChatHistory || [];
    return state.document?.chatHistory || [];
  };

  AskPDF.libraryRagSummary = function libraryRagSummary() {
    const docs = state.library || [];
    const total = docs.length;
    const ready = docs.filter((item) => item.ragStatus === "ready").length;
    const pending = docs.filter((item) => item.ragStatus !== "ready" && item.ragStatus !== "error").length;
    return { total, ready, pending };
  };

  AskPDF.libraryNeedsRagPolling = function libraryNeedsRagPolling() {
    return AskPDF.libraryRagSummary().pending > 0;
  };

  AskPDF.applyChatScope = function applyChatScope(scope, shouldRender = true) {
    state.chatScope = scope === "all" ? "all" : "document";
    document.querySelectorAll("#chat-scope-toggle button").forEach((button) => {
      button.classList.toggle("active", button.dataset.chatScope === state.chatScope);
    });
    if (els.chatTitle) {
      els.chatTitle.textContent = state.chatScope === "all" ? "Ask all PDFs" : "Ask this PDF";
    }
    els.chatInput.placeholder = state.chatScope === "all"
      ? "Ask a question across all uploaded PDFs"
      : "Ask a question about this PDF";
    if (shouldRender) {
      state.openCitations = new Set();
      AskPDF.renderChat(AskPDF.activeChatHistory());
      AskPDF.applyRagState(state.document);
      if (state.chatScope === "all" && AskPDF.libraryNeedsRagPolling()) {
        AskPDF.waitForRag();
      }
    }
  };

  AskPDF.renderChat = function renderChat(history) {
    const items = history || [];
    state.chatHistory = items;
    if (!items.length) {
      const emptyLabel = state.chatScope === "all"
        ? "Ask a question across all uploaded PDFs."
        : "Ask a question about the selected PDF.";
      els.chatLog.innerHTML = `<p class="muted">${emptyLabel}</p>`;
      AskPDF.updateClearChatBtn();
      return;
    }
    els.chatLog.innerHTML = items.map((item, index) => {
      const citationFiles = Array.from(
        new Set((item.citations || []).map((citation) => citation.filename).filter(Boolean))
      );
      const sourceFiles = Array.from(
        new Set((item.sources || []).map((source) => source.filename).filter(Boolean))
      );
      const files = citationFiles.length ? citationFiles : sourceFiles;
      const isMulti = item.scope === "all" || files.length > 1;
      const abstained = Boolean(item.abstained);
      const locationMeta = abstained
        ? ""
        : (isMulti && files.length
          ? files.join(", ")
          : (item.pages?.length ? `Pages ${item.pages.join(", ")}` : ""));
      const confidence = (!abstained && item.confidence?.label) ? `Confidence: ${item.confidence.label}` : "";
      const meta = [locationMeta, confidence].filter(Boolean).join(" · ");
      const citations = (item.citations || []).map((citation) => {
        const citeLabel = citation.filename
          ? `${AskPDF.escapeHtml(citation.filename)} · p. ${citation.page}`
          : `p. ${citation.page}`;
        return `<p class="chat-sources">${citeLabel}: ${AskPDF.escapeHtml(citation.quote || "")}</p>`;
      }).join("");
      const conflicts = (item.contradictions || []).map((conflict) => (
        `<p class="chat-sources">Conflict: ${AskPDF.escapeHtml(conflict.detail || "")}</p>`
      )).join("");
      const citationCount = (item.citations || []).length;
      const citationsOpen = state.openCitations.has(index);
      const citationToggle = citationCount
        ? `<button type="button" class="citation-toggle" data-citation-index="${index}" aria-expanded="${citationsOpen}">${citationsOpen ? "Hide citations" : "Show citations"}</button>`
        : "";
      const citationList = citationCount
        ? `<div class="citation-list${citationsOpen ? "" : " hidden"}">${citations}</div>`
        : "";
      const details = `${meta ? `<p class="chat-sources">${AskPDF.escapeHtml(meta)}</p>` : ""}${citationToggle}${citationList}${conflicts}`;
      return `<div class="chat-msg ${item.role === "user" ? "user" : "assistant"}">${AskPDF.escapeHtml(item.text)}${details}</div>`;
    }).join("");
    els.chatLog.scrollTop = els.chatLog.scrollHeight;
    AskPDF.updateClearChatBtn();
  };

  AskPDF.toggleCitations = function toggleCitations(index) {
    if (state.openCitations.has(index)) state.openCitations.delete(index);
    else state.openCitations.add(index);
    const scrollTop = els.chatLog.scrollTop;
    AskPDF.renderChat(state.chatHistory);
    els.chatLog.scrollTop = scrollTop;
  };

  AskPDF.applyRagState = function applyRagState(document) {
    if (state.chatScope === "all") {
      const { total, ready, pending } = AskPDF.libraryRagSummary();
      if (!total) {
        AskPDF.setChatReady(false, "Upload PDFs to ask questions.");
        return;
      }
      if (ready === total) {
        AskPDF.setChatReady(true, total === 1 ? "Ready for questions (1 PDF)" : `Ready — searching all ${total} PDFs`);
        return;
      }
      if (ready > 0) {
        const extra = pending > 0 ? " (others preparing…)" : "";
        AskPDF.setChatReady(true, `Searching ${ready} of ${total} ready PDFs${extra}`);
        return;
      }
      if (pending > 0) {
        AskPDF.setChatReady(false, "Preparing your PDFs for questions…");
        return;
      }
      AskPDF.setChatReady(false, "Questions are unavailable for the uploaded PDFs.");
      return;
    }
    const status = document?.ragStatus || "pending";
    if (status === "ready") {
      AskPDF.setChatReady(true, "Ready for questions");
      return;
    }
    if (status === "error") {
      AskPDF.setChatReady(false, document.ragError || "Questions are unavailable for this PDF.");
      return;
    }
    AskPDF.setChatReady(false, "Preparing this document for questions…");
  };

  AskPDF.waitForRag = async function waitForRag() {
    if (!state.document || state.ragPolling) return;
    const watchId = state.watchId;
    const docId = state.document.id;
    state.ragPolling = true;
    try {
      while (state.watchId === watchId && state.document?.id === docId) {
        const listed = await AskPDF.parseJson(await fetch("/api/documents"));
        if (state.watchId !== watchId || state.document?.id !== docId) return;
        (listed.documents || []).forEach((item) => AskPDF.upsertLibrary(item));

        const data = await AskPDF.parseJson(await fetch(`/api/documents/${docId}`));
        if (state.watchId !== watchId || state.document?.id !== docId) return;
        state.document = data.document;
        state.libraryChatHistory = data.document.libraryChatHistory || state.libraryChatHistory;
        AskPDF.upsertLibrary(data.document);
        AskPDF.applyRagState(state.document);
        if (!state.asking && state.chatScope === "document") {
          AskPDF.renderChat(state.document.chatHistory || []);
        }
        AskPDF.renderLibrary();
        const docDone = state.document.ragStatus === "ready" || state.document.ragStatus === "error";
        if (docDone && !AskPDF.libraryNeedsRagPolling()) {
          return;
        }
        await AskPDF.sleep(700);
      }
    } catch (error) {
      if (state.watchId === watchId) AskPDF.setChatReady(false, error.message);
    } finally {
      if (state.watchId === watchId) state.ragPolling = false;
    }
  };

  AskPDF.askQuestion = async function askQuestion(event) {
    event.preventDefault();
    if (!state.document || state.asking) return;
    const question = els.chatInput.value.trim();
    if (!question) return;
    const scope = state.chatScope;
    AskPDF.hideBanner();
    state.asking = true;
    AskPDF.setChatReady(false, scope === "all" ? "Looking through all PDFs…" : "Looking through the PDF…");
    try {
      const response = await fetch(`/api/documents/${state.document.id}/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, scope }),
      });
      const data = await AskPDF.parseJson(response);
      els.chatInput.value = "";
      if (scope === "all") {
        state.libraryChatHistory = data.chatHistory || [];
      } else {
        state.document.chatHistory = data.chatHistory || [];
      }
      if (state.chatScope === scope) {
        AskPDF.renderChat(data.chatHistory || []);
      }
    } catch (error) {
      AskPDF.showBanner(error.message);
    } finally {
      state.asking = false;
      AskPDF.applyRagState(state.document);
    }
  };

  AskPDF.clearChat = async function clearChat() {
    if (!state.document || state.asking || !(state.chatHistory || []).length) return;
    const scope = state.chatScope;
    AskPDF.hideBanner();
    try {
      const response = await fetch(`/api/documents/${state.document.id}/chat?scope=${encodeURIComponent(scope)}`, {
        method: "DELETE",
      });
      const data = await AskPDF.parseJson(response);
      if (scope === "all") {
        state.libraryChatHistory = data.chatHistory || [];
      } else {
        state.document.chatHistory = data.chatHistory || [];
      }
      if (state.chatScope === scope) {
        state.openCitations = new Set();
        AskPDF.renderChat([]);
      }
    } catch (error) {
      AskPDF.showBanner(error.message);
    }
  };
})();

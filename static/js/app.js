(() => {
  const AskPDF = window.AskPDF;
  const { state, els, STORAGE_KEY, MAX_FILES, ZOOM_STEP } = AskPDF;

    els.empty.classList.add("hidden");
    els.workspace.classList.remove("hidden");
    AskPDF.syncPanelHeights();
  }
  function showWorkspace() {
    els.empty.classList.add("hidden");
    els.workspace.classList.remove("hidden");
    AskPDF.syncPanelHeights();
  }

  function hideBanner() {
    els.banner.classList.add("hidden");
    els.banner.textContent = "";
    function showEmpty() {
      els.workspace.classList.add("hidden");
      els.empty.classList.remove("hidden");
    }
    function showEmpty() {
      els.workspace.classList.add("hidden");
      els.empty.classList.remove("hidden");
    }

    function currentScope() {
      return document.querySelector('input[name="scope"]:checked').value;
      function remainingSlots() {
        return Math.max(MAX_FILES - state.library.length, 0);
      }
      function remainingSlots() {
        return Math.max(MAX_FILES - state.library.length, 0);
      }

      function nextWatch() {
        state.watchId += 1;
        state.polling = false;
        state.ragPolling = false;
        return state.watchId;
        function pdfFiles(fileList) {
          return Array.from(fileList || []).filter((file) => file.name.toLowerCase().endsWith(".pdf"));
        }
        function pdfFiles(fileList) {
          return Array.from(fileList || []).filter((file) => file.name.toLowerCase().endsWith(".pdf"));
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
              zoom: state.zoom,
              length: state.length,
              scope: currentScope(),
              chatScope: state.chatScope,
              selectedPages: Array.from(state.selectedPages).sort((a, b) => a - b),
            })
          );
        }
        function infoIcon() {
          return '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"></circle><path d="M12 11v6"></path><path d="M12 8h.01"></path></svg>';
        }

        function setBusy(isBusy) {
          els.summarizeBtn.disabled = isBusy;
          els.summarizeBtn.textContent = isBusy ? "Summarizing…" : "Generate summary";
        }
        function trashIcon() {
          return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16"></path><path d="M9 7V5h6v2"></path><path d="M7 7l1 13h8l1-13"></path><path d="M10 11v6"></path><path d="M14 11v6"></path></svg>';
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
          state.openCitations = new Set();
          renderChat([]);
          setChatReady(false, "Preparing this document for questions…");
        }

        function syncPanelHeights() {
          if (!els.viewerPanel || !els.resultsPanel || els.workspace.classList.contains("hidden")) return;
          const height = Math.round(els.viewerPanel.getBoundingClientRect().height);
          if (height > 0) els.resultsPanel.style.height = `${height}px`;
        }

        function updateClearChatBtn() {
          els.clearChatBtn.disabled = state.asking || !(state.chatHistory || []).length;
        }

        function setChatOpen(isOpen) {
          state.chatOpen = Boolean(isOpen);
          els.chatDrawer.classList.toggle("hidden", !state.chatOpen);
          els.openChatBtn.setAttribute("aria-expanded", String(state.chatOpen));
          syncPanelHeights();
          if (state.chatOpen && !els.chatInput.disabled) {
            els.chatInput.focus();
          }
        }

        function setChatReady(isReady, message) {
          els.chatInput.disabled = !isReady || state.asking;
          els.chatSend.disabled = !isReady || state.asking;
          els.ragStatus.textContent = message;
          updateClearChatBtn();
        }

        function activeChatHistory() {
          if (state.chatScope === "all") return state.libraryChatHistory || [];
          return state.document?.chatHistory || [];
        }

        function applyChatScope(scope, shouldRender = true) {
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
            renderChat(activeChatHistory());
            applyRagState(state.document);
            if (state.chatScope === "all" && libraryNeedsRagPolling()) {
              waitForRag();
            }
          }
        }

        function libraryRagSummary() {
          const docs = state.library || [];
          const total = docs.length;
          const ready = docs.filter((item) => item.ragStatus === "ready").length;
          const pending = docs.filter((item) => item.ragStatus !== "ready" && item.ragStatus !== "error").length;
          return { total, ready, pending };
        }

        function libraryNeedsRagPolling() {
          return libraryRagSummary().pending > 0;
        }

        function renderChat(history) {
          const items = history || [];
          state.chatHistory = items;
          if (!items.length) {
            const emptyLabel = state.chatScope === "all"
              ? "Ask a question across all uploaded PDFs."
              : "Ask a question about the selected PDF.";
            els.chatLog.innerHTML = `<p class="muted">${emptyLabel}</p>`;
            updateClearChatBtn();
            return;
          }
          els.chatLog.innerHTML = items.map((item, index) => {
            const citationFiles = Array.from(
              new Set(
                (item.citations || [])
                  .map((citation) => citation.filename)
                  .filter(Boolean)
              )
            );
            const sourceFiles = Array.from(
              new Set(
                (item.sources || [])
                  .map((source) => source.filename)
                  .filter(Boolean)
              )
            );
            const files = citationFiles.length ? citationFiles : sourceFiles;
            const isMulti = item.scope === "all" || files.length > 1;
            const locationMeta = isMulti && files.length
              ? files.join(", ")
              : (item.pages?.length ? `Pages ${item.pages.join(", ")}` : "");
            const confidence = item.confidence?.label ? `Confidence: ${item.confidence.label}` : "";
            const meta = [locationMeta, confidence].filter(Boolean).join(" · ");
            const citations = (item.citations || []).map((citation) => {
              const citeLabel = citation.filename
                ? `${escapeHtml(citation.filename)} · p. ${citation.page}`
                : `p. ${citation.page}`;
              return `<p class="chat-sources">${citeLabel}: ${escapeHtml(citation.quote || "")}</p>`;
            }).join("");
            const conflicts = (item.contradictions || []).map((conflict) => (
              `<p class="chat-sources">Conflict: ${escapeHtml(conflict.detail || "")}</p>`
            )).join("");
            const citationCount = (item.citations || []).length;
            const citationsOpen = state.openCitations.has(index);
            const citationToggle = citationCount
              ? `<button type="button" class="citation-toggle" data-citation-index="${index}" aria-expanded="${citationsOpen}">${citationsOpen ? "Hide citations" : "Show citations"}</button>`
              : "";
            const citationList = citationCount
              ? `<div class="citation-list${citationsOpen ? "" : " hidden"}">${citations}</div>`
              : "";
            const details = `${meta ? `<p class="chat-sources">${escapeHtml(meta)}</p>` : ""}${citationToggle}${citationList}${conflicts}`;
            return `<div class="chat-msg ${item.role === "user" ? "user" : "assistant"}">${escapeHtml(item.text)}${details}</div>`;
          }).join("");
          els.chatLog.scrollTop = els.chatLog.scrollHeight;
          updateClearChatBtn();
        }

        function toggleCitations(index) {
          if (state.openCitations.has(index)) state.openCitations.delete(index);
          else state.openCitations.add(index);
          const scrollTop = els.chatLog.scrollTop;
          renderChat(state.chatHistory);
          els.chatLog.scrollTop = scrollTop;
        }

        function applyRagState(document) {
          if (state.chatScope === "all") {
            const { total, ready, pending } = libraryRagSummary();
            if (!total) {
              setChatReady(false, "Upload PDFs to ask questions.");
              return;
            }
            if (ready === total) {
              setChatReady(true, total === 1 ? "Ready for questions (1 PDF)" : `Ready — searching all ${total} PDFs`);
              return;
            }
            if (ready > 0) {
              const extra = pending > 0 ? " (others preparing…)" : "";
              setChatReady(true, `Searching ${ready} of ${total} ready PDFs${extra}`);
              return;
            }
            if (pending > 0) {
              setChatReady(false, "Preparing your PDFs for questions…");
              return;
            }
            setChatReady(false, "Questions are unavailable for the uploaded PDFs.");
            return;
          }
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

        function infoIcon() {
          return '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"></circle><path d="M12 11v6"></path><path d="M12 8h.01"></path></svg>';
        }

        function trashIcon() {
          return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16"></path><path d="M9 7V5h6v2"></path><path d="M7 7l1 13h8l1-13"></path><path d="M10 11v6"></path><path d="M14 11v6"></path></svg>';
        }

        function renderLibrary() {
          AskPDF.renderLibrary = function renderLibrary() {
            els.docCount.textContent = `${state.library.length} / ${MAX_FILES}`;
            els.addFilesBtn.disabled = state.library.length >= MAX_FILES;
            els.fileList.innerHTML = "";
            state.library.forEach((item) => {
              const card = document.createElement("div");
              const isActive = state.document?.id === item.id;
              const infoOpen = state.openDocInfo.has(item.id);
              const pageLabel = item.pageCount === 1 ? "1 page" : `${item.pageCount} pages`;
              card.className = "file-card" + (isActive ? " active" : "");
              card.innerHTML = `
  AskPDF.renderLibrary = function renderLibrary() {
    els.docCount.textContent = `${ state.library.length } / ${MAX_FILES}`;
              els.addFilesBtn.disabled = state.library.length >= MAX_FILES;
              els.fileList.innerHTML = "";
              state.library.forEach((item) => {
                const card = document.createElement("div");
                const isActive = state.document?.id === item.id;
                const infoOpen = state.openDocInfo.has(item.id);
                const pageLabel = item.pageCount === 1 ? "1 page" : `${item.pageCount} pages`;
                card.className = "file-card" + (isActive ? " active" : "");
                card.innerHTML = `
        <div class="file-row">
          <button type="button" class="file-item">${escapeHtml(item.filename)}</button>
          <button type="button" class="file-icon-btn file-info-btn" aria-expanded="${infoOpen}" aria-label="Show details for ${escapeHtml(item.filename)}">${infoIcon()}</button>
          <button type="button" class="file-icon-btn file-delete" aria-label="Remove ${escapeHtml(item.filename)}">${trashIcon()}</button>
          <button type="button" class="file-item">${AskPDF.escapeHtml(item.filename)}</button>
          <button type="button" class="file-icon-btn file-info-btn" aria-expanded="${infoOpen}" aria-label="Show details for ${AskPDF.escapeHtml(item.filename)}">${infoIcon()}</button>
          <button type="button" class="file-icon-btn file-delete" aria-label="Remove ${AskPDF.escapeHtml(item.filename)}">${trashIcon()}</button>
        </div>
        <dl class="file-info${infoOpen ? "" : " hidden"}">
          <div><dt>Pages</dt><dd>${escapeHtml(pageLabel)}</dd></div>
          <div><dt>Extracted words</dt><dd>${escapeHtml(String(item.totalWords ?? "—"))}</dd></div>
          <div><dt>File size</dt><dd>${escapeHtml(item.sizeLabel || "—")}</dd></div>
          <div><dt>Pages</dt><dd>${AskPDF.escapeHtml(pageLabel)}</dd></div>
          <div><dt>Extracted words</dt><dd>${AskPDF.escapeHtml(String(item.totalWords ?? "—"))}</dd></div>
          <div><dt>File size</dt><dd>${AskPDF.escapeHtml(item.sizeLabel || "—")}</dd></div>
        </dl>
      `;
                card.querySelector(".file-item").addEventListener("click", () => {
                  if (state.document?.id !== item.id) selectDocument(item.id);
                });
                card.querySelector(".file-info-btn").addEventListener("click", (event) => {
                  event.stopPropagation();
                  if (state.openDocInfo.has(item.id)) state.openDocInfo.delete(item.id);
                  else state.openDocInfo.add(item.id);
                  renderLibrary();
                  AskPDF.renderLibrary();
                });
                card.querySelector(".file-delete").addEventListener("click", (event) => {
                  event.stopPropagation();
                  removeDocument(item.id);
                });
                els.fileList.appendChild(card);
              });
            }
          };
          card.querySelector(".file-item").addEventListener("click", () => {
            if (state.document?.id !== item.id) selectDocument(item.id);
          });
          card.querySelector(".file-info-btn").addEventListener("click", (event) => {
            event.stopPropagation();
            if (state.openDocInfo.has(item.id)) state.openDocInfo.delete(item.id);
            else state.openDocInfo.add(item.id);
            AskPDF.renderLibrary();
          });
          card.querySelector(".file-delete").addEventListener("click", (event) => {
            event.stopPropagation();
            removeDocument(item.id);
          });
          els.fileList.appendChild(card);
        });
      };

      async function waitForRag() {
        if (!state.document || state.ragPolling) return;
        const watchId = state.watchId;
        const docId = state.document.id;
        state.ragPolling = true;
        try {
          while (state.watchId === watchId && state.document?.id === docId) {
            const listed = await parseJson(await fetch("/api/documents"));
            if (state.watchId !== watchId || state.document?.id !== docId) return;
            const available = listed.documents || [];
            available.forEach((item) => upsertLibrary(item));
            async function openDocument(docId, options = {}) {
              const watchId = AskPDF.nextWatch();
              const meta = await AskPDF.parseJson(await fetch(`/api/documents/${docId}`));
              const fileResponse = await fetch(`/api/documents/${docId}/file`);
              if (!fileResponse.ok) {
                throw new Error("This document is no longer available. Please upload the PDF again.");
              }
              const blob = await fileResponse.blob();
              if (state.watchId !== watchId) return;

              const response = await fetch(`/api/documents/${docId}`);
              const data = await parseJson(response);
              if (state.watchId !== watchId || state.document?.id !== docId) return;
              state.document = data.document;
              state.libraryChatHistory = data.document.libraryChatHistory || state.libraryChatHistory;
              upsertLibrary(data.document);
              applyRagState(state.document);
              if (!state.asking && state.chatScope === "document") {
                renderChat(state.document.chatHistory || []);
              }
              renderLibrary();
              const docDone = state.document.ragStatus === "ready" || state.document.ragStatus === "error";
              const allDone = !libraryNeedsRagPolling();
              if (docDone && allDone) {
                return;
              }
              await sleep(700);
            }
          } catch (error) {
            if (state.watchId === watchId) setChatReady(false, error.message);
          } finally {
            if (state.watchId === watchId) state.ragPolling = false;
          }
          async function openDocument(docId, options = {}) {
            const watchId = AskPDF.nextWatch();
            const meta = await AskPDF.parseJson(await fetch(`/api/documents/${docId}`));
            const fileResponse = await fetch(`/api/documents/${docId}/file`);
            if (!fileResponse.ok) {
              throw new Error("This document is no longer available. Please upload the PDF again.");
            }
            const blob = await fileResponse.blob();
            if (state.watchId !== watchId) return;
            state.document = meta.document;
            state.libraryChatHistory = meta.document.libraryChatHistory || [];
            AskPDF.upsertLibrary(meta.document);
            state.page = Math.min(Math.max(Number(options.page) || 1, 1), meta.document.pageCount);
            state.selectedPages = new Set(options.selectedPages?.length ? options.selectedPages : [1]);
            AskPDF.applyLength(options.length || "medium");
            AskPDF.applyScope(options.scope || "document");
            AskPDF.applyChatScope(options.chatScope || state.chatScope, false);
            AskPDF.resetResults();
            AskPDF.renderMeta();
            AskPDF.renderPagePicker();
            AskPDF.renderLibrary();
            showWorkspace();
            if ((options.scope || "document") === "all" && meta.document.libraryResult) {
              AskPDF.renderResult(meta.document.libraryResult);
            } else if (meta.document.lastResult) {
              AskPDF.renderResult(meta.document.lastResult);
            }
            AskPDF.applyRagState(meta.document);
            AskPDF.renderChat(AskPDF.activeChatHistory());
            if ((meta.document.ragStatus !== "ready" && meta.document.ragStatus !== "error") || AskPDF.libraryNeedsRagPolling()) {
              AskPDF.waitForRag();
            }
            const progress = meta.document.progress;
            if (progress && progress.status === "error") {
              AskPDF.showBanner(progress.error || progress.message || "The summary was interrupted. Please generate it again.");
            }
            try {
              await AskPDF.loadPreviewFromBlob(blob);
            } catch (previewError) {
              AskPDF.showBanner(previewError.message);
            }
            if (progress && (progress.status === "running" || progress.status === "retrying")) {
              AskPDF.hideBanner();
              await AskPDF.waitForSummary();
            }
            AskPDF.saveSession();
          }

          async function askQuestion(event) {
            event.preventDefault();
            if (!state.document || state.asking) return;
            const question = els.chatInput.value.trim();
            if (!question) return;
            const scope = state.chatScope;
            hideBanner();
            state.asking = true;
            setChatReady(false, scope === "all" ? "Looking through all PDFs…" : "Looking through the PDF…");
            try {
              const response = await fetch(`/api/documents/${state.document.id}/ask`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ question, scope }),
              });
              const data = await parseJson(response);
              els.chatInput.value = "";
              if (scope === "all") {
                state.libraryChatHistory = data.chatHistory || [];
              } else {
                state.document.chatHistory = data.chatHistory || [];
              }
              if (state.chatScope === scope) {
                renderChat(data.chatHistory || []);
              }
            } catch (error) {
              showBanner(error.message);
            } finally {
              state.asking = false;
              applyRagState(state.document);
            }
            state.document = meta.document;
            state.libraryChatHistory = meta.document.libraryChatHistory || [];
            AskPDF.upsertLibrary(meta.document);
            state.page = Math.min(Math.max(Number(options.page) || 1, 1), meta.document.pageCount);
            state.selectedPages = new Set(options.selectedPages?.length ? options.selectedPages : [1]);
            AskPDF.applyLength(options.length || "medium");
            AskPDF.applyScope(options.scope || "document");
            AskPDF.applyChatScope(options.chatScope || state.chatScope, false);
            AskPDF.resetResults();
            AskPDF.renderMeta();
            AskPDF.renderPagePicker();
            AskPDF.renderLibrary();
            showWorkspace();
            if ((options.scope || "document") === "all" && meta.document.libraryResult) {
              AskPDF.renderResult(meta.document.libraryResult);
            } else if (meta.document.lastResult) {
              AskPDF.renderResult(meta.document.lastResult);
            }
            async function selectDocument(docId) {
              AskPDF.hideBanner();
              try {
                await openDocument(docId);
              } catch (error) {
                AskPDF.showBanner(error.message);
              }
            }

            async function clearChat() {
              if (!state.document || state.asking || !(state.chatHistory || []).length) return;
              const scope = state.chatScope;
              hideBanner();
              try {
                const response = await fetch(`/api/documents/${state.document.id}/chat?scope=${encodeURIComponent(scope)}`, {
                  method: "DELETE",
                });
                const data = await parseJson(response);
                if (scope === "all") {
                  state.libraryChatHistory = data.chatHistory || [];
                } else {
                  state.document.chatHistory = data.chatHistory || [];
                }
                if (state.chatScope === scope) {
                  state.openCitations = new Set();
                  renderChat([]);
                }
              } catch (error) {
                showBanner(error.message);
              }
              AskPDF.applyRagState(meta.document);
              AskPDF.renderChat(AskPDF.activeChatHistory());
              if ((meta.document.ragStatus !== "ready" && meta.document.ragStatus !== "error") || AskPDF.libraryNeedsRagPolling()) {
                AskPDF.waitForRag();
              }
              async function uploadFiles(fileList) {
                AskPDF.hideBanner();
                const files = pdfFiles(fileList);
                if (!files.length) {
                  AskPDF.showBanner("Only PDF files are supported. Please upload .pdf files.");
                  return;
                }

                function renderMeta() {
                  const doc = state.document;
                  els.pageTotal.textContent = `/ ${doc.pageCount}`;
                  els.pageInput.max = String(doc.pageCount);
                  const progress = meta.document.progress;
                  if (progress && progress.status === "error") {
                    AskPDF.showBanner(progress.error || progress.message || "The summary was interrupted. Please generate it again.");
                  }
                  const remaining = remainingSlots();
                  if (remaining <= 0) {
                    AskPDF.showBanner("You can upload up to 20 PDFs. Remove a file before adding another.");
                    return;
                  }
                  if (files.length > remaining) {
                    AskPDF.showBanner(`You can upload up to 20 PDFs. You can add ${remaining} more file${remaining === 1 ? "" : "s"}.`);
                    return;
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
                    try {
                      await AskPDF.loadPreviewFromBlob(blob);
                    } catch (previewError) {
                      AskPDF.showBanner(previewError.message);
                    }
                    const form = new FormData();
                    files.forEach((file) => form.append("files", file));

                    function updatePageText() {
                      const page = state.document?.pages.find((item) => item.page === state.page);
                      els.pageText.textContent = page?.text || "No selectable text on this page.";
                      if (progress && (progress.status === "running" || progress.status === "retrying")) {
                        AskPDF.hideBanner();
                        await AskPDF.waitForSummary();
                      }
                      AskPDF.saveSession();
                    }
                    try {
                      const response = await fetch("/api/documents", { method: "POST", body: form });
                      const data = await AskPDF.parseJson(response);
                      const created = data.documents || (data.document ? [data.document] : []);
                      state.library = data.library || state.library;
                      created.forEach((document) => AskPDF.upsertLibrary(document));
                      const firstId = created[0]?.id;
                      if (firstId) {
                        await openDocument(firstId);
                      } else {
                        AskPDF.renderLibrary();
                      }
                      const failed = (data.errors || []).map((item) => item.filename).filter(Boolean);
                      const loadedLabel = created.length === 1
                        ? `Loaded ${created[0].filename} · ${created[0].pageCount} pages`
                        : `Loaded ${created.length} PDFs`;
                      if (failed.length) {
                        AskPDF.showBanner(`${loadedLabel}. Could not add: ${failed.join(", ")}`);
                      } else {
                        AskPDF.showBanner(loadedLabel, true);
                      }
                    } catch (error) {
                      AskPDF.showBanner(error.message);
                    } finally {
                      els.fileInput.value = "";
                      els.addFileInput.value = "";
                    }
                  }

                  function clampZoom(value) {
                    const zoom = Number(value);
                    if (!Number.isFinite(zoom)) return 1;
                    return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Math.round(zoom * 10) / 10));
                    async function selectDocument(docId) {
                      AskPDF.hideBanner();
                      try {
                        await openDocument(docId);
                      } catch (error) {
                        AskPDF.showBanner(error.message);
                      }
                    }
                    async function removeDocument(docId) {
                      AskPDF.hideBanner();
                      const removedId = docId || state.document?.id;
                      if (!removedId) return;
                      await fetch(`/api/documents/${removedId}`, { method: "DELETE" }).catch(() => { });
                      state.library = state.library.filter((item) => item.id !== removedId);
                      state.openDocInfo.delete(removedId);
                      if (!state.library.length) {
                        await resetWorkspace();
                        return;
                      }
                      AskPDF.renderLibrary();
                      if (state.document?.id === removedId) {
                        await selectDocument(state.library[0].id);
                      } else if (state.chatScope === "all") {
                        AskPDF.applyRagState(state.document);
                      }
                    }

                    function updateZoomUi() {
                      const percent = Math.round(state.zoom * 100);
                      els.zoomLabel.textContent = `${percent}%`;
                      els.zoomOut.disabled = state.zoom <= MIN_ZOOM;
                      els.zoomIn.disabled = state.zoom >= MAX_ZOOM;
                      els.zoomFit.disabled = state.zoom === 1;
                      async function uploadFiles(fileList) {
                        AskPDF.hideBanner();
                        const files = pdfFiles(fileList);
                        if (!files.length) {
                          AskPDF.showBanner("Only PDF files are supported. Please upload .pdf files.");
                          return;
                        }
                        async function clearDocuments() {
                          AskPDF.hideBanner();
                          const ids = state.library.map((item) => item.id);
                          await Promise.all(ids.map((id) => fetch(`/api/documents/${id}`, { method: "DELETE" }).catch(() => { })));
                          await resetWorkspace();
                        }

                        function setZoom(value, rerender = true) {
                          state.zoom = clampZoom(value);
                          updateZoomUi();
                          saveSession();
                          if (rerender && state.pdf) renderPdfPage();
                          const remaining = remainingSlots();
                          if (remaining <= 0) {
                            AskPDF.showBanner("You can upload up to 20 PDFs. Remove a file before adding another.");
                            return;
                          }
                          if (files.length > remaining) {
                            AskPDF.showBanner(`You can upload up to 20 PDFs. You can add ${remaining} more file${remaining === 1 ? "" : "s"}.`);
                            return;
                          }
                          async function resetWorkspace() {
                            AskPDF.nextWatch();
                            state.document = null;
                            state.library = [];
                            state.pdf = null;
                            state.page = 1;
                            state.selectedPages = new Set();
                            AskPDF.resetResults();
                            AskPDF.setChatOpen(false);
                            AskPDF.renderProgress(null);
                            AskPDF.setBusy(false);
                            state.asking = false;
                            state.libraryChatHistory = [];
                            state.openCitations = new Set();
                            state.openDocInfo = new Set();
                            els.fileInput.value = "";
                            els.addFileInput.value = "";
                            AskPDF.renderLibrary();
                            AskPDF.saveSession();
                            showEmpty();
                          }

                          async function renderPdfPage() {
                            if (!state.pdf) return;
                            if (state.rendering) {
                              state.renderQueued = true;
                              return;
                              const form = new FormData();
                              files.forEach((file) => form.append("files", file));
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
                                  const response = await fetch("/api/documents", { method: "POST", body: form });
                                  const data = await AskPDF.parseJson(response);
                                  const created = data.documents || (data.document ? [data.document] : []);
                                  state.library = data.library || state.library;
                                  created.forEach((document) => AskPDF.upsertLibrary(document));
                                  const firstId = created[0]?.id;
                                  if (firstId) {
                                    await openDocument(firstId);
                                  } else {
                                    AskPDF.renderLibrary();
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
                                    updateZoomUi();
                                  } finally {
                                    state.rendering = false;
                                    syncPanelHeights();
                                    if (state.renderQueued) {
                                      state.renderQueued = false;
                                      renderPdfPage();
                                    }
                                    const failed = (data.errors || []).map((item) => item.filename).filter(Boolean);
                                    const loadedLabel = created.length === 1
                                      ? `Loaded ${created[0].filename} · ${created[0].pageCount} pages`
                                      : `Loaded ${created.length} PDFs`;
                                    if (failed.length) {
                                      AskPDF.showBanner(`${loadedLabel}. Could not add: ${failed.join(", ")}`);
                                    } else {
                                      AskPDF.showBanner(loadedLabel, true);
                                    }
                                  } catch (error) {
                                    AskPDF.showBanner(error.message);
                                  } finally {
                                    els.fileInput.value = "";
                                    els.addFileInput.value = "";
                                  }
                                }
    try {
                                  const listed = await AskPDF.parseJson(await fetch("/api/documents"));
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
                                  AskPDF.setZoom(saved?.zoom, false);
                                  const activeId = (saved?.id && state.library.some((item) => item.id === saved.id))
                                    ? saved.id
                                    : state.library[0].id;
                                  await openDocument(activeId, {
                                    page: saved?.id === activeId ? saved.page : 1,
                                    length: saved?.length,
                                    scope: saved?.scope,
                                    chatScope: saved?.chatScope,
                                    selectedPages: saved?.id === activeId ? saved.selectedPages : [1],
                                  });
                                } catch (error) {
                                  localStorage.removeItem(STORAGE_KEY);
                                  showEmpty();
                                }
                              }

                              async function goToPage(page) {
                                if (!state.document) return;
                                const next = Math.min(state.document.pageCount, Math.max(1, page));
                                state.page = next;
                                saveSession();
                                await renderPdfPage();
                                async function removeDocument(docId) {
                                  AskPDF.hideBanner();
                                  const removedId = docId || state.document?.id;
                                  if (!removedId) return;
                                  await fetch(`/api/documents/${removedId}`, { method: "DELETE" }).catch(() => { });
                                  state.library = state.library.filter((item) => item.id !== removedId);
                                  state.openDocInfo.delete(removedId);
                                  if (!state.library.length) {
                                    await resetWorkspace();
                                    return;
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

                                  function showWorkspace() {
                                    els.empty.classList.add("hidden");
                                    els.workspace.classList.remove("hidden");
                                    syncPanelHeights();
                                    AskPDF.renderLibrary();
                                    if (state.document?.id === removedId) {
                                      await selectDocument(state.library[0].id);
                                    } else if (state.chatScope === "all") {
                                      AskPDF.applyRagState(state.document);
                                    }
                                  }

                                  function showEmpty() {
                                    els.workspace.classList.add("hidden");
                                    els.empty.classList.remove("hidden");
                                  }
                                  async function clearDocuments() {
                                    AskPDF.hideBanner();
                                    const ids = state.library.map((item) => item.id);
                                    await Promise.all(ids.map((id) => fetch(`/api/documents/${id}`, { method: "DELETE" }).catch(() => { })));
                                    await resetWorkspace();
                                  }

                                  async function loadPreviewFromBlob(blob) {
                                    const buffer = await blob.arrayBuffer();
                                    async function resetWorkspace() {
                                      AskPDF.nextWatch();
                                      state.document = null;
                                      state.library = [];
                                      state.pdf = null;
                                      state.page = 1;
                                      state.selectedPages = new Set();
                                      AskPDF.resetResults();
                                      AskPDF.setChatOpen(false);
                                      AskPDF.renderProgress(null);
                                      AskPDF.setBusy(false);
                                      state.asking = false;
                                      state.libraryChatHistory = [];
                                      state.openCitations = new Set();
                                      state.openDocInfo = new Set();
                                      els.fileInput.value = "";
                                      els.addFileInput.value = "";
                                      AskPDF.renderLibrary();
                                      AskPDF.saveSession();
                                      showEmpty();
                                    }

                                    async function restoreSession() {
                                      const raw = localStorage.getItem(STORAGE_KEY);
                                      let saved = null;
                                      if (raw) {
                                        try {
                                          state.pdf = await pdfjsLib.getDocument({ data: buffer }).promise;
                                          saved = JSON.parse(raw);
                                        } catch (error) {
                                          throw new Error("This PDF could not be previewed. It may be invalid or corrupted.");
                                          localStorage.removeItem(STORAGE_KEY);
                                        }
                                        await renderPdfPage();
                                      }

                                      function applyLength(length) {
                                        state.length = length || "medium";
                                        document.querySelectorAll("#length-toggle button").forEach((item) => {
                                          item.classList.toggle("active", item.dataset.length === state.length);
                                          try {
                                            const listed = await AskPDF.parseJson(await fetch("/api/documents"));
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
                                            AskPDF.setZoom(saved?.zoom, false);
                                            const activeId = (saved?.id && state.library.some((item) => item.id === saved.id))
                                              ? saved.id
                                              : state.library[0].id;
                                            await openDocument(activeId, {
                                              page: saved?.id === activeId ? saved.page : 1,
                                              length: saved?.length,
                                              scope: saved?.scope,
                                              chatScope: saved?.chatScope,
                                              selectedPages: saved?.id === activeId ? saved.selectedPages : [1],
                                            });
                                          } catch (error) {
                                            localStorage.removeItem(STORAGE_KEY);
                                            showEmpty();
                                          }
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
                                                  const blob = await fileResponse.blob();
                                                  if (state.watchId !== watchId) return;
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

                                              state.document = meta.document;
                                              state.libraryChatHistory = meta.document.libraryChatHistory || [];
                                              upsertLibrary(meta.document);
                                              state.page = Math.min(Math.max(Number(options.page) || 1, 1), meta.document.pageCount);
                                              state.selectedPages = new Set(options.selectedPages?.length ? options.selectedPages : [1]);
                                              applyLength(options.length || "medium");
                                              applyScope(options.scope || "document");
                                              applyChatScope(options.chatScope || state.chatScope, false);
                                              resetResults();
                                              renderMeta();
                                              renderPagePicker();
                                              renderLibrary();
                                              showWorkspace();
                                              if ((options.scope || "document") === "all" && meta.document.libraryResult) {
                                                renderResult(meta.document.libraryResult);
                                              } else if (meta.document.lastResult) {
                                                renderResult(meta.document.lastResult);
                                                function bindWorkspace() {
                                                  els.addFilesBtn.addEventListener("click", () => {
                                                    if (state.library.length >= MAX_FILES) {
                                                      AskPDF.showBanner("You can upload up to 20 PDFs. Remove a file before adding another.");
                                                      return;
                                                    }
                                                    applyRagState(meta.document);
                                                    renderChat(activeChatHistory());
                                                    if ((meta.document.ragStatus !== "ready" && meta.document.ragStatus !== "error") || libraryNeedsRagPolling()) {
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
  function bindWorkspace() {
                                                      els.addFilesBtn.addEventListener("click", () => {
                                                        if (state.library.length >= MAX_FILES) {
                                                          AskPDF.showBanner("You can upload up to 20 PDFs. Remove a file before adding another.");
                                                          return;
                                                        }
                                                        els.addFileInput.click();
                                                      });
                                                      els.addFileInput.addEventListener("change", () => uploadFiles(els.addFileInput.files));
                                                      els.clearBtn.addEventListener("click", clearDocuments);
                                                      els.prevPage.addEventListener("click", () => AskPDF.goToPage(state.page - 1));
                                                      els.nextPage.addEventListener("click", () => AskPDF.goToPage(state.page + 1));
                                                      els.pageInput.addEventListener("change", () => AskPDF.goToPage(Number(els.pageInput.value) || 1));
                                                      els.zoomOut.addEventListener("click", () => AskPDF.setZoom(state.zoom - ZOOM_STEP));
                                                      els.zoomIn.addEventListener("click", () => AskPDF.setZoom(state.zoom + ZOOM_STEP));
                                                      els.zoomFit.addEventListener("click", () => AskPDF.setZoom(1));
                                                      els.canvas.parentElement.addEventListener("wheel", (event) => {
                                                        if (!(event.ctrlKey || event.metaKey) || !state.pdf) return;
                                                        event.preventDefault();
                                                        AskPDF.setZoom(state.zoom + (event.deltaY < 0 ? ZOOM_STEP : -ZOOM_STEP));
                                                      }, { passive: false });
                                                      els.summarizeBtn.addEventListener("click", AskPDF.generateSummary);
                                                      els.copyBtn.addEventListener("click", async () => {
                                                        if (!state.result) return;
                                                        await navigator.clipboard.writeText(state.result.summary);
                                                        AskPDF.showBanner("Summary copied to the clipboard.", true);
                                                      });
                                                      els.exportTxt.addEventListener("click", () => AskPDF.exportSummary("txt"));
                                                      els.exportPdf.addEventListener("click", () => AskPDF.exportSummary("pdf"));
                                                      els.openChatBtn.addEventListener("click", () => AskPDF.setChatOpen(true));
                                                      els.closeChatBtn.addEventListener("click", () => AskPDF.setChatOpen(false));
                                                      els.clearChatBtn.addEventListener("click", AskPDF.clearChat);
                                                      els.chatForm.addEventListener("submit", AskPDF.askQuestion);
                                                      els.chatLog.addEventListener("click", (event) => {
                                                        const button = event.target.closest(".citation-toggle");
                                                        if (!button) return;
                                                        AskPDF.toggleCitations(Number(button.dataset.citationIndex));
                                                      });
                                                    });
                                                  els.addFileInput.addEventListener("change", () => uploadFiles(els.addFileInput.files));
                                                  els.clearBtn.addEventListener("click", clearDocuments);
                                                  els.prevPage.addEventListener("click", () => AskPDF.goToPage(state.page - 1));
                                                  els.nextPage.addEventListener("click", () => AskPDF.goToPage(state.page + 1));
                                                  els.pageInput.addEventListener("change", () => AskPDF.goToPage(Number(els.pageInput.value) || 1));
                                                  els.zoomOut.addEventListener("click", () => AskPDF.setZoom(state.zoom - ZOOM_STEP));
                                                  els.zoomIn.addEventListener("click", () => AskPDF.setZoom(state.zoom + ZOOM_STEP));
                                                  els.zoomFit.addEventListener("click", () => AskPDF.setZoom(1));
                                                  els.canvas.parentElement.addEventListener("wheel", (event) => {
                                                    if (!(event.ctrlKey || event.metaKey) || !state.pdf) return;
                                                    event.preventDefault();
                                                    AskPDF.setZoom(state.zoom + (event.deltaY < 0 ? ZOOM_STEP : -ZOOM_STEP));
                                                  }, { passive: false });
                                                  els.summarizeBtn.addEventListener("click", AskPDF.generateSummary);
                                                  els.copyBtn.addEventListener("click", async () => {
                                                    if (!state.result) return;
                                                    await navigator.clipboard.writeText(state.result.summary);
                                                    AskPDF.showBanner("Summary copied to the clipboard.", true);
                                                  });
                                                  els.exportTxt.addEventListener("click", () => AskPDF.exportSummary("txt"));
                                                  els.exportPdf.addEventListener("click", () => AskPDF.exportSummary("pdf"));
                                                  els.openChatBtn.addEventListener("click", () => AskPDF.setChatOpen(true));
                                                  els.closeChatBtn.addEventListener("click", () => AskPDF.setChatOpen(false));
                                                  els.clearChatBtn.addEventListener("click", AskPDF.clearChat);
                                                  els.chatForm.addEventListener("submit", AskPDF.askQuestion);
                                                  els.chatLog.addEventListener("click", (event) => {
                                                    const button = event.target.closest(".citation-toggle");
                                                    if (!button) return;
                                                    AskPDF.toggleCitations(Number(button.dataset.citationIndex));
                                                  });

                                                  async function selectDocument(docId) {
                                                    hideBanner();
                                                    try {
                                                      await openDocument(docId);
                                                    } catch (error) {
                                                      showBanner(error.message);
                                                      document.querySelectorAll('input[name="scope"]').forEach((input) => {
                                                        input.addEventListener("change", () => {
                                                          els.pagePicker.classList.toggle("hidden", AskPDF.currentScope() !== "pages");
                                                          if (AskPDF.currentScope() === "all" && state.document?.libraryResult) {
                                                            AskPDF.renderResult(state.document.libraryResult);
                                                          }
                                                        }
    document.querySelectorAll('input[name="scope"]').forEach((input) => {
                                                          input.addEventListener("change", () => {
                                                            els.pagePicker.classList.toggle("hidden", AskPDF.currentScope() !== "pages");
                                                            if (AskPDF.currentScope() === "all" && state.document?.libraryResult) {
                                                              AskPDF.renderResult(state.document.libraryResult);
                                                            }
                                                            AskPDF.saveSession();
                                                          });
                                                        });
                                                      });
                                                    });

                                        async function uploadFiles(fileList) {
                                          hideBanner();
                                          const files = pdfFiles(fileList);
                                          if (!files.length) {
                                            showBanner("Only PDF files are supported. Please upload .pdf files.");
                                            return;
                                          }
                                          document.querySelectorAll("#chat-scope-toggle button").forEach((button) => {
                                            button.addEventListener("click", () => {
                                              if (state.chatScope === button.dataset.chatScope) return;
                                              AskPDF.applyChatScope(button.dataset.chatScope);
                                              AskPDF.saveSession();
                                            });
                                          });
                                          document.querySelectorAll("#chat-scope-toggle button").forEach((button) => {
                                            button.addEventListener("click", () => {
                                              if (state.chatScope === button.dataset.chatScope) return;
                                              AskPDF.applyChatScope(button.dataset.chatScope);
                                              AskPDF.saveSession();
                                            });
                                          });

                                          const remaining = remainingSlots();
                                          if (remaining <= 0) {
                                            showBanner("You can upload up to 20 PDFs. Remove a file before adding another.");
                                            return;
                                          }
                                          if (files.length > remaining) {
                                            showBanner(`You can upload up to 20 PDFs. You can add ${remaining} more file${remaining === 1 ? "" : "s"}.`);
                                            return;
                                          }
                                          document.querySelectorAll("#length-toggle button").forEach((button) => {
                                            button.addEventListener("click", () => {
                                              AskPDF.applyLength(button.dataset.length);
                                              AskPDF.saveSession();
                                            });
                                          });
                                          document.querySelectorAll("#length-toggle button").forEach((button) => {
                                            button.addEventListener("click", () => {
                                              AskPDF.applyLength(button.dataset.length);
                                              AskPDF.saveSession();
                                            });
                                          });

                                          const form = new FormData();
                                          files.forEach((file) => form.append("files", file));
                                          window.addEventListener("keydown", (event) => {
                                            if (!state.document) return;
                                            const tag = (event.target && event.target.tagName) || "";
                                            if (event.key === "Escape" && state.chatOpen) {
                                              AskPDF.setChatOpen(false);
                                              return;
                                            }
                                            if (tag === "INPUT" || tag === "TEXTAREA") return;
                                            if (event.key === "ArrowLeft") AskPDF.goToPage(state.page - 1);
                                            if (event.key === "ArrowRight") AskPDF.goToPage(state.page + 1);
                                            if ((event.ctrlKey || event.metaKey) && (event.key === "=" || event.key === "+")) {
                                              event.preventDefault();
                                              AskPDF.setZoom(state.zoom + ZOOM_STEP);
                                            }
                                            if ((event.ctrlKey || event.metaKey) && event.key === "-") {
                                              event.preventDefault();
                                              AskPDF.setZoom(state.zoom - ZOOM_STEP);
                                            }
                                            if ((event.ctrlKey || event.metaKey) && event.key === "0") {
                                              event.preventDefault();
                                              AskPDF.setZoom(1);
                                            }
                                          });
                                          window.addEventListener("resize", () => {
                                            if (state.pdf) AskPDF.renderPdfPage();
                                            else AskPDF.syncPanelHeights();
                                          });
                                          document.querySelector(".extracted")?.addEventListener("toggle", AskPDF.syncPanelHeights);
                                        }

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
                                        window.addEventListener("keydown", (event) => {
                                          if (!state.document) return;
                                          const tag = (event.target && event.target.tagName) || "";
                                          if (event.key === "Escape" && state.chatOpen) {
                                            AskPDF.setChatOpen(false);
                                            return;
                                          }

                                          async function removeDocument(docId) {
                                            hideBanner();
                                            const removedId = docId || state.document?.id;
                                            if (!removedId) return;
                                            await fetch(`/api/documents/${removedId}`, { method: "DELETE" }).catch(() => { });
                                            state.library = state.library.filter((item) => item.id !== removedId);
                                            state.openDocInfo.delete(removedId);
                                            if (!state.library.length) {
                                              await resetWorkspace();
                                              return;
                                            }
                                            renderLibrary();
                                            if (state.document?.id === removedId) {
                                              await selectDocument(state.library[0].id);
                                            } else if (state.chatScope === "all") {
                                              applyRagState(state.document);
                                            }
                                            if (tag === "INPUT" || tag === "TEXTAREA") return;
                                            if (event.key === "ArrowLeft") AskPDF.goToPage(state.page - 1);
                                            if (event.key === "ArrowRight") AskPDF.goToPage(state.page + 1);
                                            if ((event.ctrlKey || event.metaKey) && (event.key === "=" || event.key === "+")) {
                                              event.preventDefault();
                                              AskPDF.setZoom(state.zoom + ZOOM_STEP);
                                            }

                                            async function clearDocuments() {
                                              hideBanner();
                                              const ids = state.library.map((item) => item.id);
                                              await Promise.all(ids.map((id) => fetch(`/api/documents/${id}`, { method: "DELETE" }).catch(() => { })));
                                              await resetWorkspace();
                                              if ((event.ctrlKey || event.metaKey) && event.key === "-") {
                                                event.preventDefault();
                                                AskPDF.setZoom(state.zoom - ZOOM_STEP);
                                              }

                                              async function resetWorkspace() {
                                                nextWatch();
                                                state.document = null;
                                                state.library = [];
                                                state.pdf = null;
                                                state.page = 1;
                                                state.selectedPages = new Set();
                                                resetResults();
                                                setChatOpen(false);
                                                renderProgress(null);
                                                setBusy(false);
                                                state.asking = false;
                                                state.libraryChatHistory = [];
                                                state.openCitations = new Set();
                                                state.openDocInfo = new Set();
                                                els.fileInput.value = "";
                                                els.addFileInput.value = "";
                                                renderLibrary();
                                                saveSession();
                                                showEmpty();
                                                if ((event.ctrlKey || event.metaKey) && event.key === "0") {
                                                  event.preventDefault();
                                                  AskPDF.setZoom(1);
                                                }
                                              });
                                        window.addEventListener("resize", () => {
                                          if (state.pdf) AskPDF.renderPdfPage();
                                          else AskPDF.syncPanelHeights();
                                        });
                                        document.querySelector(".extracted")?.addEventListener("toggle", AskPDF.syncPanelHeights);
                                      }

                                      function renderResult(result) {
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
                                        syncPanelHeights();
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
                                          setZoom(saved?.zoom, false);
                                          const activeId = (saved?.id && state.library.some((item) => item.id === saved.id))
                                            ? saved.id
                                            : state.library[0].id;
                                          await openDocument(activeId, {
                                            page: saved?.id === activeId ? saved.page : 1,
                                            length: saved?.length,
                                            scope: saved?.scope,
                                            chatScope: saved?.chatScope,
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
                                        els.clearBtn.addEventListener("click", clearDocuments);
                                        els.prevPage.addEventListener("click", () => goToPage(state.page - 1));
                                        els.nextPage.addEventListener("click", () => goToPage(state.page + 1));
                                        els.pageInput.addEventListener("change", () => goToPage(Number(els.pageInput.value) || 1));
                                        els.zoomOut.addEventListener("click", () => setZoom(state.zoom - ZOOM_STEP));
                                        els.zoomIn.addEventListener("click", () => setZoom(state.zoom + ZOOM_STEP));
                                        els.zoomFit.addEventListener("click", () => setZoom(1));
                                        els.canvas.parentElement.addEventListener("wheel", (event) => {
                                          if (!(event.ctrlKey || event.metaKey) || !state.pdf) return;
                                          event.preventDefault();
                                          setZoom(state.zoom + (event.deltaY < 0 ? ZOOM_STEP : -ZOOM_STEP));
                                        }, { passive: false });
                                        els.summarizeBtn.addEventListener("click", generateSummary);
                                        els.copyBtn.addEventListener("click", async () => {
                                          if (!state.result) return;
                                          await navigator.clipboard.writeText(state.result.summary);
                                          showBanner("Summary copied to the clipboard.", true);
                                        });
                                        els.exportTxt.addEventListener("click", () => exportSummary("txt"));
                                        els.exportPdf.addEventListener("click", () => exportSummary("pdf"));
                                        els.openChatBtn.addEventListener("click", () => setChatOpen(true));
                                        els.closeChatBtn.addEventListener("click", () => setChatOpen(false));
                                        els.clearChatBtn.addEventListener("click", clearChat);
                                        els.chatForm.addEventListener("submit", askQuestion);
                                        els.chatLog.addEventListener("click", (event) => {
                                          const button = event.target.closest(".citation-toggle");
                                          if (!button) return;
                                          toggleCitations(Number(button.dataset.citationIndex));
                                        });

                                        document.querySelectorAll('input[name="scope"]').forEach((input) => {
                                          input.addEventListener("change", () => {
                                            els.pagePicker.classList.toggle("hidden", currentScope() !== "pages");
                                            if (currentScope() === "all" && state.document?.libraryResult) {
                                              renderResult(state.document.libraryResult);
                                            }
                                            saveSession();
                                          });
                                        });

                                        document.querySelectorAll("#chat-scope-toggle button").forEach((button) => {
                                          button.addEventListener("click", () => {
                                            if (state.chatScope === button.dataset.chatScope) return;
                                            applyChatScope(button.dataset.chatScope);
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
                                          if (event.key === "Escape" && state.chatOpen) {
                                            setChatOpen(false);
                                            return;
                                          }
                                          if (tag === "INPUT" || tag === "TEXTAREA") return;
                                          if (event.key === "ArrowLeft") goToPage(state.page - 1);
                                          if (event.key === "ArrowRight") goToPage(state.page + 1);
                                          if ((event.ctrlKey || event.metaKey) && (event.key === "=" || event.key === "+")) {
                                            event.preventDefault();
                                            setZoom(state.zoom + ZOOM_STEP);
                                          }
                                          if ((event.ctrlKey || event.metaKey) && event.key === "-") {
                                            event.preventDefault();
                                            setZoom(state.zoom - ZOOM_STEP);
                                          }
                                          if ((event.ctrlKey || event.metaKey) && event.key === "0") {
                                            event.preventDefault();
                                            setZoom(1);
                                          }
                                        });
                                        window.addEventListener("resize", () => {
                                          if (state.pdf) renderPdfPage();
                                          else syncPanelHeights();
                                        });
                                        document.querySelector(".extracted")?.addEventListener("toggle", syncPanelHeights);
                                      }

                                      updateZoomUi();
                                      bindDropzone();
                                      bindWorkspace();
                                      restoreSession();
                                    }) ();
                                    AskPDF.updateZoomUi();
                                    bindDropzone();
                                    bindWorkspace();
                                    restoreSession();
                                  }) ();
                                  AskPDF.updateZoomUi();
                                  bindDropzone();
                                  bindWorkspace();
                                  restoreSession();
                                }) ();

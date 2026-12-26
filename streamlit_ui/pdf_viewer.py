"""Canvas-based PDF preview using the repo's bundled PDF.js assets.

Chrome blocks ``data:application/pdf;base64,...`` URLs inside iframes. Rendering
pages onto a ``<canvas>`` with PDF.js inside ``streamlit.components.v1.html``
avoids the block, needs no external CDN or extra Python packages, and restores
the desktop app's zoom controls.
"""

from __future__ import annotations

import base64
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components


_VENDOR_DIR = Path(__file__).resolve().parents[1] / "static" / "vendor"
_MAX_EMBED_BYTES = 10 * 1024 * 1024


@st.cache_data(show_spinner=False)
def _load_pdfjs_assets() -> tuple[str, str]:
    pdf_js = (_VENDOR_DIR / "pdf.min.js").read_text(encoding="utf-8")
    pdf_js = pdf_js.replace("</script>", "<\\/script>")
    worker_bytes = (_VENDOR_DIR / "pdf.worker.min.js").read_bytes()
    worker_b64 = base64.b64encode(worker_bytes).decode("ascii")
    return pdf_js, worker_b64


def render_pdf_canvas(pdf_bytes: bytes, page_number: int = 1, height: int = 640) -> None:
    if len(pdf_bytes) > _MAX_EMBED_BYTES:
        st.info("This PDF is large for inline preview. Use the extracted text below.")
        return

    try:
        pdf_js, worker_b64 = _load_pdfjs_assets()
    except OSError:
        st.warning("Preview assets are missing. Open the extracted text below.")
        return

    pdf_b64 = base64.b64encode(pdf_bytes).decode("ascii")
    page_num = max(1, int(page_number))

    html_doc = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8" />
  <style>
    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      background: transparent;
      font-family: "Avenir Next", "Segoe UI", sans-serif;
      color: #1c2430;
    }}
    .toolbar {{
      display: flex;
      align-items: center;
      justify-content: flex-end;
      gap: 6px;
      margin-bottom: 8px;
    }}
    .toolbar button {{
      border: 1px solid #d8d0c2;
      background: #ffffff;
      color: #1c2430;
      border-radius: 10px;
      padding: 5px 10px;
      font: inherit;
      font-size: 13px;
      cursor: pointer;
    }}
    .toolbar button:disabled {{ opacity: 0.45; cursor: not-allowed; }}
    .zoom-label {{
      min-width: 46px;
      text-align: center;
      font-size: 13px;
      color: #5d6876;
    }}
    .wrap {{
      background:
        linear-gradient(45deg, #efe8db 25%, transparent 25%) 0 0 / 16px 16px,
        linear-gradient(-45deg, #efe8db 25%, transparent 25%) 0 0 / 16px 16px,
        #f7f1e6;
      border: 1px solid #d8d0c2;
      border-radius: 14px;
      height: {height - 44}px;
      display: grid;
      place-items: safe center;
      overflow: auto;
      padding: 14px;
    }}
    canvas {{
      max-width: none;
      background: #ffffff;
      box-shadow: 0 10px 28px rgba(28, 36, 48, 0.16);
    }}
    .status {{
      color: #5d6876;
      font-size: 14px;
      padding: 18px;
      text-align: center;
    }}
  </style>
</head>
<body>
  <div class="toolbar">
    <button type="button" id="zoom-out" aria-label="Zoom out">&minus;</button>
    <span class="zoom-label" id="zoom-label">100%</span>
    <button type="button" id="zoom-in" aria-label="Zoom in">+</button>
    <button type="button" id="zoom-fit">Fit</button>
  </div>
  <div class="wrap" id="wrap">
    <div class="status" id="status">Loading preview…</div>
    <canvas id="pdf-canvas" style="display:none;"></canvas>
  </div>
  <script>{pdf_js}</script>
  <script>
    (() => {{
      const pdfB64 = "{pdf_b64}";
      const workerB64 = "{worker_b64}";
      const initialPage = {page_num};
      const MIN_ZOOM = 0.5;
      const MAX_ZOOM = 3.0;
      const STEP = 0.1;
      let zoom = 1.0;
      let pdfDoc = null;
      let rendering = false;
      let queued = false;

      const wrap = document.getElementById("wrap");
      const canvas = document.getElementById("pdf-canvas");
      const status = document.getElementById("status");
      const zoomLabel = document.getElementById("zoom-label");
      const zoomOut = document.getElementById("zoom-out");
      const zoomIn = document.getElementById("zoom-in");
      const zoomFit = document.getElementById("zoom-fit");

      function b64ToBytes(b64) {{
        const binary = atob(b64);
        const bytes = new Uint8Array(binary.length);
        for (let i = 0; i < binary.length; i += 1) {{
          bytes[i] = binary.charCodeAt(i);
        }}
        return bytes;
      }}

      function updateZoomUi() {{
        zoomLabel.textContent = Math.round(zoom * 100) + "%";
        zoomOut.disabled = zoom <= MIN_ZOOM;
        zoomIn.disabled = zoom >= MAX_ZOOM;
        zoomFit.disabled = zoom === 1;
      }}

      async function renderPage() {{
        if (!pdfDoc) return;
        if (rendering) {{
          queued = true;
          return;
        }}
        rendering = true;
        try {{
          const targetPage = Math.min(Math.max(initialPage, 1), pdfDoc.numPages);
          const page = await pdfDoc.getPage(targetPage);
          const base = page.getViewport({{ scale: 1 }});
          const fitScale = Math.max(0.5, Math.min(1.5, (wrap.clientWidth - 32) / base.width));
          const viewport = page.getViewport({{ scale: fitScale * zoom }});
          const ctx = canvas.getContext("2d");
          canvas.width = viewport.width;
          canvas.height = viewport.height;
          await page.render({{ canvasContext: ctx, viewport }}).promise;
          status.style.display = "none";
          canvas.style.display = "block";
          updateZoomUi();
        }} catch (err) {{
          status.style.display = "block";
          status.textContent = "Could not render this page. Open the extracted text below.";
          canvas.style.display = "none";
        }} finally {{
          rendering = false;
          if (queued) {{
            queued = false;
            renderPage();
          }}
        }}
      }}

      function setZoom(next) {{
        zoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Math.round(next * 10) / 10));
        updateZoomUi();
        renderPage();
      }}

      zoomOut.addEventListener("click", () => setZoom(zoom - STEP));
      zoomIn.addEventListener("click", () => setZoom(zoom + STEP));
      zoomFit.addEventListener("click", () => setZoom(1));
      window.addEventListener("resize", () => renderPage());

      try {{
        const workerBytes = b64ToBytes(workerB64);
        const workerBlob = new Blob([workerBytes], {{ type: "text/javascript" }});
        pdfjsLib.GlobalWorkerOptions.workerSrc = URL.createObjectURL(workerBlob);
        pdfjsLib.getDocument({{ data: b64ToBytes(pdfB64) }}).promise
          .then((doc) => {{
            pdfDoc = doc;
            renderPage();
          }})
          .catch(() => {{
            status.textContent = "Could not preview this PDF. Open the extracted text below.";
          }});
      }} catch (err) {{
        status.textContent = "Could not initialize PDF preview. Open the extracted text below.";
      }}
    }})();
  </script>
</body>
</html>
"""
    components.html(html_doc, height=height, scrolling=False)

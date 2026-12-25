import json
from datetime import datetime
from pathlib import Path

import app as app_module
from app import app, load_persisted_documents
from storage import document_dir, save_document


SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "sample.pdf"


def test_restart_recovers_stuck_running_progress():
    client = app.test_client()
    doc_id = "stuckjob123"
    save_document(
        {
            "id": doc_id,
            "filename": "sample.pdf",
            "sizeBytes": SAMPLE.stat().st_size,
            "sizeLabel": "3.9 KB",
            "pageCount": 5,
            "pages": [{"page": 1, "text": "Hello world from a saved PDF.", "wordCount": 6, "charCount": 29}],
            "bytes": SAMPLE.read_bytes(),
            "uploadedAt": datetime.now().isoformat(timespec="seconds"),
            "lastAccessedAt": datetime.now().isoformat(timespec="seconds"),
            "totalWords": 6,
            "lastResult": None,
            "progress": {"status": "running", "message": "Summarizing…", "current": 1, "total": 2},
        }
    )
    meta_path = document_dir(doc_id) / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["progress"] = {"status": "running", "message": "Summarizing…", "current": 1, "total": 2}
    meta_path.write_text(json.dumps(meta), encoding="utf-8")

    app_module.DOCUMENTS.clear()
    app_module.JOB_LOCKS.clear()
    load_persisted_documents()

    progress = client.get(f"/api/documents/{doc_id}/progress").get_json()["progress"]
    assert progress["status"] == "error"
    assert "interrupted" in (progress.get("error") or progress.get("message") or "").lower()

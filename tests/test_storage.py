import json
from datetime import datetime, timedelta
from pathlib import Path

from storage import cleanup_expired, document_dir, load_document, recover_progress, save_document


def test_stale_running_progress_is_recovered():
    recovered = recover_progress({"status": "running", "message": "Summarizing…", "current": 1, "total": 3})
    assert recovered["status"] == "error"
    assert "interrupted" in recovered["error"].lower()


def test_expired_and_incomplete_uploads_are_removed(tmp_path, monkeypatch):
    monkeypatch.setenv("PDF_SUMMARIZER_STORE", str(tmp_path))
    monkeypatch.setenv("PDF_SUMMARIZER_TTL_HOURS", "3")

    fresh_id = "freshdoc"
    old_id = "olddoc"
    broken_id = "brokendoc"
    pdf_bytes = b"%PDF-1.4 test"

    save_document(
        {
            "id": fresh_id,
            "filename": "fresh.pdf",
            "bytes": pdf_bytes,
            "uploadedAt": datetime.now().isoformat(timespec="seconds"),
            "lastAccessedAt": datetime.now().isoformat(timespec="seconds"),
            "pages": [],
        }
    )
    save_document(
        {
            "id": old_id,
            "filename": "old.pdf",
            "bytes": pdf_bytes,
            "uploadedAt": (datetime.now() - timedelta(hours=4)).isoformat(timespec="seconds"),
            "lastAccessedAt": (datetime.now() - timedelta(hours=4)).isoformat(timespec="seconds"),
            "pages": [],
        }
    )
    broken = document_dir(broken_id)
    broken.mkdir(parents=True)
    (broken / "meta.json").write_text("{}", encoding="utf-8")

    removed = cleanup_expired()
    assert removed == 2
    assert load_document(fresh_id) is not None
    assert load_document(old_id) is None
    assert not document_dir(old_id).exists()
    assert not document_dir(broken_id).exists()


def test_atomic_meta_write_keeps_previous_file_on_disk(tmp_path, monkeypatch):
    monkeypatch.setenv("PDF_SUMMARIZER_STORE", str(tmp_path))
    document = {
        "id": "abc123",
        "filename": "sample.pdf",
        "bytes": b"%PDF-1.4 test",
        "uploadedAt": datetime.now().isoformat(timespec="seconds"),
        "lastAccessedAt": datetime.now().isoformat(timespec="seconds"),
        "lastResult": {"summary": "kept"},
        "pages": [],
        "progress": {"status": "running"},
    }
    save_document(document)
    meta = json.loads((document_dir("abc123") / "meta.json").read_text(encoding="utf-8"))
    assert meta["lastResult"]["summary"] == "kept"
    assert "progress" not in meta
    leftovers = list(Path(tmp_path).rglob("*.tmp"))
    assert leftovers == []

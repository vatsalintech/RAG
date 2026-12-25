import os
import tempfile
from pathlib import Path

import pytest

STORE = Path(tempfile.mkdtemp(prefix="pdf-summarizer-tests-"))
os.environ["PDF_SUMMARIZER_STORE"] = str(STORE)


@pytest.fixture(autouse=True)
def disable_live_indexing(monkeypatch):
    import app as app_module

    monkeypatch.setattr(app_module, "ensure_index", lambda document: None)

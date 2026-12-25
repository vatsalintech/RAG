import os
import tempfile
from pathlib import Path

STORE = Path(tempfile.mkdtemp(prefix="pdf-summarizer-tests-"))
os.environ["PDF_SUMMARIZER_STORE"] = str(STORE)

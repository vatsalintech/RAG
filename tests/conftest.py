import os
import tempfile
from pathlib import Path

STORE = Path(tempfile.mkdtemp(prefix="askpdf-tests-"))
os.environ["ASKPDF_STORE"] = str(STORE)

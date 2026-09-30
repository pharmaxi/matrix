"""Internal isolated text extraction worker; never writes or modifies a PDF."""
import json
import sys
from pathlib import Path

from .fulltext import _extract_pdfium_pages

if __name__ == "__main__":
    pages = _extract_pdfium_pages(Path(sys.argv[1]))
    sys.stdout.write(json.dumps(pages, ensure_ascii=True))

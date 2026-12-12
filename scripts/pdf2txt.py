"""Extract plain text from a PDF, one section per page."""
import sys
from pypdf import PdfReader

reader = PdfReader(sys.argv[1])
with open(sys.argv[2], "w", encoding="utf-8") as out:
    for i, page in enumerate(reader.pages, 1):
        out.write(f"\n--- page {i} ---\n{page.extract_text()}\n")

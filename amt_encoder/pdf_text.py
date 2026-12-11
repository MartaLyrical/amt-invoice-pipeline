"""Deterministic PDF text layer - used to detect scans and to ground-check the LLM."""
from pathlib import Path

import pdfplumber

from .textnorm import digits

MIN_TEXT_CHARS = 40


def read_text(pdf_path: Path) -> str:
    with pdfplumber.open(pdf_path) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


def is_scanned(text: str) -> bool:
    return len(text.strip()) < MIN_TEXT_CHARS


def number_in_text(value: float | None, text_digits: str) -> bool:
    """True if the digits of an amount appear in the PDF text (format-agnostic)."""
    if value is None:
        return True
    v = round(float(value), 2)
    candidates = {digits(f"{v:.2f}"), digits(f"{v:.0f}") if v == int(v) else None, digits(f"{v:.3f}")}
    return any(c and c in text_digits for c in candidates)


def grounding_issues(doc: dict, text: str) -> list[str]:
    """Check that what the LLM read is actually printed in the text layer (anti-hallucination)."""
    if is_scanned(text):
        return []
    td = digits(text)
    issues = []
    inv_no = doc.get("supplier_invoice_no")
    if inv_no and digits(inv_no) and digits(inv_no) not in td:
        issues.append(f"invoice no. '{inv_no}' not found in PDF text")
    for i, ln in enumerate(doc.get("lines", []), 1):
        if not number_in_text(ln.get("amount"), td):
            issues.append(f"line {i} amount {ln.get('amount')} not found in PDF text")
    if not number_in_text(doc.get("total"), td):
        issues.append(f"total {doc.get('total')} not found in PDF text")
    return issues

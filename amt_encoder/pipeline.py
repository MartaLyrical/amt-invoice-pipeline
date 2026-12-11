"""Orchestration: extract -> verify entity -> route -> classify -> validate -> score."""
from dataclasses import dataclass, field, asdict
from pathlib import Path
import re
import time

from . import config, keywords
from .catalog import load_catalog
from .entity import verify_entity
from .llm import get_provider
from .pdf_text import grounding_issues, is_scanned, read_text

LEVELS = config.CONFIDENCE_LEVELS


def downgrade(level: str, steps: int = 1) -> str:
    return LEVELS[max(0, LEVELS.index(level) - steps)]


def cap(level: str, ceiling: str) -> str:
    return LEVELS[min(LEVELS.index(level), LEVELS.index(ceiling))]


@dataclass
class LineResult:
    Invoice_ID: str
    Billed_Entity_Detected: str
    Exact_Entity_Match: str
    Target_Sheet: str
    Line_Description: str
    Assigned_Item_No: str
    Matched_Catalog_Description: str
    Confidence: str
    Notes_or_Flags: str
    # --- extra columns (after the mandatory ones) ---
    Needs_Review: str = "NO"
    Supplier: str = ""
    Supplier_Invoice_No: str = ""
    Document_Type: str = ""
    Line_No: int = 1
    Amount: float | None = None
    Currency: str = ""
    Line_VAT_Percent: float | None = None
    Catalog_VAT_Group: str = ""
    Alternative_Item_No: str = ""
    Keyword_Prior_Item_No: str = ""
    LLM_Confidence: str = ""
    Rationale: str = ""
    Source_File: str = ""


@dataclass
class InvoiceResult:
    invoice_id: str
    source_file: str
    supplier: str
    supplier_invoice_no: str
    document_type: str
    document_date: str | None
    currency: str
    total: float | None
    scanned: bool
    entity: dict
    doc_flags: list[str]
    references: list[str]
    extraction_notes: str
    lines: list[dict] = field(default_factory=list)


def invoice_id_from(path: Path) -> str:
    m = re.match(r"(INV-\d+)", path.stem, re.IGNORECASE)
    return m.group(1).upper() if m else path.stem


def _doc_flags(doc: dict, text: str, scanned: bool) -> list[str]:
    flags = []
    dtype = doc.get("document_type")
    if dtype == "receipt":
        flags.append("DOC_NOT_INVOICE: payment receipt, not a tax invoice - match to the original "
                     "invoice before posting to avoid double encoding")
    elif dtype == "customs_assessment":
        flags.append("DOC_CUSTOMS_ASSESSMENT: customs/AGT assessment notice, not a supplier invoice")
    elif dtype not in ("invoice", "credit_note"):
        flags.append(f"DOC_TYPE_UNUSUAL: document type '{dtype}'")
    if scanned:
        flags.append("DOC_SCANNED: no text layer - values read by vision model, verify against the image")
    issues = grounding_issues(doc, text)
    if issues:
        flags.append("EXTRACTION_NOT_GROUNDED: " + "; ".join(issues))
    lines = doc.get("lines") or []
    amounts = [ln.get("amount") for ln in lines if ln.get("amount") is not None]
    if doc.get("subtotal") is not None and amounts and abs(sum(amounts) - doc["subtotal"]) > 1:
        flags.append(f"MATH_MISMATCH: lines sum {sum(amounts):,.2f} != subtotal {doc['subtotal']:,.2f}")
    if None not in (doc.get("subtotal"), doc.get("tax_total"), doc.get("total")):
        if abs(doc["subtotal"] + doc["tax_total"] - doc["total"]) > 1:
            flags.append("MATH_MISMATCH: subtotal + tax != total")
    if not lines:
        flags.append("NO_LINES: no line items could be read")
    return flags


def _score_line(ln: dict, a: dict, items: dict, tab: str, entity, doc_flags: list[str]) -> tuple[str, list[str]]:
    flags: list[str] = []
    item_no = a["item_no"]
    llm_conf = a.get("confidence", "LOW")
    conf = llm_conf

    # 1. Hard validation: code must exist in the routed tab.
    if item_no not in items:
        flags.append(f"INVALID_CODE: {item_no} not in {tab}")
        return "LOW", flags

    # 2. Fallback handling.
    if item_no == config.FALLBACK_ITEM:
        flags.append("FALLBACK_O00999: no OUTLAYSP item fits the billed service")
        conf = cap(conf, "MEDIUM")
    if not a.get("fits", True) and tab == config.TAB_OWN:
        flags.append("NO_GOOD_FIT_IN_OUTLAYS: closest item chosen; no fallback exists in OUTLAYS")
        conf = "LOW"

    # 3. Independent keyword prior (disagreement = conflict).
    prior, tied = keywords.best_guess(ln["description"], set(items))
    if prior and item_no not in tied:
        flags.append(f"CONFLICT: keyword rule suggests {prior} ({items[prior].description})")
        conf = downgrade(conf)
    elif prior and len(tied) > 1:
        others = ", ".join(t for t in tied if t != item_no)
        flags.append(f"CONFLICT: several items plausible ({others})")
        conf = cap(conf, "MEDIUM")
    if a.get("alternative_item_no") and a["alternative_item_no"] in items and conf == "HIGH" and llm_conf != "HIGH":
        conf = "MEDIUM"

    # 4. VAT consistency: invoice VAT vs the item's posting group.
    cat_vat = items[item_no].vat_rate
    line_vat = ln.get("vat_rate_percent")
    if line_vat is not None and cat_vat is not None and abs(float(line_vat) - cat_vat) > 0.01 \
            and item_no != config.FALLBACK_ITEM:
        flags.append(f"VAT_MISMATCH: invoice {line_vat:g}% vs item group {items[item_no].vat_group}")
        conf = downgrade(conf)

    # 5. Document / entity level uncertainty propagates to every line.
    if entity.certainty != "HIGH":
        conf = cap(conf, entity.certainty)
    if any(f.startswith(("DOC_SCANNED", "DOC_NOT_INVOICE", "EXTRACTION_NOT_GROUNDED")) for f in doc_flags):
        conf = cap(conf, "MEDIUM")
    if len(ln["description"].split()) < 3:
        flags.append("VAGUE_DESCRIPTION: very short line description")
        conf = downgrade(conf)
    return conf, flags


def process_invoice(pdf: Path, provider, catalog) -> InvoiceResult:
    text = read_text(pdf)
    scanned = is_scanned(text)
    doc = provider.extract(pdf)
    bt = doc.get("bill_to") or {}
    entity = verify_entity(bt.get("name"), bt.get("address_block"), bt.get("nif"),
                           bool(bt.get("explicit_bill_to", True)))
    tab = entity.target_sheet
    items = catalog[tab]
    doc_flags = _doc_flags(doc, text, scanned) + entity.flags

    assignments = {a["line_index"]: a for a in provider.classify(doc, tab, items)} if doc.get("lines") else {}
    inv = InvoiceResult(
        invoice_id=invoice_id_from(pdf), source_file=pdf.name, supplier=doc.get("supplier_name", ""),
        supplier_invoice_no=doc.get("supplier_invoice_no") or "", document_type=doc.get("document_type", ""),
        document_date=doc.get("document_date"), currency=doc.get("currency") or "", total=doc.get("total"),
        scanned=scanned, entity={"detected": entity.detected, "exact_match": entity.exact_match,
                                 "target_sheet": tab, "certainty": entity.certainty, "nif": bt.get("nif"),
                                 "explicit_bill_to": bool(bt.get("explicit_bill_to", True)),
                                 "address_block": bt.get("address_block")},
        doc_flags=doc_flags, references=doc.get("references") or [],
        extraction_notes=doc.get("extraction_notes", ""))

    for i, ln in enumerate(doc.get("lines") or []):
        a = assignments.get(i) or {"item_no": config.FALLBACK_ITEM if tab == config.TAB_CLIENT else "",
                                   "confidence": "LOW", "fits": False, "rationale": "model skipped line"}
        conf, line_flags = _score_line(ln, a, items, tab, entity, doc_flags)
        all_flags = doc_flags + line_flags
        item = items.get(a["item_no"])
        prior, _ = keywords.best_guess(ln["description"], set(items))
        row = LineResult(
            Invoice_ID=inv.invoice_id, Billed_Entity_Detected=entity.detected,
            Exact_Entity_Match="YES" if entity.exact_match else "NO", Target_Sheet=tab,
            Line_Description=ln["description"], Assigned_Item_No=a["item_no"],
            Matched_Catalog_Description=item.label if item else "", Confidence=conf,
            Notes_or_Flags=" | ".join(all_flags) if all_flags else "OK",
            Needs_Review="YES" if (conf != "HIGH" or any(not f.startswith("ENTITY_RELATED") and
                                                         not f.startswith("ENTITY_CARE_OF")
                                                         for f in all_flags)) else "NO",
            Supplier=inv.supplier, Supplier_Invoice_No=inv.supplier_invoice_no,
            Document_Type=inv.document_type, Line_No=i + 1, Amount=ln.get("amount"),
            Currency=inv.currency, Line_VAT_Percent=ln.get("vat_rate_percent"),
            Catalog_VAT_Group=item.vat_group if item else "",
            Alternative_Item_No=a.get("alternative_item_no") or "", Keyword_Prior_Item_No=prior or "",
            LLM_Confidence=a.get("confidence", ""), Rationale=a.get("rationale", ""), Source_File=pdf.name)
        inv.lines.append(asdict(row))
    return inv


def run(provider_name: str = config.LLM_PROVIDER, model: str = config.CLAUDE_MODEL,
        invoice_dir: Path = config.INVOICE_DIR, log=print) -> dict:
    catalog = load_catalog()
    provider = get_provider(provider_name, model)
    pdfs = sorted(invoice_dir.glob("*.pdf"))
    if not pdfs:
        raise SystemExit(f"No PDFs found in {invoice_dir}")
    t0 = time.time()
    invoices, errors = [], []
    for pdf in pdfs:
        try:
            inv = process_invoice(pdf, provider, catalog)
            invoices.append(inv)
            log(f"  {inv.invoice_id:8} {inv.entity['target_sheet']:8} "
                + ", ".join(f"{l['Assigned_Item_No']}({l['Confidence'][0]})" for l in inv.lines))
        except Exception as exc:  # one bad document must not stop the batch
            errors.append({"file": pdf.name, "error": f"{type(exc).__name__}: {exc}"})
            log(f"  {pdf.name}: ERROR {exc}")
    return {
        "invoices": [asdict(i) for i in invoices],
        "errors": errors,
        "catalog": {tab: [{"no": it.no, "label": it.label, "vat": it.vat_group} for it in items.values()]
                    for tab, items in catalog.items()},
        "meta": {"provider": provider.name, "model": model if provider.name == "claude" else "keyword-mock",
                 "generated_at": time.strftime("%Y-%m-%d %H:%M"), "duration_s": round(time.time() - t0, 1),
                 "target_entity": config.TARGET_ENTITY, "llm_stats": provider.stats},
    }

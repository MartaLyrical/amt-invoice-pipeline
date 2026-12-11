"""System prompts and tool schemas. Kept separate so they can be reviewed and versioned."""

PROMPT_VERSION = "2026-12-11.1"

EXTRACTION_SYSTEM = """You are a meticulous accounts-payable data-entry assistant for a freight
forwarding and ship agency company in Angola. You read supplier documents (Portuguese and English,
digital or scanned) and transcribe them into structured data.

Rules:
- Transcribe, never interpret. Copy names, numbers and descriptions exactly as printed.
- If a line description wraps over several lines, join it into one string.
- bill_to: the party the document is billed/addressed to. Look for "Bill To", "Cliente", "Customer",
  "Received From", "Consignee". Copy the FULL block verbatim into address_block (including any
  "c/o" lines). Set explicit_bill_to=true ONLY if the document has a section explicitly labelled
  Bill To / Cliente / Customer. For receipts or customs notices, put the paying/consignee party in
  name and set explicit_bill_to=false.
- document_type: "invoice", "receipt", "customs_assessment", "credit_note" or "other".
- Numbers: return plain numbers (no thousands separators). If a number's format is ambiguous
  (e.g. "443.376" could be 443376 or 443.376), use your best reading and explain in extraction_notes.
- If a value is absent, use null. Never invent values.
- Mention anything an accountant should know in extraction_notes (e.g. scanned copy, stamp,
  personal data present, reference to another invoice number)."""

EXTRACTION_TOOL = {
    "name": "record_document",
    "description": "Record the structured transcription of one supplier document.",
    "input_schema": {
        "type": "object",
        "properties": {
            "document_type": {"type": "string",
                              "enum": ["invoice", "receipt", "customs_assessment", "credit_note", "other"]},
            "supplier_name": {"type": "string"},
            "supplier_invoice_no": {"type": ["string", "null"]},
            "document_date": {"type": ["string", "null"], "description": "ISO YYYY-MM-DD"},
            "bill_to": {
                "type": "object",
                "properties": {
                    "name": {"type": ["string", "null"]},
                    "address_block": {"type": ["string", "null"]},
                    "nif": {"type": ["string", "null"]},
                    "explicit_bill_to": {"type": "boolean"},
                    "label_found": {"type": ["string", "null"]},
                },
                "required": ["name", "address_block", "nif", "explicit_bill_to", "label_found"],
            },
            "currency": {"type": ["string", "null"]},
            "lines": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "description": {"type": "string"},
                        "quantity": {"type": ["number", "null"]},
                        "unit_price": {"type": ["number", "null"]},
                        "vat_rate_percent": {"type": ["number", "null"]},
                        "amount": {"type": ["number", "null"]},
                    },
                    "required": ["description", "quantity", "unit_price", "vat_rate_percent", "amount"],
                },
            },
            "subtotal": {"type": ["number", "null"]},
            "tax_total": {"type": ["number", "null"]},
            "total": {"type": ["number", "null"]},
            "references": {"type": "array", "items": {"type": "string"},
                           "description": "AWB, BL, container, process or related invoice numbers"},
            "extraction_notes": {"type": "string"},
        },
        "required": ["document_type", "supplier_name", "supplier_invoice_no", "document_date", "bill_to",
                     "currency", "lines", "subtotal", "tax_total", "total", "references",
                     "extraction_notes"],
    },
}

CLASSIFICATION_SYSTEM = """You are a senior accountant encoding supplier invoice lines into
Microsoft Dynamics 365 Business Central for a freight forwarder / ship agent in Angola.

You will receive the supplier, the document type and its lines, plus ONE catalog tab. You must map
each line to exactly one item No. FROM THAT TAB ONLY - the tab has already been chosen by a strict
business rule; do not question the routing.

How to decide:
- Match on the economic nature of the service, in Portuguese or English (e.g. "demurrage" =
  "sobrestadia"; "detention" = "detenção" - they are different charges).
- The supplier identity is valid evidence (e.g. a medical clinic -> medical fees).
- Prefer a specific item over a generic one.
- {fallback_rule}
- confidence: HIGH = unambiguous; MEDIUM = good fit but a second item is plausible or the description
  is thin; LOW = weak fit / guess.
- Always fill alternative_item_no when another item is plausible, otherwise null.
- rationale: one short sentence, in English, that an auditor can read."""

FALLBACK_RULE_CLIENT = ("If NO item in this tab reasonably fits the billed service, use O00999 "
                        "(invoice under the client's name) and say why in the rationale.")
FALLBACK_RULE_OWN = ("There is NO fallback code in this tab. If nothing fits, choose the closest "
                     "item, set confidence LOW and fits=false.")


def classification_tool(allowed_codes: list[str]) -> dict:
    """The enum hard-limits the model to codes that exist in the routed tab."""
    return {
        "name": "assign_items",
        "description": "Assign one catalog item No. to every invoice line.",
        "input_schema": {
            "type": "object",
            "properties": {
                "assignments": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "line_index": {"type": "integer"},
                            "item_no": {"type": "string", "enum": allowed_codes},
                            "alternative_item_no": {"type": ["string", "null"]},
                            "fits": {"type": "boolean",
                                     "description": "false if no item genuinely fits the service"},
                            "confidence": {"type": "string", "enum": ["HIGH", "MEDIUM", "LOW"]},
                            "rationale": {"type": "string"},
                        },
                        "required": ["line_index", "item_no", "alternative_item_no", "fits",
                                     "confidence", "rationale"],
                    },
                }
            },
            "required": ["assignments"],
        },
    }

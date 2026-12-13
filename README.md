# AMT · Automated Supplier Invoice Line-Item Encoding Pipeline

Prototype that reads supplier invoices (PDF, Portuguese/English, digital or scanned), applies AMT's
entity-routing rule, assigns the exact Business Central item **No.** from the `OUTLAYS` / `OUTLAYSP`
catalog tabs, scores every line, and flags what a human must check. A browser review console lets
an accountant confirm or override each line and export the reviewed file.

![Architecture](docs/architecture.png)

---

## 1. Quick start

### GitHub Codespaces (recommended)
1. **Code → Codespaces → Create codespace**. Dependencies install automatically (`.devcontainer/`).
2. Run the pipeline:
   ```bash
   python -m amt_encoder run          # uses cached Claude responses in cache/llm/ - no key needed
   python -m amt_encoder evaluate     # accuracy against the human-reviewed ground truth
   python -m amt_encoder serve        # opens the review console on port 8000
   ```
3. To re-run the LLM from scratch, add `ANTHROPIC_API_KEY` as a Codespaces secret
   (or `export ANTHROPIC_API_KEY=...`) and delete `cache/llm/`.

### Local
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m amt_encoder run
```

### Offline / CI mode
```bash
python -m amt_encoder run --provider mock   # no network, no key
python -m pytest -q                         # 16 tests, also run by GitHub Actions
```
`mock` replaces the LLM with hand-transcribed fixtures (`tests/fixtures/`) and the keyword rule. It
exists to test the deterministic logic and the UI; it is labelled as `keyword-mock` in every output.

| Setting | Default | Purpose |
|---|---|---|
| `AMT_LLM_PROVIDER` | `claude` | `claude` or `mock` |
| `AMT_CLAUDE_MODEL` | `claude-haiku-5-5` | any Claude model with PDF input |
| `AMT_INVOICE_DIR` | `data/invoices` | folder with the PDFs |
| `AMT_CATALOG_PATH` | `data/catalog/Master_item_catalog.xlsx` | catalog workbook |

## 2. Deliverables

| File | Content |
|---|---|
| `output/encoded_results.csv` / `.xlsx` | The 9 mandatory columns **in the requested order**, followed by audit columns (supplier, amounts, VAT, alternative code, keyword-rule code, model confidence, rationale, `Needs_Review`) |
| `output/review.html` | Self-contained review console (works offline, opened by `serve`) |
| `output/results.json` | Full structured output, incl. extraction and entity decision per document |
| `amt_encoder/prompts.py` | System prompts and JSON tool schemas (versioned) |
| `cache/llm/*.json` | Every raw LLM response, with model, prompt version, latency and token usage |

## 3. How it works

| # | Step | Who decides | Why |
|---|---|---|---|
| 1 | **Read** the PDF into a strict schema (bill-to block, NIF, lines, VAT, totals, document type) | **LLM** (Claude, native PDF + vision) | Layouts vary per supplier and one document is a scan; a vision model reads both without per-supplier templates |
| 2 | **Ground-check** the reading: invoice no., line amounts and total must appear in the PDF text layer; lines must add up; document type checked | Rules | Catches hallucinated or mis-read numbers before they reach the ledger |
| 3 | **Entity gate**: normalise case, accents, punctuation, `Lda`↔`Limitada`; reject `c/o` addresses and related AMT companies; NIF corroborates | **Rules only** | This decision changes the tax treatment. It must be explainable, repeatable and unit-tested, so it is never delegated to a model |
| 4 | **Map** each line to an item No. **from the routed tab only** | **LLM**, constrained | Matching "Demurrage charges - Container MSKU…" to *Sobrestadia Contentor* needs bilingual semantic understanding. The tool schema's `enum` contains only that tab's codes, so the model *cannot* return a code from the wrong tab or an invented one. `O00999` exists only in the OUTLAYSP enum |
| 5 | **Score & flag** | Rules | Confidence = model's self-assessment, then downgraded by independent evidence (below) |

### Confidence model
The model's own confidence is only the starting point. Each line is downgraded or capped when:
- an independent **bilingual keyword rule** points to a different item, or several items tie → `CONFLICT`;
- the invoice VAT rate disagrees with the item's **VAT Prod. Posting Group** (e.g. 14 % on an `EXO` item) → `VAT_MISMATCH`;
- the fallback `O00999` was used → capped at MEDIUM;
- the document is a **scan**, a **receipt** or a **customs notice**, or the reading is **not grounded** in the text layer → capped at MEDIUM;
- the entity decision itself is uncertain (no Bill-To section, NIF mismatch, near-miss name) → capped.

`Needs_Review = YES` whenever confidence is below HIGH or a review-level flag exists. Informational
flags (`ENTITY_CARE_OF`, `ENTITY_RELATED_COMPANY`) explain a clear decision and do not force review.

### Flag reference
| Flag | Meaning |
|---|---|
| `ENTITY_CARE_OF` | Billed to a third party "c/o" AMT, so AMT is only the address → OUTLAYSP |
| `ENTITY_RELATED_COMPANY` | Billed to another AMT entity (e.g. *AMT - Agentes de Navegação*) → OUTLAYSP |
| `ENTITY_AMBIGUOUS` / `ENTITY_NEAR_MISS` / `ENTITY_NIF_MISMATCH` | Gate could not be decided with certainty |
| `FALLBACK_O00999` | No OUTLAYSP item fits |
| `CONFLICT` | Model and keyword rule disagree, or several items are plausible |
| `VAT_MISMATCH` | Invoice VAT ≠ item posting group |
| `DOC_NOT_INVOICE` / `DOC_CUSTOMS_ASSESSMENT` / `DOC_SCANNED` | Document needs special handling before posting |
| `EXTRACTION_NOT_GROUNDED` / `MATH_MISMATCH` | Read values not found in the PDF / totals do not add up |

## 4. Findings in the sample set

The brief mentions 10 invoices; the archive contains **12 documents / 17 line items**, two of them
real-world documents that behave very differently from the generated ones.

| Doc | Billed to | Gate | Expected item | Note |
|---|---|---|---|---|
| INV-001 | AMT Transitarios Limitada | YES | O00004 Air ticket | |
| INV-002 | TotalEnergies **c/o** AMT | **NO** | O00031 Demurrage | AMT appears in the block but is not the billed party; *detention* (O00016) is a different charge |
| INV-003 | `ADVANCED MARITIME TRANSPORTS TRANSITARIOS LDA` | **YES** | O00028 Pilot, O00043 Diving | Upper case, no hyphen, *Lda*; NIF matches |
| INV-004 | Chevron | NO | O00017 Customs escort | File name says "Alfandega", but the service is escort, not customs (O00002) |
| INV-005 | AMT Transitarios Limitada | YES | O00051 Express courier | Mentions BL/AWB; it is not a validation (O00034) |
| INV-006 | Baker Hughes | NO | O00019 Medical fees | |
| INV-007 | AMT Transitarios Limitada | YES | O00036 Sonils | Competes with O00007 (yard handling); 14 % VAT supports Sonils |
| INV-008 | Saipem | NO | **O00999** | Vehicle repair, no OUTLAYSP item fits → fallback |
| INV-009 | AMT Transitarios Limitada | YES | O00020 Hotel, O00021 Restaurant | 7 % VAT on accommodation matches the Hotel item's group |
| INV-010 | **AMT - Agentes de Navegação** Limitada | **NO** | O00063 CNCA | Sister company: same address, **different NIF** |
| INV-011 | Sonamer (scan) | NO | O00999 | **Scanned TAAG payment receipt**, not an invoice; references invoice 6788 → risk of double encoding |
| INV-012 | Sonamer (consignee) | NO | O00002 Customs | **AGT customs assessment**, no Bill-To section; `443.376` uses a dot as thousands separator; contains a named individual (personal data) |

INV-011 and INV-012 describe the **same import** (Sonamer, 2 packages, 21 Aug 2026), so a
production version should group documents by shipment/process number.

**Catalog observations** for the master-data owner: `O00015` reads *Despesas* in PT but *Storage fees*
in EN and overlaps with `O00054 Armazenamento`; `O00039 Reboque` is translated as *Trailer*, while in
port context it usually means *towage*; `O00061` and `O00063` have no EN description; several
descriptions contain invisible characters (zero-width space, NBSP), which the loader removes.

Run `python -m amt_encoder evaluate` to compare any run with this table (`tests/expected.json`).

## 5. Production readiness

**Volume (≈5,000 invoices/month ≈ 250 per working day)**
- Event-driven intake: shared mailbox or SharePoint folder → queue (Azure Service Bus) → stateless
  workers (Azure Functions / Container Apps). Idempotency key = SHA-256 of the PDF, so re-sent
  documents are never encoded twice. Receipts and customs notices are linked to their invoice or process.
- Cost: two calls per document (read + map), a few thousand tokens each. With Claude Haiku that is
  roughly **1 USD per 1,000 invoices** (measured cost per run is printed by `run`); the Batch API
  halves it for non-urgent runs. Escalate only LOW-confidence lines
  to a larger model.
- Throughput: concurrent workers with rate-limit-aware retries (already handled by the SDK).

**Accuracy over time**
- Every human override in the review console becomes a labelled example. Weekly evaluation against
  a growing golden set (the `evaluate` command), with a release gate: no prompt or model change ships
  if accuracy on the golden set drops.
- Supplier memory: once a supplier/description pair is confirmed, map it deterministically next time.
- Clean the catalog duplicates and translations listed above; they cause real ambiguity.

**Security & data protection** (financial data plus personal data, e.g. the declarant on INV-012)
- Secrets in Azure Key Vault, managed identities, no keys in code (this repo has none).
- Use an LLM endpoint with zero data retention / no training on inputs (Anthropic API commercial terms,
  or Claude via a cloud region chosen for compliance with Angola's data protection law, Lei 22/11).
- Encrypt documents at rest, role-based access to the review console (Entra ID SSO), full audit
  trail: who approved which code, when, and which model or prompt version proposed it (already
  stored in the cache metadata).
- Optionally redact personal identifiers before the model call when they are not needed for coding.

**ERP integration & human-in-the-loop**
- HIGH-confidence lines are posted automatically as **draft purchase invoices** through the Business
  Central API (`purchaseInvoices` + `purchaseInvoiceLines` with `itemId`). MEDIUM and LOW lines go to
  an approval queue (the review console, or a Teams adaptive card through Power Automate).
- Nothing is posted (final) without an approval step during the first months.

**Monitoring & alerting**
- Dashboards: documents per day, auto-approval rate, override rate per supplier and per item,
  cost per document, latency, failures.
- Alerts when the override rate rises (drift), a supplier changes layout, the API errors, or documents
  wait in the queue too long.

## 6. Repository structure
```
amt_encoder/
  config.py      business constants (target entity, tabs, fallback, model)
  entity.py      deterministic routing gate
  catalog.py     catalog loader (cleans invisible characters, VAT groups)
  llm.py         Claude provider, offline mock, content-addressed cache
  prompts.py     system prompts + JSON tool schemas
  keywords.py    independent bilingual keyword rule
  pdf_text.py    text layer, scan detection, grounding checks
  pipeline.py    orchestration, confidence model, flags
  report.py      CSV / XLSX / JSON / review console
  ui/review.html review console template
data/            sample invoices + catalog
cache/llm/       recorded LLM responses (reproducible runs without a key)
tests/           unit tests, offline fixtures, ground truth
docs/            architecture figure
```

> **Data note:** the sample set includes real third-party documents (INV-011, INV-012). Keep this
> repository **private** and share it with reviewers as collaborators.

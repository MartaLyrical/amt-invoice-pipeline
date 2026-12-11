"""LLM providers behind one small interface, with a content-addressed cache.
- ClaudeProvider: Anthropic Messages API, forced tool use => schema-valid JSON.

"""
import base64
import hashlib
import json
import os
import time
from pathlib import Path

from . import config, keywords, prompts


class LLMError(RuntimeError):
    pass


class Cache:
    """Stores every LLM response keyed by sha256(model + prompt version + input).
    Committing cache/ lets reviewers reproduce results if APi fails."""

    def __init__(self, directory: Path = config.CACHE_DIR):
        self.dir = directory
        self.dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def key(*parts: str) -> str:
        h = hashlib.sha256()
        for p in parts:
            h.update(p.encode("utf-8"))
            h.update(b"\x00")
        return h.hexdigest()[:24]

    def get(self, key: str):
        f = self.dir / f"{key}.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None

    def put(self, key: str, value, meta: dict):
        (self.dir / f"{key}.json").write_text(
            json.dumps({**value, "_meta": meta}, ensure_ascii=False, indent=2), encoding="utf-8")


class ClaudeProvider:
    name = "claude"

    def __init__(self, model: str = config.CLAUDE_MODEL, cache: Cache | None = None):
        self.model = model
        self.cache = cache or Cache()
        self._client = None
        self.stats = {"calls": 0, "cache_hits": 0, "input_tokens": 0, "output_tokens": 0}

    @property
    def client(self):
        if self._client is None:
            if not os.getenv("ANTHROPIC_API_KEY"):
                raise LLMError("ANTHROPIC_API_KEY is not set and no cached response exists. "
                               "Set the key or run with --provider mock.")
            import anthropic
            self._client = anthropic.Anthropic(max_retries=4)  # SDK retries 429/5xx with backoff
        return self._client

    def _call_tool(self, system: str, content: list, tool: dict, cache_key: str, label: str) -> dict:
        cached = self.cache.get(cache_key)
        if cached is not None:
            self.stats["cache_hits"] += 1
            cached.pop("_meta", None)
            return cached
        t0 = time.time()
        resp = self.client.messages.create(
            model=self.model, max_tokens=config.LLM_MAX_TOKENS,
            system=system, tools=[tool], tool_choice={"type": "tool", "name": tool["name"]},
            messages=[{"role": "user", "content": content}],
        )
        self.stats["calls"] += 1
        self.stats["input_tokens"] += resp.usage.input_tokens
        self.stats["output_tokens"] += resp.usage.output_tokens
        block = next((b for b in resp.content if b.type == "tool_use"), None)
        if block is None:
            raise LLMError(f"{label}: model returned no tool call")
        self.cache.put(cache_key, block.input, {
            "label": label, "model": self.model, "prompt_version": prompts.PROMPT_VERSION,
            "latency_s": round(time.time() - t0, 2),
            "usage": {"input": resp.usage.input_tokens, "output": resp.usage.output_tokens}})
        return block.input

    def extract(self, pdf_path: Path) -> dict:
        data = pdf_path.read_bytes()
        key = Cache.key("extract", self.model, prompts.PROMPT_VERSION, hashlib.sha256(data).hexdigest())
        content = [
            {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                            "data": base64.standard_b64encode(data).decode()}},
            {"type": "text", "text": "Transcribe this supplier document with the record_document tool."},
        ]
        return self._call_tool(prompts.EXTRACTION_SYSTEM, content, prompts.EXTRACTION_TOOL, key,
                               f"extract:{pdf_path.name}")

    def classify(self, doc: dict, tab: str, items: dict) -> list[dict]:
        is_client = tab == config.TAB_CLIENT
        system = prompts.CLASSIFICATION_SYSTEM.format(
            fallback_rule=prompts.FALLBACK_RULE_CLIENT if is_client else prompts.FALLBACK_RULE_OWN)
        catalog_txt = "\n".join(f"{it.no} | {it.description} | {it.description_en} | VAT {it.vat_group}"
                                for it in items.values())
        lines_txt = "\n".join(f"[{i}] {ln['description']} (VAT {ln.get('vat_rate_percent')}%)"
                              for i, ln in enumerate(doc["lines"]))
        user = (f"Supplier: {doc.get('supplier_name')}\nDocument type: {doc.get('document_type')}\n"
                f"Catalog tab: {tab}\n\nCATALOG (No. | PT | EN | VAT group)\n{catalog_txt}\n\n"
                f"INVOICE LINES\n{lines_txt}")
        tool = prompts.classification_tool(sorted(items))
        key = Cache.key("classify", self.model, prompts.PROMPT_VERSION, system, user)
        out = self._call_tool(system, [{"type": "text", "text": user}], tool, key,
                              f"classify:{doc.get('supplier_invoice_no')}")
        return out["assignments"]


class MockProvider:
    """Offline stand-in. Lets the whole pipeline + UI run in CI without network."""
    name = "mock"

    def __init__(self):
        self.stats = {"calls": 0, "cache_hits": 0, "input_tokens": 0, "output_tokens": 0}

    def extract(self, pdf_path: Path) -> dict:
        f = config.FIXTURE_DIR / f"{pdf_path.stem}.json"
        if not f.exists():
            raise LLMError(f"No offline fixture for {pdf_path.name}")
        return json.loads(f.read_text(encoding="utf-8"))

    def classify(self, doc: dict, tab: str, items: dict) -> list[dict]:
        out = []
        for i, ln in enumerate(doc["lines"]):
            top, tied = keywords.best_guess(ln["description"], set(items))
            if top is None:  # fall back to supplier identity (e.g. a clinic)
                top, tied = keywords.best_guess(doc.get("supplier_name", ""), set(items))
            if top is None:
                fallback = config.FALLBACK_ITEM if tab == config.TAB_CLIENT else sorted(items)[0]
                out.append({"line_index": i, "item_no": fallback, "alternative_item_no": None, "fits": False,
                            "confidence": "LOW", "rationale": "[mock] no keyword matched"})
            else:
                alt = next((t for t in tied if t != top), None)
                out.append({"line_index": i, "item_no": top, "alternative_item_no": alt, "fits": True,
                            "confidence": "MEDIUM" if alt else "HIGH",
                            "rationale": "[mock] keyword prior, not an LLM"})
        return out


def get_provider(name: str = config.LLM_PROVIDER, model: str = config.CLAUDE_MODEL):
    if name == "mock":
        return MockProvider()
    if name == "claude":
        return ClaudeProvider(model=model)
    raise ValueError(f"Unknown provider '{name}' (use claude or mock)")

"""Step 1 - Entity verification (the routing gate).
"""
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from . import config
from .textnorm import digits, fold

# Equivalent legal-form / spelling variants accepted as "minor differences".
_SYNONYMS = {"LDA": "LIMITADA", "LTDA": "LIMITADA", "TRANSITARIO": "TRANSITARIOS"}
_CARE_OF = re.compile(r"\b(c\s*/\s*o|care\s+of|a/c|ao\s+cuidado\s+de)\b", re.IGNORECASE)


def canonical(name: str | None) -> str:
    return " ".join(_SYNONYMS.get(tok, tok) for tok in fold(name).split())


TARGET_CANONICAL = canonical(config.TARGET_ENTITY)


@dataclass
class EntityDecision:
    detected: str
    exact_match: bool
    target_sheet: str
    certainty: str                 # HIGH | MEDIUM | LOW
    flags: list[str] = field(default_factory=list)


def verify_entity(name: str | None, raw_block: str | None = None, nif: str | None = None,
                  explicit_bill_to: bool = True) -> EntityDecision:
    detected = (name or "").strip() or "(not found)"
    flags: list[str] = []

    if not explicit_bill_to:
        flags.append("ENTITY_AMBIGUOUS: document has no Bill-To/Cliente section; "
                     "billed party inferred from document (e.g. consignee)")

    if raw_block and _CARE_OF.search(raw_block):
        flags.append("ENTITY_CARE_OF: billed to a third party 'c/o' AMT - AMT is only the "
                     "delivery address, not the billed entity")
        return EntityDecision(detected, False, config.TAB_CLIENT, "HIGH", flags)

    cand = canonical(name)
    nif_digits = digits(nif)

    if cand == TARGET_CANONICAL:
        certainty = "HIGH"
        if nif_digits and nif_digits != config.TARGET_NIF:
            certainty = "MEDIUM"
            flags.append(f"ENTITY_NIF_MISMATCH: name matches but NIF {nif_digits} differs from "
                         f"the AMT Transitarios NIF {config.TARGET_NIF}")
        if not explicit_bill_to:
            certainty = "LOW"
        return EntityDecision(detected, True, config.TAB_OWN, certainty, flags)

    # Not an exact match -> OUTLAYSP. Explain *why* when it looks close.
    similarity = SequenceMatcher(None, cand, TARGET_CANONICAL).ratio()
    certainty = "HIGH"
    if "AMT" in cand.split() or "ADVANCED MARITIME" in cand:
        flags.append("ENTITY_RELATED_COMPANY: billed to a related AMT entity, not "
                     "'Transitarios Limitada' - treated as NOT matching")
        if nif_digits and nif_digits != config.TARGET_NIF:
            flags[-1] += f" (NIF {nif_digits})"
    elif similarity >= 0.85:
        certainty = "MEDIUM"
        flags.append(f"ENTITY_NEAR_MISS: name is {similarity:.0%} similar to the target entity - "
                     "please confirm")
    if not explicit_bill_to:
        certainty = "LOW"
    return EntityDecision(detected, False, config.TAB_CLIENT, certainty, flags)

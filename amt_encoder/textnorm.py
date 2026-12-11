"""Deterministic text normalisation shared by every module."""
import re
import unicodedata

_INVISIBLE = dict.fromkeys(map(ord, "​‌‍﻿"), None)


def clean(text: str | None) -> str:
    """Strip invisible characters / NBSP found in the catalog and collapse spaces."""
    if text is None:
        return ""
    text = str(text).translate(_INVISIBLE).replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def fold(text: str | None) -> str:
    """Upper-case, accent-free, punctuation-free form used for comparisons."""
    text = unicodedata.normalize("NFKD", clean(text))
    text = "".join(c for c in text if not unicodedata.combining(c)).upper()
    text = re.sub(r"[^A-Z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def digits(text: str | None) -> str:
    return re.sub(r"\D", "", str(text or ""))

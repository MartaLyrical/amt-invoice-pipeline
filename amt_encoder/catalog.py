"""Loads the Business Central item catalog (OUTLAYS / OUTLAYSP tabs)."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import openpyxl

from . import config
from .textnorm import clean


@dataclass(frozen=True)
class CatalogItem:
    no: str
    description: str
    description_en: str
    vat_group: str
    tab: str

    @property
    def label(self) -> str:
        en = f" / {self.description_en}" if self.description_en else ""
        return f"{self.description}{en}"

    @property
    def vat_rate(self) -> float | None:
        """EXO -> 0, 'IVA 14%' -> 14. None if unknown."""
        g = self.vat_group.upper()
        if g.startswith("EXO"):
            return 0.0
        digits = "".join(ch for ch in g if ch.isdigit() or ch == ".")
        return float(digits) if digits else None


@lru_cache(maxsize=1)
def load_catalog(path: Path = config.CATALOG_PATH) -> dict[str, dict[str, CatalogItem]]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    tabs: dict[str, dict[str, CatalogItem]] = {}
    for tab in (config.TAB_OWN, config.TAB_CLIENT):
        if tab not in wb.sheetnames:
            raise ValueError(f"Catalog is missing the '{tab}' tab")
        items: dict[str, CatalogItem] = {}
        for row in wb[tab].iter_rows(min_row=2, values_only=True):
            no = clean(row[0])
            if not no:
                continue
            items[no] = CatalogItem(no=no, description=clean(row[1]), description_en=clean(row[2]),
                                    vat_group=clean(row[5]), tab=tab)
        tabs[tab] = items
    if config.FALLBACK_ITEM not in tabs[config.TAB_CLIENT]:
        raise ValueError(f"Fallback item {config.FALLBACK_ITEM} not found in {config.TAB_CLIENT}")
    return tabs

"""Writes encoded_results.csv / .xlsx, results.json and the review console (review.html)."""
import base64
import csv
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from . import config

UI_TEMPLATE = Path(__file__).parent / "ui" / "review.html"
MANDATORY = ["Invoice_ID", "Billed_Entity_Detected", "Exact_Entity_Match", "Target_Sheet",
             "Line_Description", "Assigned_Item_No", "Matched_Catalog_Description", "Confidence",
             "Notes_or_Flags"]

CONF_FILL = {"HIGH": "DDEFE3", "MEDIUM": "FBEFD3", "LOW": "F6DADA"}


def all_rows(results: dict) -> list[dict]:
    return [ln for inv in results["invoices"] for ln in inv["lines"]]


def write_csv(rows: list[dict], path: Path):
    cols = list(rows[0].keys()) if rows else MANDATORY
    with path.open("w", newline="", encoding="utf-8-sig") as fh:  # BOM: opens cleanly in Excel
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def write_xlsx(rows: list[dict], path: Path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Encoded results"
    cols = list(rows[0].keys()) if rows else MANDATORY
    ws.append(cols)
    for r in rows:
        ws.append([r.get(c) for c in cols])
    navy = PatternFill("solid", fgColor="232E5C")
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = navy
        c.alignment = Alignment(vertical="center")
    conf_col = cols.index("Confidence") + 1
    for row in ws.iter_rows(min_row=2):
        conf = row[conf_col - 1].value
        if conf in CONF_FILL:
            row[conf_col - 1].fill = PatternFill("solid", fgColor=CONF_FILL[conf])
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    widths = {"Line_Description": 48, "Matched_Catalog_Description": 36, "Notes_or_Flags": 70,
              "Billed_Entity_Detected": 34, "Rationale": 60}
    for i, c in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(i)].width = widths.get(c, 16)
    ws.freeze_panes = "B2"
    if rows:
        t = Table(displayName="EncodedResults", ref=f"A1:{get_column_letter(len(cols))}{len(rows) + 1}")
        t.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True)
        ws.add_table(t)
    wb.save(path)


def write_html(results: dict, path: Path):
    html = UI_TEMPLATE.read_text(encoding="utf-8")
    logo = base64.b64encode(config.LOGO_PATH.read_bytes()).decode() if config.LOGO_PATH.exists() else ""
    payload = json.dumps(results, ensure_ascii=False).replace("</", "<\\/")
    html = html.replace("__RESULTS_JSON__", payload).replace("__LOGO_B64__", logo)
    path.write_text(html, encoding="utf-8")


def write_all(results: dict, out_dir: Path = config.OUTPUT_DIR) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = all_rows(results)
    paths = {"csv": out_dir / "encoded_results.csv", "xlsx": out_dir / "encoded_results.xlsx",
             "json": out_dir / "results.json", "html": out_dir / "review.html"}
    write_csv(rows, paths["csv"])
    write_xlsx(rows, paths["xlsx"])
    paths["json"].write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    write_html(results, paths["html"])
    return paths

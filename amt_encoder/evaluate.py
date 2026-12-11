"""Compare output/results.json"""
import json

from . import config

EXPECTED = config.ROOT / "tests" / "expected.json"


def evaluate(results_path=config.OUTPUT_DIR / "results.json") -> dict:
    expected = {k: v for k, v in json.loads(EXPECTED.read_text(encoding="utf-8")).items() if not k.startswith("_")}
    results = json.loads(results_path.read_text(encoding="utf-8"))
    ent_ok = line_ok = line_total = 0
    misses = []
    for inv in results["invoices"]:
        exp = expected.get(inv["invoice_id"])
        if not exp:
            continue
        got_match = "YES" if inv["entity"]["exact_match"] else "NO"
        ent_ok += got_match == exp["match"]
        if got_match != exp["match"]:
            misses.append(f"{inv['invoice_id']}: entity {got_match} (expected {exp['match']})")
        for i, ln in enumerate(inv["lines"]):
            want = exp["items"][i] if i < len(exp["items"]) else exp["items"][-1]
            line_total += 1
            if ln["Assigned_Item_No"] == want:
                line_ok += 1
            else:
                misses.append(f"{inv['invoice_id']} line {i + 1}: {ln['Assigned_Item_No']} "
                              f"(expected {want}, confidence {ln['Confidence']})")
    return {"entity_accuracy": f"{ent_ok}/{len(expected)}", "line_accuracy": f"{line_ok}/{line_total}",
            "misses": misses}

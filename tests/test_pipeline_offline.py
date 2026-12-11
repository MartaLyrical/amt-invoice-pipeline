"""End-to-end run with the offline provider: no network, no API key."""
from amt_encoder import config
from amt_encoder.catalog import load_catalog
from amt_encoder.pipeline import run
from amt_encoder.report import MANDATORY, write_all


def test_offline_run_respects_business_rules(tmp_path):
    results = run("mock")
    assert not results["errors"] and len(results["invoices"]) == 12
    cat = load_catalog()
    for inv in results["invoices"]:
        for ln in inv["lines"]:
            assert list(ln)[:len(MANDATORY)] == MANDATORY
            assert ln["Assigned_Item_No"] in cat[ln["Target_Sheet"]], "code must come from the routed tab"
            if ln["Assigned_Item_No"] == config.FALLBACK_ITEM:
                assert ln["Target_Sheet"] == "OUTLAYSP"
            assert ln["Confidence"] in ("HIGH", "MEDIUM", "LOW")
    paths = write_all(results, tmp_path)
    assert all(p.exists() and p.stat().st_size > 0 for p in paths.values())
    assert "__RESULTS_JSON__" not in paths["html"].read_text(encoding="utf-8")


def test_routing_of_tricky_documents():
    by_id = {i["invoice_id"]: i for i in run("mock")["invoices"]}
    assert by_id["INV-003"]["entity"]["exact_match"]          # 'TRANSITARIOS LDA' variant
    assert not by_id["INV-002"]["entity"]["exact_match"]      # c/o AMT
    assert not by_id["INV-010"]["entity"]["exact_match"]      # sister company
    assert by_id["INV-008"]["lines"][0]["Assigned_Item_No"] == "O00999"
    assert by_id["INV-011"]["lines"][0]["Needs_Review"] == "YES"   # scanned receipt

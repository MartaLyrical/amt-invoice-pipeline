import pytest

from amt_encoder.entity import verify_entity

AMT_NIF = "5417289012"


@pytest.mark.parametrize("name", [
    "Advanced Maritime Transports - Transitarios Limitada",
    "ADVANCED MARITIME TRANSPORTS TRANSITARIOS LDA",          # casing, no hyphen, Lda
    "Advanced Maritime Transports – Transitários, Lda.",       # en dash, accent, punctuation
])
def test_exact_entity_variants_match(name):
    d = verify_entity(name, name, AMT_NIF)
    assert d.exact_match and d.target_sheet == "OUTLAYS" and d.certainty == "HIGH"


def test_care_of_is_not_a_match():
    block = "TotalEnergies EP Angola\nc/o Advanced Maritime Transports\nTorre Ambiente"
    d = verify_entity("TotalEnergies EP Angola", block, "5410004589")
    assert not d.exact_match and d.target_sheet == "OUTLAYSP"
    assert any(f.startswith("ENTITY_CARE_OF") for f in d.flags)


def test_care_of_wins_even_if_reader_returns_amt_name():
    """Defence in depth: the LLM mis-reads the billed party, the rule still catches c/o."""
    d = verify_entity("Advanced Maritime Transports - Transitarios Limitada",
                      "TotalEnergies EP Angola c/o Advanced Maritime Transports - Transitarios Limitada")
    assert not d.exact_match


def test_sister_company_is_not_a_match():
    d = verify_entity("AMT - Agentes de Navegação Limitada", None, "5417289099")
    assert not d.exact_match
    assert any(f.startswith("ENTITY_RELATED_COMPANY") for f in d.flags)


def test_name_match_with_wrong_nif_is_flagged():
    d = verify_entity("Advanced Maritime Transports - Transitarios Limitada", None, "5400000000")
    assert d.exact_match and d.certainty == "MEDIUM"
    assert any(f.startswith("ENTITY_NIF_MISMATCH") for f in d.flags)


def test_missing_bill_to_is_ambiguous():
    d = verify_entity("SONAMER PERFURACOES, LDA", None, None, explicit_bill_to=False)
    assert not d.exact_match and d.certainty == "LOW"
    assert any(f.startswith("ENTITY_AMBIGUOUS") for f in d.flags)


def test_third_party_client():
    d = verify_entity("Chevron Cabinda Gulf Oil Company", None, "5410003321")
    assert not d.exact_match and d.target_sheet == "OUTLAYSP" and d.flags == []

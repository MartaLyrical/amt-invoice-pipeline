from amt_encoder import config, keywords
from amt_encoder.catalog import load_catalog
from amt_encoder.pdf_text import number_in_text
from amt_encoder.textnorm import clean, digits


def test_catalog_tabs_and_fallback():
    cat = load_catalog()
    assert len(cat["OUTLAYS"]) == 44 and len(cat["OUTLAYSP"]) == 20
    assert config.FALLBACK_ITEM in cat["OUTLAYSP"] and config.FALLBACK_ITEM not in cat["OUTLAYS"]
    assert not set(cat["OUTLAYS"]) & set(cat["OUTLAYSP"]), "a code must live in one tab only"


def test_invisible_characters_are_removed():
    assert clean("Sea ​Ppassage") == "Sea Ppassage"
    assert clean("Certificado\xa0de\xa0desratização") == "Certificado de desratização"
    assert clean(load_catalog()["OUTLAYS"]["O00060"].description_en) == "Sea Ppassage Ticket"


def test_vat_rate_parsing():
    cat = load_catalog()["OUTLAYS"]
    assert cat["O00020"].vat_rate == 7 and cat["O00036"].vat_rate == 14 and cat["O00004"].vat_rate == 0


def test_keyword_prior_examples():
    own, client = set(load_catalog()["OUTLAYS"]), set(load_catalog()["OUTLAYSP"])
    assert keywords.best_guess("Demurrage charges - Container MSKU4829104", client)[0] == "O00031"
    assert keywords.best_guess("Container detention 5 days", client)[0] == "O00016"
    assert keywords.best_guess("Serviços de mergulho para inspeção de casco", own)[0] == "O00043"
    assert keywords.best_guess("Reparação de alternador", client)[0] is None   # -> fallback territory


def test_grounding_is_format_agnostic():
    text = digits("TOTAL: 467,400.00 AOA  Amount 1.450,00")
    assert number_in_text(467400, text) and number_in_text(1450, text)
    assert not number_in_text(999999, text)

"""Bilingual listing"""
from .textnorm import fold

KEYWORDS: dict[str, list[str]] = {
    # ---------------- OUTLAYS (billed to AMT Transitarios) ----------------
    "O00004": ["PASSAGEM AEREA", "BILHETE AVIAO", "AIR TICKET", "FLIGHT TICKET", "VOO"],
    "O00005": ["CAIXA DE ALIMENTACAO", "LUNCH BOX"],
    "O00007": ["CARREGAMENTO", "DESCARREGAMENTO", "LOADING", "UNLOADING", "MOVIMENTACAO"],
    "O00011": ["CINTAGEM", "LASHING", "PEACAO"],
    "O00012": ["COMPRA DE AGUA", "WATER"],
    "O00013": ["CONSOLIDACAO", "STUFFING", "UNSTUFFING"],
    "O00015": ["STORAGE FEES"],
    "O00018": ["CAIXAS DE MADEIRA", "WOODEN BOX", "CRATE"],
    "O00020": ["HOTEL", "ALOJAMENTO", "ACCOMMODATION", "QUARTO", "NOITES"],
    "O00021": ["RESTAURANTE", "RESTAURANT", "JANTAR", "ALMOCO", "REFEICAO", "MEAL", "DINNER"],
    "O00022": ["FUMIGACAO", "FUMIGATION"],
    "O00023": ["LEGALIZACAO", "LEGALIZATION", "NOTARIO"],
    "O00024": ["MANIFESTO", "MANIFEST"],
    "O00025": ["MANIFESTO DE CARGA", "CARGO MANIFEST"],
    "O00028": ["PILOTAGEM", "PILOT"],
    "O00030": ["PORTAGEM", "GATE PASS"],
    "O00033": ["TERMINAL DE CARGA", "TERMINAL HANDLING", "THC"],
    "O00034": ["VALIDACAO", "VALIDATION"],
    "O00036": ["SONILS"],
    "O00037": ["MIGRACAO", "ESTRANGEIROS", "SME"],
    "O00038": ["LANCHA", "SPEEDBOAT"],
    "O00039": ["REBOQUE", "TOWAGE", "TUG", "TRAILER"],
    "O00040": ["ANCORADOURO", "ANCHORAGE", "FUNDEADOURO"],
    "O00041": ["ESTADIA CAIS", "BERTH", "ATRACACAO"],
    "O00042": ["APROVISIONAMENTO", "SHIP SUPPLY", "PROVISIONS"],
    "O00043": ["MERGULHO", "DIVING", "MERGULHADOR"],
    "O00044": ["ESTIVA", "STOWAGE", "STEVEDOR"],
    "O00045": ["INSPECTOR", "INSPETOR", "SURVEYOR"],
    "O00046": ["ALUGUER", "RENTAL", "GRUA", "CRANE"],
    "O00047": ["LIXO", "GARBAGE"],
    "O00048": ["MERCADORIAS PERIGOSAS", "DANGEROUS GOODS"],
    "O00049": ["GESTOR DE NAVIO", "SHIP MANAGER"],
    "O00051": ["CORREIO", "COURIER", "EXPRESS", "DHL", "FEDEX", "ENVIO URGENTE"],
    "O00052": ["OUTRAS DESPESAS", "OTHER EXPENSES"],
    "O00053": ["IRDP", "PETROLEO"],
    "O00054": ["ARMAZENAMENTO", "ARMAZENAGEM", "STORAGE"],
    "O00056": ["PASSAGEM TERRESTRE", "AUTOCARRO", "LAND TICKET"],
    "O00057": ["LICENCA", "LICENCE", "LICENSE"],
    "O00058": ["EXCESSO BAGAGEM", "EXCESS BAGGAGE"],
    "O00059": ["BAGAGEM MAO", "HAND CARRY"],
    "O00060": ["PASSAGEM MARITIMA", "SEA PASSAGE", "FERRY"],
    "O00061": ["COMPRA DE BENS", "PURCHASE OF GOODS"],
    "S00109": ["TRANSPORTE RODOVIARIO", "ROAD FREIGHT", "CAMIAO", "TRUCKING"],
    # ---------------- OUTLAYSP (billed to anyone else) ----------------
    "O00001": ["ADIANTAMENTO", "CASH ADVANCE"],
    "O00002": ["ALFANDEGA", "CUSTOMS DUTIES", "IMPOSTO SOBRE A IMPORTACAO", "DIREITOS ADUANEIROS",
               "TAXA DE SERVICOS ADUANEIROS", "TAXA ESTATISTICA", "IVA NA IMPORTACAO"],
    "O00003": ["CARTA DE EXONERACAO", "EXONERATION"],
    "O00006": ["CAPITANIA", "HARBOUR MASTER"],
    "O00008": ["CARTA CONVITE", "INVITATION LETTER"],
    "O00009": ["CAUCAO", "CONTAINER DEPOSIT"],
    "O00010": ["DESRATIZACAO", "DERATIZATION", "DESRATIZATION"],
    "O00014": ["CUSTOS PORTUARIOS", "PORT COSTS", "TAXA PORTUARIA", "PORT DUES"],
    "O00016": ["DETENCAO", "DETENTION"],
    "O00017": ["ESCOLTA", "ESCORT"],
    "O00019": ["CLINICA", "CONSULTA MEDICA", "EXAMES CLINICOS", "MEDICAL", "HOSPITAL"],
    "O00026": ["MULTA", "FINE", "PENALTY"],
    "O00029": ["POLICIA FISCAL", "POLICE"],
    "O00031": ["SOBRESTADIA", "DEMURRAGE"],
    "O00035": ["VISTO", "VISA"],
    "O00050": ["PRORROGACAO", "EXTENSION"],
    "O00055": ["SIMINCO"],
    "O00062": ["SANIDADE", "HEALTH AUTHORITY"],
    "O00063": ["CNCA", "CONSELHO NACIONAL DE CARREGADORES"],
}


def score_items(description: str, allowed: set[str]) -> list[tuple[str, int]]:
    """Return (item_no, hits) sorted by hits desc, only for allowed items with hits > 0."""
    text = f" {fold(description)} "
    scores = []
    for item_no, words in KEYWORDS.items():
        if item_no not in allowed:
            continue
        hits = sum(1 for w in words if f" {w} " in text)
        if hits:
            scores.append((item_no, hits))
    return sorted(scores, key=lambda s: (-s[1], s[0]))


def best_guess(description: str, allowed: set[str]) -> tuple[str | None, list[str]]:
    """Top item and the list of tied/competing items (for conflict detection)."""
    scores = score_items(description, allowed)
    if not scores:
        return None, []
    top_hits = scores[0][1]
    tied = [no for no, h in scores if h == top_hits]
    return scores[0][0], tied

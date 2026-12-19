import re


RECEIPT_PATTERNS = [
    ("cash_receipt", r"КАССОВЫЙ\s*ЧЕК", 5),
    ("income_marker", r"ПРИХОД", 2),
    ("fiscal_number", r"(?:Ф|Φ)\s*(?:Н|H)", 2),
    ("fiscal_document", r"(?:Ф|Φ)\s*(?:Д|D)", 2),
    ("fiscal_sign", r"(?:Ф|Φ)\s*(?:П|P)", 2),
    ("kkt_marker", r"(?:З|3)\s*(?:Н|H)\s*[КK][КK][ТT]", 2),
    ("settlement_place", r"МЕСТО\s+РАСЧЕТОВ", 1),
    ("total", r"ИТОГ(?:О)?(?:\s+К\s+ОПЛАТЕ)?", 1),
    ("payment", r"НАЛИЧНЫМИ|БЕЗНАЛИЧНЫМИ", 1),
    ("receipt_number", r"ЧЕК\s+\d{2,}", 1),
]

ORDER_PATTERNS = [
    ("order_form", r"БЛАНК[-\s]*ЗАКАЗ", 5),
    ("order_number", r"НОМЕР\s+ЗАКАЗА", 4),
    ("article_column", r"АРТИКУЛ", 1),
    ("buyer", r"ПОКУПАТЕЛЬ", 1),
    ("paid_status", r"ОПЛАЧЕН", 1),
    ("order_state", r"СОСТОЯНИЕ", 1),
]


def _extract_text(source):
    if isinstance(source, str):
        return source.upper()

    return " ".join(
        block.get("text", "")
        for block in source
    ).upper()


def _evaluate_patterns(text, patterns):
    score = 0
    evidence = []

    for name, pattern, weight in patterns:
        if re.search(pattern, text, re.IGNORECASE):
            score += weight
            evidence.append({
                "name": name,
                "weight": weight,
            })

    return score, evidence


def classify_document(source):
    text = _extract_text(source)

    receipt_score, receipt_evidence = _evaluate_patterns(
        text,
        RECEIPT_PATTERNS,
    )

    order_score, order_evidence = _evaluate_patterns(
        text,
        ORDER_PATTERNS,
    )

    if receipt_score >= 4 and receipt_score > order_score:
        document_type = "receipt"

    elif order_score >= 4 and order_score > receipt_score:
        document_type = "order"

    else:
        document_type = "unknown"

    return {
        "document_type": document_type,
        "receipt_score": receipt_score,
        "order_score": order_score,
        "receipt_evidence": receipt_evidence,
        "order_evidence": order_evidence,
    }

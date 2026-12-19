from services.receipt_classifier import classify_document


def test_cash_receipt():
    text = (
        "\u041a\u0410\u0421\u0421\u041e\u0412\u042b\u0419 \u0427\u0415\u041a "
        "\u041f\u0420\u0418\u0425\u041e\u0414 "
        "\u0424\u041d 123456 "
        "\u0424\u0414 123 "
        "\u0418\u0422\u041e\u0413 150.00"
    )

    result = classify_document(text)

    assert result["document_type"] == "receipt"


def test_order_document():
    text = (
        "\u0411\u041b\u0410\u041d\u041a-\u0417\u0410\u041a\u0410\u0417 "
        "\u0410\u0420\u0422\u0418\u041a\u0423\u041b "
        "\u041f\u041e\u041a\u0423\u041f\u0410\u0422\u0415\u041b\u042c "
        "\u041e\u041f\u041b\u0410\u0427\u0415\u041d "
        "\u0421\u041e\u0421\u0422\u041e\u042f\u041d\u0418\u0415"
    )

    result = classify_document(text)

    assert result["document_type"] == "order"


def test_unknown_document():
    result = classify_document(
        "\u041f\u043e\u043a\u0443\u043f\u043a\u0438 "
        "\u0438 \u0442\u043e\u0432\u0430\u0440\u044b"
    )

    assert result["document_type"] == "unknown"


def test_paid_status_alone_is_not_receipt():
    result = classify_document(
        "\u041e\u041f\u041b\u0410\u0427\u0415\u041d"
    )

    assert result["document_type"] == "unknown"

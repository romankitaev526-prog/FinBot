from services.receipt_normalizer import (
    normalize_product_name,
    detect_product_category,
    normalize_receipt_item,
)


def test_normalize_known_product():
    assert normalize_product_name("\u0421\u041c\u0415\u0422\u0410\u041d\u0410") == "\u0421\u043c\u0435\u0442\u0430\u043d\u0430"


def test_normalize_latin_lookalike_letters():
    assert normalize_product_name("C\u041c\u0415\u0422\u0410\u041d\u0410") == "\u0421\u043c\u0435\u0442\u0430\u043d\u0430"


def test_normalize_unknown_product_preserves_original_name():
    raw_name = "\u041d\u0435\u0438\u0437\u0432\u0435\u0441\u0442\u043d\u044b\u0439 \u0442\u043e\u0432\u0430\u0440"
    assert normalize_product_name(raw_name) == raw_name


def test_detect_category_for_known_product():
    assert detect_product_category("\u0411\u0410\u041d\u0410\u041d") == "\u041f\u0440\u043e\u0434\u0443\u043a\u0442\u044b"


def test_detect_category_for_unknown_product():
    assert detect_product_category("\u041d\u0415\u0418\u0417\u0412\u0415\u0421\u0422\u041d\u042b\u0419 \u0422\u041e\u0412\u0410\u0420") == "\u0414\u0440\u0443\u0433\u043e\u0435"


def test_normalize_receipt_item_preserves_other_fields():
    item = {
        "name": "\u0411\u0410\u041d\u0410\u041d",
        "amount": 150.0,
        "confidence": 0.95,
    }

    result = normalize_receipt_item(item)

    assert result["name"] == "\u0411\u0430\u043d\u0430\u043d\u044b"
    assert result["category"] == "\u041f\u0440\u043e\u0434\u0443\u043a\u0442\u044b"
    assert result["amount"] == 150.0
    assert result["confidence"] == 0.95


def test_unrelated_word_does_not_match_chicken_rule():
    raw_name = "\u0410\u0411\u0426\u0411\u0414"
    assert normalize_product_name(raw_name) == raw_name


def test_normalize_package():
    assert normalize_product_name("\u041f\u0410\u041a\u0415\u0422") == "\u041f\u0430\u043a\u0435\u0442"


def test_normalize_garland():
    assert normalize_product_name("\u0413\u0418\u0420\u041b\u042f\u041d\u0414\u0410") == "\u0413\u0438\u0440\u043b\u044f\u043d\u0434\u0430"


def test_normalize_plural_product_names():
    assert normalize_product_name("\u041c\u0410\u041d\u0414\u0410\u0420\u0418\u041d\u042b") == "\u041c\u0430\u043d\u0434\u0430\u0440\u0438\u043d\u044b"
    assert normalize_product_name("\u041e\u0413\u0423\u0420\u0426\u042b") == "\u041e\u0433\u0443\u0440\u0446\u044b"
    assert normalize_product_name("\u0411\u0410\u041d\u0410\u041d\u042b") == "\u0411\u0430\u043d\u0430\u043d\u044b"
    assert normalize_product_name("\u0410\u041f\u0415\u041b\u042c\u0421\u0418\u041d\u042b") == "\u0410\u043f\u0435\u043b\u044c\u0441\u0438\u043d\u044b"

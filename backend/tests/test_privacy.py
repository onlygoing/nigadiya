from app.model_config import PrivacyLevel
from app.privacy import redact


def test_balanced_masks_inn_and_phone():
    text = "ИНН 7707083893, тел. +7 999 123-45-67, сумма 100000 руб."
    safe, report = redact(text, PrivacyLevel.BALANCED)
    assert "7707083893" not in safe
    assert "123-45-67" not in safe
    assert "100000" in safe
    assert "inn" in report.categories
    assert "phone" in report.categories


def test_strict_drops_fragment_with_amount():
    text = "Сумма 100000 руб. Срок 10 дней."
    safe, report = redact(text, PrivacyLevel.STRICT)
    assert "100000" not in safe
    assert "10 дней" in safe
    assert report.dropped_fragments == 1


def test_off_keeps_text():
    text = "ИНН 7707083893"
    safe, report = redact(text, PrivacyLevel.OFF)
    assert safe == text
    assert report.redacted_count == 0

import pytest

from app.utils.plates import compact_plate, normalize_plate


def test_normalize_plate_removes_separators_and_uppercases():
    assert normalize_plate("1234 ab-01") == "1234AB01"
    assert normalize_plate("ab.123.cd") == "AB123CD"


@pytest.mark.parametrize("value", ["!!!!", "ab", "A" * 16])
def test_normalize_plate_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        normalize_plate(value)


def test_compact_plate_is_lenient():
    assert compact_plate(" 12 34-ab ") == "1234AB"
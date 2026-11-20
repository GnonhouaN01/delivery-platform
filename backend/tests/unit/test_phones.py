import pytest

from app.utils.phones import compact_phone, normalize_phone


def test_normalize_phone_removes_separators():
    assert normalize_phone("+225 01 02 03 04 05") == "+2250102030405"
    assert normalize_phone("(07) 08-09.10.11") == "0708091011"


@pytest.mark.parametrize("value", ["abc", "123", "+" + "1" * 16, "12 34 5x"])
def test_normalize_phone_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        normalize_phone(value)


def test_compact_phone_is_lenient():
    assert compact_phone(" 07 08 ") == "0708"
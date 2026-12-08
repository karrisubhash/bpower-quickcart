from types import SimpleNamespace

import pytest

from app.services.matching import Size, best_match, is_same_product, parse_size, size_label, tokens


@pytest.mark.parametrize(
    "text, expected",
    [
        ("500 ml", Size(500, "ml")),
        ("500ML", Size(500, "ml")),
        ("1 L", Size(1000, "ml")),
        ("1.5 litre", Size(1500, "ml")),
        ("1kg", Size(1000, "g")),
        ("5 Kg", Size(5000, "g")),
        ("70g", Size(70, "g")),
        ("70 gm", Size(70, "g")),
        ("12 pcs", Size(12, "pcs")),
        ("Amul Milk 500 ml pouch", Size(500, "ml")),
        ("Maggi 2-minute Masala Noodles", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_size(text, expected):
    assert parse_size(text) == expected


def test_size_label_round_trip():
    assert size_label(parse_size("1000 g")) == "1kg"
    assert size_label(parse_size("1 L")) == "1L"
    assert size_label(parse_size("500ml")) == "500ml"
    assert size_label(None) == ""


def test_tokens_drop_size_noise_and_punctuation():
    assert tokens("Amul Taaza Milk Pouch 500 ml") == ["amul", "taaza", "milk"]
    assert tokens("Lay's Classic Salted Chips") == ["lays", "classic", "salted", "chips"]
    assert tokens("Coca-Cola 750ml") == ["coca", "cola"]


def test_same_product_across_different_titles():
    s = Size(500, "ml")
    assert is_same_product("Amul Milk", s, "AMUL MILK (500 ml)", s) == 1.0
    assert is_same_product("Lays Classic Salted 52g", parse_size("52g"), "Lay's Classic Salted Chips", parse_size("52 g")) >= 0.8
    assert is_same_product("Coca-Cola 750ml", Size(750, "ml"), "Coca Cola Soft Drink", Size(750, "ml")) >= 0.8


def test_different_size_or_brand_never_matches():
    assert is_same_product("Amul Milk", Size(500, "ml"), "Amul Milk", Size(1000, "ml")) == 0.0  # 500 ml != 1 L
    assert is_same_product("Amul Butter", Size(100, "g"), "Britannia Butter", Size(100, "g")) == 0.0  # other brand
    assert is_same_product("Tata Salt", Size(1000, "g"), "Tata Tea Gold", Size(1000, "g")) < 0.8  # same brand, other product


def test_best_match_prefers_the_exact_title_over_a_superset():
    catalogue = [
        SimpleNamespace(name="Amul Milk 500ml", size_value=500, size_unit="ml"),
        SimpleNamespace(name="Amul Gold Milk 500ml", size_value=500, size_unit="ml"),
    ]
    item, score = best_match("Amul Gold Milk", Size(500, "ml"), catalogue)
    assert item is catalogue[1] and score == 1.0
    item, _ = best_match("Amul Milk", Size(500, "ml"), catalogue)
    assert item is catalogue[0]
    assert best_match("Nandini Milk", Size(500, "ml"), catalogue) == (None, 0.0)

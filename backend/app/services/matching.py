"""Product matching: decide whether two platform listings are the *same* product.

Quick-commerce apps title the same item differently ("Amul Milk 500 ml", "AMUL MILK (500ml)",
"Amul Taaza Milk Pouch"), so we can't compare strings directly. Our approach:

  1. Normalise the text: lower-case, drop punctuation / apostrophes, drop filler words.
  2. Parse the pack size and convert it to a base unit (1 kg -> 1000 g, 1 L -> 1000 ml).
     Different pack size => never the same product (500ml milk != 1L milk).
  3. Require the same brand (first meaningful word).
  4. Score the remaining words: identical word sets score 1.0; if one title simply has extra
     descriptive words ("... Masala Noodles") the shorter one must be fully contained, and the score
     shrinks as the extra words grow. Otherwise fall back to a fuzzy ratio on the sorted words.
  5. Pick the best candidate above a threshold; anything below creates a *new* catalogue item.

Known limits (what we'd do in production): variants that differ only by an extra word
("Amul Gold" vs "Amul Taaza") can be confused when only one of them exists in the catalogue. A real
system would match on barcode / GTIN or a curated alias table first and use this only as a fallback.
"""
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

# word -> (base unit, multiplier)
_UNITS: dict[str, tuple[str, float]] = {
    "kg": ("g", 1000), "kilogram": ("g", 1000), "kilograms": ("g", 1000),
    "g": ("g", 1), "gm": ("g", 1), "gms": ("g", 1), "gram": ("g", 1), "grams": ("g", 1),
    "l": ("ml", 1000), "lt": ("ml", 1000), "ltr": ("ml", 1000), "litre": ("ml", 1000),
    "litres": ("ml", 1000), "liter": ("ml", 1000), "liters": ("ml", 1000),
    "ml": ("ml", 1),
    "pc": ("pcs", 1), "pcs": ("pcs", 1), "piece": ("pcs", 1), "pieces": ("pcs", 1),
    "unit": ("pcs", 1), "units": ("pcs", 1),
}
# longest alternatives first so "ml" is not read as "m" + "l", "gms" not as "g" + ...
_SIZE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(kilograms?|kg|grams?|gms?|g|litres?|liters?|ltr|lt|ml|l|pieces?|pcs?|units?)\b",
    re.IGNORECASE,
)
_NOISE = {
    "pouch", "pack", "packet", "pkt", "fresh", "bottle", "pet", "jar", "the", "of", "and", "with",
    "new", "combo", "pouches", "tetra", "bag", "box",
}
MATCH_THRESHOLD = 0.8


@dataclass(frozen=True)
class Size:
    value: float  # in the base unit
    unit: str  # g | ml | pcs


def parse_size(text: str | None) -> Size | None:
    """'500 ml' -> Size(500,'ml'); '1.5 L' -> Size(1500,'ml'); '5kg' -> Size(5000,'g')."""
    if not text:
        return None
    m = _SIZE_RE.search(text)
    if not m:
        return None
    unit, factor = _UNITS[m.group(2).lower()]
    return Size(round(float(m.group(1)) * factor, 3), unit)


def size_label(size: Size | None) -> str:
    """Human label for a normalised size: Size(1000,'g') -> '1kg', Size(500,'ml') -> '500ml'."""
    if size is None:
        return ""
    value, unit = size.value, size.unit
    if unit in ("g", "ml") and value >= 1000 and value % 1000 == 0:
        return f"{int(value // 1000)}{'kg' if unit == 'g' else 'L'}"
    number = int(value) if float(value).is_integer() else value
    return f"{number}{unit}"


def tokens(name: str) -> list[str]:
    """Meaningful lower-case words of a title, with the pack size and filler words removed."""
    text = _SIZE_RE.sub(" ", name.lower())
    text = text.replace("'", "").replace("’", "")  # Lay's -> lays
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return [t for t in text.split() if t not in _NOISE]


def score(a: list[str], b: list[str]) -> float:
    """Similarity of two token lists in [0, 1] (assumes sizes were already checked)."""
    if not a or not b:
        return 0.0
    sa, sb = set(a), set(b)
    if sa == sb:
        return 1.0
    small, big = (sa, sb) if len(sa) <= len(sb) else (sb, sa)
    if small <= big:  # one title is the other plus extra descriptive words
        return 0.8 + 0.2 * len(small) / len(big)
    return SequenceMatcher(None, " ".join(sorted(a)), " ".join(sorted(b))).ratio()


def is_same_product(name_a: str, size_a: Size | None, name_b: str, size_b: Size | None) -> float:
    """Return a match score (0 when sizes/brands rule it out)."""
    if size_a and size_b and size_a != size_b:
        return 0.0
    ta, tb = tokens(name_a), tokens(name_b)
    if not ta or not tb or ta[0] != tb[0]:  # brand = first meaningful word
        return 0.0
    return score(ta, tb)


def best_match(name: str, size: Size | None, candidates):
    """Pick the catalogue item that best matches a listing.

    `candidates` are objects with .name, .size_value, .size_unit (CatalogItem rows).
    Returns (candidate, score) or (None, 0.0).
    """
    best, best_score = None, 0.0
    for c in candidates:
        c_size = Size(c.size_value, c.size_unit) if c.size_value is not None and c.size_unit else None
        s = is_same_product(name, size, c.name, c_size)
        if s > best_score:
            best, best_score = c, s
    if best is not None and best_score >= MATCH_THRESHOLD:
        return best, best_score
    return None, 0.0

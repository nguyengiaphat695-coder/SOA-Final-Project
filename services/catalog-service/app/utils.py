"""ISBN (BR-CAT-02), slug (BR-CAT-04) and accent-insensitive search text (BR-SRC-01)."""
import re
import unicodedata


def fold(text: str | None) -> str:
    """Lower case, no Vietnamese accents (đ/Đ included), words separated by one space."""
    s = (text or "").replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


def slugify_vi(text: str) -> str:
    return fold(text).replace(" ", "-")


def book_slug(title: str, isbn13: str) -> str:
    return f"{slugify_vi(title)[:280]}-{isbn13}"


def isbn13_valid(s: str) -> bool:
    return bool(re.fullmatch(r"97[89]\d{10}", s)) and sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(s)) % 10 == 0


def normalize_isbn(raw: str | None) -> str | None:
    """Remove hyphens/spaces; a valid ISBN-10 becomes 978 + 9 digits + new check digit. None when invalid."""
    s = re.sub(r"[\s-]", "", raw or "").upper()
    if re.fullmatch(r"\d{9}[\dX]", s):
        if sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(s)) % 11 != 0:
            return None
        core = "978" + s[:9]
        s = core + str((10 - sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(core)) % 10) % 10)
    return s if isbn13_valid(s) else None


def looks_like_isbn(q: str) -> bool:
    return bool(re.fullmatch(r"[\d\s-]{9,17}[\dxX]?", q.strip())) and len(re.sub(r"[^\dxX]", "", q)) in (10, 13)

"""34 provincial-level units of Viet Nam from 01/07/2025 (Resolution 202/2025/QH15): 6 cities + 28 provinces.

Shared configuration (ERD E-23): Auth validates addresses with it; Shipping maps it to fee zones.
Input is matched without accents/case/punctuation and with common prefixes removed ("TP.", "Thành phố", "Tỉnh"),
then stored under the canonical name below.
"""
import re
import unicodedata

CITIES = ["Thành phố Hà Nội", "Thành phố Hồ Chí Minh", "Thành phố Hải Phòng", "Thành phố Đà Nẵng", "Thành phố Cần Thơ", "Thành phố Huế"]
PROVINCES = ["Lai Châu", "Điện Biên", "Sơn La", "Lạng Sơn", "Quảng Ninh", "Thanh Hóa", "Nghệ An", "Hà Tĩnh", "Cao Bằng",
             "Tuyên Quang", "Lào Cai", "Thái Nguyên", "Phú Thọ", "Bắc Ninh", "Hưng Yên", "Ninh Bình", "Quảng Trị", "Quảng Ngãi",
             "Gia Lai", "Khánh Hòa", "Lâm Đồng", "Đắk Lắk", "Đồng Nai", "Tây Ninh", "Vĩnh Long", "Đồng Tháp", "Cà Mau", "An Giang"]
ALL = CITIES + PROVINCES
assert len(ALL) == 34


def fold(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\b(thanh pho|tp|tinh)\b", " ", text)
    return re.sub(r"\s+", " ", text).strip()


_INDEX = {fold(name): name for name in ALL}
_INDEX.update({"ho chi minh": "Thành phố Hồ Chí Minh", "hcm": "Thành phố Hồ Chí Minh", "tphcm": "Thành phố Hồ Chí Minh",
               "sai gon": "Thành phố Hồ Chí Minh", "hn": "Thành phố Hà Nội"})


def canonical(name: str | None) -> str | None:
    """Canonical name of one of the 34 units, or None when the input is not one of them."""
    if not name:
        return None
    return _INDEX.get(fold(name))

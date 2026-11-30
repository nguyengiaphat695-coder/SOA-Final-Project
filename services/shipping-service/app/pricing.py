import re
import unicodedata

FREE_SHIPPING_THRESHOLD = 300000

ZONE_1_PROVINCES = {
    "tp ho chi minh",
    "thanh pho ho chi minh",
    "ho chi minh",
    "tphcm",
    "hcm",
    "sai gon",
    "ha noi",
    "thanh pho ha noi",
    "tp ha noi",
    "hn",
}

ZONE_2_PROVINCES = {
    "binh duong",
    "dong nai",
    "long an",
    "tay ninh",
    "ba ria vung tau",
    "tien giang",
    "ben tre",
    "vinh long",
    "can tho",
    "thanh pho can tho",
    "tp can tho",
    "da nang",
    "thanh pho da nang",
    "tp da nang",
    "hai phong",
    "thanh pho hai phong",
    "tp hai phong",
    "bac ninh",
    "hung yen",
    "hai duong",
    "vinh phuc",
    "ha nam",
    "nam dinh",
    "thai binh",
    "thua thien hue",
    "hue",
    "thanh pho hue",
}


def normalize_province(province: str) -> str:
    replaced = province.replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFKD", replaced).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9\s]", " ", normalized).strip().lower()
    return re.sub(r"\s+", " ", cleaned)


def calculate_shipping_quote(province: str, item_count: int, subtotal: int) -> tuple[str, int, bool, str, int]:
    norm = normalize_province(province)
    extra_items = max(0, item_count - 3)

    if norm in ZONE_1_PROVINCES:
        zone = "ZONE_1_INNER"
        base_fee = 18000 + extra_items * 2000
        estimated_days = "1 - 2 ngày"
        max_days = 2
    elif norm in ZONE_2_PROVINCES:
        zone = "ZONE_2_NEAR"
        base_fee = 28000 + extra_items * 3000
        estimated_days = "2 - 3 ngày"
        max_days = 3
    else:
        zone = "ZONE_3_FAR"
        base_fee = 35000 + extra_items * 4000
        estimated_days = "3 - 5 ngày"
        max_days = 5

    is_free = subtotal >= FREE_SHIPPING_THRESHOLD
    final_fee = 0 if is_free else base_fee
    return zone, final_fee, is_free, estimated_days, max_days

"""Shipping fee (BR-SHP-01, BR-VOU-05) on the 34 provincial-level units valid from 01/07/2025 (shared config E-23).

Fees and zones are the approved table of DESIGN_DECISIONS.md §6 (zone 1: 18.000 + 2.000/book from the 4th; zone 2:
28.000 + 3.000; zone 3: 35.000 + 4.000; free when goods after discount >= 300.000). The zone-2 list of that table
named pre-2025 provinces; it is carried over to the unit each of them belongs to now (Resolution 202/2025/QH15):
Bình Dương -> TP. Hồ Chí Minh (zone 1); Long An -> Tây Ninh; Tiền Giang -> Đồng Tháp; Bến Tre -> Vĩnh Long;
Hải Dương -> TP. Hải Phòng; Vĩnh Phúc -> Phú Thọ; Hà Nam, Nam Định -> Ninh Bình; Thái Bình -> Hưng Yên;
Thừa Thiên Huế -> TP. Huế; Bà Rịa - Vũng Tàu -> TP. Hồ Chí Minh. All other units are zone 3.
A name that is not one of the 34 units is NOT guessed: the quote is refused (PROVINCE_UNKNOWN).
"""
from bookstore_shared.provinces import ALL, canonical

FREE_SHIPPING_THRESHOLD = 300_000
ZONES = {
    "ZONE_1_INNER": {"base": 18_000, "extra": 2_000, "eta": (1, 2)},
    "ZONE_2_NEAR": {"base": 28_000, "extra": 3_000, "eta": (2, 3)},
    "ZONE_3_FAR": {"base": 35_000, "extra": 4_000, "eta": (3, 5)},
}
ZONE_1 = {"Thành phố Hồ Chí Minh", "Thành phố Hà Nội"}
ZONE_2 = {"Thành phố Hải Phòng", "Thành phố Đà Nẵng", "Thành phố Cần Thơ", "Thành phố Huế", "Bắc Ninh", "Hưng Yên", "Đồng Nai",
          "Tây Ninh", "Vĩnh Long", "Đồng Tháp", "Phú Thọ", "Ninh Bình"}
assert ZONE_1 <= set(ALL) and ZONE_2 <= set(ALL)


def zone_of(province: str) -> str | None:
    name = canonical(province)
    if name is None:
        return None
    return "ZONE_1_INNER" if name in ZONE_1 else "ZONE_2_NEAR" if name in ZONE_2 else "ZONE_3_FAR"


def quote(province: str, item_count: int, subtotal_after_discount: int) -> dict | None:
    zone = zone_of(province)
    if zone is None:
        return None
    z = ZONES[zone]
    free = subtotal_after_discount >= FREE_SHIPPING_THRESHOLD
    fee = 0 if free else z["base"] + max(0, item_count - 3) * z["extra"]
    return {"zone": zone, "fee": fee, "free_shipping": free, "eta_days": {"min": z["eta"][0], "max": z["eta"][1]},
            "province": canonical(province)}


def calculate_shipping_quote(province: str, item_count: int, subtotal: int) -> tuple[str, int, bool, str, int]:
    """Baseline signature kept for the baseline shipment code (unused by the target flow); unknown names -> zone 3."""
    q = quote(province, item_count, subtotal) or {"zone": "ZONE_3_FAR", "fee": 0 if subtotal >= FREE_SHIPPING_THRESHOLD else
                                                   ZONES["ZONE_3_FAR"]["base"] + max(0, item_count - 3) * ZONES["ZONE_3_FAR"]["extra"],
                                                   "free_shipping": subtotal >= FREE_SHIPPING_THRESHOLD, "eta_days": {"min": 3, "max": 5}}
    return q["zone"], q["fee"], q["free_shipping"], f"{q['eta_days']['min']} - {q['eta_days']['max']} ngày", q["eta_days"]["max"]

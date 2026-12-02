"""Two-level address labels shared with the browser. Fee zones use provinces.py."""

import json
from pathlib import Path
from unicodedata import normalize

from .provinces import canonical


def _ward_key(name: str) -> str:
    return normalize("NFC", " ".join(name.split())).casefold()


_units = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))["provinces"]
_by_province = {
    canonical(unit["name"]): (unit["name"], {_ward_key(name): name for _, name in unit["wards"]})
    for unit in _units
}


def canonical_pair(province: str, ward: str) -> tuple[str, str] | None:
    unit = _by_province.get(canonical(province))
    if unit is None:
        return None
    label = unit[1].get(_ward_key(ward))
    return (unit[0], label) if label is not None else None

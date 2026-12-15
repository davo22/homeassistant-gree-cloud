"""Read-only diagnostics for model 9300 units that push calendar arrays."""

from __future__ import annotations

from calendar import monthrange
from collections.abc import Mapping
from datetime import datetime, timezone
import math
import re
from typing import TypedDict

from .heatpump import ENERGY_MONTH_KEYS


class VersatiReport(TypedDict):
    """One MQTT message and the last observed changes during this session."""

    received: str
    fields: dict[str, int | float | str | list[int]]
    changed: dict[str, str]


# Only protocol fields observed on the calendar variant. Never forward a raw
# message, arbitrary strings or identifiers to the Home Assistant state machine.
_NUMERIC = frozenset(
    """
FastHtWter ColHtWter HetHtWter TemUn SvSt Quiet Emegcy LefHom Mod SwDisFct Pow ZonePow1
ZonePow2 CoWatOutTemSet HeWatOutTemSet CoHomTemSet HeHomTemSet WatBoxTemSet Reset AllErr
TemRec TemRecB EVU WDTemSet ZoneCtr TemRecZ ZCOutCoolTem TemRecC AllInWatTemHi AllInWatTemLo
AllOutWatTemHi AllOutWatTemLo HepOutWatTemHi HepOutWatTemLo WatBoxTemHi WatBoxTemLo
RmoHomTemHi RmoHomTemLo WatBoxElcHeRunSta SyAnFroRunSta ElcHe1RunSta ElcHe2RunSta
AnFrzzRunSta VersatiSeries WatBoxExt BordTest RomHomTemExt FocModSwh ColColetSwh
EndTemCotSwh HanFroSwh WatSyExhSwh
""".split()
)
_PRIVATE = {"header", "hid", "name", "mac", "host", "InHid", "time", "bc"}
_METADATA = {
    "ver": r"V[0-9.]{1,10}[A-Z]?",
    "mid": r"9300",
    "vender": r"[0-9]{1,4}",
    "ModelType": r"[A-Fa-f0-9]{8}",
}
# The arrays carry no year. February may have a spare -1 leap-day slot.
_LENGTHS = {key: monthrange(2000, i)[1] for i, key in enumerate(ENERGY_MONTH_KEYS, 1)}
_LENGTHS["EleLastYear"] = 12


def _valid_array(key: str, values: object) -> bool:
    if not isinstance(values, list):
        return False
    if len(values) != _LENGTHS[key] and not (key == "EleFeb" and len(values) == 28):
        return False
    return all(
        type(n) is int and (0 <= n <= 10000 or (key == "EleFeb" and i == 28 and n == -1))
        for i, n in enumerate(values)
    )


def update_report(
    previous: VersatiReport | None, data: Mapping[str, object]
) -> VersatiReport | None:
    """Keep the original receipt time on deltas and malformed calendar pushes."""
    series = data.get("VersatiSeries")
    if type(series) is not int or series != 1 or not any(k in data for k in ENERGY_MONTH_KEYS):
        return previous

    fields: dict[str, int | float | str | list[int]] = {}
    for key, value in data.items():
        if key in _NUMERIC:
            if type(value) is int and value.bit_length() <= 32:
                fields[key] = value
            elif type(value) is float and math.isfinite(value):
                fields[key] = value
        elif key in _LENGTHS and isinstance(value, list) and _valid_array(key, value):
            fields[key] = value.copy()
        elif key in _METADATA and isinstance(value, str) and re.fullmatch(_METADATA[key], value):
            fields[key] = value
        elif key in _PRIVATE:
            fields[key] = "" if value == "" else "[redacted]"
        elif "\ufffd" in key or key == "[unreadable]":
            # One observed key contains a Unicode replacement character.
            fields["[unreadable]"] = "9300" if value == "9300" else "[redacted]"

    if not any(k in fields for k in ENERGY_MONTH_KEYS):
        return previous

    received = datetime.now(timezone.utc).isoformat(timespec="seconds")
    changed = {}
    if previous is not None:
        for key in fields.keys() & previous["fields"].keys():
            if fields[key] != previous["fields"][key]:
                changed[key] = received
            elif key in previous["changed"]:
                changed[key] = previous["changed"][key]
    return {"received": received, "fields": fields, "changed": changed}

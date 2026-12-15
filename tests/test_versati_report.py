"""Privacy and message boundaries of the Versati IV calendar report."""

from __future__ import annotations

import pytest

from custom_components.gree_cloud.versati_report import update_report

# Calendar layout from a Versati IV 9300, V3.5.M. The February array
# includes an unused leap-day slot. December values already appear in #105.
CALENDAR = {"VersatiSeries": 1, "EleDec": [343, 227] + [0] * 29}


@pytest.mark.parametrize("unreadable", ["\ufffd", "[unreadable]"])
def test_calendar_preserves_protocol_values_and_masks_identifiers(unreadable: str) -> None:
    private = dict.fromkeys(("host", "hid", "InHid", "name", "mac", "bc", "header", "time"), "private")
    february = [0] * 28 + [-1]
    incoming = {
        **CALENDAR, **private, "EleFeb": february, "EleLastYear": [0] * 12,
        "AllInWatTemHi": 126, "AllInWatTemLo": 2, "ver": "V3.5.M",
        "ModelType": "90000000", "mid": "9300", "vender": "1", unreadable: "9300",
        "unknown": "private",
    }
    report = update_report(None, incoming)
    assert report is not None
    february[0] = 343
    assert report["fields"] == {
        **CALENDAR, **dict.fromkeys(private, "[redacted]"),
        "EleFeb": [0] * 28 + [-1], "EleLastYear": [0] * 12,
        "AllInWatTemHi": 126, "AllInWatTemLo": 2, "ver": "V3.5.M",
        "ModelType": "90000000", "mid": "9300", "vender": "1", "[unreadable]": "9300",
    }
    assert "private" not in str(report)


@pytest.mark.parametrize("invalid", [
    {"VersatiSeries": 7}, {"VersatiSeries": True}, {"EleDec": [0] * 30},
    {"EleDec": [-1] * 31}, {"EleDec": [False] * 31}, {"EleDec": [10001] * 31},
    {"EleDec": ["private"] * 31}, {"EleDec": None},
])
def test_bad_calendar_cannot_refresh_an_older_report(invalid: dict) -> None:
    previous = update_report(None, CALENDAR)
    assert previous is not None
    assert update_report(previous, {**CALENDAR, **invalid}) is previous


def test_reject_unsafe_metadata_and_non_numeric_readings() -> None:
    report = update_report(None, {
        **CALENDAR, "Pow": True, "Quiet": "private", "Mod": float("nan"),
        "SvSt": float("inf"), "ver": "V3.5.M private", "mid": "private",
        "ModelType": ["private"], "vender": "private", "EleLastYear": [0] * 13,
        "EleFeb": [-1] + [0] * 28, "WatBoxTemSet": 10**400,
    })
    assert report is not None
    assert report["fields"] == CALENDAR


def test_change_times_survive_equal_values_but_not_missing_fields() -> None:
    first = update_report(None, {**CALENDAR, "Quiet": 0})
    second = update_report(first, {**CALENDAR, "Quiet": 1})
    third = update_report(second, {**CALENDAR, "Quiet": 1})
    assert second["changed"] == third["changed"] == {"Quiet": second["received"]}
    assert update_report(third, CALENDAR)["changed"] == {}

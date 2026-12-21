"""Reference values used to standardise silver (from the 56 months downloaded 2026-12-21)."""

from __future__ import annotations

import re

CATEGORIES: tuple[str, ...] = (
    "BYO Permit",
    "Full Club Licence",
    "General Licence",
    "Late night (general) Licence",
    "Late night (on-premises) Licence",
    "Late night (packaged liquor) Licence",
    "Limited Licence",
    "On-Premises Licence",
    "Packaged Liquor Licence",
    "Pre-retail Licence",
    "Producer's Licence",
    "Remote Seller's Licence",
    "Restaurant and cafe Licence",
    "Restricted Club Licence",
)

# The publisher renamed councils mid-series; map old -> current so a rename is not a "change".
COUNCIL_RENAMES: dict[str, str] = {"MORELAND CITY COUNCIL": "MERRI-BEK CITY COUNCIL"}

SUBURB_PLACEHOLDERS: frozenset[str] = frozenset({"[NOT APPLICABLE] -"})

# `After 11 pm` source code -> trades after 11 pm.
# 0 ordinary hours, 88 pre-retail, 99 not applicable.
AFTER_11PM_CODES: dict[str, bool] = {
    "0": False,
    "88": False,
    "99": False,
    "1": True,
    "2": True,
    "3": True,
    "4": True,
    "5": True,
    "6": True,
    "7": True,
    "8": True,
    "24": True,
}
# `Trading Hours` text that means trading past 11 pm. Checked against months that still carry the
# source code: tests/test_real_data.py asserts the text rule reproduces the code-based flag.
LATE_TRADING_HOURS: frozenset[str] = frozenset(
    {
        "trading to 12 midnight",
        "trading to 1am",
        "trading to 2am",
        "trading to 3am",
        "trading to 4am",
        "trading to 5am",
        "trading to 6am",
        "trading to 7am",
        "trading 24 hours",
    }
)

_WS = re.compile(r"\s+")


def key(text: str) -> str:
    """Case-, whitespace- and apostrophe-insensitive comparison key."""
    return _WS.sub(" ", text.replace("\u2019", "'").strip()).casefold()


_CATEGORY_BY_KEY = {key(c): c for c in CATEGORIES}


def canonical_category(raw: str | None) -> str | None:
    if raw is None:
        return None
    return _CATEGORY_BY_KEY.get(key(raw))

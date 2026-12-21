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


# ---- normalisation for change detection (gold) -------------------------------------------------
_ADDRESS_ABBREV = {
    "st": "street",
    "sts": "streets",
    "rd": "road",
    "ave": "avenue",
    "av": "avenue",
    "pl": "place",
    "dr": "drive",
    "ct": "court",
    "hwy": "highway",
    "cres": "crescent",
    "pde": "parade",
    "bvd": "boulevard",
    "blvd": "boulevard",
    "ln": "lane",
    "tce": "terrace",
    "cct": "circuit",
    "esp": "esplanade",
    "cnr": "corner",
    "sq": "square",
    "gr": "grove",
    "cl": "close",
    "pwy": "parkway",
    "rdge": "ridge",
    "hts": "heights",
}
_ABBREV_RE = re.compile(r"\b(" + "|".join(_ADDRESS_ABBREV) + r")\b")
_PUNCT = re.compile(r"[.,'\u2019\"`]")
_DASH = re.compile(r"\s*-\s*")


def norm_text(text: str | None) -> str | None:
    """Casefold, drop . , ' quotes, tidy dashes and whitespace (PTY. LTD. == PTY LTD)."""
    if text is None:
        return None
    t = _PUNCT.sub("", text.casefold())
    return _WS.sub(" ", _DASH.sub("-", t)).strip()


def norm_address(text: str | None) -> str | None:
    """norm_text plus street-type abbreviations expanded (187 NELSON PL == 187 NELSON PLACE)."""
    t = norm_text(text)
    return None if t is None else _ABBREV_RE.sub(lambda m: _ADDRESS_ABBREV[m.group(1)], t)


_REG_ID = re.compile(r"\(a\d{6,}[a-z]?\)")
_LEGAL_WORDS = {"limited": "ltd", "proprietary": "pty", "incorporated": "inc"}
_LEGAL_WORDS_RE = re.compile(r"\b(" + "|".join(_LEGAL_WORDS) + r")\b")
_LEGAL_TAIL = re.compile(r"(?:\s+(?:pty ltd|pty|ltd|inc))+$")


def norm_licensee(text: str | None) -> str | None:
    """Licensee identity for change detection: norm_text minus registration ids and legal suffix.

    ALDI FOODS PTY LTD == ALDI FOODS PTY LIMITED; KILMORE CRICKET CLUB == KILMORE CRICKET CLUB INC.
    """
    t = norm_text(text)
    if t is None:
        return None
    t = _REG_ID.sub("", t)
    t = _LEGAL_WORDS_RE.sub(lambda m: _LEGAL_WORDS[m.group(1)], t)
    return _LEGAL_TAIL.sub("", _WS.sub(" ", t).strip()).strip() or t


_HOURS_CLASS = {
    "ordinary trading hours": "ordinary",
    "ordinary": "ordinary",
    "trade to midnight": "to_midnight",
    "trading to 12 midnight": "to_midnight",
    "trading to 1am": "to_1am",
    "trading to 2am": "to_2am",
    "trading to 3am": "to_3am",
    "trading to 4am": "to_4am",
    "trading to 5am": "to_5am",
    "trading to 6am": "to_6am",
    "trading to 7am": "to_7am",
    "trading 24 hours": "24_hours",
    "non-ordinary": "non_ordinary",
    "non-standard trading hours": "non_ordinary",
}


def hours_class(text: str | None) -> str | None:
    """Canonical trading-hours class: the publisher renamed the same hours several times."""
    if text is None:
        return None
    k = key(text)
    if k in _HOURS_CLASS:
        return _HOURS_CLASS[k]
    # hours text equal to a licence category means "no trading hours recorded" (BYO, Limited, ...);
    # the publisher later filled such placeholders with "Ordinary", which is not a real change.
    return "ordinary" if k in _CATEGORY_BY_KEY else "other:" + k

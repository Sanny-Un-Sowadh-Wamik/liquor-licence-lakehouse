"""Schema-mapping layer: the publisher's column names drifted across 4 layouts (2022-2026)."""

from __future__ import annotations

import re

CANONICAL: tuple[str, ...] = (
    "licence_num",
    "licensee",
    "trading_as",
    "category",
    "trading_hours",
    "after_11pm",
    "max_capacity",
    "address",
    "suburb",
    "postcode",
    "latitude",
    "longitude",
    "postal_address",
    "postal_suburb",
    "postal_postcode",
    "council",
    "region",
    "metro_regional",
    "gaming",
)

# normalised header (lower-case, alphanumerics only) -> canonical column
ALIASES: dict[str, str] = {
    "licencenum": "licence_num",
    "licencenumber": "licence_num",
    "licensee": "licensee",
    "licenseename": "licensee",
    "tradingas": "trading_as",
    "category": "category",
    "licencecategory": "category",
    "tradinghours": "trading_hours",
    "after11pm": "after_11pm",
    "hoursafter11pm": "after_11pm",
    "maximumcapacity": "max_capacity",
    "maximumcapacitynumber": "max_capacity",
    "patroncapacityifapplicable": "max_capacity",
    "address": "address",
    "streetaddress": "address",
    "premisesaddressline1": "address",
    "suburb": "suburb",
    "premisessuburb": "suburb",
    "postcode": "postcode",
    "premisespostcode": "postcode",
    "latitude": "latitude",
    "premiseslatitude": "latitude",
    "longitude": "longitude",
    "premiseslongitude": "longitude",
    "postaladdress": "postal_address",
    "postaladdressline1": "postal_address",
    "postalsuburb": "postal_suburb",
    "postalpostcode": "postal_postcode",
    "council": "council",
    "councilname": "council",
    "region": "region",
    "metroregional": "metro_regional",
    "regiontype": "metro_regional",
    "gaming": "gaming",
    "egmvenue": "gaming",
}

# Rows are only usable if the source has these (others become null columns in silver).
REQUIRED: frozenset[str] = frozenset({"licence_num", "category", "suburb"})


def norm_header(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def map_columns(raw_columns: list[str]) -> tuple[dict[str, str], list[str], list[str]]:
    """Return (raw->canonical, unmapped raw columns, canonical columns absent from the source).

    Raises ValueError if two raw columns map to the same canonical name or a required
    column is missing, so schema drift fails loudly instead of silently nulling data.
    """
    mapping: dict[str, str] = {}
    unmapped: list[str] = []
    seen: dict[str, str] = {}
    for raw in raw_columns:
        canon = ALIASES.get(norm_header(raw))
        if canon is None:
            unmapped.append(raw)
            continue
        if canon in seen:
            raise ValueError(f"columns {seen[canon]!r} and {raw!r} both map to {canon!r}")
        seen[canon] = raw
        mapping[raw] = canon
    missing = [c for c in CANONICAL if c not in seen]
    missing_required = REQUIRED.intersection(missing)
    if missing_required:
        raise ValueError(f"required columns missing from source: {sorted(missing_required)}")
    return mapping, unmapped, missing

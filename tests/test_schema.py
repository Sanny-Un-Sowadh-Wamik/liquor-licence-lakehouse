import pytest

from liquor_lakehouse.schema import CANONICAL, map_columns
from tests.conftest import LAYOUT_2026, LAYOUT_OLD


def test_old_layout_maps_all_columns():
    mapping, unmapped, absent = map_columns([c for c in LAYOUT_OLD if c])
    assert set(mapping.values()) == set(CANONICAL)
    assert unmapped == [] and absent == []


def test_2026_layout_reports_missing_columns_not_failure():
    mapping, _, absent = map_columns([c for c in LAYOUT_2026 if c])
    assert mapping["Patron Capacity (if applicable)"] == "max_capacity"
    assert set(absent) == {"after_11pm", "gaming"}


def test_missing_required_column_fails_loudly():
    with pytest.raises(ValueError, match="required columns missing"):
        map_columns(["Licensee", "Suburb"])


def test_two_columns_to_same_canonical_fails():
    with pytest.raises(ValueError, match="both map to"):
        map_columns(["Licence Num", "Licence Number", "Category", "Suburb"])

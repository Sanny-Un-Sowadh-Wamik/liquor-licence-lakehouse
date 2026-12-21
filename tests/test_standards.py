import pandas as pd

from liquor_lakehouse.silver import build_silver
from liquor_lakehouse.standards import canonical_category
from tests.conftest import LAYOUT_2026, LAYOUT_OLD, old_row


def test_category_case_whitespace_and_apostrophe_drift():
    assert canonical_category("On-premises  Licence ") == "On-Premises Licence"
    assert canonical_category("Producer\u2019s Licence") == "Producer's Licence"
    assert canonical_category("Nope") is None


def _bronze(layout: list[str | None], rows: list[list[str | None]]) -> pd.DataFrame:
    cols = [c for c in layout if c]
    df = pd.DataFrame(
        [[v for v, h in zip(r, layout, strict=True) if h] for r in rows],
        columns=cols,
        dtype="string",
    )
    df["_snapshot_month"], df["_source_file"], df["_file_sha256"] = "2022-01", "x", "y"
    return df


def test_unknown_category_kept_and_flagged_not_dropped():
    silver, quar, _ = build_silver(_bronze(LAYOUT_OLD, [old_row("1", Category="Mystery Licence")]))
    assert len(quar) == 0 and silver["category"].iloc[0] == "Mystery Licence"
    assert "category_unknown" in silver["dq_flags"].iloc[0]


def test_suburb_placeholder_nulled_and_council_rename_mapped():
    rows = [
        old_row("1", Suburb="[Not applicable] -", Council="Moreland City Council"),
        old_row("2", Council="MERRI-BEK CITY COUNCIL"),
    ]
    silver, _, _ = build_silver(_bronze(LAYOUT_OLD, rows))
    assert (
        pd.isna(silver["suburb"].iloc[0]) and "suburb_not_applicable" in silver["dq_flags"].iloc[0]
    )
    assert set(silver["council"]) == {"MERRI-BEK CITY COUNCIL"}
    assert silver["council_raw"].iloc[0] == "Moreland City Council"


def test_late_night_flag_from_code_and_from_hours_text():
    rows = [
        old_row("1", **{"After 11 pm": "2"}),
        old_row("2", **{"After 11 pm": "99"}),
        old_row("3", **{"After 11 pm": "24"}),
        old_row("4", **{"After 11 pm": "0"}),
    ]
    s, _, _ = build_silver(_bronze(LAYOUT_OLD, rows))
    assert s["trades_after_11pm"].tolist() == [True, False, True, False]
    assert set(s["after_11pm_source"]) == {"source_code"}

    def row26(num: str, hours: str) -> list[str | None]:
        return [
            num,
            "X",
            "Y",
            "General Licence",
            hours,
            "",
            "1 A St",
            None,
            None,
            "BRUNSWICK",
            "3056",
            "MERRI-BEK CITY COUNCIL",
            "Metro North",
            None,
            None,
            "Metro",
            "-37.7",
            "144.9",
            "PO BOX",
            "BRUNSWICK",
            "3056",
        ]

    s26, _, _ = build_silver(
        _bronze(
            LAYOUT_2026,
            [
                row26("1", "Trading to 1am"),
                row26("2", "Ordinary"),
                row26("3", "Trading 24 hours"),
                row26("4", "Trade to midnight"),
            ],
        )
    )
    assert s26["trades_after_11pm"].tolist() == [True, False, True, False]
    assert set(s26["after_11pm_source"]) == {"derived_from_trading_hours"}


def test_licensee_identity_ignores_legal_form_ids_and_punctuation():
    from liquor_lakehouse.standards import norm_licensee

    same = [
        ("ALDI FOODS PTY LTD", "ALDI FOODS PTY LIMITED"),
        ("KILMORE CRICKET CLUB", "KILMORE CRICKET CLUB INC."),
        (
            "IMPERIAL FOOTBALL AND NETBALL CLUB INC. (A0008051E)",
            "IMPERIAL FOOTBALL AND NETBALL CLUB INC.",
        ),
        ("LIQUORLAND (AUSTRALIA) PTY. LTD.", "LIQUORLAND (AUSTRALIA) PTY LTD"),
    ]
    for a, b in same:
        assert norm_licensee(a) == norm_licensee(b), (a, b)
    assert norm_licensee("ACME PTY LTD") != norm_licensee("ACORN PTY LTD")
    assert norm_licensee(None) is None


def test_hours_placeholder_equals_ordinary_but_late_hours_do_not():
    from liquor_lakehouse.standards import hours_class

    assert (
        hours_class("Remote Seller's Licence")
        == hours_class("Ordinary trading hours")
        == "ordinary"
    )
    assert hours_class("Trading to 1am") != hours_class("Ordinary")

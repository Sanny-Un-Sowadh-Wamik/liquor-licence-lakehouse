"""SCD2 / event logic on synthetic snapshots: new, closed, changed, reopened, gaps, cosmetics."""

from __future__ import annotations

import pandas as pd
import pytest

from liquor_lakehouse.gold import INPUT_COLUMNS, build_tables


def snap(rows: list[tuple[str, str, dict]]) -> pd.DataFrame:
    """rows: (licence_num, 'YYYY-MM', overrides) -> silver-shaped DataFrame."""
    base = {
        "licensee": "ACME PTY LTD",
        "trading_as": "ACME BAR",
        "category": "General Licence",
        "trading_hours": "Ordinary trading hours",
        "after_11pm": "0",
        "trades_after_11pm": False,
        "max_capacity": 100,
        "address": "1 HIGH STREET",
        "suburb": "BRUNSWICK",
        "postcode": "3056",
        "latitude": -37.77,
        "longitude": 144.96,
        "council": "MERRI-BEK CITY COUNCIL",
        "region": "Metro North",
        "metro_regional": "Metro",
        "gaming": False,
    }
    data = [{**base, "licence_num": n, "snapshot_month": m, **o} for n, m, o in rows]
    df = pd.DataFrame(data, columns=list(INPUT_COLUMNS))
    df["max_capacity"] = df["max_capacity"].astype("Int64")
    df["trades_after_11pm"] = df["trades_after_11pm"].astype("boolean")
    df["gaming"] = df["gaming"].astype("boolean")
    return df


def run(rows):
    t = build_tables(snap(rows))
    ev = t["fact_licence_event"]
    ev = ev.assign(m=ev["event_month"].dt.strftime("%Y-%m"))
    return t, ev


def events(ev: pd.DataFrame, lic: str) -> list[tuple[str, str]]:
    e = ev[ev["licence_num"] == lic].sort_values(["m", "event_type"])
    return list(zip(e["event_type"], e["m"], strict=True))


MONTHS = ["2022-01", "2022-02", "2022-03", "2022-04"]


def test_new_licence_after_first_month_is_a_real_opening():
    # B appears in March; A anchors the first month so 2022-01 is the first observed month
    t, ev = run([("A", m, {}) for m in MONTHS] + [("B", "2022-03", {}), ("B", "2022-04", {})])
    assert events(ev, "B") == [("opened", "2022-03")]
    b = ev[ev["licence_num"] == "B"].iloc[0]
    assert not b["left_censored"] and not b["is_reopen"]
    d = t["dim_licence"]
    assert len(d[d["licence_num"] == "B"]) == 1 and d[d["licence_num"] == "B"]["is_current"].all()


def test_first_month_cohort_is_flagged_left_censored():
    _, ev = run([("A", m, {}) for m in MONTHS])
    a = ev[ev["licence_num"] == "A"].iloc[0]
    assert a["event_type"] == "opened" and bool(a["left_censored"])


def test_closed_licence_gets_valid_to_and_event_in_first_absent_month():
    t, ev = run([("A", m, {}) for m in MONTHS] + [("B", m, {}) for m in MONTHS[:3]])
    assert events(ev, "B") == [("opened", "2022-01"), ("closed", "2022-04")]
    d = t["dim_licence"].query("licence_num == 'B'").iloc[0]
    assert not d["is_current"] and d["valid_to"] == pd.Timestamp("2022-03-01")
    assert d["last_seen_month"] == pd.Timestamp("2022-03-01")


def test_licensee_change_splits_version_with_adjacent_intervals_and_event():
    rows = [("A", m, {}) for m in MONTHS]
    rows += [
        ("B", m, {"licensee": "OLD OWNER PTY LTD" if m < "2022-03" else "NEW OWNER PTY LTD"})
        for m in MONTHS
    ]
    t, ev = run(rows)
    d = t["dim_licence"].query("licence_num == 'B'").sort_values("version_no")
    assert len(d) == 2
    assert d.iloc[0]["valid_to"] == pd.Timestamp("2022-02-01")
    assert d.iloc[1]["valid_from"] == pd.Timestamp("2022-03-01") and d.iloc[1]["is_current"]
    assert pd.isna(d.iloc[1]["valid_to"])
    assert ("changed_licensee", "2022-03") in events(ev, "B")
    row = ev[(ev["licence_num"] == "B") & (ev["event_type"] == "changed_licensee")].iloc[0]
    assert (row["old_value"], row["new_value"]) == ("OLD OWNER PTY LTD", "NEW OWNER PTY LTD")


@pytest.mark.parametrize(
    ("field", "old", "new", "event"),
    [
        ("category", "General Licence", "Late night (general) Licence", "changed_category"),
        ("max_capacity", 100, 250, "changed_capacity"),
        ("trading_hours", "Ordinary trading hours", "Trading to 1am", "changed_hours"),
    ],
)
def test_each_tracked_field_emits_its_own_event(field, old, new, event):
    rows = [("A", m, {}) for m in MONTHS]
    rows += [("B", m, {field: old if m < "2022-03" else new}) for m in MONTHS]
    _, ev = run(rows)
    assert (event, "2022-03") in events(ev, "B")


def test_cosmetic_edits_do_not_create_versions():
    rows = [("A", m, {}) for m in MONTHS]
    rows += [
        (
            "B",
            "2022-01",
            {
                "licensee": "C.E. & J. GENT PTY. LTD.",
                "address": "187 NELSON PL",
                "trading_hours": "Ordinary trading hours",
            },
        ),
        (
            "B",
            "2022-02",
            {
                "licensee": "CE & J GENT PTY LTD",
                "address": "187 NELSON PLACE",
                "trading_hours": "Ordinary",
            },
        ),
        (
            "B",
            "2022-03",
            {
                "licensee": "CE & J GENT PTY LTD",
                "address": "187 NELSON PLACE",
                "trading_hours": "Ordinary",
                "latitude": -37.7701,
                "region": "NORTH WEST",
                "council": "MORELAND",
            },
        ),
    ]
    rows.append(
        (
            "B",
            "2022-04",
            {
                "licensee": "CE & J GENT PTY LTD",
                "address": "187 NELSON PLACE",
                "trading_hours": "Ordinary",
            },
        )
    )
    t, ev = run(rows)
    assert len(t["dim_licence"].query("licence_num == 'B'")) == 1
    assert events(ev, "B") == [("opened", "2022-01")]
    assert int(t["_change_audit"]["raw_changes"].iloc[0]) > int(
        t["_change_audit"]["normalised_changes"].iloc[0]
    )


def test_layout_switch_without_gaming_or_code_creates_no_version():
    rows = [("A", m, {}) for m in MONTHS]
    rows += [
        ("B", m, {"gaming": None, "after_11pm": None} if m >= "2022-03" else {}) for m in MONTHS
    ]
    t, _ = run(rows)
    b = t["dim_licence"].query("licence_num == 'B'")
    assert len(b) == 1 and not bool(b.iloc[0]["gaming"])


def test_reopened_licence_has_two_spells_closed_and_reopen_events():
    rows = [("A", m, {}) for m in MONTHS + ["2022-05"]]
    rows += [("B", "2022-01", {}), ("B", "2022-04", {}), ("B", "2022-05", {})]
    t, ev = run(rows)
    assert events(ev, "B") == [("opened", "2022-01"), ("closed", "2022-02"), ("opened", "2022-04")]
    reopen = ev[(ev["licence_num"] == "B") & (ev["event_type"] == "opened")].sort_values("m")
    assert reopen["is_reopen"].tolist() == [False, True]
    assert t["dim_licence"].query("licence_num == 'B'")["spell_no"].tolist() == [1, 2]


def test_unobserved_month_is_no_closure_but_marks_events_uncertain():
    # 2022-03 has no snapshot at all. A is always present; B vanishes; C appears in 2022-04.
    obs = ["2022-01", "2022-02", "2022-04", "2022-05"]
    rows = [("A", m, {}) for m in obs]
    rows += [("B", "2022-01", {}), ("B", "2022-02", {})]
    rows += [("C", "2022-04", {}), ("C", "2022-05", {})]
    rows += [("D", m, {}) for m in obs]  # continuous across the unobserved month
    t, ev = run(rows)
    assert len(t["dim_licence"].query("licence_num == 'D'")) == 1
    assert events(ev, "D") == [("opened", "2022-01")]
    closed = ev[(ev["licence_num"] == "B") & (ev["event_type"] == "closed")].iloc[0]
    assert closed["m"] == "2022-04" and bool(closed["month_uncertain"])
    opened = ev[(ev["licence_num"] == "C") & (ev["event_type"] == "opened")].iloc[0]
    assert opened["m"] == "2022-04" and bool(opened["month_uncertain"])
    dd = t["dim_date"]
    gap = dd.loc[dd["snapshot_month"] == pd.Timestamp("2022-03-01"), "is_snapshot_available"]
    assert not bool(gap.iloc[0])


def test_invariants_every_snapshot_row_joins_one_version_and_versions_do_not_overlap():
    rows = [("A", m, {"max_capacity": 100 + i}) for i, m in enumerate(MONTHS)]
    rows += [("B", m, {}) for m in ["2022-01", "2022-03", "2022-04"]]
    t, _ = run(rows)
    f, d = t["fact_licence_snapshot"], t["dim_licence"]
    assert len(f) == len(rows) and f["licence_key"].notna().all()
    assert f.groupby(["licence_num", "snapshot_month"]).size().max() == 1
    for _, g in d.groupby("licence_num"):
        g = g.sort_values("valid_from")
        ends = g["last_seen_month"].tolist()
        starts = g["valid_from"].tolist()
        assert all(s > e for s, e in zip(starts[1:], ends[:-1], strict=True))


def test_build_is_deterministic():
    rows = [("A", m, {}) for m in MONTHS] + [
        ("B", "2022-02", {}),
        ("B", "2022-03", {"max_capacity": 5}),
    ]
    a, _ = run(rows)
    b, _ = run(rows)
    for name in ("dim_licence", "fact_licence_event", "fact_licence_snapshot"):
        pd.testing.assert_frame_equal(a[name], b[name])


def test_every_gold_column_is_documented_in_the_contract():
    from liquor_lakehouse.contract import DOCS

    t, _ = run([("A", m, {}) for m in MONTHS])
    for name, df in t.items():
        if name.startswith("_"):
            continue
        undocumented = set(df.columns) - set(DOCS[name][1])
        stale = set(DOCS[name][1]) - set(df.columns)
        assert not undocumented and not stale, (name, undocumented, stale)


def test_2022_11_limited_to_remote_seller_wave_is_flagged_not_dropped():
    months = ["2022-10", "2022-11", "2022-12"]
    rows = [("A", m, {}) for m in months]
    rows += [("L", "2022-10", {"category": "Limited Licence"})]
    rows += [("R", m, {"category": "Remote Seller's Licence"}) for m in months[1:]]
    _, ev = run(rows)
    wave = ev[ev["is_reissue_wave"]]
    assert sorted(zip(wave["licence_num"], wave["event_type"], strict=True)) == [
        ("L", "closed"),
        ("R", "opened"),
    ]


def test_transient_change_and_null_fill_flags():
    # B: licensee A -> B for one month -> back to A (transient); capacity None -> 80 (null fill)
    lic = {
        "2022-01": "ALPHA PTY LTD",
        "2022-02": "ALPHA PTY LTD",
        "2022-03": "BRAVO PTY LTD",
        "2022-04": "ALPHA PTY LTD",
    }
    rows = [("A", m, {}) for m in MONTHS]
    rows += [
        ("B", m, {"licensee": lic[m], "max_capacity": None if m < "2022-03" else 80})
        for m in MONTHS
    ]
    _, ev = run(rows)
    b = ev[ev["licence_num"] == "B"]
    lic_ev = b[b["event_type"] == "changed_licensee"]
    assert lic_ev["is_transient"].tolist() == [True, False]  # A->B reverts, B->A is the revert
    cap = b[b["event_type"] == "changed_capacity"].iloc[0]
    assert bool(cap["involves_null"]) and not bool(cap["is_transient"])

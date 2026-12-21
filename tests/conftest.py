from __future__ import annotations

from pathlib import Path

import openpyxl
import pytest

LAYOUT_OLD = [
    "Licence Num",
    "Licensee",
    "Trading As",
    "Category",
    "Trading Hours",
    "After 11 pm",
    "Maximum Capacity",
    "Address",
    "Suburb",
    "Postcode",
    "Latitude",
    "Longitude",
    None,
    None,
    "Postal Address",
    "Postal Suburb",
    "Postal Postcode",
    "Council",
    "Region",
    "Metro/Regional",
    "Gaming",
]
LAYOUT_2026 = [
    "Licence Number",
    "Licensee",
    "Trading As",
    "Licence Category",
    "Trading Hours",
    "Patron Capacity (if applicable)",
    "Street Address",
    None,
    None,
    "Suburb",
    "Postcode",
    "Council",
    "Region",
    None,
    None,
    "Metro/Regional",
    "Latitude",
    "Longitude",
    "Postal Address",
    "Postal Suburb",
    "Postal Postcode",
]


def old_row(num: str, **kw: str) -> list[str | None]:
    d = {
        "Licence Num": num,
        "Licensee": "A B",
        "Trading As": "Pub",
        "Category": "General Licence",
        "Trading Hours": "Trading to 1am",
        "After 11 pm": "2",
        "Maximum Capacity": "100",
        "Address": "1 High St",
        "Suburb": "BRUNSWICK",
        "Postcode": "3056",
        "Latitude": "-37.77",
        "Longitude": "144.96",
        "Postal Address": "PO BOX 1",
        "Postal Suburb": "BRUNSWICK",
        "Postal Postcode": "3056",
        "Council": "MERRI-BEK CITY COUNCIL",
        "Region": "Metro North West",
        "Metro/Regional": "Metro",
        "Gaming": "N",
    }
    d.update(kw)
    return [d.get(h) if h else None for h in LAYOUT_OLD]


def write_xlsx(
    path: Path, header: list[str | None], rows: list[list[str | None]], title: str, offset: int = 3
) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    for _ in range(offset - 2):
        ws.append([])
    ws.append([title])
    ws.append([])
    ws.append(header)
    for r in rows:
        ws.append(r)
    wb.save(path)
    return path


@pytest.fixture
def raw_old(tmp_path: Path) -> Path:
    rows = [old_row("31100099"), old_row("00012345"), old_row("31100120", Suburb="  Fitzroy  ")]
    return write_xlsx(
        tmp_path / "2022-01.xlsx",
        LAYOUT_OLD,
        rows,
        "Current Victorian Liquor Licences as of 31/01/2022",
    )

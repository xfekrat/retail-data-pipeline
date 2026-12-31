"""The whole chain on a tiny workbook, including every analysis query."""
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import openpyxl

from pipeline import load, mart, rates, transform


def test_workbook_to_analysis(conn, tmp_path):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Year"
    sheet.append(load.HEADER)
    sheet.append(["1", "85123A", "HEART", 2, datetime(2010, 1, 4, 9), 1.5, 13085, "UK"])
    sheet.append(["2", "85123A", "HEART", 1, datetime(2010, 2, 4, 9), 1.5, 13085, "UK"])
    sheet.append(["2", "DOT", "DOTCOM POSTAGE", 1, datetime(2010, 2, 4, 9), 9, 13085, "UK"])
    path = tmp_path / "book.xlsx"
    book.save(path)

    assert load.load(conn, load.read_rows(path), expected={"Year": (3, 4)}) == 3
    transform.transform(conn)
    rates.store(conn, [(date(2010, 1, 4), Decimal("1.6")), (date(2010, 2, 4), Decimal("1.5"))])
    # Rates further than 5 days back do not count, so give every sale day its own.
    mart.build(conn)

    results = {f.name: conn.execute(f.read_text()).fetchall()
               for f in sorted(Path("sql/analysis").glob("*.sql"))}
    assert len(results) == 3
    # Postage is not revenue from products.
    assert [r[:2] for r in results["01_monthly_revenue.sql"]] == [("2010-01", 3), ("2010-02", 2)]
    assert results["02_customer_segments.sql"][0][1] == 1
    assert results["03_cohort_retention.sql"][0][:3] == ("2010-01", 1, Decimal("100.0"))

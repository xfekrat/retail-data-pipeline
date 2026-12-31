"""Bad input must be quarantined, and the checks must be able to fail."""
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from pipeline import load, mart, rates, transform

RATES = [(date(2010, 12, 3), Decimal("1.5"))]


def row(number, invoice="1", code="85123A", quantity="2", price="1.5", customer="13085",
        when="2010-12-03 08:00:00"):
    return ("Year", number, invoice, code, "HEART", quantity, when, price, customer, "UK")


def stage(conn, *rows):
    load.load(conn, rows)
    return transform.transform(conn)


def build(conn, *rows):
    stage(conn, *rows)
    rates.store(conn, RATES)
    return mart.build(conn)


def test_missing_and_unparseable_values_are_rejected(conn):
    stage(conn, row(2, invoice=None), row(3, quantity=None), row(4, price=None),
          row(5, quantity="abc"), row(6, customer="x"), row(7, when="soon"))
    assert conn.execute("SELECT source_row, reason FROM staging.rejected ORDER BY 1").fetchall() == [
        (2, "missing_value"), (3, "missing_value"), (4, "missing_value"),
        (5, "unparseable_value"), (6, "unparseable_value"), (7, "unparseable_value")]


def test_test_records_are_rejected(conn):
    stage(conn, row(2, code="TEST001"))
    assert conn.execute("SELECT reason FROM staging.rejected").fetchall() == [("test_record",)]


def test_products_are_separated_from_charges(conn):
    codes = ["85123A", "DOT", "AMAZONFEE", "M", "GIFT_0001_20", "DCGS0058"]
    build(conn, *[row(n, code=code) for n, code in enumerate(codes, start=2)])
    assert dict(conn.execute("SELECT stock_code, line_type FROM mart.dim_product").fetchall()) == {
        "85123A": "product", "DCGS0058": "product", "DOT": "shipping",
        "AMAZONFEE": "fee", "M": "adjustment", "GIFT_0001_20": "gift_voucher"}


def test_empty_source_keeps_previous_data(conn):
    load.load(conn, [row(2)])
    with pytest.raises(RuntimeError):
        load.load(conn, [])
    assert conn.execute("SELECT count(*) FROM raw.online_retail").fetchone()[0] == 1


def test_control_totals_must_match_the_source(conn):
    load.load(conn, [row(2)], expected={"Year": (1, 2)})
    with pytest.raises(RuntimeError):
        load.load(conn, [row(2), row(3)], expected={"Year": (2, 5)})


def test_new_load_removes_stale_downstream_layers(conn):
    build(conn, row(2))
    load.load(conn, [row(3)])
    assert conn.execute("SELECT to_regclass('mart.fact_sales'), to_regclass('staging.sales')"
                        ).fetchone() == (None, None)


@pytest.mark.parametrize("damage", [
    "UPDATE staging.sales SET customer_id = 0",
    "UPDATE staging.sales SET invoiced_at = invoiced_at + interval '1 year'",
    "DELETE FROM staging.sales",
    "INSERT INTO staging.rejected VALUES ('Year', 2, 'bogus')",
    "WITH moved AS (DELETE FROM staging.sales RETURNING source_sheet, source_row) "
    "INSERT INTO staging.rejected SELECT *, 'overlap_between_sheets' FROM moved",
])
def test_staging_check_detects_damage(conn, damage):
    stage(conn, row(2))
    conn.execute(damage)
    assert transform.problems(conn)


@pytest.mark.parametrize("damage", [
    "UPDATE mart.fact_sales SET amount_usd = amount_usd * 2",
    "UPDATE mart.fact_sales SET customer_id = 0",
    "UPDATE mart.fact_sales SET quantity = 99",
])
def test_mart_check_detects_damage(conn, damage):
    build(conn, row(2), row(3, customer=None))
    conn.execute(damage)
    assert mart.problems(conn)


def test_impossible_dates_are_rejected_instead_of_stopping_the_run(conn):
    stage(conn, row(2), row(3, when="2010-13-03 08:00:00"), row(4, when="2011-02-30 08:00:00"),
          row(5, when="2010-12-03 25:00:00"))
    assert conn.execute("SELECT source_row, reason FROM staging.rejected ORDER BY 1").fetchall() == [
        (3, "unparseable_value"), (4, "unparseable_value"), (5, "unparseable_value")]

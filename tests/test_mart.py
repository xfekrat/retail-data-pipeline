from datetime import date
from decimal import Decimal

import pytest

from pipeline import load, mart, rates, transform

# Friday and the following Monday.
RATES = [(date(2010, 12, 3), Decimal("1.5")), (date(2010, 12, 6), Decimal("2"))]


def row(number, day="2010-12-03", code="85123a", description="HEART", customer="13085",
        country="United Kingdom", quantity="2", invoice="1"):
    return ("Year", number, invoice, code, description, quantity,
            f"{day} 08:00:00", "1.5", customer, country)


def build(conn, rows, fx=RATES):
    load.load(conn, rows)
    transform.transform(conn)
    rates.store(conn, fx)
    return mart.build(conn)


def query(conn, sql):
    return conn.execute(sql).fetchall()


def test_parse_rates():
    payload = {"rates": {"2009-12-02": {"USD": 1.6687}, "2009-12-01": {"USD": 1.6568}}}
    assert rates.parse(payload) == [(date(2009, 12, 1), Decimal("1.6568")),
                                    (date(2009, 12, 2), Decimal("1.6687"))]


def test_parse_rejects_sampled_series():
    payload = {"rates": {"2009-12-01": {"USD": 1.6}, "2009-12-15": {"USD": 1.6}}}
    with pytest.raises(ValueError):
        rates.parse(payload)


def test_weekend_uses_previous_rate(conn):
    build(conn, [row(2, day="2010-12-05"), row(3, day="2010-12-06")])
    assert query(conn, "SELECT amount_gbp, amount_usd FROM mart.fact_sales ORDER BY source_row") == [
        (Decimal("3.000"), Decimal("4.5000")), (Decimal("3.000"), Decimal("6.0000"))]


def test_missing_rate_fails(conn):
    with pytest.raises(RuntimeError):
        build(conn, [row(2, day="2010-12-01")])


def test_dimensions(conn):
    build(conn, [
        row(2, code="85123a "), row(3, code="85123A"), row(4, code="85123A", description="TYPO"),
        row(5, day="2010-12-06", country="France"), row(6, customer=None),
    ])
    assert query(conn, "SELECT stock_code, description FROM mart.dim_product") == [("85123A", "HEART")]
    assert query(conn, "SELECT customer_id, country FROM mart.dim_customer ORDER BY 1") == [
        (0, "Unknown"), (13085, "France")]


def test_fact_reconciles_and_rerun_is_stable(conn):
    expected = {"sales": 2, "amount_gbp": Decimal("0.000")}
    assert build(conn, [row(2), row(3, quantity="-2", invoice="C2")]) == expected
    assert mart.build(conn) == expected

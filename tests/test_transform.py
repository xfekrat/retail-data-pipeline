from decimal import Decimal

from pipeline import load, transform

FIRST, SECOND = "Year 2009-2010", "Year 2010-2011"


def row(sheet, number, invoice="489434", quantity="2", price="1.5", customer="13085.0"):
    return (sheet, number, invoice, "85048", "LIGHT", quantity,
            "2010-12-01 08:00:00", price, customer, "United Kingdom")


def run(conn, *rows):
    load.load(conn, rows)
    return transform.transform(conn)


def sales(conn):
    return conn.execute("SELECT source_sheet, source_row, customer_id, quantity, amount, "
                        "is_cancellation FROM staging.sales ORDER BY 1, 2").fetchall()


def reasons(conn):
    return conn.execute("SELECT source_row, reason FROM staging.rejected ORDER BY 1").fetchall()


def test_missing_customer_is_kept_as_unknown(conn):
    run(conn, row(FIRST, 2, customer=None))
    assert sales(conn) == [(FIRST, 2, 0, 2, Decimal("3.000"), False)]


def test_cancellation_is_kept_as_negative_sale(conn):
    run(conn, row(FIRST, 2, invoice="C489434", quantity="-2"))
    assert sales(conn) == [(FIRST, 2, 13085, -2, Decimal("-3.000"), True)]


def test_invalid_rows_are_rejected_with_a_reason(conn):
    run(conn,
        row(FIRST, 2, invoice="A506401", price="-53594.36"),
        row(FIRST, 3, price="0"),
        row(FIRST, 4, invoice="C1", quantity="1"),
        row(FIRST, 5, quantity="-1"))
    assert sales(conn) == []
    assert reasons(conn) == [(2, "accounting_adjustment"), (3, "non_positive_price"),
                             (4, "quantity_sign_mismatch"), (5, "quantity_sign_mismatch")]


def test_overlap_between_sheets_is_counted_once(conn):
    # Two identical lines in one sheet are kept; their copies in the other sheet are not.
    run(conn, row(FIRST, 2), row(FIRST, 3), row(SECOND, 2), row(SECOND, 3), row(SECOND, 4))
    assert [(s[0], s[1]) for s in sales(conn)] == [(FIRST, 2), (FIRST, 3), (SECOND, 4)]
    assert reasons(conn) == [(2, "overlap_between_sheets"), (3, "overlap_between_sheets")]


def test_counts_reconcile_and_rerun_is_stable(conn):
    rows = (row(FIRST, 2), row(FIRST, 3, price="0"))
    assert run(conn, *rows) == {"raw": 2, "sales": 1, "rejected": 1}
    assert transform.transform(conn) == {"raw": 2, "sales": 1, "rejected": 1}

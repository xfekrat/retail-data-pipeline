from datetime import datetime

import openpyxl
import pytest

from pipeline import load

HEADER = ["Invoice", "StockCode", "Description", "Quantity",
          "InvoiceDate", "Price", "Customer ID", "Country"]
ROW = ["489434", "85048", None, 12, datetime(2009, 12, 1, 7, 45), 6.95, 13085, "United Kingdom"]


def workbook(tmp_path, header, rows):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Year"
    sheet.append(header)
    for row in rows:
        sheet.append(row)
    path = tmp_path / "book.xlsx"
    book.save(path)
    return path


def test_to_text_keeps_empty_as_none():
    assert load.to_text(None) is None
    assert load.to_text(datetime(2009, 12, 1, 7, 45)) == "2009-12-01 07:45:00"
    assert load.to_text(6.95) == "6.95"


def test_read_rows_adds_source_position(tmp_path):
    rows = list(load.read_rows(workbook(tmp_path, HEADER, [ROW])))
    assert rows == [("Year", 2, "489434", "85048", None, "12",
                     "2009-12-01 07:45:00", "6.95", "13085", "United Kingdom")]


def test_read_rows_rejects_changed_header(tmp_path):
    with pytest.raises(ValueError):
        list(load.read_rows(workbook(tmp_path, HEADER[::-1], [ROW])))


def count(conn):
    return conn.execute("SELECT count(*) FROM raw.online_retail").fetchone()[0]


ONE = ("Year", 2, "489434", "85048", None, "12", "2009-12-01 07:45:00", "6.95", "13085", "UK")


def test_load_twice_does_not_duplicate(conn):
    assert load.load(conn, [ONE]) == 1
    assert load.load(conn, [ONE]) == 1
    assert count(conn) == 1


def test_failed_load_keeps_previous_rows(conn):
    load.load(conn, [ONE])

    def broken():
        yield ONE
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        load.load(conn, broken())
    assert count(conn) == 1

"""Download UCI Online Retail II and load it, unchanged, into raw.online_retail."""
import os
import shutil
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

import openpyxl
import psycopg

URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
FILE_NAME = "online_retail_II.xlsx"
HEADER = ["Invoice", "StockCode", "Description", "Quantity",
          "InvoiceDate", "Price", "Customer ID", "Country"]
COLUMNS = ("source_sheet, source_row, invoice, stock_code, description, "
           "quantity, invoice_date, price, customer_id, country")


def download(directory: Path) -> Path:
    """Return the workbook path, downloading it only if it is missing."""
    target = directory / FILE_NAME
    if target.exists():
        return target
    directory.mkdir(parents=True, exist_ok=True)
    archive = directory / "online_retail_II.zip"
    urllib.request.urlretrieve(URL, archive)
    partial = target.with_suffix(".part")
    # Only the one expected member is extracted.
    with zipfile.ZipFile(archive) as zipped, zipped.open(FILE_NAME) as source:
        with open(partial, "wb") as out:
            shutil.copyfileobj(source, out)
    partial.replace(target)
    return target


def to_text(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    return str(value)


def read_rows(path: Path):
    """Yield one tuple per data row, prefixed with its sheet and row number."""
    book = openpyxl.load_workbook(path, read_only=True)
    try:
        for sheet in book.worksheets:
            rows = sheet.iter_rows(values_only=True)
            header = list(next(rows, ()))
            if header != HEADER:
                raise ValueError(f"Unexpected header in sheet {sheet.title!r}: {header}")
            for number, row in enumerate(rows, start=2):
                yield (sheet.title, number, *map(to_text, row))
    finally:
        book.close()


def load(conn: psycopg.Connection, rows) -> int:
    """Replace the table contents in one transaction and return the row count."""
    total = 0
    with conn.transaction(), conn.cursor() as cursor:
        cursor.execute("TRUNCATE raw.online_retail")
        with cursor.copy(f"COPY raw.online_retail ({COLUMNS}) FROM STDIN") as copy:
            for row in rows:
                copy.write_row(row)
                total += 1
    conn.commit()
    return total


def main() -> None:
    path = download(Path("data"))
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute(Path("sql/001_raw.sql").read_text())
        conn.commit()
        print(f"Loaded {load(conn, read_rows(path))} rows into raw.online_retail")


if __name__ == "__main__":
    main()

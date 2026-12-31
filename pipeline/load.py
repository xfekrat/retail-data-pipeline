"""Download UCI Online Retail II and load it, unchanged, into raw.online_retail."""
import hashlib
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
# Control totals of the published file: sheet -> (data rows, sum of Quantity).
# UCI documents 1,067,371 rows.
SHA256 = "bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980"
EXPECTED = {"Year 2009-2010": (525461, 5432041), "Year 2010-2011": (541910, 5176451)}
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


def load(conn: psycopg.Connection, rows, expected: dict | None = None) -> int:
    """Replace the raw table in one transaction and return the row count.

    Nothing changes if the source is empty or misses its control totals
    (expected: sheet -> (rows, quantity sum)).
    """
    total = 0
    with conn.transaction(), conn.cursor() as cursor:
        # Layers built from the old data must not survive next to the new data.
        cursor.execute("DROP SCHEMA IF EXISTS staging, mart CASCADE")
        cursor.execute("TRUNCATE raw.online_retail")
        with cursor.copy(f"COPY raw.online_retail ({COLUMNS}) FROM STDIN") as copy:
            for row in rows:
                copy.write_row(row)
                total += 1
        if not total:
            raise RuntimeError("The source has no rows")
        if expected is not None:
            cursor.execute(
                "SELECT source_sheet, count(*), sum(quantity::bigint) "
                "FROM raw.online_retail GROUP BY 1")
            actual = {sheet: (count, int(quantity)) for sheet, count, quantity in cursor}
            if actual != expected:
                raise RuntimeError(f"Control totals differ: {actual} != {expected}")
    conn.commit()
    return total


def check_file(path: Path) -> None:
    with open(path, "rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    if digest != SHA256:
        raise RuntimeError(f"{path} is not the expected file (SHA-256 {digest})")


def main() -> None:
    path = download(Path("data"))
    check_file(path)
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute(Path("sql/001_raw.sql").read_text())
        conn.commit()
        print(f"Loaded {load(conn, read_rows(path), EXPECTED)} rows into raw.online_retail")


if __name__ == "__main__":
    main()

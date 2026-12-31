"""GBP to USD daily rates from the public Frankfurter API (ECB reference rates)."""
import json
import os
import urllib.request
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import psycopg

URL = "https://api.frankfurter.dev/v1/{start}..{end}?base=GBP&symbols=USD"
MAX_GAP = timedelta(days=5)  # weekends and holidays


def fetch(start: date, end: date, cache: Path) -> dict:
    """Return the API response, cached so that re-runs work offline."""
    path = cache / f"gbp_usd_{start}_{end}.json"
    if not path.exists():
        request = urllib.request.Request(URL.format(start=start, end=end),
                                         headers={"User-Agent": "retail-data-pipeline"})
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read()
        cache.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        partial.write_bytes(body)
        partial.replace(path)
    return json.loads(path.read_text(), parse_float=Decimal)


def parse(payload: dict) -> list[tuple[date, Decimal]]:
    rows = sorted((date.fromisoformat(day), Decimal(str(values["USD"])))
                  for day, values in payload["rates"].items())
    # The API may thin out long ranges; a daily series has only short gaps.
    for (previous, _), (current, _) in zip(rows, rows[1:]):
        if current - previous > MAX_GAP:
            raise ValueError(f"Rates are missing between {previous} and {current}")
    return rows


def store(conn: psycopg.Connection, rows: list[tuple[date, Decimal]]) -> None:
    with conn.transaction(), conn.cursor() as cursor:
        cursor.execute("TRUNCATE raw.exchange_rate")
        cursor.executemany("INSERT INTO raw.exchange_rate VALUES (%s, %s)", rows)
    conn.commit()


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        first, last = conn.execute(
            "SELECT min(invoiced_at)::date, max(invoiced_at)::date FROM staging.sales").fetchone()
        # Start earlier so that the first sale day has a previous rate.
        rows = parse(fetch(first - timedelta(days=10), last, Path("data")))
        store(conn, rows)
        print(f"Loaded {len(rows)} exchange rates")


if __name__ == "__main__":
    main()

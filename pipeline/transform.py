"""Build the staging layer from raw and check that nothing was lost."""
import os
from pathlib import Path

import psycopg

# Every raw row must be in exactly one of the two staging tables,
# and their amounts must add up to the raw amount.
RECONCILE = """
SELECT (SELECT count(*) FROM raw.online_retail),
       (SELECT count(*) FROM staging.sales),
       (SELECT count(*) FROM staging.rejected),
       (SELECT coalesce(sum(quantity::integer * price::numeric(12, 3)), 0)
          FROM raw.online_retail),
       (SELECT coalesce(sum(amount), 0) FROM staging.sales)
     + (SELECT coalesce(sum(r.quantity::integer * r.price::numeric(12, 3)), 0)
          FROM raw.online_retail r
          JOIN staging.rejected USING (source_sheet, source_row))
"""


def transform(conn: psycopg.Connection) -> dict[str, int]:
    """Rebuild staging in one transaction; roll back if it does not reconcile."""
    with conn.transaction():
        conn.execute(Path("sql/002_staging.sql").read_text())
        raw, sales, rejected, raw_amount, staged_amount = conn.execute(RECONCILE).fetchone()
        if raw != sales + rejected or raw_amount != staged_amount:
            raise RuntimeError(
                f"Reconciliation failed: rows {raw} != {sales} + {rejected}, "
                f"amount {raw_amount} vs {staged_amount}")
    conn.commit()
    return {"raw": raw, "sales": sales, "rejected": rejected}


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        counts = transform(conn)
        print("Reconciled: {raw} raw = {sales} sales + {rejected} rejected".format(**counts))
        for reason, total in conn.execute(
                "SELECT reason, count(*) FROM staging.rejected GROUP BY 1 ORDER BY 2 DESC"):
            print(f"  {reason}: {total}")


if __name__ == "__main__":
    main()

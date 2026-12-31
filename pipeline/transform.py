"""Build the staging layer from raw and check that nothing was lost."""
import os
from pathlib import Path

import psycopg

# Each query counts violations; all must return zero.
CHECKS = {
    "raw rows not in exactly one staging table": """
        SELECT count(*) FROM raw.online_retail r
        LEFT JOIN staging.sales s USING (source_sheet, source_row)
        LEFT JOIN staging.rejected j USING (source_sheet, source_row)
        WHERE (s.source_row IS NULL) = (j.source_row IS NULL)""",
    "staging rows without a raw row": """
        SELECT count(*) FROM (
            SELECT source_sheet, source_row FROM staging.sales
            UNION ALL SELECT source_sheet, source_row FROM staging.rejected) t
        LEFT JOIN raw.online_retail r USING (source_sheet, source_row)
        WHERE r.source_row IS NULL""",
    "sales values that differ from raw": """
        SELECT count(*) FROM staging.sales s
        JOIN raw.online_retail r USING (source_sheet, source_row)
        WHERE (s.invoice, s.stock_code, s.description, s.country) IS DISTINCT FROM
              (r.invoice, r.stock_code, r.description, r.country)
           OR s.quantity <> r.quantity::integer
           OR s.unit_price <> r.price::numeric(12, 3)
           OR s.amount <> r.quantity::integer * r.price::numeric(12, 3)
           OR s.invoiced_at <> r.invoice_date::timestamp
           OR s.customer_id <> coalesce(r.customer_id::numeric::integer, 0)""",
    "overlap rejections without a matching kept or rejected twin": """
        WITH lines AS (
            SELECT j.reason IS NOT DISTINCT FROM 'overlap_between_sheets' AS overlap,
                   r.invoice, r.stock_code, r.description, r.quantity,
                   r.invoice_date, r.price, r.customer_id, r.country
            FROM raw.online_retail r
            LEFT JOIN staging.rejected j USING (source_sheet, source_row)
        ), unmatched AS (
            SELECT invoice, stock_code, description, quantity,
                   invoice_date, price, customer_id, country FROM lines WHERE overlap
            EXCEPT ALL
            SELECT invoice, stock_code, description, quantity,
                   invoice_date, price, customer_id, country FROM lines WHERE NOT overlap
        )
        SELECT count(*) FROM unmatched""",
}

COUNTS = """
SELECT (SELECT count(*) FROM raw.online_retail),
       (SELECT count(*) FROM staging.sales),
       (SELECT count(*) FROM staging.rejected)
"""


def problems(conn: psycopg.Connection) -> list[str]:
    found = []
    for name, query in CHECKS.items():
        violations = conn.execute(query).fetchone()[0]
        if violations:
            found.append(f"{name}: {violations}")
    return found


def transform(conn: psycopg.Connection) -> dict[str, int]:
    """Rebuild staging in one transaction; roll back if a check fails."""
    with conn.transaction():
        conn.execute(Path("sql/002_staging.sql").read_text())
        found = problems(conn)
        if found:
            raise RuntimeError("Reconciliation failed: " + "; ".join(found))
        raw, sales, rejected = conn.execute(COUNTS).fetchone()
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

CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.online_retail (
    source_sheet text    NOT NULL,
    source_row   integer NOT NULL,
    invoice      text,
    stock_code   text,
    description  text,
    quantity     text,
    invoice_date text,
    price        text,
    customer_id  text,
    country      text,
    PRIMARY KEY (source_sheet, source_row)
);

CREATE TABLE IF NOT EXISTS raw.exchange_rate (
    rate_date date           PRIMARY KEY,
    gbp_usd   numeric(10, 5) NOT NULL
);

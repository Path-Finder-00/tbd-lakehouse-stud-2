import marimo

app = marimo.App(width="full")


@app.cell
def _():
    import marimo as mo
    import pandas as pd
    import hashlib
    import re
    from tbd_lakehouse.lab import engines

    engines.DEMO_ROLES["MARKETING_USER"] = "MARKETING"

    return mo, pd, hashlib, re, engines


@app.cell
def _(mo):
    mo.md("""
    # MARKETING — PII masking

    | PII_TYPE | Masking |
    |---|---|
    | NAME | Every second character |
    | EMAIL | SHA-256 pseudonym (12 characters) |
    | PHONE | Number length classification |
    | ADDRESS | Full masking |
    | DOB | Year only |
    | IP | First two octets |
    | CARD | Full masking |
    """)
    return


@app.cell
def _(hashlib, re, pd):

    def mask_phone(v):
        n = len(re.sub(r"[^0-9]", "", v))
        return "SHORT" if n < 9 else "9-12_DIGITS" if n <= 12 else "LONG"

    masks = {
        "first_name": lambda v: re.sub(r"(.).", r"\1*", v),
        "last_name": lambda v: re.sub(r"(.).", r"\1*", v),
        "email": lambda v: hashlib.sha256(v.lower().encode()).hexdigest()[:12],
        "phone": mask_phone,
        "street": lambda v: "***",
        "date_of_birth": lambda v: pd.Timestamp(v).replace(month=1, day=1).date(),
        "ip_address": lambda v: ".".join(v.split(".")[:2]) + ".0.0",
        "card_last4": lambda v: "****",
    }

    return masks


@app.cell
def _(engines, masks, pd, mo):

    queries = {
        "CUSTOMERS_CURRENT": (
            "customer_id, first_name, last_name, email, "
            "phone, street, date_of_birth, country"
        ),
        "ORDERS_LATEST": (
            "order_id, ip_address, card_last4"
        ),
    }

    results = []
    displays = []

    for _table, columns in queries.items():
        _sql = f"SELECT {columns} FROM {{db}}.SILVER.{_table} ORDER BY 1 LIMIT 10"

        for engine, read in [
            ("Snowflake", lambda q, u: engines.snowflake_df_as(q.format(db="LAKEHOUSE"), u)),
            ("Spark", engines.spark_df),
        ]:
            raw = read(_sql, "PII_ADMIN_USER")
            masked = read(_sql, "MARKETING_USER")

            raw.columns = raw.columns.str.lower()
            masked.columns = masked.columns.str.lower()

            key = raw.columns[0]
            raw = raw.set_index(key).sort_index()
            masked = masked.set_index(key).sort_index()

            displays.extend([
                mo.md(f"### {_table} — {engine}"),
                mo.md("**PII_ADMIN / MARKETING**"),
                mo.hstack([raw.reset_index(), masked.reset_index()]),
            ])

            for col in raw.columns:
                if col not in masks:
                    continue

                expected = raw[col].map(
                    lambda v: masks[col](v)
                    if pd.notna(v)
                    else masks[col](v) if col in ["street", "card_last4"]
                    else None
                )

                ok = (
                    not raw.empty
                    and raw.index.equals(masked.index)
                    and expected.astype(str).equals(masked[col].astype(str))
                )

                results.append({
                    "_table": _table,
                    "Engine": engine,
                    "Column": col,
                    "Result": "PASS" if ok else "FAIL",
                })

    mo.vstack(displays + [
        mo.md("## Masking verification"),
        pd.DataFrame(results)
    ])
    return


@app.cell
def _(engines, mo):

    _sql = """
        SELECT country, COUNT(*) AS customers
        FROM LAKEHOUSE.SILVER.CUSTOMERS_CURRENT
        GROUP BY country ORDER BY country
    """

    mo.vstack([
        mo.md("""
        ## Row Access Policy

        MARKETING belongs to `all_rows_roles`,
        while SUPPORT is restricted to PL and NL.
        """),
        mo.md("**MARKETING**"),
        engines.snowflake_df_as(_sql, "MARKETING_USER"),
        mo.md("**SUPPORT**"),
        engines.snowflake_df_as(_sql, "SUPPORT_USER"),
    ])
    return


@app.cell
def _(engines, mo):

    _sql = """
        SELECT customer_id, first_name, email, phone, country
        FROM {db}.SILVER.CUSTOMERS_CURRENT
        ORDER BY customer_id LIMIT 10
    """

    mo.vstack([
        mo.md("## SUPPORT — unchanged masking"),
        engines.snowflake_df_as(_sql.format(db="LAKEHOUSE"), "SUPPORT_USER"),
        engines.spark_df(_sql, "SUPPORT_USER"),
    ])
    return


@app.cell
def _(engines, mo):

    outputs = [mo.md("## DuckDB — protected _tables")]

    for _table in ["CUSTOMERS_CURRENT", "ORDERS_LATEST"]:
        try:
            engines.duckdb_df(
                f"SELECT * FROM {{db}}.SILVER.{_table} LIMIT 1",
                "MARKETING_USER"
            )
            outputs.append(mo.md(f"**{_table}: FAIL — access allowed**"))
        except Exception as e:
            outputs.append(mo.md(f"**{_table}: Access refused** — `{str(e)[:300]}`"))

    mo.vstack(outputs)
    return


if __name__ == "__main__":
    app.run()
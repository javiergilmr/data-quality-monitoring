"""Learns aggregate statistics from the reference dataset. Reads it, never writes to it."""
import json
import os
from pathlib import Path

import duckdb

from .schema import DEMOGRAPHIC_CATEGORIES, TABLES

QUANTILES = [i / 100 for i in range(0, 100, 2)] + [0.995]


def fingerprint(source: Path) -> dict:
    return {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in sorted(source.glob("*.csv"))}


def build_profile(source: Path, out: Path) -> None:
    source, out = Path(source), Path(out)
    if out.resolve().is_relative_to(source.resolve()):
        raise ValueError("Refusing to write inside the source folder")
    missing = [t for t in TABLES if not (source / f"{t}.csv").exists()]
    if missing:
        raise FileNotFoundError(f"Missing in {source}: {', '.join(missing)}. Set DQM_SOURCE_DIR.")
    before = fingerprint(source)

    con = duckdb.connect()
    for t in TABLES:
        path = (source / f"{t}.csv").as_posix().replace("'", "''")
        types = ", types={'TRANS_TIME': 'VARCHAR'}" if t == "transaction_data" else ""
        if t == "causal_data":
            types = ", types={'display': 'VARCHAR', 'mailer': 'VARCHAR'}"
        con.execute(f"create view {t} as select * from read_csv('{path}'{types})")

    def rows(sql):
        return [list(r) for r in con.execute(sql).fetchall()]

    def quantiles(sql):
        return con.execute(f"select quantile_cont(v, {QUANTILES}) from ({sql})").fetchone()[0]

    con.execute("""create temp table lines as
        select PRODUCT_ID, QUANTITY, (SALES_VALUE - RETAIL_DISC - COUPON_MATCH_DISC) / QUANTITY as price,
               p.COMMODITY_DESC as commodity, p.DEPARTMENT as department
        from transaction_data join product p using (PRODUCT_ID)
        where QUANTITY > 0 and SALES_VALUE > 0""")

    profile = {
        # one row per hierarchy path and brand, weighted by sales lines
        "catalogue": rows("""
            select p.DEPARTMENT, p.COMMODITY_DESC, p.SUB_COMMODITY_DESC, p.BRAND,
                   count(distinct p.PRODUCT_ID), count(t.PRODUCT_ID)
            from product p left join transaction_data t using (PRODUCT_ID)
            group by 1,2,3,4 order by 1,2,3,4"""),
        "sizes": [r[0] for r in rows("""select trim(CURR_SIZE_OF_PRODUCT) from product
            where trim(CURR_SIZE_OF_PRODUCT) <> '' group by 1 order by count(*) desc, 1 limit 40""")],
        "commodity": {r[0]: {"price": r[1], "quantity": r[2]} for r in rows(f"""
            select commodity, quantile_cont(price, {QUANTILES}), quantile_cont(QUANTITY, {QUANTILES})
            from lines group by 1 order by 1""")},
        "popularity": quantiles("select count(*) v from transaction_data group by PRODUCT_ID"),
        "baskets_per_household": quantiles(
            "select count(distinct BASKET_ID) v from transaction_data group by household_key"),
        "lines_per_basket": quantiles("select count(*) v from transaction_data group by BASKET_ID"),
        "day_weights": rows("select DAY, count(distinct BASKET_ID) from transaction_data group by 1 order by 1"),
        "hours": rows("""select TRANS_TIME, count(distinct BASKET_ID) from transaction_data
            group by 1 order by 1"""),
        "discounts": {
            "share": rows("""select avg((RETAIL_DISC < 0)::int), avg((COUPON_DISC < 0)::int),
                                    avg((COUPON_MATCH_DISC < 0)::int) from transaction_data""")[0],
            "depth": quantiles("""select -RETAIL_DISC / (SALES_VALUE - RETAIL_DISC) v from transaction_data
                                  where RETAIL_DISC < 0 and SALES_VALUE > 0"""),
        },
        "demographics": {c: rows(f"select {c}, count(*) from hh_demographic group by 1 order by 1")
                         for c in DEMOGRAPHIC_CATEGORIES},
        "demographic_share": rows("""select (select count(*) from hh_demographic) * 1.0 /
                                    count(distinct household_key) from transaction_data""")[0][0],
        "campaigns": rows("""
            select d.DESCRIPTION, d.START_DAY, d.END_DAY,
                   (select count(*) from campaign_table t where t.CAMPAIGN = d.CAMPAIGN) * 1.0 /
                   (select count(distinct household_key) from transaction_data),
                   (select count(distinct COUPON_UPC) from coupon c where c.CAMPAIGN = d.CAMPAIGN),
                   (select count(*) from coupon c where c.CAMPAIGN = d.CAMPAIGN),
                   (select count(*) from coupon_redempt r where r.CAMPAIGN = d.CAMPAIGN) * 1.0 /
                   nullif((select count(*) from campaign_table t where t.CAMPAIGN = d.CAMPAIGN), 0)
            from campaign_desc d order by d.CAMPAIGN"""),
        "promotions": rows("select display, mailer, count(*) from causal_data group by 1,2 order by 1,2"),
    }
    if fingerprint(source) != before:
        raise RuntimeError("Source files changed while profiling")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(profile), encoding="utf-8")

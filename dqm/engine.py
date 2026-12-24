"""Validation engine: Bronze (as delivered) -> findings -> Silver and quarantine.

It sees only the delivered files, the contract and the control totals. It never reads the ground truth.
"""
import difflib
import json
import re
from pathlib import Path

import duckdb

from .schema import LAST_WEEK, TABLES

INT = r"^-?\d+$"
DECIMAL = r"^-?\d+(\.\d+)?$"
DATE_LIKE = r"^\d{4}-\d{1,2}-\d{1,2}$|^\d{1,2}/\d{1,2}/\d{2,4}$"


def q(name):
    return f'"{name}"'


def lit(value):
    return "'" + str(value).replace("'", "''") + "'"


def normalise(value):
    return re.sub(r"[^0-9a-z]+", " ", value.lower()).strip()


def match_schema(expected, actual):
    """Returns ({expected column: delivered column}, findings on the header)."""
    mapping = {c: c for c in expected if c in actual}
    missing = [c for c in expected if c not in actual]
    extra = [c for c in actual if c not in expected]
    findings = []
    for column in list(missing):        # a renamed column looks like one missing plus one extra
        scored = sorted(((difflib.SequenceMatcher(None, normalise(column).replace(" ", ""),
                                                  normalise(e).replace(" ", "")).ratio(), e) for e in extra),
                        reverse=True)
        if scored and scored[0][0] >= 0.6:
            mapping[column] = scored[0][1]
            extra.remove(scored[0][1])
            missing.remove(column)
            findings.append((column, f"column renamed to {scored[0][1]}"))
    findings += [(c, "column missing") for c in missing]
    findings += [(c, "unexpected column") for c in extra]
    if not findings and list(actual) != list(expected):
        findings.append(("*", "columns reordered"))
    return mapping, findings


def validate(delivery: Path, layers: Path) -> duckdb.DuckDBPyConnection:
    delivery, layers = Path(delivery), Path(layers)
    for layer in ("bronze", "silver", "quarantine"):
        (layers / layer).mkdir(parents=True, exist_ok=True)
    domains = json.loads((delivery / "contract.json").read_text(encoding="utf-8"))
    manifest = json.loads((delivery / "manifest.json").read_text(encoding="utf-8"))
    con = duckdb.connect()
    con.execute("""create table findings (table_name varchar, row_number bigint, column_name varchar,
                   anomaly_type varchar, partition_key varchar, detail varchar)""")

    def save(table, path):
        con.execute(f"copy {table} to {lit(Path(path).as_posix())} (format parquet)")

    def flag(table, column, kind, where, rule, source=None):
        con.execute(f"""insert into findings select {lit(table)}, _row, {lit(column)}, {lit(kind)}, null,
                        {lit(rule)} from {source or 't_' + table} where {where}""")

    # Bronze: every value as text, header mapped back to the contract
    for name, spec in TABLES.items():
        path = lit((delivery / f"{name}.csv").as_posix())
        con.execute(f"""create table raw_{name} as select row_number() over () as _row, *
                        from read_csv({path}, all_varchar=true, header=true, delim=',', quote='"',
                                      nullstr='', parallel=false)""")
        save(f"raw_{name}", layers / "bronze" / f"{name}.parquet")
        actual = [r[0] for r in con.execute(f"describe raw_{name}").fetchall()][1:]
        mapping, header_findings = match_schema(spec.columns, actual)
        for column, detail in header_findings:
            con.execute("insert into findings values (?, null, ?, 'schema_change', null, ?)", [name, column, detail])
        select = ", ".join(f"{q(mapping[c]) if c in mapping else 'cast(null as varchar)'} as {q(c)}"
                           for c in spec.columns)
        con.execute(f"create table t_{name} as select _row, {select} from raw_{name}")
        spec_present = set(mapping)

        # duplicates: every copy after the first
        cols = ", ".join(map(q, spec.columns))
        complete = " and ".join(f"{q(c)} is not null" for c in spec.key)   # no full key, no proof of a copy
        con.execute(f"""create table dup_{name} as select _row from
                        (select _row, row_number() over (partition by {cols} order by _row) as n from t_{name}
                         where {complete})
                        where n > 1""")
        flag(name, "*", "duplicate_record", f"_row in (select _row from dup_{name})", "exact duplicate row")
        con.execute(f"create view u_{name} as select * from t_{name} where _row not in (select _row from dup_{name})")

        for column in spec_present:
            c = q(column)
            numeric = column in spec.ints or column in spec.decimals
            dated = column in spec.days or column in spec.weeks
            if column in spec.required:
                flag(name, column, "null_value", f"{c} is null", "required value is empty", f"u_{name}")
            if numeric:
                pattern = lit(INT if column in spec.ints else DECIMAL)
                bad = f"{c} is not null and not regexp_matches({c}, {pattern})"
                if dated:
                    flag(name, column, "invalid_date", f"{bad} and regexp_matches({c}, {lit(DATE_LIKE)})",
                         "calendar date where a day number is expected", f"u_{name}")
                    bad += f" and not regexp_matches({c}, {lit(DATE_LIKE)})"
                flag(name, column, "invalid_type", bad, "value does not match the column type", f"u_{name}")
            if column in spec.days:
                low, high = spec.days[column]
                flag(name, column, "invalid_date", f"try_cast({c} as bigint) not between {low} and {high}",
                     "day outside the calendar", f"u_{name}")
            if column in spec.weeks:
                flag(name, column, "invalid_date", f"try_cast({c} as bigint) not between 1 and {LAST_WEEK}",
                     "week outside the calendar", f"u_{name}")

        for column in spec.categories:
            if column not in spec_present:
                continue
            allowed = domains[f"{name}.{column}"]
            canonical = {normalise(v) or v.lower(): v for v in allowed}
            fixes, unexpected = [], []
            values = con.execute(f"select distinct {q(column)} from u_{name} where {q(column)} is not null").fetchall()
            for (value,) in values:
                if value in allowed:
                    continue
                key = normalise(value) or value.strip().lower()
                (fixes if key in canonical else unexpected).append((value, canonical.get(key)))
            for kind, group, rule in (("inconsistent_category", fixes, "same category written differently"),
                                      ("unexpected_value", unexpected, "value outside the declared domain")):
                if group:
                    flag(name, column, kind, f"{q(column)} in ({', '.join(lit(v) for v, _ in group)})",
                         rule, f"u_{name}")
            if fixes:   # repaired in Silver
                cases = " ".join(f"when {lit(v)} then {lit(fix)}" for v, fix in fixes)
                con.execute(f"update t_{name} set {q(column)} = case {q(column)} {cases} else {q(column)} end")

    # referential integrity, against the parent keys as delivered
    for name, spec in TABLES.items():
        for column, (parent, key) in spec.refs.items():
            has_parent = con.execute(f"select count({q(key)}) from t_{parent}").fetchone()[0]
            if has_parent:
                flag(name, column, "orphan_fk",
                     f"""try_cast({q(column)} as bigint) is not null and try_cast({q(column)} as bigint) not in
                         (select try_cast({q(key)} as bigint) from t_{parent}
                          where try_cast({q(key)} as bigint) is not null)""",
                     f"no such {key} in {parent}", f"u_{name}")

    # business rules
    flag("campaign_desc", "END_DAY", "invalid_date",
         "try_cast(END_DAY as bigint) < try_cast(START_DAY as bigint)", "campaign ends before it starts",
         "u_campaign_desc")
    flag("transaction_data", "DAY", "invalid_date",
         "(try_cast(DAY as bigint) + 8) // 7 <> try_cast(WEEK_NO as bigint) and try_cast(DAY as bigint) between 1 and 711 "
         "and try_cast(WEEK_NO as bigint) between 1 and 102", "day and week disagree", "u_transaction_data")
    flag("transaction_data", "TRANS_TIME", "unexpected_value",
         "TRANS_TIME is not null and not regexp_matches(TRANS_TIME, '^([01][0-9]|2[0-3])[0-5][0-9]$')",
         "not a 24-hour time", "u_transaction_data")

    con.execute("""create table tx as select _row, PRODUCT_ID as product,
        try_cast(QUANTITY as double) as quantity, try_cast(SALES_VALUE as double) as sales,
        try_cast(RETAIL_DISC as double) as loyalty, try_cast(COUPON_MATCH_DISC as double) as matched
        from u_transaction_data""")
    con.execute("""create table stats as select product, count(*) as n, median(quantity) as quantity,
        median((sales - coalesce(loyalty, 0) - coalesce(matched, 0)) / quantity) as price
        from tx where quantity > 0 and sales > 0 group by product""")
    flag("transaction_data", "QUANTITY", "invalid_quantity",
         "quantity < 0 or (quantity = 0 and sales > 0)", "negative, or zero with a charge", "tx")
    flag("transaction_data", "QUANTITY", "invalid_quantity",
         "_row in (select _row from tx join stats s using (product) "
         "where tx.quantity > greatest(30, 12 * s.quantity))", "far above the usual quantity of the product", "tx")
    flag("transaction_data", "SALES_VALUE", "incorrect_price", "sales < 0", "negative amount", "tx")
    flag("transaction_data", "SALES_VALUE", "incorrect_price",
         """_row in (select _row from tx join stats s using (product)
              where s.n >= 5 and tx.quantity > 0 and tx.sales > 0
                and (tx.sales - coalesce(tx.loyalty, 0) - coalesce(tx.matched, 0)) / tx.quantity / s.price
                    not between 0.5 and 2.0
                -- materiality: on amounts of a few cents, rounding alone distorts the unit price
                and abs(tx.sales - coalesce(tx.loyalty, 0) - coalesce(tx.matched, 0) - s.price * tx.quantity) > 0.05)
            and _row not in (select row_number from findings
                             where table_name = 'transaction_data' and column_name = 'QUANTITY')""",
         "unit price far from the product median", "tx")

    # completeness against the control totals of the delivery
    for name, totals in manifest.items():
        spec = TABLES[name]
        parts = ", ".join(f"try_cast({q(c)} as bigint) as p{i}" for i, c in enumerate(spec.partition))
        keys = ", ".join(f"p{i}" for i in range(len(spec.partition)))
        con.execute(f"create table expected_{name} ({', '.join(f'p{i} bigint' for i in range(len(spec.partition)))}, n bigint)")
        con.executemany(f"insert into expected_{name} values ({', '.join('?' * (len(spec.partition) + 1))})", totals)
        source = f"select {parts} from u_{name}"
        if name == "transaction_data":
            # all lines of a basket share day and store: the other lines repair a corrupted one
            source = f"""select coalesce(b.p0, l.p0) as p0, coalesce(b.p1, l.p1) as p1
                from (select BASKET_ID, {parts} from u_{name}) l left join
                     (select BASKET_ID, mode(try_cast(DAY as bigint)) filter
                              (where try_cast(DAY as bigint) between 1 and 711) as p0,
                             mode(try_cast(STORE_ID as bigint)) as p1
                      from u_{name} group by 1) b using (BASKET_ID)"""
        con.execute(f"""insert into findings
            select {lit(name)}, null, '*', 'missing_record', concat_ws('|', {keys}),
                   'rows short of the control total: ' || (e.n - coalesce(o.n, 0))
            from expected_{name} e left join
                 (select {keys}, count(*) as n from ({source}) group by all) o using ({keys})
            where coalesce(o.n, 0) < e.n""")

    # Silver and quarantine
    for name, spec in TABLES.items():
        cols = []
        for c in spec.columns:
            kind = "bigint" if c in spec.ints else "double" if c in spec.decimals else None
            value = f"try_cast({q(c)} as {kind})" if kind else q(c)
            if not spec.fact:   # dimensions keep the row and blank the bad cell
                value = f"""case when _row in (select row_number from findings where table_name = {lit(name)}
                            and column_name = {lit(c)} and anomaly_type <> 'inconsistent_category')
                            then null else {value} end"""
            cols.append(f"{value} as {q(c)}")
        rejected = ""
        if spec.fact:
            rejected = f"""and _row not in (select row_number from findings where table_name = {lit(name)}
                           and row_number is not null and anomaly_type <> 'inconsistent_category')"""
        con.execute(f"create table silver_{name} as select {', '.join(cols)} from u_{name} where true {rejected}")
        save(f"silver_{name}", layers / "silver" / f"{name}.parquet")
        con.execute(f"""create table quarantine_{name} as
            select f.anomaly_type, f.column_name, f.detail, r.* from findings f join raw_{name} r
            on r._row = f.row_number where f.table_name = {lit(name)}""")
        save(f"quarantine_{name}", layers / "quarantine" / f"{name}.parquet")
    save("findings", layers / "findings.parquet")
    return con

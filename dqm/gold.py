"""Business KPIs of one scenario, so that the three can be compared."""


def kpis(con, prefix: str) -> dict:
    """prefix 'silver_' for validated data; 'raw_' for a pipeline with no quality controls."""
    tx, product = f"{prefix}transaction_data", f"{prefix}product"

    def column(table, name):    # a naive pipeline gets nothing from a renamed or dropped column
        present = {r[0] for r in con.execute(f"describe {table}").fetchall()}
        return f'"{name}"' if name in present else "cast(null as varchar)"

    base = f"""(select {column(tx, 'BASKET_ID')} as basket, {column(tx, 'household_key')} as household,
                {column(tx, 'PRODUCT_ID')} as product_id, try_cast({column(tx, 'SALES_VALUE')} as double) as sales
                from {tx})"""
    total, lines, baskets, households = con.execute(
        f"select coalesce(sum(sales), 0), count(*), count(distinct basket), count(distinct household) from {base}"
    ).fetchone()
    departments = con.execute(f"""
        select coalesce(p.department, '(sin departamento)') as department, coalesce(sum(b.sales), 0)
        from {base} b left join
             (select try_cast({column(product, 'PRODUCT_ID')} as bigint) as product_id,
                     any_value({column(product, 'DEPARTMENT')}) as department from {product} group by 1) p
             on try_cast(b.product_id as bigint) = p.product_id
        group by 1""").fetchall()
    return {"sales": total, "lines": lines, "baskets": baskets, "households": households,
            "avg_basket": total / baskets if baskets else 0, "departments": dict(departments)}

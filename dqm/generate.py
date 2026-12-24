"""Synthesizes the clean dataset from the profile. No source row is copied."""
import csv
import json
from collections import Counter
from pathlib import Path

import numpy as np

from .profile import QUANTILES
from .schema import DEMOGRAPHIC_CATEGORIES, LAST_CAMPAIGN_DAY, LAST_DAY, TABLES, week_of


def sample(rng, quantiles, size):
    return np.interp(rng.random(size), QUANTILES, quantiles)


def weighted(rng, weights, size):
    w = np.asarray(weights, float)
    return rng.choice(len(w), size=size, p=w / w.sum())


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def clean_text(value):
    return "" if value is None else value.strip()


def generate(profile: dict, scale: dict, out: Path) -> None:
    rng = np.random.default_rng(scale["seed"])
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    tables = {}

    # products: hierarchy paths drawn in proportion to how many products they hold
    cat = [r for r in profile["catalogue"] if all(clean_text(v) for v in r[:4]) and r[1] in profile["commodity"]]
    n = scale["products"]
    path = weighted(rng, [r[4] for r in cat], n)
    product_id = np.arange(100001, 100001 + n)
    base_price = np.empty(n)
    base_quantity = [None] * n
    for i, p in enumerate(path):
        stats = profile["commodity"][cat[p][1]]
        price_low, price_high = stats["price"][2], stats["price"][-3]     # trim the extreme tails
        base_price[i] = max(np.clip(sample(rng, stats["price"], 1)[0], price_low, price_high), 0.001)
        base_quantity[i] = stats["quantity"]
    popularity = sample(rng, profile["popularity"], n)
    popularity /= popularity.sum()
    sizes = profile["sizes"] or [""]
    tables["product"] = [
        [int(product_id[i]), int(rng.integers(1, 1500)), cat[p][0].strip(), cat[p][3].strip(), cat[p][1].strip(),
         cat[p][2].strip(), sizes[rng.integers(len(sizes))]] for i, p in enumerate(path)]

    # baskets and lines
    households = scale["households"]
    per_household = np.maximum(sample(rng, profile["baskets_per_household"], households).round().astype(int), 1)
    basket_household = np.repeat(np.arange(1, households + 1), per_household)
    baskets = len(basket_household)
    days = np.array([d for d, _ in profile["day_weights"]])
    basket_day = days[weighted(rng, [w for _, w in profile["day_weights"]], baskets)]
    stores = np.arange(301, 301 + scale["stores"])
    home = rng.choice(stores, households)
    basket_store = np.where(rng.random(baskets) < 0.85, home[basket_household - 1], rng.choice(stores, baskets))
    basket_time = np.array([t for t, _ in profile["hours"]])[weighted(rng, [w for _, w in profile["hours"]], baskets)]

    per_basket = np.maximum(sample(rng, profile["lines_per_basket"], baskets).round().astype(int), 1)
    line_basket = np.repeat(np.arange(baskets), per_basket)
    line_product = rng.choice(n, len(line_basket), p=popularity)
    _, first = np.unique(line_basket * n + line_product, return_index=True)   # grain: basket x product
    line_basket, line_product = line_basket[first], line_product[first]
    lines = len(line_basket)

    quantity = np.ones(lines)
    u = rng.random(lines)
    for i in range(lines):
        quantity[i] = np.interp(u[i], QUANTILES, base_quantity[line_product[i]])
    quantity = np.maximum(quantity.round().astype(int), 1)
    price = base_price[line_product] * np.exp(rng.normal(0, 0.06, lines))
    gross = np.maximum((price * quantity).round(2), 0.01)

    share_loyalty, share_coupon, share_match = profile["discounts"]["share"]
    depth = np.clip(sample(rng, profile["discounts"]["depth"], lines), 0, 0.6)
    loyalty = -np.where(rng.random(lines) < share_loyalty, (gross * depth).round(2), 0.0)
    coupon = -np.where(rng.random(lines) < share_coupon, np.minimum(gross, 1.0).round(2), 0.0)
    match = -np.where((coupon < 0) & (rng.random(lines) < min(share_match / max(share_coupon, 1e-9), 1)),
                      np.minimum(gross * 0.1, 0.5).round(2), 0.0)
    sales = np.maximum((gross + loyalty + match).round(2), 0.01)

    money = lambda v: f"{v + 0.0:.2f}"
    tables["transaction_data"] = [
        [int(basket_household[b]), int(10_000_000 + b), int(basket_day[b]), int(product_id[p]), int(quantity[i]),
         money(sales[i]), int(basket_store[b]), money(loyalty[i]), str(basket_time[b]), int(week_of(basket_day[b])),
         money(coupon[i]), money(match[i])]
        for i, (b, p) in enumerate(zip(line_basket, line_product))]

    # demographics: independent marginals, for a random subset of households
    with_demo = rng.choice(np.arange(1, households + 1),
                           max(int(households * profile["demographic_share"]), 1), replace=False)
    columns = []
    for c in DEMOGRAPHIC_CATEGORIES:
        values = profile["demographics"][c]
        columns.append([clean_text(str(values[i][0])) for i in weighted(rng, [w for _, w in values], len(with_demo))])
    tables["hh_demographic"] = [list(r) + [int(h)] for r, h in zip(zip(*columns), np.sort(with_demo))]

    # campaigns, targets, coupons and redemptions
    descs, targets, coupons, redemptions = [], [], [], []
    next_upc = 50_000_000_000
    for number, (kind, start, end, reach, n_upc, n_coupon_rows, redeem) in enumerate(profile["campaigns"], 1):
        start, end = int(start), int(min(end, LAST_CAMPAIGN_DAY))
        descs.append([kind, number, start, end])
        chosen = rng.choice(np.arange(1, households + 1), min(max(round(reach * households), 1), households),
                            replace=False)
        targets += [[kind, int(h), number] for h in np.sort(chosen)]
        upcs = [next_upc + i for i in range(max(min(n_upc, 40), 1))]
        next_upc += 1000
        for upc in upcs:
            size = max(min(round(n_coupon_rows / max(n_upc, 1)), 25), 1)
            coupons += [[upc, int(p), number] for p in np.sort(rng.choice(product_id, size, replace=False))]
        last = min(end, LAST_DAY)
        seen = set()
        for _ in range(round((redeem or 0) * len(chosen))):
            r = (int(rng.choice(chosen)), int(rng.integers(start, max(last, start) + 1)),
                 int(rng.choice(upcs)), number)
            if r not in seen:
                seen.add(r)
                redemptions.append(list(r))
    tables["campaign_desc"], tables["campaign_table"] = descs, targets
    tables["coupon"], tables["coupon_redempt"] = coupons, redemptions

    # weekly promotions: unique product x store x week
    total = scale["causal_rows"]
    keys = np.unique(np.stack([product_id[rng.choice(n, total, p=popularity)], rng.choice(stores, total),
                               rng.integers(9, 102, total)], axis=1), axis=0)
    promos = profile["promotions"]
    pick = weighted(rng, [r[2] for r in promos], len(keys))
    tables["causal_data"] = [[int(a), int(b), int(c), promos[i][0], promos[i][1]]
                             for (a, b, c), i in zip(keys, pick)]

    for name, spec in TABLES.items():
        write_csv(out / f"{name}.csv", spec.columns, tables[name])

    # what the source system declares: valid domains and control totals of the delivery
    domains = {f"{name}.{c}": sorted({str(r[spec.columns.index(c)]) for r in tables[name]} - {""})
               for name, spec in TABLES.items() for c in spec.categories}
    totals = {}
    for name, spec in TABLES.items():
        if spec.partition:
            at = [spec.columns.index(c) for c in spec.partition]
            count = Counter(tuple(int(r[i]) for i in at) for r in tables[name])
            totals[name] = [list(k) + [v] for k, v in sorted(count.items())]
    (out / "contract.json").write_text(json.dumps(domains), encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps(totals), encoding="utf-8")

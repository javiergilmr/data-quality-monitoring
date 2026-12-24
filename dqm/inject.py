"""Creates the dirty dataset from the clean one and records every anomaly (the ground truth)."""
import csv
import json
import shutil
from pathlib import Path

import numpy as np

from .generate import write_csv
from .schema import TABLES

GROUND_TRUTH = ["anomaly_id", "anomaly_type", "table_name", "row_number", "column_name",
                "partition_key", "original_value", "injected_value"]
ROW_TYPES = ["duplicate_record", "null_value", "invalid_type", "orphan_fk", "invalid_date",
             "incorrect_price", "invalid_quantity", "inconsistent_category", "unexpected_value"]
ALL_TYPES = ROW_TYPES + ["missing_record", "schema_change"]


def pick(rng, options):
    return options[rng.integers(len(options))]


def eligible_columns(name, kind):
    t = TABLES[name]
    # keys of dimensions are left intact, so that one error doesn't cascade into thousands of orphans
    protected = () if t.fact else t.key
    return {
        "duplicate_record": ["*"],
        "null_value": [c for c in t.required if c not in protected],
        "invalid_type": [c for c in t.ints + t.decimals if c not in protected],
        "orphan_fk": list(t.refs),
        "invalid_date": list(t.days) + list(t.weeks),
        "incorrect_price": ["SALES_VALUE"] if name == "transaction_data" else [],
        "invalid_quantity": ["QUANTITY"] if name == "transaction_data" else [],
        "inconsistent_category": list(t.categories),
        "unexpected_value": list(t.categories) + (["TRANS_TIME"] if name == "transaction_data" else []),
    }[kind]


def corrupt(rng, table, kind, column, value):
    """Returns the corrupted value, or None when this cell can't carry this anomaly."""
    if kind == "null_value":
        return "" if value != "" else None
    if value == "":
        return None
    if kind == "invalid_type":
        return pick(rng, ["abc", "N/A", "#REF!", f"${value}", f"{value}x"])
    if kind == "orphan_fk":
        return str(990_000_000 + int(rng.integers(1_000_000)))
    if kind == "invalid_date":
        options = ["0", "-5", "9999", "2024-02-30"]
        if table == "transaction_data":     # DAY and WEEK_NO check each other, so a plausible value is still wrong
            options.append(str(int(value) + int(pick(rng, [-60, 45]))))
        return pick(rng, options)
    if kind == "incorrect_price":   # from obvious to subtle: x1.4 is meant to be hard to catch
        return f"{float(value) * pick(rng, [100, 10, -1, 4, 1.4]):.2f}"
    if kind == "invalid_quantity":
        q = int(value)
        return str(pick(rng, [-q, 0, q * 100, q * 1000, q * 4]))
    if kind == "inconsistent_category":
        options = [v for v in (value.lower(), value.upper(), f" {value}", f"{value}  ", f"{value}.") if v != value]
        return pick(rng, options)
    if kind == "unexpected_value":
        if column == "TRANS_TIME":
            return pick(rng, ["2575", "9999", "2460"])
        return pick(rng, ["UNKNOWN??", "TEST", "ZZ", "#"])
    raise ValueError(kind)


def change_schema(rng, name, header, rows):
    """Renames, drops, adds or reorders a column. Returns (header, rows, record)."""
    t = TABLES[name]
    kinds = ["rename", "add", "reorder"] + (["drop"] if t.optional else [])
    kind = pick(rng, kinds)
    if kind == "rename":
        i = int(rng.integers(len(header)))
        new = pick(rng, [f"{header[i]}_v2", f"src_{header[i]}", header[i].replace("_", "").title() + "Col"])
        record = (header[i], header[i], new)
        header[i] = new
    elif kind == "drop":
        i = header.index(pick(rng, list(t.optional)))
        record = (header[i], header[i], "")
        del header[i]
        for r in rows:
            del r[i]
    elif kind == "add":
        record = ("LOAD_FLAG", "", "LOAD_FLAG")
        header.append("LOAD_FLAG")
        for r in rows:
            r.append("Y")
    else:
        order = list(range(len(header)))
        order = order[1:] + order[:1]
        record = ("*", ",".join(header), ",".join(header[i] for i in order))
        header[:] = [header[i] for i in order]
        rows = [[r[i] for i in order] for r in rows]
    return header, rows, record


def inject(clean: Path, dirty: Path, rates: dict, seed: int) -> None:
    clean, dirty = Path(clean), Path(dirty)
    unknown = set(rates) - set(ALL_TYPES)
    if unknown:
        raise ValueError(f"Unknown anomaly types: {', '.join(sorted(unknown))}")
    if any(not 0 <= v <= 1 for v in rates.values()):
        raise ValueError("Rates must be between 0 and 1")
    if clean.resolve() == dirty.resolve():
        raise ValueError("The dirty folder must differ from the clean one")
    rng = np.random.default_rng(seed)
    dirty.mkdir(parents=True, exist_ok=True)
    for f in ("contract.json", "manifest.json"):
        shutil.copy(clean / f, dirty / f)
    truth = []

    def record(kind, table, row="", column="", partition="", original="", injected=""):
        truth.append([len(truth) + 1, kind, table, row, column, partition, original, injected])

    changed = int(np.ceil(rates.get("schema_change", 0) * len(TABLES) - 1e-9))
    schema_tables = set(rng.choice(list(TABLES), changed, replace=False).tolist())

    for name, spec in TABLES.items():
        with open(clean / f"{name}.csv", newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            header = next(reader)
            rows = list(reader)
        n = len(rows)
        free = rng.permutation(n).tolist()      # each row is used by one anomaly at most
        missing, duplicates, edits = set(), set(), {}

        if spec.partition:
            for _ in range(round(rates.get("missing_record", 0) * n)):
                missing.add(free.pop())
        for kind in ROW_TYPES:
            columns = eligible_columns(name, kind)
            wanted = round(rates.get(kind, 0) * n) if columns else 0
            while wanted and free:
                i = free.pop()
                if kind == "duplicate_record":
                    duplicates.add(i)
                else:
                    column = pick(rng, columns)
                    at = header.index(column)
                    new = corrupt(rng, name, kind, column, rows[i][at])
                    if new is None or new == rows[i][at]:
                        continue
                    edits[i] = (kind, column, rows[i][at], new)
                wanted -= 1

        for i in sorted(missing):
            key = "|".join(rows[i][header.index(c)] for c in spec.partition)
            record("missing_record", name, partition=key, original=",".join(rows[i]))
        out = []
        for i, row in enumerate(rows):
            if i in missing:
                continue
            if i in edits:
                kind, column, old, new = edits[i]
                row = list(row)
                row[header.index(column)] = new
                record(kind, name, len(out) + 1, column, original=old, injected=new)
            out.append(row)
            if i in duplicates:
                out.append(list(row))           # the second copy is the anomaly
                record("duplicate_record", name, len(out), "*")

        if name in schema_tables:
            header, out, (column, old, new) = change_schema(rng, name, header, out)
            if new == "":   # errors planted in a dropped column no longer exist in the delivery
                truth[:] = [t for t in truth if (t[2], t[4]) != (name, column)]
            record("schema_change", name, column=column, original=old, injected=new)
        write_csv(dirty / f"{name}.csv", header, out)

    truth = [[i, *t[1:]] for i, t in enumerate(truth, 1)]
    write_csv(dirty.parent / "ground_truth.csv", GROUND_TRUTH, truth)

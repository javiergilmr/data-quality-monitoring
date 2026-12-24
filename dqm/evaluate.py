"""Scores the engine's findings against the ground truth."""
from .engine import lit
from .inject import ALL_TYPES


def score(tp, fp, fn) -> dict:
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}


def evaluate(con, ground_truth) -> dict:
    """Unit of a match: (table, row, type) for row anomalies, (table, column) for schema changes,
    (table, control partition) for missing records."""
    con.execute(f"""create or replace table truth as select * from read_csv({lit(ground_truth.as_posix())},
        header=true, all_varchar=true, delim=',', quote='"', nullstr='')""")

    def compare(expected, found):
        return con.execute(f"""with e as (select distinct * from ({expected})), f as (select distinct * from ({found}))
            select (select count(*) from (select * from e intersect select * from f)),
                   (select count(*) from (select * from f except select * from e)),
                   (select count(*) from (select * from e except select * from f))""").fetchone()

    unit = {"schema_change": "table_name, column_name", "missing_record": "table_name, partition_key"}
    by_type = {}
    for kind in ALL_TYPES:
        cols = unit.get(kind, "table_name, cast(row_number as bigint)")
        by_type[kind] = score(*compare(f"select {cols} from truth where anomaly_type = '{kind}'",
                                       f"select {cols} from findings where anomaly_type = '{kind}'"))
    rows = "select table_name, cast(row_number as bigint) from {} where row_number is not null"
    overall = [sum(by_type[k][m] for k in ALL_TYPES) for m in ("tp", "fp", "fn")]
    return {"by_type": by_type, "overall": score(*overall),
            "row_detection": score(*compare(rows.format("truth"), rows.format("findings")))}

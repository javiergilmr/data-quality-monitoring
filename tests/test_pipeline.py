"""End to end on a tiny hand-written profile, so the tests run without the reference dataset."""
import csv
import hashlib
import json

import pytest

from dqm.__main__ import run
from dqm.engine import match_schema
from dqm.evaluate import score
from dqm.inject import ALL_TYPES, inject
from dqm.profile import QUANTILES, build_profile
from dqm.schema import DEMOGRAPHIC_CATEGORIES, TABLES

flat = lambda low, high: [low + (high - low) * p for p in QUANTILES]
PROFILE = {
    "catalogue": [["GROCERY", "BREAD", "BREAD:WHEAT", "National", 5, 50],
                  ["PRODUCE", "APPLES", "APPLES:RED", "Private", 3, 30]],
    "sizes": ["1 LB", "12 OZ"],
    "commodity": {"BREAD": {"price": flat(2, 3), "quantity": flat(1, 3)},
                  "APPLES": {"price": flat(1, 2), "quantity": flat(1, 4)}},
    "popularity": flat(5, 50), "baskets_per_household": flat(20, 40), "lines_per_basket": flat(2, 8),
    "day_weights": [[d, 1] for d in range(1, 712)], "hours": [["0900", 1], ["1730", 2]],
    "discounts": {"share": [0.4, 0.02, 0.01], "depth": flat(0.05, 0.3)},
    "demographics": {c: [["a", 2], ["b", 1]] for c in DEMOGRAPHIC_CATEGORIES},
    "demographic_share": 0.5,
    "campaigns": [["TypeA", 200, 260, 0.5, 5, 20, 0.3], ["TypeB", 300, 340, 0.3, 3, 12, 0.2]],
    "promotions": [["0", "A", 5], ["5", "0", 2], ["A", "D", 1]],
}
RATES = {t: 0.01 for t in ALL_TYPES} | {"schema_change": 0.5}
CONFIG = {"scale": {"seed": 7, "households": 100, "stores": 5, "products": 100, "causal_rows": 3000},
          "anomalies": RATES}


def digest(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.glob("*.csv"))}


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    work = tmp_path_factory.mktemp("work")
    return work, run(PROFILE, CONFIG, work, work / "report.html")


def test_clean_data_has_no_findings(result):
    assert result[1]["context"]["clean_findings"] == 0


def test_no_anomalies_means_identical_data(result, tmp_path):
    data = result[0] / "datasets"
    inject(data / "clean", tmp_path / "dirty", {}, 7)
    assert digest(tmp_path / "dirty") == digest(data / "clean")


def test_injection_is_reproducible_and_leaves_clean_untouched(result, tmp_path):
    data = result[0] / "datasets"
    before = digest(data / "clean")
    inject(data / "clean", tmp_path / "dirty", RATES, 7)
    assert digest(tmp_path / "dirty") == digest(data / "dirty")
    assert digest(data / "clean") == before


def test_ground_truth_points_at_the_injected_values(result):
    data = result[0] / "datasets"
    with open(data / "ground_truth.csv", newline="", encoding="utf-8") as f:
        truth = list(csv.DictReader(f))
    changed = {t["table_name"] for t in truth if t["anomaly_type"] == "schema_change"}
    checked = 0
    for name in set(TABLES) - changed:
        with open(data / "dirty" / f"{name}.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        for t in truth:
            if t["table_name"] == name and t["column_name"] not in ("", "*"):
                assert rows[int(t["row_number"]) - 1][t["column_name"]] == t["injected_value"]
                checked += 1
    assert checked > 0


@pytest.mark.parametrize("kind", ["duplicate_record", "null_value", "invalid_type", "orphan_fk", "schema_change"])
def test_structural_anomalies_are_found(result, kind):
    assert result[1]["metrics"]["by_type"][kind]["recall"] > 0.95


def test_score():
    assert score(3, 1, 2)["precision"] == 0.75
    assert score(3, 1, 2)["recall"] == 0.6
    assert score(0, 0, 0)["precision"] is None


def test_schema_drift():
    mapping, findings = match_schema(("COUPON_UPC", "PRODUCT_ID"), ["PRODUCT_ID", "CouponupcCol"])
    assert mapping["COUPON_UPC"] == "CouponupcCol" and findings == [("COUPON_UPC", "column renamed to CouponupcCol")]


def test_invalid_rate_is_rejected(result, tmp_path):
    with pytest.raises(ValueError):
        inject(result[0] / "datasets" / "clean", tmp_path / "d", {"null_value": 2}, 1)


def test_profile_refuses_to_write_into_the_source(tmp_path):
    with pytest.raises(ValueError):
        build_profile(tmp_path, tmp_path / "profile.json")

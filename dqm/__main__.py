"""Command line: python -m dqm {profile,run}."""
import argparse
import json
import os
import tomllib
from pathlib import Path

from .engine import validate
from .evaluate import evaluate
from .generate import generate
from .gold import kpis
from .inject import inject
from .profile import build_profile
from .report import render

ROOT = Path(__file__).resolve().parent.parent


def run(profile: dict, config: dict, work: Path, report: Path) -> dict:
    data = work / "datasets"
    generate(profile, config["scale"], data / "clean")
    inject(data / "clean", data / "dirty", config["anomalies"], config["scale"]["seed"])
    clean = validate(data / "clean", work / "layers" / "clean")
    dirty = validate(data / "dirty", work / "layers" / "dirty")
    metrics = evaluate(dirty, data / "ground_truth.csv")
    scenarios = {"clean": kpis(clean, "silver_"), "before": kpis(dirty, "raw_"), "after": kpis(dirty, "silver_")}
    context = {"seed": config["scale"]["seed"], "households": config["scale"]["households"],
               "anomalies": dirty.execute("select count(*) from truth").fetchone()[0],
               "clean_findings": clean.execute("select count(*) from findings").fetchone()[0]}
    gold = work / "layers" / "gold"
    gold.mkdir(parents=True, exist_ok=True)
    result = {"scenarios": scenarios, "metrics": metrics, "context": context}
    (gold / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    render(report, scenarios, metrics, context)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(prog="dqm")
    parser.add_argument("command", choices=["profile", "run"])
    parser.add_argument("--config", type=Path, default=ROOT / "config" / "pipeline.toml")
    parser.add_argument("--rate", action="append", default=[], metavar="TYPE=VALUE",
                        help="override an anomaly rate, e.g. --rate null_value=0.05")
    args = parser.parse_args()
    config = tomllib.loads(args.config.read_text(encoding="utf-8"))
    for item in args.rate:
        name, _, value = item.partition("=")
        config["anomalies"][name] = float(value)
    profile_path = ROOT / "data" / "profile" / "profile.json"
    if args.command == "profile":
        build_profile(Path(os.environ.get("DQM_SOURCE_DIR") or config["source"]["dir"]), profile_path)
        print(f"Profile written to {profile_path}")
        return
    if not profile_path.exists():
        parser.error("No profile yet. Run: python -m dqm profile")
    report = ROOT / "reports" / "before_after.html"
    result = run(json.loads(profile_path.read_text(encoding="utf-8")), config, ROOT / "data", report)
    print(f"Findings on clean data: {result['context']['clean_findings']}")
    print(f"{'anomaly':24}{'tp':>8}{'fp':>8}{'fn':>8}{'precision':>11}{'recall':>9}")
    for name, m in [*result["metrics"]["by_type"].items(), ("TOTAL", result["metrics"]["overall"])]:
        fmt = lambda v: "-" if v is None else f"{v:.3f}"
        print(f"{name:24}{m['tp']:>8}{m['fp']:>8}{m['fn']:>8}{fmt(m['precision']):>11}{fmt(m['recall']):>9}")
    for name, s in result["scenarios"].items():
        print(f"{name:7} sales={s['sales']:,.0f} lines={s['lines']:,} departments={len(s['departments'])}")
    print(f"Report: {report}")


if __name__ == "__main__":
    main()

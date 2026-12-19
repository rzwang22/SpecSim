"""Single active batch with explicit synthetic verification shapes."""
import argparse
from pathlib import Path

from .batches import simulate
from .e001 import encode
from .experiment_config import load_cases


def trials(cases):
    seen = set()
    for case in cases:
        common = {key: case[key] for key in ("requests", "m", "d", "x", "y")}
        for model in case["models"]:
            rate = {k: v for k, v in model.items() if k != "id"}
            group = case["id"] + "-" + model["id"]
            variants = [("ar_single", dict(mode="ar_single"))]
            variants.extend((f"{p}-B{b}", dict(mode="single", selector=p, batch_budget=b))
                            for p in case["policies"] for b in case["budgets"])
            for variant, options in variants:
                key = f"{group}-{variant}"
                if key in seen:
                    raise ValueError(f"ambiguous combination of case/model IDs: {key}")
                seen.add(key)
                yield dict(case_id=key, v=rate, **common, **options)


def run(config, directory):
    if directory.exists():
        raise FileExistsError(f"output already exists: {directory}")
    cases = load_cases(config.read_bytes(), shaped=True)
    events, registrations = [], []
    plans = list(trials(cases))  # Only controls. Steps arise at real completions.
    for plan in plans:
        order = []
        events.extend(simulate(**plan, registrations=order))
        registrations.extend(dict(case_id=plan["case_id"], seq=i, **entry)
                             for i, entry in enumerate(order, 1))
    directory.mkdir(parents=True, exist_ok=False)
    effective = dict(version=1, unit="us", cases=cases)
    (directory / "effective.json").write_text(encode(effective) + "\n", encoding="utf-8")
    for filename, records in (("events", events), ("registrations", registrations)):
        with (directory / f"{filename}.jsonl").open("w", encoding="utf-8", newline="") as out:
            for record in records:
                out.write(encode(record) + "\n")
    print(f"{len(plans)} trials, {len(events)} events, {len(registrations)} processes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        run(args.config, args.output_dir)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

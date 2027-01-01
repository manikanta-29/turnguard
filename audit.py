"""Re-score synthetic agent traces without trusting the run's verdict."""
import json
import sys
from pathlib import Path
from collections import Counter

from evaluate import assess
from scenarios import CASES


def audit(rows):
    suite = {case.name:case for case in CASES}
    counts = Counter(row["name"] for row in rows)
    if set(counts) != set(suite) or len(set(counts.values())) != 1:
        raise ValueError("Require the same positive number of runs for each scenario")
    failures = []
    for i, row in enumerate(rows, 1):
        case = suite[row["name"]]
        trace = row["trace"]
        for step, event in zip(trace, case.events):
            if not isinstance(step["action"], str) or not isinstance(step["visits"], list):
                raise ValueError("Invalid observation")
            if not all(isinstance(slot, str) for slot in step["visits"]):
                raise ValueError("Invalid appointment list")
            if isinstance(event, bytes):
                matches = step["input"] == f"PCM {len(event)} bytes"
            else:
                matches = json.loads(step["input"]) == event
            if not matches:
                raise ValueError(f"Wrong event for {case.name} in run {i}")
        errors = assess(case, trace)
        if errors:
            failures.append(dict(row=i, scenario=case.name, errors=errors))
    return dict(verdict="HOLD" if failures else "REVIEW", calls=len(rows), failures=failures)


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))
    result = audit(data[sys.argv[2]]["rows"])
    print(json.dumps(result, indent=2))
    sys.exit(int(result["verdict"] == "HOLD"))

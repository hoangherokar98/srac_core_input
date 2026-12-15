"""Check a single fresh PIJ case or a COREBN run using files from one run."""
import argparse
import json
import math
from pathlib import Path
import re

BAD = re.compile(
    r"ERROR\s+STOP|UNEXPECTED END OF INPUT|DEFINED LENGTH OVER|"
    r"\b(?:READ|WRITE|OPEN|CLOSE)\s+(?:MACRO\s+)?ERROR|ECODE\s*=\s*[1-9]|"
    r"NEGATIVE FLUX|NOT CONVERGED|FORTRAN RUNTIME ERROR|SEGMENTATION FAULT|"
    r"\b(?:S?NAN|INF(?:INITY)?)\b(?<!K-INF)", re.I)
PAIR = re.compile(r"K-EFF\s*=\s*([\d.]+)\s+K-INF\s*=\s*([\d.]+)")
STATE = re.compile(r"CONVERGENCE INDICATION[^\n]*?\bK\s+([\d.]+)")


def check(mode, logs, output, returncode, case=None, states=None):
    errors = []
    if returncode != 0:
        errors.append(f"exit={returncode}")
    texts = []
    for path in logs:
        text = path.read_text(encoding="ascii", errors="replace")
        texts.append(text)
        for i, line in enumerate(text.splitlines(), 1):
            if BAD.search(line):
                errors.append(f"{path.name}:{i} {line.strip()[:150]}")
    if mode == "srac":
        if not case or not re.fullmatch("[A-Za-z0-9]{4}", case):
            raise ValueError("Provide four-character --case")
        marker = "END OF SRAC CALCULATION"
        files = [output / name for name in ("CONTA000", case+"A010", case+"A01N", case+"A01Z")]
        values = PAIR.findall(texts[1])
        expected = 1
    else:
        if not states or states < 1:
            raise ValueError("Provide positive --states")
        marker = "END OF COREBN CALCULATION"
        files = [output]
        values = [(k,) for k in STATE.findall(texts[1])]
        expected = states
    if max(t.count(marker) for t in texts[:2]) != 1:
        errors.append("Missing or repeated " + marker)
    for f in files:
        if not f.is_file() or f.stat().st_size == 0:
            errors.append(f"Missing or empty: {f}")
    if len(values) != expected:
        errors.append(f"Expected {expected} records, found {len(values)}")
    for row in values:
        if not all(math.isfinite(float(v)) and float(v) > 0 for v in row):
            errors.append("Invalid eigenvalue")
    return {"status": "CHECK_LOG" if errors else "EXECUTION_PASS",
            "issues": errors[:12], "issue_count": len(errors), "printed": values}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("srac", "corebn"))
    parser.add_argument("logs", nargs="+", type=Path, help="06 99 [stderr ...]")
    parser.add_argument("--output", type=Path, required=True, help="MACRO directory or EO1C")
    parser.add_argument("--exit-code", required=True, type=int)
    parser.add_argument("--case")
    parser.add_argument("--states", type=int)
    args = parser.parse_args()
    if len(args.logs) < 2:
        parser.error("Provide 06 and 99 logs in order")
    try:
        result = check(args.mode, args.logs, args.output, args.exit_code, args.case, args.states)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    raise SystemExit(int(bool(result["issues"])))


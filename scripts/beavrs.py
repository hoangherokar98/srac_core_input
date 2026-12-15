"""Inventory BEAVRS C1 loading and axial coverage. No solver required."""
import argparse
import csv
import json
from pathlib import Path


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def audit(root):
    mapping = rows(root / "assembly_map.csv")
    intervals = rows(root / "assemblies" / "axial_intervals.csv")
    positions = {r["position"] for r in mapping}
    coords = {(int(r["row"]), int(r["column"])) for r in mapping}
    if len(positions) != 193 or len(coords) != 193 or len(mapping) != 193:
        raise ValueError("Expected 193 unique assemblies and coordinates")
    if not all(1 <= x <= 15 and 1 <= y <= 15 for x, y in coords):
        raise ValueError("Outside 15x15 loading grid")
    if len(intervals) != 34:
        raise ValueError("Expected 34 project axial intervals")
    previous = None
    missing = []
    for i, row in enumerate(intervals, 1):
        low, high = float(row["z_bottom_cm"]), float(row["z_top_cm"])
        if not low < high or (previous is not None and previous != low):
            raise ValueError(f"Invalid axial bounds at interval {i}")
        previous = high
        if not row["srac_case_ids"].strip():
            missing.append(i)
    return {"assemblies": len(mapping), "intervals": len(intervals),
            "unassigned_intervals": missing, "status": "INCOMPLETE" if missing else "MAP_ONLY"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    try:
        result = audit(args.root)
    except (ValueError, OSError, KeyError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    raise SystemExit(int(bool(result["unassigned_intervals"])))


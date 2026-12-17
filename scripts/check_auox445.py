"""Check a supplied classic AUOX445 assembly deck without running SRAC."""
import argparse
import hashlib
import json
from pathlib import Path

import classic
import pij_template


def check(path):
    # Short relative paths keep the expanded legacy cards within 72 columns.
    paths = {"SRACLIB_DIR": "lib", "PDS_DIR": "pds", "NOW_DIR": ".", "XDR": "macro"}
    data = classic.extract(path)
    original = classic.render(data, [], paths)
    _, report = pij_template.build(data, {"paths": paths}, preview=True)
    fields = report["fields"]
    if not report["rings"] or report["cases"] != 14:
        raise ValueError("Expected the AUOX445 IGT 16 assembly deck with 14 cases")
    expected = {
        "XU050000": "1.05289E-03", "XU080000": "2.23220E-02", "XO060000": "4.67498E-02"
    }
    changes = {}
    headers = []
    for material in ("A004X04X", "A005X05X"):
        prefix = f"A0A8.{material}"
        header = fields[prefix + ".temperature_K"]
        if pij_template.number(header[1]) != 900:
            raise ValueError(f"Expected 900 K for {material}")
        headers.append(header[2].encode("ascii"))
        changes[prefix + ".temperature_K"] = "950"
        for isotope, density in expected.items():
            actual = fields[prefix + ".density." + isotope][1]
            if pij_template.number(actual) != pij_template.number(density):
                raise ValueError(f"Unexpected density for {material}/{isotope}")

    result, changed = pij_template.build(data, {"paths": paths, "set": changes})
    expected_bytes = original
    for header in headers:
        if expected_bytes.count(header) != 1:
            raise ValueError("Material header is ambiguous")
        expected_bytes = expected_bytes.replace(header, header.replace(b"900.00", b"950.00"))
    if result != expected_bytes or len(changed["edits"]) != 2:
        raise ValueError("AUOX445 benchmark mismatch")
    return {"input_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), **changed}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("template", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(check(args.template), ensure_ascii=False, indent=2))
    except (KeyError, ValueError, OSError) as exc:
        parser.exit(1, str(exc) + "\n")

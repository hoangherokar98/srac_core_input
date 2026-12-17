"""Inspect and edit named PIJ fields in an existing classic deck."""
import argparse
import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml
import classic
from deck import SRAC, StrictLoader
from srac_validator import validate_srac_lines

ASSETS = Path(__file__).resolve().parents[1] / "assets"
TEST_HASH = "b1b04e7e02f8d8d092b43a66be9bde04a1a5fb7165a56d569bce216f4243afec"


class RequestLoader(StrictLoader):
    """Keep numeric tokens exact until checked against the template."""


for tag in ("int", "float"):
    RequestLoader.add_constructor("tag:yaml.org,2002:" + tag, RequestLoader.construct_scalar)


def template(name):
    if name == "Test":
        path, digest = ASSETS / "Test.inp", TEST_HASH
    elif name in ("A0A8", "B0A8", "C0A8"):
        path = ASSETS / "SMR37" / (name + ".inp")
        hashes = dict(line.split()[::-1] for line in (path.parent / "SHA256SUMS").read_text().splitlines())
        digest = hashes[path.name]
    else:
        return classic.extract(Path(name))
    data = classic.extract(path)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Reference hash mismatch: {name}")
    return data


def number(text):
    value = Decimal(str(text).upper().replace("D", "E"))
    if not value.is_finite() or (value and abs(value.adjusted()) > 308):
        raise ValueError("Nonfinite value")
    return value


def formatted(old, value):
    if number(old) == value:
        return old
    mantissa, separator, exponent = re.fullmatch(
        r"([+-]?\d*\.?\d+)([eEdD]?)([+-]?\d*)", old).groups()
    places = len(mantissa.partition(".")[2])
    if separator:
        power = value.adjusted() if value else 0
        if mantissa.startswith("0.") and value:
            power += 1
        digits = len(exponent.lstrip("+-"))
        sign = "-" if power < 0 else "+" if exponent.startswith(("+", "-")) else ""
        result = f"{value.scaleb(-power):.{places}f}{separator}{sign}{abs(power):0{digits}d}"
    else:
        result = f"{value:.{places}f}"
    if len(result) > len(old) or number(result) != value:
        raise ValueError(f"Cannot represent {value} exactly in field {old}")
    return result.rjust(len(old))


def tokens(line):
    return list(re.finditer(r"\S+", re.split(r"[&/]", line, 1)[0]))


def inspect(data):
    lines = data.decode("ascii").splitlines()
    trace = []
    diagnostics, meta = validate_srac_lines(lines, SRAC, "sracMax", trace=trace)
    errors = [d.format() for d in diagnostics if d.severity == "ERROR"]
    if errors:
        raise ValueError("\n".join(errors[:4]))
    if not trace or len(trace) != meta["cases"] or "igt" not in trace[0]:
        raise ValueError("Expected PIJ geometry in first case")
    fields = {}
    groups = []
    rings = []

    def register(key, line, token, parsed):
        text = token.group()
        if token.end() > 72 or not re.fullmatch(r"\d+\.?\d*(?:[eEdD][+-]?\d+)?", text):
            raise ValueError(f"Unsupported numeric layout at line {line}: {text}")
        if float(number(text)) != parsed or key in fields:
            raise ValueError(f"Ambiguous field {key} at line {line}")
        fields[key] = (line, token.start()+1, text)

    for case in trace:
        if "igt" not in case:
            continue
        prefix = case["id"]
        for mat in case["materials"]:
            if not mat["isotopes"]:
                continue
            key = prefix + "." + mat["name"]
            n = mat["line"]
            header = tokens(lines[n-1])
            if len(header) != 6 or header[0].group() != mat["name"]:
                raise ValueError(f"Unsupported material header at line {n}")
            register(key + ".temperature_K", n, header[3], mat["temp"])
            for row, isotope, density in mat["isotopes"]:
                parts = tokens(lines[row-1])
                if len(parts) != 4 or parts[0].group() != isotope:
                    raise ValueError(f"Unsupported isotope card at line {row}")
                register(key + ".density." + isotope, row, parts[3], density)

        if case["igt"] == 4:
            n, rx = case["rx"]
            parts = tokens(lines[n-1])
            if len(parts) == len(rx):
                group = []
                for i, token in enumerate(parts):
                    key = f"{prefix}.rx_cm.{i}"
                    register(key, n, token, rx[i])
                    group.append(key)
                groups.append(group)
        if case["igt"] == 16 and "rings" in case:
            start, stop, width, values = case["rings"]
            offset = 0
            for n in range(start, stop):
                line = lines[n-1]
                if line.startswith("*") or not line.strip():
                    continue
                match = re.fullmatch(r"\s*(\d+)\(([^()]*)\)\s*(?:[&/].*)?", line)
                if not match or len(match[2].split()) != width or int(match[1]) < 1:
                    raise ValueError(f"Unsupported PIJ ring layout at line {n}")
                group = []
                for i, token in enumerate(re.compile(r"\S+").finditer(line, match.start(2), match.end(2))):
                    key = f"{prefix}.rings_cm.{offset//width+1}.{i}"
                    register(key, n, token, values[offset+i])
                    group.append(key)
                offset += int(match[1])*width
                groups.append(group)
                rings.append({"case": prefix, "repeat": int(match[1]), "keys": group,
                              "cm": [fields[key][2] for key in group], "line": n})
            if offset != len(values):
                raise ValueError("Ring count mismatch")
    if not fields:
        raise ValueError("No editable PIJ fields")
    for group in groups:
        radii = [number(fields[k][2]) for k in group]
        if radii[0] != 0 or any(x >= y for x, y in zip(radii, radii[1:])):
            raise ValueError(f"Check ordered radial boundaries: {group}")
    return fields, [d.format() for d in diagnostics], meta["cases"], rings


def select_rings(rings, selectors, changes):
    """Edit complete repeated groups with an explicit expected physical slot count."""
    if not isinstance(selectors, list):
        raise ValueError("Expected a list of ring selections")
    for selector in selectors:
        if not isinstance(selector, dict) or set(selector) != {"case", "from_cm", "to_cm", "count"}:
            raise ValueError("Expected case, from_cm, to_cm and count")
        old, new = selector["from_cm"], selector["to_cm"]
        if not isinstance(old, list) or not isinstance(new, list) or len(old) != len(new):
            raise ValueError("Changing the number of rings requires a different template")
        matches = [group for group in rings if group["case"] == selector["case"]
                   and list(map(number, group["cm"])) == list(map(number, old))]
        count = sum(group["repeat"] for group in matches)
        if not count or str(count) != str(selector["count"]):
            raise ValueError(f"Matched {count} modeled pins, check scope")
        for group in matches:
            for key, value in zip(group["keys"], new):
                if key in changes:
                    raise ValueError(f"Overlapping changes to {key}")
                changes[key] = value


def build(data, request, preview=False):
    if not isinstance(request, dict) or request.keys() - {"paths", "set", "rings"}:
        raise ValueError("Expected paths, set and/or rings")
    changes = request.get("set", {})
    if not isinstance(changes, dict):
        raise ValueError("Expected a mapping of named fields")
    changes = changes.copy()
    source = classic.render(data, [], request.get("paths", {}))
    fields, warnings, count, rings = inspect(source)
    lines = source.decode("ascii").splitlines()
    report = {"cases": count, "warning_count": len(warnings), "warnings": warnings[:4],
              "check": "PIJ_FIELDS_CHECKED"}
    if preview:
        report["rings"] = rings
        report["fields"] = {k: [n, old, lines[n-1]] for k, (n, col, old) in fields.items()
                            if ".rings_cm." not in k}
        return source, report
    select_rings(rings, request.get("rings", []), changes)
    if not changes:
        raise ValueError("Specify named fields to change")
    edits = []
    expected = fields.copy()
    for key, raw in changes.items():
        if key not in fields:
            raise ValueError(f"Unknown field: {key}")
        n, col, old = fields[key]
        value = number(raw)
        if value < 0 or (key.endswith(".temperature_K") and not value):
            raise ValueError(f"Invalid value: {key}")
        new = formatted(old, value)
        if new != old:
            edits.append([n, col, old, new])
            expected[key] = (n, col + len(new) - len(new.lstrip()), new.lstrip())
    result = classic.render(source, edits, {})
    actual, after, cases, _ = inspect(result)
    if expected != actual or count != cases or after != warnings:
        raise ValueError("Unexpected changes after reading back the PIJ deck")
    report["edits"] = edits
    return result, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("template")
    parser.add_argument("--request", type=Path)
    parser.add_argument("-o", type=Path)
    args = parser.parse_args()
    try:
        request = yaml.load(args.request.read_text(encoding="utf-8-sig"), Loader=RequestLoader) if args.request else {}
        result, report = build(template(args.template), request, preview=args.o is None)
        if args.o:
            if args.o.suffix.lower() != ".inp":
                raise ValueError("Expected .inp")
            with args.o.open("xb") as stream:
                stream.write(result)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except (ValueError, OSError, InvalidOperation, IndexError, NotImplementedError, yaml.YAMLError) as exc:
        parser.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    main()

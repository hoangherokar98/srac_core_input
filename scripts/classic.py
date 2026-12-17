"""Extract one legacy deck without executing shell. Columns count bytes from 1."""
import argparse
import json
import re
from pathlib import Path


class Missing(ValueError):
    pass


def extract(source):
    data = source.read_bytes()
    if source.suffix.lower() in (".sh", ".srac", ".csh") and (
            b"<<" in data or data.startswith(b"#!")):
        starts = list(re.finditer(rb"(?m)^[ \t]*cat[ \t]+-[ \t]+<<[ \t]*END_DATA\b[^\n]*\n", data))
        if len(starts) != 1:
            raise ValueError("Expected exactly one cat - << END_DATA block")
        body = data[starts[0].end():]
        end = re.search(rb"(?m)^END_DATA[ \t]*\r?$", body)
        if not end:
            raise ValueError("Missing END_DATA terminator")
        data = body[:end.start()]
    elif source.suffix.lower() not in (".inp", ".srac"):
        raise ValueError("Expected .inp, .srac or a supported shell template")
    if not data.strip() or b"\x00" in data or data.startswith(b"#!"):
        raise ValueError("Invalid input template")
    return data


def render(data, edits, paths):
    lines = data.splitlines(keepends=True)
    if not isinstance(edits, list) or not isinstance(paths, dict):
        raise ValueError("Expected edits list and paths object")
    spans = {}
    for edit in edits:
        if not isinstance(edit, list) or len(edit) != 4:
            raise ValueError("Expected [line, column, old, new]")
        n, col, old, new = edit
        if type(n) is not int or type(col) is not int or not 1 <= n <= len(lines) or col < 1:
            raise ValueError("Invalid line or column")
        if not all(isinstance(v, str) and v.isascii() and v.isprintable() and v.strip()
                   for v in (old, new)) or len(old) != len(new):
            raise ValueError(f"Line {n}: use an equal-width printable ASCII field")
        line = lines[n-1]
        start, stop = col-1, col-1+len(old)
        if line.lstrip().startswith(b"*") or line[start:stop] != old.encode():
            raise ValueError(f"Line {n}: comment or source field mismatch")
        if any(start < b and a < stop for a, b in spans.get(n, [])):
            raise ValueError(f"Line {n}: overlapping edits")
        spans.setdefault(n, []).append((start, stop))
        lines[n-1] = line[:start] + new.encode() + line[stop:]
    missing, used = set(), set()

    def substitute(m):
        key = (m[1] or m[2]).decode()
        used.add(key)
        if not paths.get(key):
            missing.add(key)
            return m[0]
        value = paths[key]
        if not isinstance(value, str) or not re.fullmatch(r"[-A-Za-z0-9_./+]+", value):
            raise ValueError(f"Invalid path for {key}")
        return value.encode()

    for i, line in enumerate(lines):
        if line.lstrip().startswith(b"*"):
            continue
        result = re.sub(rb"\$\{(\w+)\}|\$(\w+)", substitute, line)
        if b"\x60" in result or (b"$" in result and not missing):
            raise ValueError(f"Line {i+1}: unsupported shell expression")
        if line != result and len(result.rstrip()) > 72:
            raise ValueError(f"Line {i+1}: expanded path exceeds 72 columns")
        lines[i] = result
    if missing:
        raise Missing("Cần giá trị đường dẫn cho " + ", ".join(sorted(missing)))
    if paths.keys() - used:
        raise ValueError("Unused variable names in path mapping")
    return b"".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("template", type=Path)
    parser.add_argument("-o", required=True, type=Path)
    parser.add_argument("--changes", type=Path)
    parser.add_argument("--mode", required=True, choices=("srac", "hist", "corebn"))
    args = parser.parse_args()
    try:
        if args.o.suffix.lower() != ".inp":
            raise ValueError("Output must be .inp")
        cfg = json.loads(args.changes.read_text(encoding="utf-8-sig")) if args.changes else {}
        if not isinstance(cfg, dict) or cfg.keys() - {"edits", "paths"}:
            raise ValueError("Expected edits and/or paths")
        body = extract(args.template)
        result = render(body, cfg.get("edits", []), cfg.get("paths", {}))
        check = "layout_only"
        warnings = []
        if args.mode == "srac":
            from deck import SRAC, validate_srac_lines
            diagnostics, meta = validate_srac_lines(result.decode("ascii").splitlines(), SRAC, "sracMax")
            errors = [d.format() for d in diagnostics if d.severity == "ERROR"]
            if errors or not meta["cases"]:
                raise ValueError("\n".join(errors) or "No SRAC case")
            warnings = [d.format() for d in diagnostics]
            check = "SRAC_CHECKED"
        with args.o.open("xb") as f:
            f.write(result)
        print(json.dumps({"status": "READY", "check": check, "warnings": warnings,
                          "identical": body == result, "output": str(args.o)}))
    except (ValueError, OSError) as exc:
        print(json.dumps({"status": "NEED_DATA" if isinstance(exc, Missing) else "UNSUPPORTED",
                          "reason": str(exc)}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

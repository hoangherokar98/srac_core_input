"""Create checked input decks or inspect plain .inp files. Never run a solver."""
import argparse
import json
import re
from pathlib import Path
import yaml
from corebn_hist_generator import generate_hist_lines, generate_corebn_lines
from corebn_hist_validator import validate_hist_lines, validate_corebn_lines
from srac_generator import generate_srac_lines
from srac_validator import validate_srac_lines
from cross_validator import check_pair, require, unique

HERE = Path(__file__).resolve().parent
SRAC = str(HERE / "01_input_grammar.yaml")
CORE = str(HERE / "07_corebn_hist_grammar.yaml")


class StrictLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        if len(result) != len(node.value):
            raise ValueError(f"Duplicate YAML key near line {node.start_mark.line + 1}")
        return result


def load(path):
    return yaml.load(Path(path).read_text(encoding="utf-8-sig"), Loader=StrictLoader)


def inspect(lines, mode, profile="sracMax", init=None):
    require(any(line.strip() for line in lines), "Empty deck")
    for i, line in enumerate(lines, 1):
        require(line.isascii() and line.isprintable(), f"Line {i}: TAB/control/non-ASCII")
        if len(line.rstrip()) > 72 and not line.startswith("*"):
            require(" /" in line[:72], f"Line {i}: data beyond column 72")
        if mode == "srac" and re.match(r"^ +X[A-Z0-9]{7}\s+[-+0-9]", line):
            raise ValueError(f"Line {i}: check isotope ID in column 1")
    if mode == "srac":
        diagnostics, meta = validate_srac_lines(lines, SRAC, profile)
        require(meta["cases"] > 0 or diagnostics, "No SRAC case")
    elif mode == "hist":
        diagnostics, meta = validate_hist_lines(lines, CORE)
        require(meta["modules"] or diagnostics, "No HIST module")
    elif mode == "corebn":
        hints = {}
        if init:
            hints = {key + "_hint": init[key] for key in ("nmat", "igeom", "nregkb")}
        diagnostics, meta = validate_corebn_lines(lines, CORE, **hints)
        require([s.strip() for s in lines if s.strip() and not s.startswith("*")][-1] == "999",
                "COREBN: expected final CITATION 999")
    else:
        raise NotImplementedError(mode)
    if diagnostics:
        message = "\n".join(d.format() for d in diagnostics)
        if any(d.severity == "ERROR" for d in diagnostics):
            raise ValueError(message)
        raise NotImplementedError(message)
    return {"program": mode, "format": "FORMAT_PASS", "syntax": "SYNTAX_PASS",
            "lines": len(lines), "metadata": meta}


def render(cfg, hist=None):
    mode = cfg.get("program", "srac" if "cases" in cfg else "").lower()
    profile = cfg.get("profile", "srac100m")
    init = None
    if hist is not None:
        require(mode == "corebn" and hist["program"] == "hist", "Expected HIST + COREBN")
        render(hist)
        init = check_pair(hist, cfg)
    if mode == "srac":
        require(profile in ("srac100m", "sracMax"), "Unknown SRAC profile")
        for case in cfg["cases"]:
            require(len(case["controls"]) == 20, "Expected 20 IC flags")
            mats = case.get("materials", [])
            names = unique(mats, "name", "SRAC materials")
            if len({name[:4] for name in names}) != len(names):
                raise NotImplementedError("BMIC: shared material prefix requires review")
        lines = generate_srac_lines(cfg, load(SRAC))
    elif mode == "hist":
        lines = generate_hist_lines(cfg, load(CORE))
    elif mode == "corebn":
        ctrl = cfg["control"]
        for field, records in (("nofcor", "fuel_loading"), ("noccor", "control_rods")):
            count = len(cfg.get(records, []))
            require(ctrl.get(field, count) == count, f"{field}: expected {count}")
        size = ctrl["nsbstp"] + int(ctrl.get("irccn4", 1) != 0)
        for key in ("period_hours", "power_mwt"):
            require(len(cfg[key]) == size, f"{key}: expected {size} values")
        if init is None and (cfg.get("control_rods") or abs(ctrl.get("irccn6", 1)) == 3):
            raise NotImplementedError("Provide --hist for geometry and NMAT")
        lines = generate_corebn_lines(cfg, load(CORE))
    else:
        raise NotImplementedError(f"Unknown program {mode!r}")
    deck = "\n".join(lines) + "\n"
    report = inspect(deck.splitlines(), mode, profile, init)
    if init:
        report["registration"] = "CONSISTENCY_PASS"
    return deck, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--hist", type=Path, help="HIST initialization YAML for COREBN YAML")
    parser.add_argument("--check", choices=["hist", "corebn", "srac"], help="Check plain input")
    parser.add_argument("--profile", choices=["sracMax", "srac100m"], default="sracMax")
    parser.add_argument("-o", type=Path, help="New deck path, never overwrite")
    args = parser.parse_args()
    try:
        if args.check:
            require(not args.o and not args.hist, "--check accepts plain decks only")
            report = inspect(args.source.read_text(encoding="ascii").splitlines(), args.check, args.profile)
        else:
            deck, report = render(load(args.source), load(args.hist) if args.hist else None)
            if args.o:
                with args.o.open("x", encoding="ascii", newline="\n") as stream:
                    stream.write(deck)
                report["output"] = str(args.o)
        print(json.dumps(report, indent=2))
        return 0
    except Exception as error:
        status = "UNSUPPORTED" if isinstance(error, NotImplementedError) else "BLOCKED"
        print(json.dumps({"status": status, "error": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())


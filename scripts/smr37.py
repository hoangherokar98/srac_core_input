"""Write the supplied SMR37 reference or a user-specified permutation of it."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

BASE = Path(__file__).resolve().parents[1] / "assets" / "SMR37"
REFERENCE = [".........", "...111...", "..23232..", ".1311131.", ".1211121.",
             ".1311131.", "..23232..", "...111...", "........."]
BOX = re.compile(rb"^(FUEL\w{4})( +)(\d)  \3   (\d)  \4(?= )", re.M)


def build(rows):
    if not rows:
        raise ValueError("Cậu gửi sơ đồ nạp hoặc chọn giữ nguyên Hình 11 nhé.")
    if len(rows) != 9 or any(len(row) != 9 or set(row) - set("123.") for row in rows):
        raise ValueError("Cần 9 hàng × 9 ô, dùng dấu chấm cho nước và 1/2/3 cho F235/F340/F445.")
    files = {}
    for line in (BASE / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        data = (BASE / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise RuntimeError(f"Reference mismatch: {name}")
        files[name] = data
    if len(files) != 11:
        raise RuntimeError("Incomplete reference")
    types = dict(re.findall(rb"^(FUEL\w{4}) +FUELTYP([123]) ", files["hist.inp"], re.M))
    def positions(deck):
        return {m[1]: (int(m[3]), int(m[4])) for m in BOX.finditer(deck)}
    original = positions(files["corebn.inp"])
    def mapping(grid):
        return {(x, y): cell.encode() for y, row in enumerate(grid, 1)
                for x, cell in enumerate(row, 1) if cell != "."}
    target = mapping(rows)
    if len(types) != 37 or types.keys() != original.keys() or {
            xy: types[key] for key, xy in original.items()} != mapping(REFERENCE):
        raise RuntimeError("Invalid reference mapping")
    if target.keys() != mapping(REFERENCE).keys() or sorted(target.values()) != sorted(types.values()):
        raise NotImplementedError("Mẫu hoán vị chỉ hỗ trợ cùng 37 vị trí và cơ cấu 21/8/8.")
    # Preserve every ID whose type already matches and move only the others.
    final = {key: xy for key, xy in original.items() if target[xy] == types[key]}
    used = set(final.values())
    for key in original:
        if key not in final:
            final[key] = next(xy for xy in target if xy not in used and target[xy] == types[key])
            used.add(final[key])
    def replace(m):
        x, y = final[m[1]]
        return m[1] + m[2] + f"{x}  {x}   {y}  {y}".encode()
    core = BOX.sub(replace, files["corebn.inp"])
    if positions(core) != final or {xy: types[key] for key, xy in final.items()} != target:
        raise RuntimeError("Output mapping mismatch")
    files["corebn.inp"] = core
    return files, {k.decode(): [original[k], xy] for k, xy in final.items() if xy != original[k]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--fig11", action="store_true")
    group.add_argument("--map", type=Path)
    args = parser.parse_args()
    try:
        rows = REFERENCE if args.fig11 else (
            args.map.read_text(encoding="utf-8-sig").splitlines() if args.map else None)
        files, moved = build(rows)
        with ZipFile(args.output, "x", ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        print(json.dumps({"status": "MAP_CHECKED", "moved": moved, "inputs": len(files)}))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, str(exc) + "\n")

"""Cross-check initial HIST registration and COREBN YAML, before serialization."""
def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(items, key, label):
    values = [item[key] for item in items]
    for value in values:
        require(isinstance(value, str) and 0 < len(value) <= 8 and
                value.isascii() and not any(c.isspace() for c in value),
                f"{label}: invalid identifier {value!r}")
    require(len(set(values)) == len(values), f"{label}: duplicate {key}")
    return set(values)


def check_pair(hist, core):
    steps = hist["steps"]
    if [s["imod"] for s in steps] not in ([1, 2, 3, 4], [1, 2, 3, 4, 0]):
        raise NotImplementedError("Pair check requires HIST initial sequence 1,2,3,4[,0]")
    init, fuel, other, registry = steps[:4]
    for first, second in zip(steps[:3], steps[1:4]):
        require(first["nhis2"] == second["nhis1"], "HIST: disconnected history units")
    materials = unique(init["materials"], "name", "HIST materials")
    require(len(materials) == init["nmat"], "HIST: NMAT mismatch")
    types = unique(fuel["fuel_types"], "name", "HIST fuel types")
    overlays = unique(other["other_types"], "name", "HIST other types")
    for group in fuel["fuel_types"] + other["other_types"]:
        missing = set(group["materials"]) - materials
        require(not missing, f"HIST {group['name']}: unknown materials {sorted(missing)}")
    registered = unique(registry["fuel_elements"], "id", "HIST registry")
    for element in registry["fuel_elements"]:
        require(element["fuel_type"] in types, f"HIST {element['id']}: unknown fuel type")
    loaded = unique(core["fuel_loading"], "id", "COREBN loading")
    require(loaded <= registered, f"COREBN: unregistered fuel {sorted(loaded - registered)}")
    require(core["background_material"] in materials, "COREBN: unknown background material")
    for overlay in core.get("nonfuel_overlays", []):
        require(overlay["name"] in overlays, f"COREBN: unknown overlay {overlay['name']}")
    return init


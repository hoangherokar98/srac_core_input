#!/usr/bin/env python3
"""
SRAC2006 Input Generator (Grammar-Driven)
=========================================
Generates valid SRAC2006 fixed-format / REAM0 input decks (or runnable .sh
csh wrapper scripts) from a clean, human-readable YAML problem specification.

Reads lexical limits (72-col REAM0 limit, 10-line PDS order, compile profiles)
from work/01_input_grammar.yaml and can optionally run srac_validator.py on
the generated output (--validate).

Dependencies: Python 3 standard library + PyYAML.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import yaml

# Canonical IC1..IC20 friendly alias map (input1.f:110-127, Manual 2.2)
IC_ALIASES: Dict[str, int] = {
    "pij": 1,
    "cell_solver": 2,
    "dancoff_method": 3,
    "thermal": 4,
    "res_opt": 5,
    "flux_calc": 6,
    "fast_upper": 7,
    "umcross_grid": 8,
    "bare_spectrum": 9,
    "collapse_cell": 10,
    "reuse_geom": 11,
    "core_solver": 12,
    "collapse_core": 13,
    "cit_interface": 14,
    "xs_avg": 15,
    "tr_xs": 16,
    "diff_opt": 17,
    "react": 18,
    "print_macro": 19,
    "burnup": 20,
}

# Canonical IBC1..IBC20 friendly alias map (burnip.f:120-260, Manual 2.11)
IBC_ALIASES: Dict[str, int] = {
    "nep": 1,
    "unit_mode": 2,
    "power_mode": 3,
    "print_opt": 4,
    "conv_ratio": 5,
    "mic_list": 6,
    "xe_sm_opt": 7,
    "chain_opt": 8,
    "replace_cnt": 9,
    "depl_mat_opt": 10,
    "fp_yield_opt": 11,
}

ANISN_INT_IDS = {8, 9, 10, 11, 15, 19, 22, 23, 24, 27}
ANISN_FLT_IDS = {4, 12, 16, 20, 21, 25, 26, 34}
ANISN_EMPTY_IDS = {6, 7}


def load_grammar(grammar_path: str) -> Dict[str, Any]:
    with open(grammar_path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def fmt_int(v: int) -> str:
    return str(int(v))


def fmt_float(v: Union[float, int, str]) -> str:
    """Format a real number compactly within REAM0's 12-char token limit (ream0.f:199)."""
    if isinstance(v, str):
        s = v.strip()
        if len(s) <= 12:
            return s
        v = float(s)
    fv = float(v)
    if fv == 0.0:
        return "0.0"
    afv = abs(fv)
    if 1.0e-4 <= afv < 1.0e6:
        s = f"{fv:.7g}"
        if "." not in s and "e" not in s and "E" not in s:
            s += ".0"
        if len(s) <= 12:
            return s.upper()
    s = f"{fv:.5E}"
    if len(s) <= 12:
        return s
    return f"{fv:.4E}"


def pack_ream_tokens(
    tokens: Sequence[str],
    max_col: int = 72,
    prefix: str = "",
    comment: Optional[str] = None,
    terminate: bool = True,
) -> List[str]:
    """
    Pack space-separated REAM0 tokens strictly within max_col (72) columns.
    Appends '/' on the final line (with optional inline comment after '/')
    when terminate=True so REAM0 stops cleanly.
    """
    lines: List[str] = []
    cur = prefix
    # Reserve space on lines without needing overflow
    for idx, tok in enumerate(tokens):
        sep = "" if (cur == "" or cur.endswith(" ")) else " "
        cand = cur + sep + tok
        # Leave at least 2 chars if this is the last token and terminate is True
        limit = max_col - 2 if (terminate and idx == len(tokens) - 1) else max_col
        if len(cand) <= limit or (cur == prefix and len(cand) <= max_col):
            cur = cand
        else:
            lines.append(cur)
            cur = " " + tok if prefix else tok
    if terminate:
        if comment:
            tail = f" / {comment}"
            # Comments after '/' can go up to 80 cols (DTLIST limit) cleanly,
            # while '/' itself MUST sit at <= max_col (72).
            if len(cur) + 2 <= max_col:
                # Truncate comment only if exceeding 80 cols total
                full = cur + tail
                if len(full) > 80:
                    full = full[:80].rstrip()
                lines.append(full)
            else:
                lines.append(cur)
                full = f"/ {comment}"
                lines.append(full[:80].rstrip())
        else:
            if len(cur) + 2 <= max_col:
                lines.append(cur + " /")
            else:
                lines.append(cur)
                lines.append("/")
    else:
        if cur or not lines:
            lines.append(cur)
    return lines


def pack_ints(
    values: Sequence[int],
    max_col: int = 72,
    comment: Optional[str] = None,
    compress: bool = False,
) -> List[str]:
    """Format an integer array for REAM0; optionally run-length compress repeats as N(val)."""
    if compress and len(values) >= 4:
        toks: List[str] = []
        i = 0
        n = len(values)
        while i < n:
            j = i + 1
            while j < n and values[j] == values[i]:
                j += 1
            cnt = j - i
            if cnt >= 4:
                toks.append(f"{cnt}({int(values[i])})")
            else:
                for k in range(i, j):
                    toks.append(fmt_int(values[k]))
            i = j
    else:
        toks = [fmt_int(v) for v in values]
    return pack_ream_tokens(toks, max_col=max_col, comment=comment, terminate=True)


def pack_floats(
    values: Sequence[Union[float, int, str]],
    max_col: int = 72,
    comment: Optional[str] = None,
    compress: bool = False,
) -> List[str]:
    if compress and len(values) >= 4:
        toks: List[str] = []
        fstrs = [fmt_float(v) for v in values]
        i = 0
        n = len(fstrs)
        while i < n:
            j = i + 1
            while j < n and fstrs[j] == fstrs[i]:
                j += 1
            cnt = j - i
            if cnt >= 4:
                toks.append(f"{cnt}({fstrs[i]})")
            else:
                toks.extend(fstrs[i:j])
            i = j
    else:
        toks = [fmt_float(v) for v in values]
    return pack_ream_tokens(toks, max_col=max_col, comment=comment, terminate=True)


def resolve_20_flags(spec: Union[List[int], Dict[str, Any]], prefix: str, aliases: Dict[str, int]) -> List[int]:
    """Accept either a 20-element list or a dict with ic1..ic20 / aliases."""
    if isinstance(spec, list):
        if len(spec) != 20:
            raise ValueError(f"Expected 20 integers for {prefix} flags, got {len(spec)}")
        return [int(x) for x in spec]
    if isinstance(spec, dict):
        out = [0] * 20
        for k, v in spec.items():
            kl = str(k).lower()
            if kl in aliases:
                out[aliases[kl] - 1] = int(v)
            elif kl.startswith(prefix.lower()) and kl[len(prefix):].isdigit():
                idx = int(kl[len(prefix):])
                if not (1 <= idx <= 20):
                    raise ValueError(f"Flag index out of range: {k}")
                out[idx - 1] = int(v)
            else:
                raise ValueError(f"Unknown {prefix} control flag key: '{k}'")
        return out
    raise ValueError(f"{prefix} flags must be a 20-element list or dict")


def fmt_cit_24i3(vals: Sequence[int]) -> str:
    """Format up to 24 integers in Fortran FORMAT(24I3)."""
    if len(vals) > 24:
        raise ValueError(f"CITATION (24I3) accepts at most 24 ints, got {len(vals)}")
    return "".join(f"{int(v):3d}" for v in vals)


def fmt_cit_6e12(vals: Sequence[Union[float, int, str]]) -> str:
    """Format up to 6 reals in Fortran FORMAT(6E12.0)."""
    if len(vals) > 6:
        raise ValueError(f"CITATION (6E12.0) accepts at most 6 floats, got {len(vals)}")
    parts = []
    for v in vals:
        if isinstance(v, str):
            s = v.strip()
            parts.append(f"{s:>12s}"[:12])
        else:
            fv = float(v)
            if fv == 0.0:
                parts.append(f"{'0.0':>12s}")
            elif 1.0e-5 <= abs(fv) < 1.0e7:
                s = f"{fv:.7g}"
                if "." not in s and "e" not in s and "E" not in s:
                    s += ".0"
                parts.append(f"{s:>12s}")
            else:
                parts.append(f"{fv:12.5E}")
    return "".join(parts)


def fmt_cit_sec004_axis(entries: Sequence[Dict[str, Any]]) -> List[str]:
    """
    Format one axis of CITATION Section 004 in FORMAT(6(I3,E9.0)).
    Each entry is {meshes: int, width: float} or [meshes, width].
    Appends terminating '  0' automatically if multiple of 6 or if needed.
    """
    pairs: List[Tuple[int, float]] = []
    for e in entries:
        if isinstance(e, dict):
            pairs.append((int(e["meshes"]), float(e["width"])))
        else:
            pairs.append((int(e[0]), float(e[1])))

    lines: List[str] = []
    idx = 0
    while idx < len(pairs):
        chunk = pairs[idx : idx + 6]
        buf = ""
        for m, w in chunk:
            ws = fmt_float(w)
            if len(ws) > 9:
                ws = f"{w:.3E}"
            buf += f"{m:3d}{ws:>9s}"
        if idx + 6 >= len(pairs):
            if len(chunk) < 6:
                buf += f"{0:3d}"
                lines.append(buf)
            else:
                lines.append(buf)
                lines.append(f"{0:3d}")
        else:
            lines.append(buf)
        idx += 6
    if not lines:
        lines.append(f"{0:3d}")
    return lines


def generate_citation_deck(deck: Dict[str, Any]) -> List[str]:
    """Generate CITATION fixed-format deck (sections 001..024 + 999 + blank line)."""
    out: List[str] = []
    if "raw_lines" in deck:
        out.extend(str(x) for x in deck["raw_lines"])
        # Ensure 999 + blank terminator if not already present
        if not (len(out) >= 2 and out[-2].strip() == "999" and out[-1].strip() == ""):
            out.append("999")
            out.append("")
        return out

    out.append(str(deck.get("title1", "SRAC CITATION CORE CALCULATION"))[:72])
    out.append(str(deck.get("title2", ""))[:72])

    # Section 001 (4 lines: NGC(24I3), IEDG(24I3), ITMX(24I3), TIMX(6E12.0))
    if "sec001" in deck:
        s1 = deck["sec001"]
        out.append("001")
        out.append(fmt_cit_24i3(s1.get("ngc", [0] * 22)))
        out.append(fmt_cit_24i3(s1.get("iedg", [0] * 24)))
        itmx = s1.get("itmx", [0])
        out.append(fmt_cit_24i3(itmx if isinstance(itmx, list) else [itmx]))
        timx = s1.get("timx", [0.0])
        out.append(fmt_cit_6e12(timx if isinstance(timx, list) else [timx]))

    # Section 003 (NUAC(24I3), EPI(6E12.0), XMIS(6E12.0))
    if "sec003" in deck:
        s3 = deck["sec003"]
        out.append("003")
        out.append(fmt_cit_24i3(s3["nuac"]))
        out.append(fmt_cit_6e12(s3.get("epi", [1.0e-4, 1.0e-5])))
        out.append(fmt_cit_6e12(s3.get("xmis", [0.0, 0.0, 1.0, 1.0, 1.0])))

    # Section 004 (Mesh intervals along J, [I], [KB])
    if "sec004" in deck:
        s4 = deck["sec004"]
        out.append("004")
        axes = s4["axes"] if isinstance(s4, dict) and "axes" in s4 else s4
        if isinstance(axes, dict):
            for ax in ("j", "i", "kb"):
                if ax in axes and axes[ax]:
                    out.extend(fmt_cit_sec004_axis(axes[ax]))
        elif isinstance(axes, list):
            for ax_entries in axes:
                out.extend(fmt_cit_sec004_axis(ax_entries))

    # Section 005 (Zone assignment map in FORMAT(24I3))
    if "sec005" in deck:
        s5 = deck["sec005"]
        out.append("005")
        planes = s5["planes"] if isinstance(s5, dict) else s5
        for plane in planes:
            # Each plane is a list of rows (each row is a list of zone ints)
            if plane and isinstance(plane[0], list):
                for row in plane:
                    for off in range(0, len(row), 24):
                        out.append(fmt_cit_24i3(row[off : off + 24]))
            else:
                # 1D row directly
                for off in range(0, len(plane), 24):
                    out.append(fmt_cit_24i3(plane[off : off + 24]))

    # Section 006 (Zone overlay boxes in FORMAT(18I4))
    if "sec006" in deck:
        s6 = deck["sec006"]
        out.append("006")
        for ov in s6:
            znum = int(ov["zone"])
            out.append(f"{znum:4d}")
            boxes = ov["boxes"]  # list of [j1, j2, i1, i2, k1, k2]
            idx = 0
            while idx < len(boxes):
                chunk = boxes[idx : idx + 3]
                line = ""
                for b in chunk:
                    b6 = (list(b) + [0] * 6)[:6]
                    line += "".join(f"{int(x):4d}" for x in b6)
                if idx + 3 >= len(boxes):
                    if len(chunk) < 3:
                        out.append(line)
                    else:
                        out.append(line)
                        out.append(f"{0:4d}")
                else:
                    out.append(line)
                idx += 3
        out.append(f"{0:4d}")

    # Section 008 (Macro XS control card in FORMAT(24I3))
    if "sec008" in deck:
        out.append("008")
        s8 = deck["sec008"]
        out.append(fmt_cit_24i3(s8 if isinstance(s8, list) else s8["values"]))

    # Section 012 (SSET / search cards)
    if "sec012" in deck:
        out.append("012")
        for row in deck["sec012"]:
            out.append(str(row))
        out.append(f"{0:3d}")

    # Section 024 (Transverse buckling in FORMAT(6E12.0))
    if "sec024" in deck:
        out.append("024")
        s24 = deck["sec024"]
        out.append(fmt_cit_6e12(s24 if isinstance(s24, list) else [s24]))

    # Mandatory end-of-CITATION marker + 1 blank line (cit1.f:138-141)
    out.append("999")
    out.append("")
    return out


def generate_srac_lines(cfg: Dict[str, Any], grammar: Dict[str, Any]) -> List[str]:
    """Generate SRAC2006 input lines from a parsed YAML config dictionary."""
    max_col = int(grammar["lexical_rules"]["ream0"]["effective_max_col"])
    input1_sec = next(s for s in grammar["case_loop"]["sections"] if s["id"] == "INPUT1")
    pds_card = next(c for c in input1_sec["cards"] if c["id"] == "PDS_FILES")
    pds_order: List[str] = pds_card["order"]
    compress = bool(cfg.get("compress_arrays", False))

    # Allow single-case shorthand at top level if 'cases' is omitted
    if "cases" in cfg:
        cases = cfg["cases"]
    else:
        cases = [cfg]

    lines: List[str] = []
    initl = 0
    fastp_used = False
    thermp_used = False

    for cidx, case in enumerate(cases):
        if cidx > 0:
            lines.append("*" * 72)

        # 1. CASE_ID and CASE_TITLE (input1.f:84-87)
        cid_raw = str(case["case_id"])
        cid_4 = cid_raw[:4].ljust(4)
        cid_rest = cid_raw[4:]
        cid_comment = case.get("case_id_comment", "")
        if cid_comment:
            cid_line = f"{cid_4}{cid_rest} {cid_comment}"[:72]
        else:
            cid_line = f"{cid_4}{cid_rest}"[:72]
        lines.append(cid_line)
        lines.append(str(case.get("title", f"SRAC2006 Case {cid_4.strip()}"))[:72])

        # Optional header comment block
        for hcom in case.get("comments", []):
            lines.append(f"* {hcom}"[:80])

        # 2. CONTROL_FLAGS (IC1..IC20)
        ic_list = resolve_20_flags(case["controls"], "IC", IC_ALIASES)
        ic = [0] + ic_list  # 1-based indexing matching Fortran IOPT(1..20)
        ic2_raw, ic5_raw, ic12_raw = ic[2], ic[5], ic[12]
        ic2_eff = 1 if ic2_raw == -1 else (2 if ic2_raw == -2 else ic2_raw)
        ic12_eff = 1 if ic12_raw == -1 else (2 if ic12_raw == -2 else ic12_raw)

        lines.extend(pack_ints(ic_list, max_col=max_col, comment="IC1..IC20"))

        # 3. BUCKLING
        bsq = case.get("buckling", 1.0e-20)
        lines.extend(pack_floats([bsq], max_col=max_col, comment="BSQ"))

        # 4. PDS_FILES & ENERGY_GROUPS (only on first case INITL == 0)
        if initl == 0:
            pds_cfg = cfg.get("pds", case.get("pds", {}))
            lines.append("*- PDS files ------2---------3---------4---------5---------6---------7--")
            for pname in pds_order:
                entry = pds_cfg.get(pname)
                if entry is None or entry == "":
                    lines.append("")
                elif isinstance(entry, str):
                    if len(entry) > max_col:
                        raise ValueError(f"PDS line '{pname}' exceeds {max_col} cols: {entry}")
                    lines.append(entry)
                elif isinstance(entry, dict):
                    path = str(entry["path"]).strip()
                    status = str(entry.get("status", "Scratch")).strip()
                    io_mode = str(entry.get("io", "Core")).strip()
                    pline = f"{path}  {status}  {io_mode}"
                    if len(pline) > max_col:
                        # Use 1-letter abbreviations per opnpds.f / lnpath.f
                        pline = f"{path} {status[0]} {io_mode[0]}"
                    if len(pline) > max_col:
                        raise ValueError(f"PDS line '{pname}' exceeds {max_col} cols even abbreviated: {pline}")
                    lines.append(pline)
                else:
                    raise ValueError(f"Invalid PDS entry for {pname}: {entry}")

                non_blank = len(lines[-1]) > 0 and lines[-1][0] != " "
                if pname == "FASTP" and non_blank:
                    fastp_used = True
                if pname == "THERMALP" and non_blank:
                    thermp_used = True

            # Energy groups
            eg = cfg.get("energy_groups", case.get("energy_groups"))
            if not eg:
                raise ValueError("Missing 'energy_groups' section on first case")
            nef = int(eg["nef"])
            net = int(eg["net"])
            nerf = int(eg.get("nerf", 0))
            nert = int(eg.get("nert", 0))
            lines.append("* Energy group structure")
            lines.extend(pack_ints([nef, net, nerf, nert], max_col=max_col, comment="NEF NET NERF NERT"))
            if fastp_used:
                negf = eg.get("negf", [1] * nef)
                lines.extend(pack_ints(negf, max_col=max_col, comment="NEGF", compress=True))
            if thermp_used and net != 0:
                negt = eg.get("negt", [1] * net)
                lines.extend(pack_ints(negt, max_col=max_col, comment="NEGT", compress=True))
            if ic[10] != 0 or ic[13] != 0:
                necf = eg["necf"]
                lines.extend(pack_ints(necf, max_col=max_col, comment="NECF"))
                if ic[4] != 0:
                    nect = eg["nect"]
                    lines.extend(pack_ints(nect, max_col=max_col, comment="NECT"))

        # 5. Geometry & USERFL block (only if IC11 == 0)
        pij_nrr = 0
        if ic[11] == 0:
            if initl == 0:
                initl = 1
                if fastp_used:
                    lines.append("* USERFL (extra nuclides / TEMPSET, ended by 1 blank line)")
                    ufl = cfg.get("userfl", case.get("userfl")) or {}
                    if "raw_entries" in ufl:
                        for ent in ufl["raw_entries"]:
                            nid = str(ent["id"])[:8].ljust(8)
                            lines.append(nid)
                            if nid.strip() == "TEMPSET":
                                lines.extend(pack_floats(ent["temps"], max_col=max_col, comment="TEMPSET(35)"))
                    else:
                        if "tempset" in ufl and ufl["tempset"]:
                            lines.append("TEMPSET ")
                            lines.extend(pack_floats(ufl["tempset"], max_col=max_col, comment="TEMPSET(35)"))
                        for nid in ufl.get("nuclides", []):
                            lines.append(str(nid)[:8].ljust(8))
                    # Mandatory blank line terminating USERFL (uflcal.f:183-196)
                    lines.append("")

            # 5a. PIJ
            if ic[1] != 0:
                pij = case["pij"]
                lines.append("* PIJ geometry input")
                igt = int(pij["igt"])
                nr = int(pij["nr"])
                nz = int(pij.get("nz", nr))
                nrr = int(pij.get("nrr", nr))
                nxr = int(pij.get("nxr", 1))
                ibound = int(pij.get("ibound", 1))
                nx = int(pij["nx"])
                ny = int(pij.get("ny", 0))
                ntpin = int(pij.get("ntpin", 0))
                napin = int(pij.get("napin", 0))
                ncell = int(pij.get("ncell", 5 if abs(ibound) == 1 else 0))
                iedpij = int(pij.get("iedpij", 0))
                ngr = int(pij.get("ngr", 6))
                nda = int(pij.get("nda", 15))
                ndpin = int(pij.get("ndpin", 0))
                idivp = int(pij.get("idivp", 0))
                ibetm = int(pij.get("ibetm", 45))
                iplopt = int(pij.get("iplopt", 0))
                pij_nrr = nrr

                pij_ctrl = [
                    igt, nz, nr, nrr, nxr, ibound, nx, ny, ntpin, napin,
                    ncell, iedpij, ngr, nda, ndpin, idivp, ibetm, iplopt,
                ]
                lines.extend(pack_ints(pij_ctrl, max_col=max_col, comment="PIJ Control"))

                # PIJ Iteration (7 ints + 6 floats)
                it_cfg = pij.get("iteration", {})
                if isinstance(it_cfg, dict):
                    it_ints = [
                        int(it_cfg.get("ipij", 0)),
                        int(it_cfg.get("nmax", 50)),
                        int(it_cfg.get("ninner", 50)),
                        int(it_cfg.get("iterm", 5)),
                        int(it_cfg.get("itero", 5)),
                        int(it_cfg.get("iedflx", 5)),
                        int(it_cfg.get("imat", -1)),
                    ]
                    it_flts = [
                        it_cfg.get("epsp", 1.0e-4),
                        it_cfg.get("epso", 1.0e-5),
                        it_cfg.get("epsi", 1.0e-3),
                        it_cfg.get("dref", 1.0),
                        it_cfg.get("fref", 10.0),
                        it_cfg.get("alpha", 0.5),
                    ]
                else:
                    it_ints = [int(x) for x in it_cfg[:7]]
                    it_flts = list(it_cfg[7:13])
                it_toks = [fmt_int(x) for x in it_ints] + [fmt_float(x) for x in it_flts]
                lines.extend(pack_ream_tokens(it_toks, max_col=max_col, comment="PIJ Iter"))

                if nz != nr:
                    lines.extend(pack_ints(pij["nreg"], max_col=max_col, comment="NREG (R-S)", compress=compress))
                if nr != nrr:
                    lines.extend(pack_ints(pij["irr"], max_col=max_col, comment="IRR (T-R)", compress=compress))
                if nrr != nxr:
                    lines.extend(pack_ints(pij["ixr"], max_col=max_col, comment="IXR (X-T)", compress=True))
                mar = [int(x) for x in pij["mar"]]
                lines.extend(pack_ints(mar, max_col=max_col, comment="MAR (M-T)", compress=compress))

                if igt in (10, 14) and napin != 0:
                    lines.extend(pack_ints(pij["npin_ring"], max_col=max_col, comment="NPIN_RING"))

                lines.extend(pack_floats(pij["rx"], max_col=max_col, comment="RX"))

                if igt == 9 and napin != 0:
                    lines.extend(pack_floats(pij["rpp"], max_col=max_col, comment="RPP"))
                    lines.extend(pack_floats(pij["rdp"], max_col=max_col, comment="RDP"))
                elif igt == 10:
                    if napin != 0:
                        lines.extend(pack_floats(pij["rpp"], max_col=max_col, comment="RPP"))
                    if ntpin != 0:
                        lines.extend(pack_floats(pij["thetap"], max_col=max_col, comment="THETAP"))
                        lines.extend(pack_floats(pij["rdp"], max_col=max_col, comment="RDP"))
                elif igt in (11, 12):
                    if ny > 1:
                        lines.extend(pack_floats(pij["ty"], max_col=max_col, comment="TY"))
                    if ntpin != 0:
                        lines.extend(pack_floats(pij["rpp"], max_col=max_col, comment="RPP"))
                        lines.extend(pack_floats(pij["thetap"], max_col=max_col, comment="THETAP"))
                        lines.extend(pack_floats(pij["rdp"], max_col=max_col, comment="RDP"))
                elif igt in (13, 15, 16):
                    lines.extend(pack_floats(pij["ty"], max_col=max_col, comment="TY"))
                    if ntpin != 0:
                        lines.extend(pack_ints(pij["ixp"], max_col=max_col, comment="IXP"))
                        lines.extend(pack_ints(pij["iyp"], max_col=max_col, comment="IYP"))
                        lines.extend(pack_floats(pij["rdp"], max_col=max_col, comment="RDP"))
                elif igt == 14 and napin != 0:
                    lines.extend(pack_floats(pij["rpp"], max_col=max_col, comment="RPP"))
                    lines.extend(pack_floats(pij["rdp"], max_col=max_col, comment="RDP"))

                if iplopt != 0:
                    for prec in pij.get("plot", [[0, 0, 1]]):
                        lines.extend(pack_ints(prec, max_col=max_col, comment="PIJ PLOT"))

                if any(m < 0 for m in mar):
                    dh = pij["double_het"]
                    dh_toks = [
                        fmt_int(dh["itype"]),
                        fmt_int(dh["imesh"]),
                        fmt_int(dh["igran"]),
                        fmt_float(dh["drf"]),
                        fmt_float(dh["drm"]),
                    ]
                    lines.extend(pack_ream_tokens(dh_toks, max_col=max_col, comment="PIJ1D Double-Het"))

            # 5b. ANISN
            if ic2_eff == 2 or ic12_eff == 2:
                an = case["anisn"]
                lines.append("* ANISN input")
                for bkey in ("block1", "block2"):
                    for item in an[bkey]:
                        idno = int(item["id"])
                        if idno in ANISN_EMPTY_IDS:
                            tag = item.get("tag", "$")
                            lines.append(f"{idno:2d}{tag}")
                        elif idno in ANISN_INT_IDS:
                            lines.append(f"{idno:2d}$")
                            lines.extend(pack_ints(item["values"], max_col=max_col, compress=compress))
                        elif idno in ANISN_FLT_IDS:
                            lines.append(f"{idno:2d}*")
                            lines.extend(pack_floats(item["values"], max_col=max_col, compress=compress))
                        else:
                            raise ValueError(f"Unknown ANISN array ID: {idno}")
                    lines.append("  T")

            # 5c. TWOTRAN
            if ic2_eff == 3 or ic12_eff == 3:
                tw = case["twotran"]
                lines.append("* TWOTRAN input")
                titles = tw.get("titles", [])
                lines.extend(pack_ints([len(titles)], max_col=max_col, comment="ITCARD"))
                for t in titles:
                    lines.append(str(t)[:72])
                iw = [int(x) for x in tw["int_params"]]
                if len(iw) != 42:
                    raise ValueError(f"TWOTRAN int_params must have 42 ints, got {len(iw)}")
                lines.extend(pack_ints(iw, max_col=max_col, comment="TW_INT(42)"))
                istart = iw[11]
                ms = iw[15]
                ievt = iw[10]
                ixm, iym = iw[26], iw[27]
                iedopt, isdf = iw[30], iw[31]
                if abs(istart) != 6:
                    lines.extend(pack_floats(tw["float_params"], max_col=max_col, comment="TW_FLT(10)"))
                lines.extend(pack_ints(tw["ihx"], max_col=max_col, comment="IHX"))
                lines.extend(pack_ints(tw["ihy"], max_col=max_col, comment="IHY"))
                if abs(istart) != 6:
                    lines.extend(pack_floats(tw["xr"], max_col=max_col, comment="XR"))
                    lines.extend(pack_floats(tw["yr"], max_col=max_col, comment="YR"))
                    lines.extend(pack_ints(tw["ldc"], max_col=max_col, comment="LDC"))
                    if ms > 0:
                        lines.extend(pack_ints(tw["mix_mat"], max_col=max_col, comment="MIX_MAT"))
                        lines.extend(pack_ints(tw["mix_iso"], max_col=max_col, comment="MIX_ISO"))
                        lines.extend(pack_floats(tw["mix_den"], max_col=max_col, comment="MIX_DEN"))
                    if ievt == 4:
                        if ixm != 0:
                            lines.extend(pack_floats(tw["bx"], max_col=max_col, comment="BX"))
                        if iym != 0:
                            lines.extend(pack_floats(tw["by"], max_col=max_col, comment="BY"))
                    if isdf != 0:
                        lines.extend(pack_floats(tw["sdf_x"], max_col=max_col, comment="SDF_X"))
                        lines.extend(pack_floats(tw["sdf_y"], max_col=max_col, comment="SDF_Y"))
                if iedopt != 0:
                    edits = tw["edits"]
                    lines.extend(pack_ints([len(edits["zones"])], max_col=max_col, comment="NEDS"))
                    if iedopt in (2, 4):
                        mn = edits["materials"]
                        lines.extend(pack_ints([len(mn)], max_col=max_col, comment="MN"))
                        lines.extend(pack_ints(mn, max_col=max_col, comment="EDIT_MATS"))
                    for ez in edits["zones"]:
                        lines.extend(pack_ints(ez["header"], max_col=max_col))
                        lines.extend(pack_ints(ez["map"], max_col=max_col))
                lines.extend(pack_ints(tw["xreg_map"], max_col=max_col, comment="TW_XREG"))

            # 5d. TUD
            if ic2_eff == 4 or ic12_eff == 4:
                tud = case["tud"]
                lines.append("* TUD input")
                b1 = [int(x) for x in tud["block1"]]
                lines.extend(pack_ints(b1, max_col=max_col, comment="TUD_B1"))
                lines.extend(pack_ints(tud["block2"], max_col=max_col, comment="TUD_B2"))
                lines.extend(pack_floats(tud["block3"], max_col=max_col, comment="TUD_B3"))
                lines.extend(pack_ints(tud["nk"], max_col=max_col, comment="NK"))
                lines.extend(pack_ints(tud["ik"], max_col=max_col, comment="IK"))
                lines.extend(pack_ints(tud["xr"], max_col=max_col, comment="XR"))
                lines.extend(pack_floats(tud["rk"], max_col=max_col, comment="RK"))
                lines.extend(pack_floats([tud["bsq1"]], max_col=max_col, comment="BSQ1"))
                if b1[2] == 2:
                    lines.extend(pack_floats([tud["xlamd"]], max_col=max_col, comment="XLAMD"))

        # 6. CITATION (outside IC11==0 block per srac.f:187-188)
        if ic2_eff == 5 or ic12_eff == 5 or ic[14] != 0:
            cit = case["citation"]
            lines.append("* CITATION wrapper & deck")
            nm_cit = int(cit["nm"])
            nxr_cit = int(cit.get("nxr", 0))
            id_cit = int(cit.get("id", 1))
            lines.extend(pack_ints([nm_cit, nxr_cit, id_cit], max_col=max_col, comment="NM NXR ID"))
            if id_cit < 0:
                xd = cit.get("xi_delay", [1, 1])
                lines.extend(pack_ints(xd, max_col=max_col, comment="IXKI IDELAY"))
            if abs(id_cit) == 3:
                lines.extend(pack_ints(cit["ixyz"], max_col=max_col, comment="IXYZ"))
            if nm_cit < 0:
                perts = cit["perturbation"]
                lines.extend(pack_ints([len(perts)], max_col=max_col, comment="ICASE"))
                for pc in perts:
                    pname = str(pc["name"])[:8].ljust(8)
                    ptoks = [fmt_int(pc["iopt"]), fmt_int(pc["idopt"]), fmt_float(pc["bkle"])]
                    lines.extend(pack_ream_tokens(ptoks, max_col=max_col, prefix=pname + " "))
                    if int(pc["iopt"]) == 1:
                        lines.extend(pack_ints(pc["ixyz"], max_col=max_col))
                    elif int(pc["iopt"]) > 1:
                        lines.extend(pack_floats(pc["xyz"], max_col=max_col))
                    if float(pc["bkle"]) < 0.0:
                        lines.extend(pack_floats(pc["bklgp"], max_col=max_col))
            if ic2_eff == 5 or ic12_eff == 5:
                lines.extend(generate_citation_deck(cit["deck"]))
            lines.extend(pack_ints(cit["mat_map"], max_col=max_col, comment="CITTOS MAT"))
            if (ic2_eff == 5 or ic12_eff == 5) and nxr_cit != 0:
                lines.extend(pack_ints(cit["xreg_map"], max_col=max_col, comment="CITTOS XREG"))

        # 7. INPUT2 (Materials)
        mats = case["materials"]
        nmat_sign = -1 if case.get("nmat_negative", False) else 1
        lines.append("* Material specifications (INPUT2)")
        lines.extend(pack_ints([nmat_sign * len(mats)], max_col=max_col, comment="NMAT"))
        for midx, mat in enumerate(mats, 1):
            mname = str(mat["name"])[:8].ljust(8)
            ncom = int(mat.get("ncom", 0))
            nucs = mat.get("nuclides", [])
            niso = len(nucs)
            temp = mat.get("temp", 0.0)
            xl = mat.get("xl", 0.0)
            dancof = float(mat.get("dancoff", 0.0))
            mcomment = mat.get("comment") or f"Mat {midx}"
            mtoks = [fmt_int(ncom), fmt_int(niso), fmt_float(temp), fmt_float(xl), fmt_float(dancof)]
            lines.extend(pack_ream_tokens(mtoks, max_col=max_col, prefix=mname + "  ", comment=mcomment))
            if ncom > 0:
                words = str(mat["comment_words"]).ljust(4 * ncom)[: 4 * ncom]
                for off in range(0, len(words), 72):
                    lines.append(words[off : off + 72])
            elif ncom < 0:
                lines.append(str(mat["weighting_flux"])[:8].ljust(8))
            for nuc in nucs:
                nid = str(nuc["id"])[:8].ljust(8)
                ires = int(nuc.get("ires", 0))
                ixmicr = int(nuc.get("ixmicr", 0))
                dn = nuc["density"]
                ntoks = [fmt_int(ires), fmt_int(ixmicr), fmt_float(dn)]
                if dancof < 0.0:
                    ntoks.append(fmt_float(nuc.get("dancoff", 0.0)))
                ncom_str = nuc.get("comment")
                lines.extend(pack_ream_tokens(ntoks, max_col=max_col, prefix=nid + "  ", comment=ncom_str))

        # 8. REACT
        if ic[18] != 0:
            rc = case["react"]
            lines.append("* Reaction rate edit (REACT)")
            nf = rc.get("nonfiltered", [])
            fl = rc.get("filtered", [])
            ig = rc.get("integrated", [])
            cr = rc.get("conv_ratio")
            ncr_pairs = len(cr["pairs"]) if cr else 0
            lines.extend(pack_ints([len(nf), len(fl), len(ig), ncr_pairs], max_col=max_col, comment="REACT_CTRL"))
            for item in nf:
                rname = str(item["name"])[:8].ljust(8)
                triples = item["items"]
                lines.extend(pack_ream_tokens([fmt_int(item["iopt"]), fmt_int(len(triples))], max_col=max_col, prefix=rname + " "))
                flat = [int(x) for trip in triples for x in trip]
                lines.extend(pack_ints(flat, max_col=max_col))
            for item in fl:
                rname = str(item["name"])[:8].ljust(8)
                triples = item["items"]
                lines.extend(pack_ream_tokens([fmt_int(item["iopt"]), fmt_int(len(triples))], max_col=max_col, prefix=rname + " "))
                flat = [int(x) for trip in triples for x in trip]
                lines.extend(pack_ints(flat, max_col=max_col))
                lines.extend(pack_floats(item["weights"], max_col=max_col))
            for item in ig:
                toks = [fmt_int(x) for x in item["params"]] + [fmt_float(x) for x in item["weights"]]
                lines.extend(pack_ream_tokens(toks, max_col=max_col))
            if cr:
                regs = cr["regions"]
                lines.extend(pack_ints([len(regs)], max_col=max_col))
                for rg in regs:
                    lines.append(str(rg)[:8].ljust(8))
                for p1, p2 in cr["pairs"]:
                    lines.extend(pack_ints([p1, p2], max_col=max_col))

        # 9. BURNUP
        if ic[20] != 0:
            bn = case["burnup"]
            lines.append("* Cell burn-up calculation (BURNUP)")
            ibc_list = resolve_20_flags(bn["ibc"], "IBC", IBC_ALIASES)
            nep = ibc_list[0]
            lines.extend(pack_ints(ibc_list, max_col=max_col, comment="IBC1..IBC20"))
            pwr = bn["power"]
            if not isinstance(pwr, list):
                pwr = [pwr] * nep
            lines.extend(pack_floats(pwr, max_col=max_col, comment="POWER", compress=True))
            lines.extend(pack_floats(bn["period"], max_col=max_col, comment="PERIOD"))
            if ibc_list[1] < 0:
                lines.append(str(bn["std_nuc"])[:4].ljust(4))
            if abs(ibc_list[2]) == 2:
                lines.append(str(bn["branch_id"])[:4].ljust(4))
            if abs(ibc_list[2]) == 4:
                idn = bn["init_den"]
                lines.extend(pack_ream_tokens([fmt_int(idn["step"])], max_col=max_col, prefix=str(idn["case_id"])[:4].ljust(4) + " "))
            if ibc_list[4] == 1:
                bcr = bn["conv_ratio"]
                num_list = bcr["numerator"]
                den_list = bcr["denominator"]
                lines.extend(pack_ints([len(num_list), len(den_list)], max_col=max_col))
                for ent in num_list:
                    lines.extend(pack_ream_tokens([fmt_int(ent["type"]), fmt_float(ent["weight"])], max_col=max_col, prefix=str(ent["nuc"])[:4].ljust(4) + " "))
                for ent in den_list:
                    lines.extend(pack_ream_tokens([fmt_int(ent["type"]), fmt_float(ent["weight"])], max_col=max_col, prefix=str(ent["nuc"])[:4].ljust(4) + " "))
            if ibc_list[5] == 1:
                ml = bn["mic_list"]
                lines.extend(pack_ints([len(ml)], max_col=max_col))
                mstr = "".join(str(x)[:4].ljust(4) for x in ml)
                for off in range(0, len(mstr), 72):
                    lines.append(mstr[off : off + 72])
            if ibc_list[9] == 1:
                lines.extend(pack_ints(bn["depl_mat"], max_col=max_col, comment="DEPL_MAT"))
            if abs(ibc_list[2]) == 3:
                lines.extend(pack_floats([bn["flux_level"]], max_col=max_col, comment="FLXNRM1"))
            if ibc_list[8] > 0:
                for rep in bn["replace"]:
                    lines.append(str(rep["nuc"])[:4].ljust(4))
                    for mat_ent in rep["materials"]:
                        lines.extend(pack_ints([mat_ent["mat_no"]], max_col=max_col))
                        lines.extend(pack_floats(mat_ent["densities"], max_col=max_col))
                    lines.extend(pack_ints([0], max_col=max_col))

        # 10. FSOURC_DIST
        if ic[6] != 0 and ic2_raw == -1 and pij_nrr > 0:
            lines.append("* Distributed fixed source (FSOURC)")
            lines.extend(pack_floats(case["fsourc"], max_col=max_col, comment="PD"))

        # 11. PEACO
        if ic[6] != 0 and ic2_eff == 1 and abs(ic5_raw) == 2:
            pco = case.get("peaco", {})
            lines.append("* PEACO ultra-fine resonance option")
            iplot = int(pco.get("iplot", 0))
            lines.extend(pack_ints([iplot], max_col=max_col, comment="IPLOT"))
            if ic5_raw == -2:
                lines.extend(pack_ints(pco["ncor"], max_col=max_col, comment="NCOR"))
            if iplot == 3:
                lines.extend(pack_floats(pco["pelow"], max_col=max_col, comment="PELOW"))
                lines.extend(pack_floats(pco["peup"], max_col=max_col, comment="PEUP"))

    # Mandatory blank line terminating SRAC case loop (input1.f:98, srac.f:150)
    lines.append("* End of SRAC2006 job (blank line below)")
    lines.append("")
    return lines


def wrap_in_csh(input_lines: List[str], sw: Dict[str, Any]) -> str:
    """Wrap generated SRAC input in a standard csh execution script (SRAC/smpl/shr style)."""
    srac_dir = sw.get("srac_dir", "$HOME/SRAC2006/SRAC")
    lmn = sw.get("lmn", "SRAC.100m")
    brn = sw.get("brn", "u4cm6fp50bp16T")
    odr = sw.get("odr", "$SRAC_DIR/smpl/outp")
    case = sw.get("case", "MyCase")
    pdsd = sw.get("pdsd", "$SRAC_DIR/tmp")
    keep_pds = bool(sw.get("keep_pds", False))
    enable_fu98 = bool(sw.get("enable_fu98", False))
    enable_fu89 = bool(sw.get("enable_fu89", False))

    header = [
        "#!/bin/csh",
        "# Generated by srac_generator.py",
        "alias mkdir mkdir",
        "alias cat   cat",
        "alias cd    cd",
        "alias rm    rm",
        "",
        f"set SRAC_DIR = {srac_dir}",
        f"set LMN      = {lmn}",
        f"set BRN      = {brn}",
        f"set ODR      = {odr}",
        f"set CASE     = {case}",
        f"set PDSD     = {pdsd}",
        "",
        "set PDS_DIR  = $PDSD/$CASE",
        "mkdir -p $PDS_DIR/UFAST $PDS_DIR/UTHERMAL $PDS_DIR/UMCROSS \\",
        "         $PDS_DIR/MACROWRK $PDS_DIR/MACRO $PDS_DIR/FLUX $PDS_DIR/MICREF",
        "",
        "set LM       = $SRAC_DIR/bin/$LMN",
        "set DATE     = `date +%Y.%m.%d.%H.%M.%S`",
        "set WKDR     = $HOME/SRACtmp.$CASE.$DATE",
        "mkdir -p $WKDR $ODR",
        "",
        "setenv fu50  $SRAC_DIR/lib/burnlibT/$BRN",
        "setenv fu85  $SRAC_DIR/lib/kintab.dat",
        ("setenv fu89  $ODR/$CASE.SFT89.$DATE" if enable_fu89 else "# setenv fu89 $ODR/$CASE.SFT89.$DATE"),
        ("setenv fu98  $ODR/$CASE.SFT98.$DATE" if enable_fu98 else "# setenv fu98 $ODR/$CASE.SFT98.$DATE"),
        "setenv fu99  $ODR/$CASE.SFT99.$DATE",
        "set OUTLST = $ODR/$CASE.SFT06.$DATE",
        "",
        "cd $WKDR",
        "cat - << END_DATA | $LM >& $OUTLST",
    ]
    footer = [
        "END_DATA",
        "cd $HOME",
        "rm -rf $WKDR",
        ("# Keep PDS_DIR" if keep_pds else "rm -rf $PDS_DIR"),
    ]
    return "\n".join(header + input_lines + footer) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Generate a SRAC2006 input deck (or .sh script) from a YAML config.")
    ap.add_argument("yaml_file", help="Path to input YAML configuration")
    ap.add_argument("-o", "--output", help="Output file path (default: stdout)")
    ap.add_argument("--grammar", default=os.path.join(os.path.dirname(__file__), "01_input_grammar.yaml"),
                    help="Path to 01_input_grammar.yaml")
    ap.add_argument("--shell", action="store_true", help="Wrap output in a csh .sh script (uses shell_wrapper key if present)")
    ap.add_argument("--validate", action="store_true", help="Validate generated output with srac_validator.py")
    ap.add_argument("--profile", choices=["srac100m", "sracMax"], default=None,
                    help="Override compile profile for --validate (default: cfg['profile'] or srac100m)")
    args = ap.parse_args()

    grammar = load_grammar(args.grammar)
    with open(args.yaml_file, "r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)

    input_lines = generate_srac_lines(cfg, grammar)
    if args.shell or ("shell_wrapper" in cfg and cfg["shell_wrapper"]):
        text = wrap_in_csh(input_lines, cfg.get("shell_wrapper") or {})
    else:
        text = "\n".join(input_lines) + "\n"

    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8", newline="\n") as out_fh:
            out_fh.write(text)
        print(f"Generated: {args.output} ({len(input_lines)} SRAC input lines)")
    else:
        sys.stdout.write(text)

    if args.validate:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from srac_validator import validate_srac_lines

        prof = args.profile or cfg.get("profile", "srac100m")
        diags, meta = validate_srac_lines(input_lines, args.grammar, profile=prof)
        errs = [d for d in diags if d.severity == "ERROR"]
        warns = [d for d in diags if d.severity == "WARN"]
        print(f"[Validate ({prof})] Cases={meta['cases']} | {len(errs)} ERROR(s), {len(warns)} WARNING(s)", file=sys.stderr)
        for d in diags:
            print("  " + d.format(), file=sys.stderr)
        if errs:
            sys.exit(1)


if __name__ == "__main__":
    main()

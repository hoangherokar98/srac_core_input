#!/usr/bin/env python3
"""
SRAC2006 COREBN & HIST Input Generator (Grammar-Driven)
=======================================================
Generates valid HIST or COREBN input decks (or runnable csh .sh scripts) from
clean YAML problem configurations. Reads lexical limits from
work/07_corebn_hist_grammar.yaml and supports --validate via
corebn_hist_validator.py.

Dependencies: Python 3 standard library + PyYAML.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Dict, List, Optional, Sequence

import yaml

WORK_DIR = os.path.dirname(os.path.abspath(__file__))
if WORK_DIR not in sys.path:
    sys.path.insert(0, WORK_DIR)

from srac_generator import (
    fmt_cit_24i3,
    fmt_cit_6e12,
    fmt_float,
    fmt_int,
    pack_floats,
    pack_ints,
    pack_ream_tokens,
)


def pack_reac_strings(items: Sequence[str], mxchar: int, max_col: int = 72, compress: bool = True, comment: Optional[str] = None) -> List[str]:
    """Pack character tokens for HIST REAC(N, MXCHAR) with optional N(STR) repeat syntax."""
    clean = [str(s).strip()[:mxchar] for s in items]
    toks: List[str] = []
    if compress and len(clean) >= 4:
        i = 0
        n = len(clean)
        while i < n:
            j = i + 1
            while j < n and clean[j] == clean[i]:
                j += 1
            cnt = j - i
            if cnt >= 4 and clean[i] != "":
                toks.append(f"{cnt}({clean[i]})")
            else:
                toks.extend(clean[i:j])
            i = j
    else:
        toks = clean
    return pack_ream_tokens(toks, max_col=max_col, comment=comment, terminate=True)


def generate_hist_lines(cfg: Dict[str, Any], grammar: Dict[str, Any]) -> List[str]:
    max_col = int(grammar["lexical_rules"]["ream0"]["effective_max_col"])
    lines: List[str] = []
    igeom_cur = int(cfg.get("igeom", 0))
    ntnuc_cur = int(cfg.get("ntnuc", 0))
    nhvnuc_cur = int(cfg.get("nhvnuc", 0))
    fuel_types: Dict[str, int] = {}

    for step in cfg["steps"]:
        imod = int(step["imod"])
        nhis1 = int(step.get("nhis1", 0))
        nhis2 = int(step.get("nhis2", 0))
        lines.append("*" * 72)
        lines.extend(pack_ints([imod, nhis1, nhis2], max_col=max_col, comment=f"HIST IMOD={imod}"))

        if imod == 99:
            # PDSTPS calls STOP immediately after converting fu51 -> NHIS2
            return lines

        elif imod == 1:
            hdr = step.get("header", ["HIST INITIALIZATION", ""])
            lines.append(str(hdr[0])[:72])
            lines.append(str(hdr[1] if len(hdr) > 1 else "")[:72])
            igeom_cur = int(step["igeom"])
            nregi = int(step["nregi"])
            nregj = int(step.get("nregj", 0))
            nregkb = int(step.get("nregkb", 0))
            mats = step.get("materials", [])
            nmat = int(step.get("nmat", len(mats)))
            niso = step.get("depl_nuclides", [])
            hv = step.get("heavy_nuclides", [])
            ntnuc_cur = int(step.get("ntnuc", len(niso)))
            nhvnuc_cur = int(step.get("nhvnuc", len(hv)))

            lines.extend(pack_ints([igeom_cur, nregi, nregj, nregkb, nmat, ntnuc_cur, nhvnuc_cur], max_col=max_col, comment="IGEOM NREGI/J/KB NMAT NTNUC NHVNUC"))
            ig_abs = abs(igeom_cur)
            if igeom_cur < 0 or nmat >= 0:
                lines.extend(pack_ints(step["nmeshx"], max_col=max_col, comment="NMESHX", compress=True))
                lines.extend(pack_floats(step["xx"], max_col=max_col, comment="XX", compress=True))
                if ig_abs > 5:
                    lines.extend(pack_ints(step["nmeshy"], max_col=max_col, comment="NMESHY", compress=True))
                    lines.extend(pack_floats(step["yy"], max_col=max_col, comment="YY", compress=True))
                if ig_abs > 10:
                    lines.extend(pack_ints(step["nmeshz"], max_col=max_col, comment="NMESHZ", compress=True))
                    lines.extend(pack_floats(step["zz"], max_col=max_col, comment="ZZ", compress=True))
            if igeom_cur > 0 and nmat > 0:
                for m in mats:
                    mname = str(m["name"])[:8].ljust(8)
                    ifors = int(m["ifors"])
                    lines.extend(pack_ream_tokens([fmt_int(ifors)], max_col=max_col, prefix=mname + "  ", comment=m.get("comment")))
                    if ifors < 0:
                        lines.extend(pack_floats([m["volfs"]], max_col=max_col, comment="VOLFS"))
                if ntnuc_cur > 0:
                    lines.extend(pack_reac_strings(niso, 4, max_col=max_col, compress=False, comment="Dep.Nuclides"))
                if nhvnuc_cur > 0:
                    lines.extend(pack_reac_strings(hv, 4, max_col=max_col, compress=False, comment="Heavy Metals"))

        elif imod == 2:
            for ft in step.get("fuel_types", []):
                iopt = int(ft.get("iopt", 1))
                lines.extend(pack_ints([iopt], max_col=max_col, comment="FUELTU IOPT"))
                fname = str(ft["name"])[:8].ljust(8)
                nrkf = int(ft["nrkf"])
                nrk1 = int(ft["nrk1"])
                fuel_types[fname] = nrk1
                if iopt == 1:
                    lines.extend(pack_ream_tokens([fmt_int(nrkf), fmt_int(nrk1)], max_col=max_col, prefix=fname + "  "))
                else:
                    old_n = str(ft["old_name"])[:8].ljust(8)
                    lines.extend(pack_ream_tokens([fmt_int(nrkf), fmt_int(nrk1)], max_col=max_col, prefix=fname + old_n + "  "))
                lines.extend(pack_floats(ft["volf"], max_col=max_col, comment="VOLF", compress=True))
                tzinv = ft.get("tzinv")
                if tzinv is None:
                    tzinv = [0.0] * (nhvnuc_cur * nrk1)
                lines.extend(pack_floats(tzinv, max_col=max_col, comment="TZINV", compress=True))
                lines.extend(pack_reac_strings(ft["materials"], 8, max_col=max_col, compress=True, comment="MATSP"))
            lines.extend(pack_ints([0], max_col=max_col, comment="End IMOD=2"))

        elif imod == 3:
            for ot in step.get("other_types", []):
                iopt = int(ot.get("iopt", 1))
                lines.extend(pack_ints([iopt], max_col=max_col, comment="OTHERU IOPT"))
                oname = str(ot["name"])[:8].ljust(8)
                nrko = int(ot["nrko"])
                if iopt == 1:
                    lines.extend(pack_ream_tokens([fmt_int(nrko)], max_col=max_col, prefix=oname + "  "))
                else:
                    old_n = str(ot["old_name"])[:8].ljust(8)
                    lines.extend(pack_ream_tokens([fmt_int(nrko)], max_col=max_col, prefix=oname + old_n + "  "))
                lines.extend(pack_reac_strings(ot["materials"], 8, max_col=max_col, compress=True, comment="MATSP"))
            lines.extend(pack_ints([0], max_col=max_col, comment="End IMOD=3"))

        elif imod == 4:
            iopt = int(step.get("iopt", 1))
            lines.extend(pack_ints([iopt], max_col=max_col, comment="FUELU IOPT"))
            if iopt == 1:
                for fe in step.get("fuel_elements", []):
                    eid = str(fe["id"])[:8].ljust(8)
                    ftn = str(fe["fuel_type"])[:8].ljust(8)
                    inopt1 = int(fe.get("inopt1", 1))
                    inopt2 = int(fe.get("inopt2", 1))
                    bu = fe.get("burnup", [0.0, 0.0])
                    prefix = eid + "    " + ftn + "  "
                    toks = [fmt_int(inopt1), fmt_int(inopt2), fmt_float(bu[0]), fmt_float(bu[1])]
                    lines.extend(pack_ream_tokens(toks, max_col=max_col, prefix=prefix))
                    if inopt1 == 0 and igeom_cur > 10:
                        lines.extend(pack_floats(fe["burnuz"], max_col=max_col, compress=True))
                    if inopt2 == 0:
                        lines.extend(pack_floats(fe["zinv"], max_col=max_col, compress=True))
                # Terminator: blank 20-char (5A4) + 0 0 0.0 0.0
                lines.extend(pack_ream_tokens(["0", "0", "0.0", "0.0"], max_col=max_col, prefix=" " * 20 + " ", comment="End IMOD=4"))
            elif iopt == 3:
                for d in step.get("deletes", []):
                    lines.extend(pack_ream_tokens([fmt_int(d["nseq"])], max_col=max_col, prefix=str(d["id"])[:8].ljust(8) + " "))
                lines.extend(pack_ream_tokens(["0"], max_col=max_col, prefix=" " * 9))
            elif iopt == 4:
                ioptb = int(step["ioptb"])
                lines.extend(pack_ints([ioptb], max_col=max_col))
                if ioptb == 1:
                    lines.extend(pack_floats([step["hour"]], max_col=max_col))
                else:
                    for it in step.get("factors", []):
                        c12 = str(it["id"])[:8].ljust(8) + " " + str(it.get("mask", " "))[:1].ljust(3)
                        lines.extend(pack_ream_tokens([fmt_float(it["factor"])], max_col=max_col, prefix=c12 + " "))
                    lines.extend(pack_ream_tokens(["0.0"], max_col=max_col, prefix=" " * 13))
            elif iopt == 5:
                for it in step.get("decays", []):
                    c12 = str(it["id"])[:8].ljust(8) + " " + str(it.get("mask", " "))[:1].ljust(3)
                    lines.extend(pack_ream_tokens([fmt_float(it["dtime"])], max_col=max_col, prefix=c12 + " "))
                lines.extend(pack_ream_tokens(["0.0"], max_col=max_col, prefix=" " * 13))

        elif imod == 5:
            lines.extend(pack_ints([step["nbach1"], step["nbach2"]], max_col=max_col))
        elif imod == 7:
            for q in step.get("queries", []):
                lines.extend(pack_ints([q["iopt"], q.get("icbno", 0)], max_col=max_col))
            lines.extend(pack_ints([0, 0], max_col=max_col))
        elif imod == 10:
            for q in step.get("queries", []):
                lines.extend(pack_ream_tokens([fmt_int(q["iopt"])], max_col=max_col, prefix=str(q.get("id", ""))[:8].ljust(8) + " "))
            lines.extend(pack_ream_tokens(["0"], max_col=max_col, prefix=" " * 9))
        elif imod == 13:
            for m in step.get("members", []):
                lines.append(str(m)[:8].ljust(8))
            lines.append("")

    lines.extend(pack_ints([0, 0, 0], max_col=max_col, comment="End of HIST"))
    return lines


def generate_corebn_lines(cfg: Dict[str, Any], grammar: Dict[str, Any]) -> List[str]:
    max_col = int(grammar["lexical_rules"]["ream0"]["effective_max_col"])
    lines: List[str] = []

    titles = cfg.get("title", ["COREBN BURNUP CALCULATION", ""])
    if isinstance(titles, str):
        titles = [titles, ""]
    lines.append(str(titles[0])[:72])
    lines.append(str(titles[1] if len(titles) > 1 else "")[:72])

    ctrl = cfg["control"]
    fuel_list = cfg["fuel_loading"]
    cr_list = cfg.get("control_rods", [])

    nob = int(ctrl.get("nob", 1))
    noc = int(ctrl.get("noc", 1))
    nofcor = int(ctrl.get("nofcor", len(fuel_list)))
    noccor = int(ctrl.get("noccor", len(cr_list)))
    nsbstp_in = int(ctrl["nsbstp"])
    idate1 = int(ctrl.get("idate1", 0))
    idate2 = int(ctrl.get("idate2", 0))
    irccn1 = int(ctrl.get("irccn1", 0))
    irccn2 = int(ctrl.get("irccn2", 0))
    irccn3 = int(ctrl.get("irccn3", 2))
    irccn4 = int(ctrl.get("irccn4", 1))
    irccn5 = int(ctrl.get("irccn5", 0))
    irccn6 = int(ctrl.get("irccn6", 1))
    ixki = int(ctrl.get("ixki", 1))
    avftmp = float(ctrl.get("avftmp", 900.0))
    avmtmp = float(ctrl.get("avmtmp", 600.0))

    nsbstp_eff = nsbstp_in + 1 if irccn4 != 0 else nsbstp_in

    ctrl_toks = [
        fmt_int(x) for x in [
            nob, noc, nofcor, noccor, nsbstp_in, idate1, idate2,
            irccn1, irccn2, irccn3, irccn4, irccn5, irccn6, ixki,
        ]
    ] + [fmt_float(avftmp), fmt_float(avmtmp)]
    lines.extend(pack_ream_tokens(ctrl_toks, max_col=max_col, comment="CRBN Control"))

    if irccn3 == 3:
        lines.extend(pack_floats(cfg["facxe"], max_col=max_col, comment="FACXE"))
    if abs(irccn6) == 3:
        lines.extend(pack_ints(cfg["mdxyz"], max_col=max_col, comment="MDXYZ"))
    if irccn5 == 1:
        lines.extend(pack_floats(cfg["tempf"], max_col=max_col, comment="TEMPF(11)"))
        lines.extend(pack_floats(cfg["tempm"], max_col=max_col, comment="TEMPM(11)"))

    lines.extend(pack_floats(cfg["period_hours"], max_col=max_col, comment="Period (hr)"))
    pwr = cfg["power_mwt"]
    if not isinstance(pwr, list):
        pwr = [pwr] * nsbstp_eff
    lines.extend(pack_floats(pwr, max_col=max_col, comment="Power (MWt)", compress=True))

    # Block 5: Fuel loading
    lines.append("* Loading of fuel elements")
    for fe in fuel_list:
        fid = str(fe["id"])[:8].ljust(8)
        boxes = fe["boxes"] if "boxes" in fe else [[fe["lx1"], fe["lx2"], fe["ly1"], fe["ly2"]]]
        # Ensure negative lx1 on all boxes except the last one
        b0 = list(boxes[0])
        if len(boxes) > 1 and b0[0] > 0:
            b0[0] = -b0[0]
        lz1 = int(fe.get("lz1", 1))
        itemp = int(fe.get("itemp", -1))
        corf = int(fe.get("corf", 0))
        ifsame = int(fe.get("ifsame", 0))
        toks = [fmt_int(x) for x in [b0[0], b0[1], b0[2], b0[3], lz1, itemp, corf, ifsame]]
        lines.extend(pack_ream_tokens(toks, max_col=max_col, prefix=fid + "  "))
        for bi_idx, bx in enumerate(boxes[1:], 1):
            b = list(bx)
            if bi_idx < len(boxes) - 1 and b[0] > 0:
                b[0] = -b[0]
            lines.extend(pack_ints(b, max_col=max_col))
        if ifsame == 0:
            if itemp == 0 or itemp > 100:
                lines.extend(pack_floats(fe["zftemp"], max_col=max_col))
                lines.extend(pack_floats(fe["zmtemp"], max_col=max_col))

    # Block 6: Control rod loading
    if cr_list:
        lines.append("* Loading of control rods")
        for cr in cr_list:
            cid = str(cr["id"])[:8].ljust(8)
            mnc = str(cr["mat"])[:8].ljust(8)
            boxes = cr["boxes"] if "boxes" in cr else [[cr["lx1"], cr["lx2"], cr["ly1"], cr["ly2"]]]
            b0 = list(boxes[0])
            if len(boxes) > 1 and b0[0] > 0:
                b0[0] = -b0[0]
            prefix = cid + "    " + mnc + "  "
            toks = [fmt_int(x) for x in b0] + [fmt_float(z) for z in cr["clocz"]]
            lines.extend(pack_ream_tokens(toks, max_col=max_col, prefix=prefix))
            for bi_idx, bx in enumerate(boxes[1:], 1):
                b = list(bx)
                if bi_idx < len(boxes) - 1 and b[0] > 0:
                    b[0] = -b[0]
                lines.extend(pack_ints(b, max_col=max_col))
            if "lcz" in cr and cr["lcz"]:
                lines.extend(pack_ints(cr["lcz"], max_col=max_col))

    # Block 7: Background material + Non-fuel overlays
    lines.append("* Background & non-fuel overlays")
    lines.append(str(cfg["background_material"])[:8].ljust(8))
    for ov in cfg.get("nonfuel_overlays", []):
        lines.append(str(ov["name"])[:8].ljust(8))
        for bx in ov["boxes"]:
            lines.extend(pack_ints(bx, max_col=max_col))
        lines.extend(pack_ints([0, 0, 0, 0, 0], max_col=max_col))
    lines.append("")  # End of Block 7

    # Block 8: Minimal CITATION skeleton
    lines.append("* CITATION skeleton")
    cit = cfg["citation"]
    if "raw_lines" in cit:
        lines.extend(str(x) for x in cit["raw_lines"])
        if not lines or lines[-1].strip() != "999":
            lines.append("999")
    else:
        s1 = cit["sec001"]
        lines.append("001")
        lines.append(fmt_cit_24i3(s1.get("ngc", [0] * 18 + [1] + [0] * 5)))
        lines.append(fmt_cit_24i3(s1.get("iedg", [1] + [0] * 11 + [1] + [0] * 11)))
        itmx = s1.get("itmx", [200])
        lines.append(itmx if isinstance(itmx, str) else fmt_cit_24i3(itmx))
        timx = s1.get("timx", [1.5, 0.001])
        lines.append(timx if isinstance(timx, str) else fmt_cit_6e12(timx))

        s3 = cit["sec003"]
        lines.append("003")
        lines.append(fmt_cit_24i3(s3.get("nuac", [0] * 24)))
        epi = s3.get("epi", [1.0e-4, 1.0e-5])
        lines.append(epi if isinstance(epi, str) else fmt_cit_6e12(epi))
        xmis = s3.get("xmis", [0.0])
        lines.append(xmis if isinstance(xmis, str) else fmt_cit_6e12(xmis))
        for bc_line in s3.get("group_bc_lines", []):
            lines.append(fmt_cit_6e12(bc_line) if isinstance(bc_line, list) else str(bc_line))

        for extra in cit.get("extra_sections", []):
            lines.append(f"{int(extra['id']):03d}")
            for ln in extra["lines"]:
                lines.append(str(ln))
        lines.append("999")

    return lines


def wrap_hist_csh(input_lines: List[str], sw: Dict[str, Any]) -> str:
    crbn_dir = sw.get("crbn_dir", "$HOME/SRAC2006/COREBN")
    lmn = sw.get("lmn", "HIST.100m")
    odr = sw.get("odr", "$CRBN_DIR/smpl/outp")
    xdr = sw.get("xdr", "$CRBN_DIR/smpl/macroPDS")
    hto = sw.get("hto", "")
    htn = sw.get("htn", "$ODR/HIST.BO1C")
    psx = sw.get("psx", "$CRBN_DIR/smpl/macroPS.dat")
    case = sw.get("case", "HISTrun")

    hdr = [
        "#!/bin/csh",
        "# Generated by corebn_hist_generator.py (HIST)",
        f"set CRBN_DIR = {crbn_dir}",
        f"set LMN      = {lmn}",
        f"set ODR      = {odr}",
        f"set XDR      = {xdr}",
        f"set HTO      = {hto}",
        f"set HTN      = {htn}",
        f"set PSX      = {psx}",
        f"set CASE     = {case}",
        "set LM       = $CRBN_DIR/bin/$LMN",
        "set TAB      = $CRBN_DIR/lib/standard",
        "set DATE     = `date +%Y.%m.%d.%H.%M.%S`",
        "set WKDR     = $HOME/HISTtmp.$CASE.$DATE",
        "mkdir -p $WKDR $ODR",
        "set OUTLST   = $ODR/$CASE.HFT06.$DATE",
        ("setenv fu10  $HTO" if hto else "# setenv fu10 $HTO"),
        ("setenv fu20  $HTN" if htn else "# setenv fu20 $HTN"),
        "setenv fu52  $TAB",
        ("setenv fu90  $PSX" if sw.get("use_psx", False) else "# setenv fu90 $PSX"),
        "echo $XDR > $WKDR/tmp.$DATE",
        "cd $XDR",
        "ls -1 ????[AFD]??? >> $WKDR/tmp.$DATE",
        "setenv fu51  $WKDR/tmp.$DATE",
        "cd $WKDR",
        "cat - << END_DATA | $LM >& $OUTLST",
    ]
    ftr = ["END_DATA", "cd $HOME", "rm -rf $WKDR"]
    return "\n".join(hdr + input_lines + ftr) + "\n"


def wrap_corebn_csh(input_lines: List[str], sw: Dict[str, Any]) -> str:
    crbn_dir = sw.get("crbn_dir", "$HOME/SRAC2006/COREBN")
    lmn = sw.get("lmn", "CRBN.100m")
    odr = sw.get("odr", "$CRBN_DIR/smpl/outp")
    hto = sw.get("hto", "$ODR/HIST.BO1C")
    htn = sw.get("htn", "$ODR/HIST.EO1C")
    psx = sw.get("psx", "$CRBN_DIR/smpl/macroPS.dat")
    case = sw.get("case", "CRBNrun")

    hdr = [
        "#!/bin/csh",
        "# Generated by corebn_hist_generator.py (COREBN)",
        f"set CRBN_DIR = {crbn_dir}",
        f"set LMN      = {lmn}",
        f"set ODR      = {odr}",
        f"set HTO      = {hto}",
        f"set HTN      = {htn}",
        f"set PSX      = {psx}",
        f"set CASE     = {case}",
        "set LM       = $CRBN_DIR/bin/$LMN",
        "set DATE     = `date +%Y.%m.%d.%H.%M.%S`",
        "set WKDR     = $HOME/CRBNtmp.$CASE.$DATE",
        "mkdir -p $WKDR $ODR",
        "set OUTLST   = $ODR/$CASE.CFT06.$DATE",
        "setenv fu99  $ODR/$CASE.CFT99.$DATE",
        "setenv fu90  $PSX",
        "setenv fu92  $HTO",
        "setenv fu93  $HTN",
        "cd $WKDR",
        "cat - << END_DATA | $LM >& $OUTLST",
    ]
    ftr = ["END_DATA", "cd $HOME", "rm -rf $WKDR"]
    return "\n".join(hdr + input_lines + ftr) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Generate a SRAC2006 HIST or COREBN input deck from YAML.")
    ap.add_argument("yaml_file", help="Path to YAML configuration")
    ap.add_argument("-o", "--output", help="Output path (default: stdout)")
    ap.add_argument("--grammar", default=os.path.join(WORK_DIR, "07_corebn_hist_grammar.yaml"))
    ap.add_argument("--shell", action="store_true", help="Wrap output in a runnable csh .sh script")
    ap.add_argument("--validate", action="store_true", help="Validate generated output via corebn_hist_validator.py")
    args = ap.parse_args()

    with open(args.grammar, "r", encoding="utf-8") as fh:
        grammar = yaml.safe_load(fh)
    with open(args.yaml_file, "r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)

    prog = str(cfg.get("program", "hist" if "steps" in cfg else "corebn")).lower()
    if prog == "hist":
        input_lines = generate_hist_lines(cfg, grammar)
        text = wrap_hist_csh(input_lines, cfg.get("shell_wrapper") or {}) if (args.shell or cfg.get("shell_wrapper")) else ("\n".join(input_lines) + "\n")
    elif prog == "corebn":
        input_lines = generate_corebn_lines(cfg, grammar)
        text = wrap_corebn_csh(input_lines, cfg.get("shell_wrapper") or {}) if (args.shell or cfg.get("shell_wrapper")) else ("\n".join(input_lines) + "\n")
    else:
        raise ValueError(f"Unknown program: {prog} (expected 'hist' or 'corebn')")

    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8", newline="\n") as out_fh:
            out_fh.write(text)
        print(f"Generated ({prog.upper()}): {args.output} ({len(input_lines)} input lines)")
    else:
        sys.stdout.write(text)

    if args.validate:
        from corebn_hist_validator import validate_corebn_lines, validate_hist_lines
        if prog == "hist":
            diags, meta = validate_hist_lines(input_lines, args.grammar)
        else:
            diags, meta = validate_corebn_lines(input_lines, args.grammar)
        errs = [d for d in diags if d.severity == "ERROR"]
        warns = [d for d in diags if d.severity == "WARN"]
        print(f"[Validate {prog.upper()}] {meta} | {len(errs)} ERROR(s), {len(warns)} WARNING(s)", file=sys.stderr)
        for d in diags:
            print("  " + d.format(), file=sys.stderr)
        if errs:
            sys.exit(1)


if __name__ == "__main__":
    main()

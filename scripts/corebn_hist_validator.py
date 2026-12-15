#!/usr/bin/env python3
"""
SRAC2006 COREBN & HIST Input Validator (Grammar-Driven)
=======================================================
Loads grammar & compile limits from work/07_corebn_hist_grammar.yaml and
validates HIST and COREBN input decks or .sh wrapper scripts:
  - DTLIST + REAM0 + REAC lexical rules (col <= 72, no TAB, exact counts)
  - HIST modules IMOD = 0..16, 99 (INIT, FUELTU, OTHERU, FUELU, OPERD, listings, PDSTPS)
  - COREBN CRBNIN + CRBNI2 + CITATION skeleton (001, 003, optional 024.., 999)
  - Compile-limit checks (crbn100m: NSBSMX, NOFCMX, NOCCMX, MAXMTN, MAXX/Y/Z, etc.)
  - Known original-source bug warnings (ndenl.f:46, init3.f:35)

Dependencies: Python 3 standard library + PyYAML.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import yaml

WORK_DIR = os.path.dirname(os.path.abspath(__file__))
if WORK_DIR not in sys.path:
    sys.path.insert(0, WORK_DIR)

from srac_validator import Diagnostic, extract_input_lines


class CorebnGrammar:
    def __init__(self, grammar_path: str, profile: str = "crbn100m"):
        with open(grammar_path, "r", encoding="utf-8") as fh:
            self.raw: Dict[str, Any] = yaml.safe_load(fh)
        self.lexical = self.raw["lexical_rules"]
        self.limits = self.raw["compile_limits"][profile]
        self.profile = profile
        self.geom_codes = set(int(k) for k in self.raw["geometry_codes"]["values"].keys())
        self.hist_allowed_imod = set(self.raw["hist"]["loop_card"]["fields"][0]["allowed"])
        self.crbn_ctrl_fields = {
            f["name"]: f for f in self.raw["corebn"]["cards"][1]["fields"]
        }


class CorebnStream:
    """Faithful DTLIST + REAM0 + REAC reader using limits from 07_corebn_hist_grammar.yaml."""

    def __init__(self, start_line: int, raw_lines: List[str], g: CorebnGrammar, diags: List[Diagnostic]):
        self.g = g
        self.diags = diags
        self.comment_char = g.lexical["dtlist"]["comment_col1_char"]
        self.max_col_dtlist = int(g.lexical["dtlist"]["max_col"])
        self.eff_max_col = int(g.lexical["ream0"]["effective_max_col"])
        self.max_tok_len = int(g.lexical["ream0"]["max_token_len"])
        self.term_char = g.lexical["ream0"]["line_terminator"]
        self.cont_char = g.lexical["ream0"]["continuation_comment"]
        self.char_width = int(g.lexical["ream0"]["char_word_width"])

        self.raw = [(start_line + i, ln) for i, ln in enumerate(raw_lines)]
        self.data: List[Tuple[int, str]] = []
        for ln_no, ln in self.raw:
            trimmed = ln.rstrip()
            if len(trimmed) > self.max_col_dtlist and not ln.startswith(self.comment_char):
                self.diags.append(Diagnostic(
                    "WARN", ln_no, "DTLIST",
                    f"Dòng dài {len(trimmed)} cột vượt giới hạn {self.max_col_dtlist} cột của DTLIST",
                    "lexical_rules/dtlist", g.lexical["dtlist"]["source"]
                ))
            if not ln.startswith(self.comment_char):
                self.data.append((ln_no, ln))
        self.idx = 0

    def eof(self) -> bool:
        return self.idx >= len(self.data)

    def current_line_no(self) -> int:
        if self.idx < len(self.data):
            return self.data[self.idx][0]
        return self.raw[-1][0] if self.raw else 1

    def read_line(self, card: str, sref: str = "") -> Tuple[Optional[int], Optional[str]]:
        if self.eof():
            self.diags.append(Diagnostic("ERROR", self.current_line_no(), card, "Kết thúc file đột ngột (EOF)", card, sref))
            return None, None
        ln_no, ln = self.data[self.idx]
        self.idx += 1
        return ln_no, ln

    def ream(self, nca: int, nci: int, ncr: int, card: str, sref: str = "") -> Tuple[List[str], List[int], List[float], int]:
        av: List[str] = []
        iv: List[int] = []
        rv: List[float] = []
        first_ln = self.current_line_no()
        line = ""
        ipos = 0
        nchar = 0
        jlast = 0
        sl = -1

        if nca > 0:
            while len(av) < nca:
                if self.eof():
                    self.diags.append(Diagnostic("ERROR", first_ln, card, f"EOF khi đọc {nca} từ A{self.char_width}", card, sref))
                    raise StopIteration("EOF")
                ln_no, raw = self.data[self.idx]
                self.idx += 1
                tail = raw[self.eff_max_col:].strip()
                if tail and self.term_char not in raw[:self.eff_max_col] and not tail.startswith((self.cont_char, self.term_char)):
                    self.diags.append(Diagnostic("WARN", ln_no, card, f"Dữ liệu sau cột {self.eff_max_col} bị bỏ qua", "lexical_rules/ream0", "SRAC/src/common/ream0.f:17,59"))
                line = raw[:self.eff_max_col].ljust(self.eff_max_col + 1)
                sl = line.find(self.term_char)
                nchar = sl if sl >= 0 else self.eff_max_col
                ipos = 0
                while ipos < nchar and len(av) < nca:
                    end = min(nchar, ipos + self.char_width)
                    av.append(line[ipos:end].ljust(self.char_width))
                    ipos = end
            if sl >= 0:
                jlast = 1

        ndata = nci + ncr
        idata = 0
        nrep = 0
        irep = 0
        cur_ln = first_ln

        while idata < ndata:
            if ipos == 0 or ipos >= nchar:
                if jlast != 0:
                    break
                if self.eof():
                    self.diags.append(Diagnostic("ERROR", cur_ln, card, f"EOF (cần {ndata} số, mới đọc {idata})", card, sref))
                    raise StopIteration("EOF")
                cur_ln, raw = self.data[self.idx]
                self.idx += 1
                if "\t" in raw[:self.eff_max_col]:
                    self.diags.append(Diagnostic("ERROR", cur_ln, card, "Phát hiện ký tự TAB trong 72 cột đầu", "lexical_rules/ream0", "SRAC/src/common/ream0.f:140"))
                tail = raw[self.eff_max_col:].strip()
                if tail and not tail.startswith((self.cont_char, self.term_char)) and self.term_char not in raw[:self.eff_max_col] and self.cont_char not in raw[:self.eff_max_col]:
                    self.diags.append(Diagnostic("WARN", cur_ln, card, f"Nội dung sau cột {self.eff_max_col} bị cắt bỏ", "lexical_rules/ream0", "SRAC/src/common/ream0.f:17,113"))
                line = raw[:self.eff_max_col].ljust(self.eff_max_col + 1)
                ldlr = line.find(self.cont_char)
                lslsh = line.find(self.term_char)
                if lslsh >= 0 and (ldlr < 0 or lslsh < ldlr):
                    jlast = 1
                    nchar = lslsh
                else:
                    nchar = ldlr if ldlr >= 0 else self.eff_max_col
                ipos = 0

            is_pos = -1
            i = ipos
            while i < nchar:
                ch = line[i]
                if is_pos < 0:
                    if ch != " ":
                        is_pos = i
                elif ch in " ,*()+-Ee":
                    ipos = i
                    if ch == " ":
                        j = ipos + 1
                        while j < nchar and line[j] == " ":
                            j += 1
                        ipos = j
                    if ipos < nchar and line[ipos] in "Ee":
                        if ipos + 1 < nchar and line[ipos + 1] in "+-":
                            ipos += 1
                        j = ipos + 1
                        while j < nchar and line[j] not in " ,)+-":
                            j += 1
                        ipos = j
                    break
                i += 1
            else:
                ipos = nchar

            if is_pos < 0:
                ipos = nchar
                continue

            token = line[is_pos:ipos].replace(" ", "")
            if len(token) > self.max_tok_len:
                self.diags.append(Diagnostic("ERROR", cur_ln, card, f"Token số vượt {self.max_tok_len} ký tự: '{token}'", "lexical_rules/ream0", "SRAC/src/common/ream0.f:199"))
                raise StopIteration("TOKEN_LEN")

            next_ch = line[ipos] if ipos < len(line) else " "
            if next_ch in "(*":
                try:
                    nrep = int(token)
                except ValueError:
                    self.diags.append(Diagnostic("ERROR", cur_ln, card, f"Hệ số lặp không hợp lệ: '{token}'", card, sref))
                    raise StopIteration("BAD_REP")
                if next_ch == "*":
                    nrep = -nrep
                irep = 0
                ipos += 1
                continue

            if nrep < 0:
                dinc = float(token)
            else:
                idata += 1
                if idata <= nci:
                    try:
                        iv.append(int(token))
                    except ValueError:
                        self.diags.append(Diagnostic("ERROR", cur_ln, card, f"Sai kiểu số nguyên (#{idata}/{nci}): '{token}'", card, sref))
                        raise StopIteration("BAD_INT")
                else:
                    try:
                        rv.append(float(token))
                    except ValueError:
                        self.diags.append(Diagnostic("ERROR", cur_ln, card, f"Sai kiểu số thực (#{idata-nci}/{ncr}): '{token}'", card, sref))
                        raise StopIteration("BAD_REAL")

            if nrep > 0:
                irep += 1

            if next_ch == ")":
                for _ in range(max(0, nrep - 1)):
                    for _k in range(irep):
                        idata += 1
                        if idata <= ndata:
                            if idata <= nci:
                                iv.append(iv[-irep])
                            else:
                                rv.append(float(iv[nci + len(rv) - irep]) if len(rv) < irep else rv[-irep])
                nrep = 0
                ipos += 1
                continue
            elif nrep < 0:
                for _ in range(-nrep):
                    idata += 1
                    if idata <= nci:
                        iv.append(iv[-1] + int(dinc))
                    else:
                        rv.append((float(iv[-1]) if len(rv) == 0 else rv[-1]) + dinc)
                nrep = 0
                continue
            if next_ch == ",":
                ipos += 1

        if idata != ndata:
            self.diags.append(Diagnostic("ERROR", cur_ln, card, f"Số phần tử không khớp (cần {ndata}, đọc {idata}) -> STOP 901", card, sref))
            raise StopIteration("COUNT")
        return av, iv, rv, first_ln

    def reac(self, ndata: int, mxchar: int, card: str, sref: str = "") -> Tuple[List[str], int]:
        """Faithful Python implementation of COREBN/src/hist/reac.f (free-format char array with N(STR))."""
        out: List[str] = []
        first_ln = self.current_line_no()
        while len(out) < ndata:
            if self.eof():
                self.diags.append(Diagnostic("ERROR", first_ln, card, f"REAC gặp EOF (cần {ndata} chuỗi, mới đọc {len(out)})", "lexical_rules/reac", "COREBN/src/hist/reac.f:43"))
                raise StopIteration("REAC_EOF")
            cur_ln, raw = self.data[self.idx]
            self.idx += 1
            if "\t" in raw[:self.eff_max_col]:
                self.diags.append(Diagnostic("ERROR", cur_ln, card, "Phát hiện ký tự TAB trong REAC", "lexical_rules/reac", "COREBN/src/hist/reac.f:43"))
            line = raw[:self.eff_max_col]
            done_slash = False
            i = 0
            n = len(line)
            while i < n:
                ch = line[i]
                if ch == "&":
                    break
                if ch == "/":
                    done_slash = True
                    break
                if ch in " ,":
                    if ch == "," and (i == 0 or line[i - 1] in " ,"):
                        out.append(" " * mxchar)
                    i += 1
                    continue
                # Read token until space, comma, '(', '/', '&'
                j = i
                while j < n and line[j] not in " ,(/&":
                    j += 1
                if j < n and line[j] == "(":
                    rep_str = line[i:j].strip()
                    nrep = int(rep_str) if rep_str else 1
                    k = line.find(")", j + 1)
                    if k < 0:
                        self.diags.append(Diagnostic("ERROR", cur_ln, card, "REAC thiếu dấu ')' đóng ngoặc lặp", "lexical_rules/reac", "COREBN/src/hist/reac.f:93-97"))
                        raise StopIteration("REAC_PAREN")
                    inner = line[j + 1 : k]
                    if len(inner) > mxchar:
                        self.diags.append(Diagnostic("WARN", cur_ln, card, f"Chuỗi REAC '{inner}' dài hơn {mxchar} ký tự", "lexical_rules/reac", "COREBN/src/hist/reac.f:101"))
                    for _ in range(nrep):
                        out.append(inner[:mxchar].ljust(mxchar))
                    i = k + 1
                else:
                    tok = line[i:j]
                    if len(tok) > mxchar:
                        self.diags.append(Diagnostic("WARN", cur_ln, card, f"Chuỗi REAC '{tok}' dài hơn {mxchar} ký tự", "lexical_rules/reac", "COREBN/src/hist/reac.f:64"))
                    out.append(tok[:mxchar].ljust(mxchar))
                    i = j
            if done_slash:
                break
        if len(out) != ndata:
            self.diags.append(Diagnostic("ERROR", first_ln, card, f"REAC không khớp số chuỗi (cần {ndata}, đọc {len(out)})", "lexical_rules/reac", "COREBN/src/hist/reac.f:130"))
            raise StopIteration("REAC_COUNT")
        return out, first_ln


def detect_program(raw_lines: List[str]) -> str:
    """Auto-detect whether an input deck belongs to HIST or COREBN."""
    data = [l for l in raw_lines if not l.startswith("*") and l.strip() != ""]
    if not data:
        return "hist"
    # First non-comment line of HIST is 3 integers: IMOD NHIS1 NHIS2 (e.g. '1 0 10' or '99 0 90')
    head = data[0].split("/")[0].split("&")[0].strip().split()
    if len(head) == 3 and all(re.match(r"^[+-]?\d+$", t) for t in head):
        return "hist"
    return "corebn"


def validate_hist_lines(
    raw_lines: List[str],
    grammar_path: str,
    profile: str = "crbn100m",
    start_ln: int = 1,
) -> Tuple[List[Diagnostic], Dict[str, Any]]:
    g = CorebnGrammar(grammar_path, profile=profile)
    lim = g.limits
    diags: List[Diagnostic] = []
    st = CorebnStream(start_ln, raw_lines, g, diags)

    modules_run: List[int] = []
    # Track state created in IMOD=1..3 for cross-validation within the same HIST run
    igeom = 0
    nmat = 0
    ntnuc = 0
    nhvnuc = 0
    defined_mats: set = set()
    fuel_types: Dict[str, Tuple[int, int]] = {}  # FTCOM -> (NRKF, NRK1)
    other_types: Dict[str, int] = {}

    try:
        while not st.eof():
            _, iv, _, ln_mod = st.ream(0, 3, 0, "HIST:MODULE_SELECT", "COREBN/src/hist/main000.f:56")
            imod, nhis1, nhis2 = iv
            if imod == 0:
                break
            if imod not in g.hist_allowed_imod:
                diags.append(Diagnostic("ERROR", ln_mod, "HIST:MODULE_SELECT", f"IMOD={imod} không hợp lệ (chỉ chấp nhận 0..16 hoặc 99)", "hist/loop_card", "COREBN/src/hist/main000.f:60-63"))
                break
            modules_run.append(imod)

            if imod == 99:
                # PDSTPS stops immediately after converting fu51 -> fu90 (pdstps.f:92)
                break

            elif imod == 1:
                st.read_line("HIST:INIT_HEADER", "COREBN/src/hist/init.f:48")
                st.read_line("HIST:INIT_HEADER", "COREBN/src/hist/init.f:48")
                _, p7, _, ln_p = st.ream(0, 7, 0, "HIST:INIT_PARAMS", "COREBN/src/hist/init.f:50")
                igeom, nregi, nregj, nregkb, nmat, ntnuc, nhvnuc = p7
                if igeom < 0:
                    # INIT2 geometry update
                    ig_abs = abs(igeom)
                    if ig_abs not in g.geom_codes:
                        diags.append(Diagnostic("ERROR", ln_p, "HIST:INIT2", f"IGEOM={igeom} ngoài phạm vi hợp lệ", "hist/modules/1", "COREBN/src/hist/init2.f:42"))
                    st.ream(0, nregi, 0, "HIST:INIT2_X", "COREBN/src/hist/init2.f:60")
                    st.ream(0, 0, nregi, "HIST:INIT2_X", "COREBN/src/hist/init2.f:61")
                    if ig_abs > 5:
                        st.ream(0, nregj, 0, "HIST:INIT2_Y", "COREBN/src/hist/init2.f:72")
                        st.ream(0, 0, nregj, "HIST:INIT2_Y", "COREBN/src/hist/init2.f:73")
                    if ig_abs > 10:
                        st.ream(0, nregkb, 0, "HIST:INIT2_Z", "COREBN/src/hist/init2.f:81")
                        st.ream(0, 0, nregkb, "HIST:INIT2_Z", "COREBN/src/hist/init2.f:82")
                elif nmat < 0:
                    diags.append(Diagnostic("WARN", ln_p, "HIST:INIT3", "NMAT<0 gọi INIT3 (có lỗi gốc init3.f:35 kiểm tra IFORS thay vì IFORSI)", "hist/modules/1", "COREBN/src/hist/init3.f:35"))
                    for _ in range(-nmat):
                        _, ifo, _, _ = st.ream(4, 1, 0, "HIST:INIT3", "COREBN/src/hist/init3.f:33")
                        if ifo[0] < 0:
                            st.ream(0, 0, 1, "HIST:INIT3", "COREBN/src/hist/init3.f:36")
                else:
                    if igeom not in g.geom_codes:
                        diags.append(Diagnostic("ERROR", ln_p, "HIST:INIT_PARAMS", f"IGEOM={igeom} không thuộc tập hợp lệ {sorted(g.geom_codes)}", "geometry_codes", "COREBN/src/hist/init.f:55"))
                    if nregi > lim["MAXX"] or nregj > lim["MAXY"] or nregkb > lim["MAXZ"]:
                        diags.append(Diagnostic("ERROR", ln_p, "HIST:INIT_PARAMS", f"Số vùng ({nregi},{nregj},{nregkb}) vượt giới hạn ({lim['MAXX']},{lim['MAXY']},{lim['MAXZ']})", "hist/modules/1", "COREBN/src/hist/init.f:70"))
                    if nmat > lim["MAXMTN"]:
                        diags.append(Diagnostic("ERROR", ln_p, "HIST:INIT_PARAMS", f"NMAT={nmat} > MAXMTN={lim['MAXMTN']}", "hist/modules/1", "COREBN/src/hist/init.f:99"))
                    st.ream(0, nregi, 0, "HIST:INIT_NMESHX", "COREBN/src/hist/init.f:74")
                    st.ream(0, 0, nregi, "HIST:INIT_XX", "COREBN/src/hist/init.f:75")
                    if igeom > 5:
                        st.ream(0, nregj, 0, "HIST:INIT_NMESHY", "COREBN/src/hist/init.f:86")
                        st.ream(0, 0, nregj, "HIST:INIT_YY", "COREBN/src/hist/init.f:87")
                    if igeom > 10:
                        st.ream(0, nregkb, 0, "HIST:INIT_NMESHZ", "COREBN/src/hist/init.f:95")
                        st.ream(0, 0, nregkb, "HIST:INIT_ZZ", "COREBN/src/hist/init.f:96")
                    for _m in range(nmat):
                        mav, miv, _, ln_m = st.ream(2, 1, 0, "HIST:INIT_MAT", "COREBN/src/hist/init.f:104")
                        mname = (mav[0] + mav[1]).ljust(8)
                        defined_mats.add(mname)
                        if miv[0] < 0:
                            st.ream(0, 0, 1, "HIST:INIT_VOLFS", "COREBN/src/hist/init.f:107")
                    if ntnuc > 0:
                        if ntnuc > lim["MXISO"]:
                            diags.append(Diagnostic("ERROR", ln_p, "HIST:INIT_PARAMS", f"NTNUC={ntnuc} > MXISO={lim['MXISO']}", "hist/modules/1", "COREBN/src/hist/init.f:156"))
                        niso_list, _ = st.reac(ntnuc, 4, "HIST:INIT_NISO", "COREBN/src/hist/init.f:160")
                    else:
                        niso_list = []
                    if nhvnuc > 0:
                        if nhvnuc > lim["MXHVIS"]:
                            diags.append(Diagnostic("ERROR", ln_p, "HIST:INIT_PARAMS", f"NHVNUC={nhvnuc} > MXHVIS={lim['MXHVIS']}", "hist/modules/1", "COREBN/src/hist/init.f:217"))
                        hv_list, ln_hv = st.reac(nhvnuc, 4, "HIST:INIT_NHVISO", "COREBN/src/hist/init.f:221")
                        if niso_list:
                            niso_3 = set(x[1:4] for x in niso_list)
                            for hv in hv_list:
                                if hv[1:4] not in niso_3:
                                    diags.append(Diagnostic("ERROR", ln_hv, "HIST:INIT_NHVISO", f"Nuclide nặng '{hv.strip()}' không có trong danh sách NISO", "hist/modules/1", "COREBN/src/hist/init.f:262-267"))

            elif imod == 2:
                while True:
                    _, io, _, ln_o = st.ream(0, 1, 0, "HIST:FUELTU_IOPT", "COREBN/src/hist/fueltu.f:60")
                    if io[0] == 0:
                        break
                    if io[0] not in (1, 2):
                        diags.append(Diagnostic("ERROR", ln_o, "HIST:FUELTU_IOPT", f"IOPT={io[0]} phải là 0, 1 hoặc 2", "hist/modules/2", "COREBN/src/hist/fueltu.f:63-66"))
                        raise StopIteration("FUELTU_OPT")
                    nca_ft = 2 if io[0] == 1 else 4
                    fav, fiv, _, ln_ft = st.ream(nca_ft, 2, 0, "HIST:FUELTU_HDR", "COREBN/src/hist/fueltu.f:71,132")
                    ftname = (fav[0] + fav[1]).ljust(8)
                    nrkf, nrk1 = fiv[0], fiv[1]
                    if nrkf > lim["MAXKF"] or nrk1 > lim["MAXK1"]:
                        diags.append(Diagnostic("ERROR", ln_ft, "HIST:FUELTU_HDR", f"NRKF={nrkf} hoặc NRK1={nrk1} vượt giới hạn ({lim['MAXKF']},{lim['MAXK1']})", "hist/modules/2", "COREBN/src/hist/fueltu.f:73-80"))
                    st.ream(0, 0, nrk1, "HIST:FUELTU_VOLF", "COREBN/src/hist/fueltu.f:83")
                    if nhvnuc > 0:
                        st.ream(0, 0, nhvnuc * nrk1, "HIST:FUELTU_TZINV", "COREBN/src/hist/fueltu.f:84")
                    mats_sp, ln_ms = st.reac(nrkf, 8, "HIST:FUELTU_MATSP", "COREBN/src/hist/fueltu.f:95")
                    if defined_mats:
                        for ms in mats_sp:
                            if ms.strip() and ms not in defined_mats:
                                diags.append(Diagnostic("ERROR", ln_ms, "HIST:FUELTU_MATSP", f"Vật liệu '{ms.strip()}' chưa được khai báo ở IMOD=1", "hist/modules/2", "COREBN/src/hist/fueltu.f:117-121"))
                    fuel_types[ftname] = (nrkf, nrk1)

            elif imod == 3:
                while True:
                    _, io, _, ln_o = st.ream(0, 1, 0, "HIST:OTHERU_IOPT", "COREBN/src/hist/otheru.f:42")
                    if io[0] == 0:
                        break
                    if io[0] not in (1, 2):
                        diags.append(Diagnostic("ERROR", ln_o, "HIST:OTHERU_IOPT", f"IOPT={io[0]} phải là 0, 1 hoặc 2", "hist/modules/3", "COREBN/src/hist/otheru.f:45-48"))
                        raise StopIteration("OTHERU_OPT")
                    nca_ot = 2 if io[0] == 1 else 4
                    oav, oiv, _, ln_ot = st.ream(nca_ot, 1, 0, "HIST:OTHERU_HDR", "COREBN/src/hist/otheru.f:53,84")
                    otname = (oav[0] + oav[1]).ljust(8)
                    nrko = oiv[0]
                    if nrko > lim["MAXKO"]:
                        diags.append(Diagnostic("ERROR", ln_ot, "HIST:OTHERU_HDR", f"NRKO={nrko} > MAXKO={lim['MAXKO']}", "hist/modules/3", "COREBN/src/hist/otheru.f:55"))
                    mats_sp, ln_ms = st.reac(nrko, 8, "HIST:OTHERU_MATSP", "COREBN/src/hist/otheru.f:60")
                    if defined_mats:
                        for ms in mats_sp:
                            if ms.strip() and ms not in defined_mats:
                                diags.append(Diagnostic("ERROR", ln_ms, "HIST:OTHERU_MATSP", f"Vật liệu '{ms.strip()}' chưa khai báo ở IMOD=1", "hist/modules/3", "COREBN/src/hist/otheru.f:71-75"))
                    other_types[otname] = nrko

            elif imod == 4:
                _, io, _, ln_o = st.ream(0, 1, 0, "HIST:FUELU_IOPT", "COREBN/src/hist/fuelu.f:47")
                iopt = io[0]
                if iopt == 1:
                    while True:
                        av, iv, rv, ln_fe = st.ream(5, 2, 2, "HIST:FUELU_ADD", "COREBN/src/hist/fuelu.f:110")
                        ident = av[0] + av[1]
                        if ident.strip() == "":
                            break
                        ftnam = av[3] + av[4]
                        inopt1, inopt2 = iv[0], iv[1]
                        if fuel_types and ftnam not in fuel_types:
                            diags.append(Diagnostic("ERROR", ln_fe, "HIST:FUELU_ADD", f"Loại nhiên liệu '{ftnam.strip()}' chưa khai báo ở IMOD=2", "hist/modules/4", "COREBN/src/hist/fuelu.f:123-127"))
                        nrk1 = fuel_types[ftnam][1] if ftnam in fuel_types else 1
                        if inopt1 == 0 and igeom > 10:
                            st.ream(0, 0, 2 * nrk1, "HIST:FUELU_BURNUZ", "COREBN/src/hist/fuelu.f:154")
                        if inopt2 == 0:
                            st.ream(0, 0, ntnuc * nrk1, "HIST:FUELU_ZINV", "COREBN/src/hist/fuelu.f:160")
                elif iopt == 2:
                    while True:
                        av, icor, _, _ = st.ream(2, 4, 0, "HIST:FUELU_COR", "COREBN/src/hist/fuelu.f:243")
                        if (av[0] + av[1]).strip() == "":
                            break
                        if icor[0] != 0: st.ream(2, 0, 0, "HIST:FUELU_COR_ID", "COREBN/src/hist/fuelu.f:258")
                        if icor[1] != 0: st.ream(2, 0, 0, "HIST:FUELU_COR_FT", "COREBN/src/hist/fuelu.f:265")
                        if icor[2] != 0:
                            st.ream(0, 0, 2, "HIST:FUELU_COR_BU", "COREBN/src/hist/fuelu.f:278")
                            if igeom > 10:
                                st.ream(0, 0, 2, "HIST:FUELU_COR_BUZ", "COREBN/src/hist/fuelu.f:292")
                        if icor[3] != 0 and ntnuc > 0:
                            st.ream(0, 0, ntnuc, "HIST:FUELU_COR_ZINV", "COREBN/src/hist/fuelu.f:310")
                elif iopt == 3:
                    while True:
                        av, nsq, _, _ = st.ream(2, 1, 0, "HIST:FUELU_DEL", "COREBN/src/hist/fuelu.f:356")
                        if (av[0] + av[1]).strip() == "" and nsq[0] == 0:
                            break
                elif iopt == 4:
                    _, ib, _, _ = st.ream(0, 1, 0, "HIST:FUELU_IOPTB", "COREBN/src/hist/fuelu.f:50")
                    if ib[0] == 1:
                        st.ream(0, 0, 1, "HIST:FUELU1_HOUR", "COREBN/src/hist/fuelu1.f:30")
                    elif ib[0] == 2:
                        while True:
                            av, _, _, _ = st.ream(3, 0, 1, "HIST:FUELU2_FACT", "COREBN/src/hist/fuelu2.f:23")
                            if (av[0] + av[1]).strip() == "":
                                break
                elif iopt == 5:
                    while True:
                        av, _, _, _ = st.ream(3, 0, 1, "HIST:FUELU3_DECAY", "COREBN/src/hist/fuelu3.f:33")
                        if (av[0] + av[1]).strip() == "":
                            break
                else:
                    diags.append(Diagnostic("ERROR", ln_o, "HIST:FUELU_IOPT", f"IOPT={iopt} ngoài 1..5", "hist/modules/4", "COREBN/src/hist/fuelu.f:88"))

            elif imod == 5:
                st.ream(0, 2, 0, "HIST:OPERD", "COREBN/src/hist/operd.f:17")
            elif imod == 7:
                while True:
                    _, iv7, _, _ = st.ream(0, 2, 0, "HIST:OPERL", "COREBN/src/hist/operl.f:14")
                    if iv7[0] == 0:
                        break
            elif imod == 10:
                while True:
                    _, iv10, _, _ = st.ream(2, 1, 0, "HIST:FUELL", "COREBN/src/hist/fuell.f:26")
                    if iv10[0] == 0:
                        break
            elif imod == 13:
                diags.append(Diagnostic("WARN", ln_mod, "HIST:NDENL", "IMOD=13 gặp lỗi mã nguồn gốc tại ndenl.f:46 (IF(LENG.LT.MAXWRK) STOP)", "hist/modules/13", "COREBN/src/hist/ndenl.f:46"))
                while not st.eof():
                    _, ln13 = st.read_line("HIST:NDENL", "COREBN/src/hist/ndenl.f:32")
                    if ln13 is None or ln13[:8].strip() == "":
                        break
            # IMOD 6,8,9,11,12,14,15,16 consume no extra stdin cards

        if not st.eof():
            ln_rem, txt_rem = st.data[st.idx]
            diags.append(Diagnostic("WARN", ln_rem, "HIST:TRAILING", f"Còn {len(st.data)-st.idx} dòng chưa đọc sau khi kết thúc HIST ('{txt_rem[:35]}')", "hist/loop_card", "COREBN/src/hist/main000.f:57"))
    except StopIteration:
        pass

    return diags, {"program": "HIST", "modules": modules_run, "igeom": igeom, "nmat": nmat, "ntnuc": ntnuc, "nhvnuc": nhvnuc}


def validate_corebn_lines(
    raw_lines: List[str],
    grammar_path: str,
    profile: str = "crbn100m",
    start_ln: int = 1,
    nmat_hint: Optional[int] = None,
    igeom_hint: Optional[int] = None,
    nregkb_hint: Optional[int] = None,
) -> Tuple[List[Diagnostic], Dict[str, Any]]:
    g = CorebnGrammar(grammar_path, profile=profile)
    lim = g.limits
    diags: List[Diagnostic] = []
    st = CorebnStream(start_ln, raw_lines, g, diags)

    meta: Dict[str, Any] = {"program": "COREBN"}
    try:
        st.read_line("COREBN:TITLE", "COREBN/src/crbn/crbnin.f:27")
        st.read_line("COREBN:TITLE", "COREBN/src/crbn/crbnin.f:28")
        _, iv, rv, ln_ctrl = st.ream(0, 14, 2, "COREBN:CONTROL", "COREBN/src/crbn/crbnin.f:31")
        nob, noc, nofcor, noccor, nsbstp_in, idate1, idate2 = iv[0:7]
        irccn = [0] + iv[7:13]  # 1-based IRCCN(1..6)
        ixki = iv[13]
        avftmp, avmtmp = rv[0], rv[1]

        nsbstp = nsbstp_in + 1 if irccn[4] != 0 else nsbstp_in
        irccn6_abs = abs(irccn[6])

        # Allowed flag checks from YAML
        flag_vals = {
            "IRCCN1": irccn[1], "IRCCN2": irccn[2], "IRCCN3": irccn[3],
            "IRCCN4": irccn[4], "IRCCN5": irccn[5], "IRCCN6": irccn[6], "IXKI": ixki,
        }
        for fname, fval in flag_vals.items():
            allowed = g.crbn_ctrl_fields[fname].get("allowed")
            if allowed is not None and fval not in allowed:
                diags.append(Diagnostic("ERROR", ln_ctrl, "COREBN:CONTROL", f"{fname}={fval} ngoài tập cho phép {allowed}", f"corebn/CRBN_CONTROL/{fname}", "COREBN/src/crbn/crbnin.f:31-58"))

        if nsbstp > lim["NSBSMX"]:
            diags.append(Diagnostic("ERROR", ln_ctrl, "COREBN:CONTROL", f"NSBSTP hiệu dụng={nsbstp} > NSBSMX={lim['NSBSMX']}", "corebn/CRBN_CONTROL", "COREBN/src/crbn/crbnin.f:59-61"))
        if nofcor > lim["NOFCMX"]:
            diags.append(Diagnostic("ERROR", ln_ctrl, "COREBN:CONTROL", f"NOFCOR={nofcor} > NOFCMX={lim['NOFCMX']}", "corebn/CRBN_CONTROL", "COREBN/src/crbn/crbnin.f:63-65"))
        if noccor > lim["NOCCMX"]:
            diags.append(Diagnostic("ERROR", ln_ctrl, "COREBN:CONTROL", f"NOCCOR={noccor} > NOCCMX={lim['NOCCMX']}", "corebn/CRBN_CONTROL", "COREBN/src/crbn/crbnin.f:67-69"))
        if avftmp <= 0.0 or avmtmp <= 0.0:
            diags.append(Diagnostic("WARN", ln_ctrl, "COREBN:CONTROL", f"Nhiệt độ trung bình AVFTMP={avftmp}, AVMTMP={avmtmp} <= 0 K", "corebn/CRBN_CONTROL", "COREBN/src/crbn/crbnin.f:54-55"))

        meta.update({"nob": nob, "noc": noc, "nofcor": nofcor, "noccor": noccor, "nsbstp_eff": nsbstp})

        if irccn[3] == 3:
            st.ream(0, 0, nsbstp, "COREBN:FACXE", "COREBN/src/crbn/crbni2.f:39")
        if irccn6_abs == 3:
            if nmat_hint is not None:
                st.ream(0, nmat_hint, 0, "COREBN:MDXYZ", "COREBN/src/crbn/crbni2.f:47")
            else:
                # Consume the single REAM card dynamically (up to '/' or end of line)
                ln_m, raw_m = st.read_line("COREBN:MDXYZ", "COREBN/src/crbn/crbni2.f:47")
                if raw_m is None:
                    raise StopIteration("EOF")
                toks = raw_m[:72].split("/")[0].split("&")[0].replace(",", " ").split()
                if not toks or not all(re.match(r"^[+-]?\d+$", t) for t in toks):
                    diags.append(Diagnostic("ERROR", ln_m, "COREBN:MDXYZ", "Thẻ MDXYZ (IRCCN6=3) không phải mảng số nguyên hợp lệ", "corebn/CRBN_MDXYZ", "COREBN/src/crbn/crbni2.f:47"))
        if irccn[5] == 1:
            st.ream(0, 0, 11, "COREBN:TEMPF", "COREBN/src/crbn/crbni2.f:52")
            st.ream(0, 0, 11, "COREBN:TEMPM", "COREBN/src/crbn/crbni2.f:53")

        _, _, per, ln_per = st.ream(0, 0, nsbstp, "COREBN:PERIOD", "COREBN/src/crbn/crbni2.f:57")
        _, _, pwr, ln_pwr = st.ream(0, 0, nsbstp, "COREBN:POWER", "COREBN/src/crbn/crbni2.f:59")
        if any(x < 0.0 for x in per):
            diags.append(Diagnostic("ERROR", ln_per, "COREBN:PERIOD", "Thời gian bước cháy PERIOD (giờ) có giá trị âm", "corebn/CRBN_PERIOD", "COREBN/src/crbn/crbni2.f:57"))
        if any(x < 0.0 for x in pwr):
            diags.append(Diagnostic("ERROR", ln_pwr, "COREBN:POWER", "Công suất bước cháy AVRPOW (MWt) có giá trị âm", "corebn/CRBN_POWER", "COREBN/src/crbn/crbni2.f:59"))

        # Fuel loading loop (NOFCOR)
        for nf in range(1, nofcor + 1):
            _, fiv, _, ln_f = st.ream(2, 8, 0, "COREBN:FUEL_LOAD", "COREBN/src/crbn/crbni2.f:64")
            lx1, lx2, ly1, ly2, lz1, itemp, corf, ifsame = fiv
            boxes = [(lx1, lx2, ly1, ly2)]
            while boxes[-1][0] < 0 and len(boxes) < lim["MXYZF"]:
                _, biv, _, _ = st.ream(0, 4, 0, "COREBN:FUEL_LOAD_CONT", "COREBN/src/crbn/crbni2.f:88")
                boxes.append(tuple(biv))
            for bx1, bx2, by1, by2 in boxes:
                if abs(bx1) <= 0 or bx2 <= 0 or abs(bx1) > bx2 or by1 <= 0 or by2 <= 0 or by1 > by2:
                    diags.append(Diagnostic("ERROR", ln_f, "COREBN:FUEL_LOAD", f"Bó #{nf}: tọa độ hộp không hợp lệ ({bx1},{bx2},{by1},{by2})", "corebn/CRBN_FUEL_LOADING", "COREBN/src/crbn/crbni2.f:98-109"))
            if ifsame == 0:
                if itemp == 0:
                    if nregkb_hint is None:
                        diags.append(Diagnostic("WARN", ln_f, "COREBN:FUEL_TEMP", "ITEMP=0 yêu cầu cung cấp --nregkb để kiểm tra chính xác số phần tử ZFTEMP/ZMTEMP", "corebn/CRBN_FUEL_LOADING", "COREBN/src/crbn/crbni2.f:120-121"))
                        raise StopIteration("NEED_NREGKB")
                    st.ream(0, 0, nsbstp * nregkb_hint, "COREBN:ZFTEMP", "COREBN/src/crbn/crbni2.f:120")
                    st.ream(0, 0, nsbstp * nregkb_hint, "COREBN:ZMTEMP", "COREBN/src/crbn/crbni2.f:121")
                elif itemp > 100:
                    if nregkb_hint is None:
                        diags.append(Diagnostic("WARN", ln_f, "COREBN:FUEL_TEMP", "ITEMP>100 yêu cầu cung cấp --nregkb", "corebn/CRBN_FUEL_LOADING", "COREBN/src/crbn/crbni2.f:134-138"))
                        raise StopIteration("NEED_NREGKB")
                    st.ream(0, 0, nregkb_hint, "COREBN:ZFTEMP1", "COREBN/src/crbn/crbni2.f:134")
                    st.ream(0, 0, nregkb_hint, "COREBN:ZMTEMP1", "COREBN/src/crbn/crbni2.f:138")

        # Control rod loading loop (NOCCOR)
        for nc in range(1, noccor + 1):
            _, civ, _, ln_c = st.ream(5, 4, nsbstp, "COREBN:CR_LOAD", "COREBN/src/crbn/crbni2.f:177")
            boxes = [tuple(civ)]
            while boxes[-1][0] < 0 and len(boxes) < lim["MXYZC"]:
                _, biv, _, _ = st.ream(0, 4, 0, "COREBN:CR_LOAD_CONT", "COREBN/src/crbn/crbni2.f:189")
                boxes.append(tuple(biv))
            if igeom_hint is not None and igeom_hint > 10:
                st.ream(0, nsbstp, 0, "COREBN:CR_LCZ", "COREBN/src/crbn/crbni2.f:200")

        # Non-fuel overlay (Block 7)
        maxov = 0
        while True:
            ln_ov, lov = st.read_line("COREBN:OVERLAY", "COREBN/src/crbn/crbni2.f:225")
            if lov is None:
                raise StopIteration("EOF")
            if lov[:8].strip() == "":
                break
            maxov += 1
            if maxov > lim["MAXNO"]:
                diags.append(Diagnostic("ERROR", ln_ov, "COREBN:OVERLAY", f"Số khối phi nhiên liệu vượt MAXNO={lim['MAXNO']}", "corebn/CRBN_NONFUEL_OVERLAY", "COREBN/src/crbn/crbni2.f:229-231"))
            if maxov == 1:
                continue  # Background material (no coordinate lines)
            nbox = 0
            while True:
                _, biv, _, ln_b = st.ream(0, 5, 0, "COREBN:OVERLAY_BOX", "COREBN/src/crbn/crbni2.f:240")
                if biv[0] == 0:
                    break
                nbox += 1
                if nbox > lim["MAXII"]:
                    diags.append(Diagnostic("ERROR", ln_b, "COREBN:OVERLAY_BOX", f"Số hộp overlay vượt MAXII={lim['MAXII']}", "corebn/CRBN_NONFUEL_OVERLAY", "COREBN/src/crbn/crbni2.f:243-245"))
                if biv[0] <= 0 or biv[1] <= 0 or biv[0] > biv[1] or biv[2] <= 0 or biv[3] <= 0 or biv[2] > biv[3]:
                    diags.append(Diagnostic("ERROR", ln_b, "COREBN:OVERLAY_BOX", f"Tọa độ hộp overlay không hợp lệ: {biv}", "corebn/CRBN_NONFUEL_OVERLAY", "COREBN/src/crbn/crbni2.f:251-260"))

        # CITATION skeleton (001, 003, optional extras, 999)
        found_001 = False
        found_003 = False
        found_999 = False
        while not st.eof():
            ln_c, cl = st.read_line("COREBN:CITATION", "COREBN/src/crbn/crbni2.f:269")
            if cl is None:
                break
            s3 = cl[:3].strip()
            if s3 == "001":
                found_001 = True
                for _ in range(4):
                    st.read_line("COREBN:CIT_001", "COREBN/src/crbn/crbn2.f:43-55")
            elif s3 == "003":
                found_003 = True
                st.read_line("COREBN:CIT_003_NUAC", "COREBN/src/crbn/crbn2.f:60")
                st.read_line("COREBN:CIT_003_EPI", "COREBN/src/crbn/crbn2.f:63")
                _, lxmis = st.read_line("COREBN:CIT_003_XMIS", "COREBN/src/crbn/crbn2.f:65")
            elif s3 == "999":
                found_999 = True
                break
        if not found_001 or not found_003 or not found_999:
            diags.append(Diagnostic(
                "ERROR", st.current_line_no(), "COREBN:CITATION",
                f"Khung CITATION thiếu thẻ bắt buộc (001={found_001}, 003={found_003}, 999={found_999})",
                "corebn/CRBN_CITATION_SKELETON", "COREBN/src/crbn/crbn2.f:41-109"
            ))
        meta["overlays"] = maxov
    except StopIteration:
        pass

    return diags, meta


def validate_file(
    filepath: str,
    grammar_path: str,
    mode: str = "auto",
    profile: str = "crbn100m",
    nmat_hint: Optional[int] = None,
    igeom_hint: Optional[int] = None,
    nregkb_hint: Optional[int] = None,
) -> Tuple[List[Diagnostic], Dict[str, Any]]:
    start_ln, raw_lines = extract_input_lines(filepath)
    prog = detect_program(raw_lines) if mode == "auto" else mode
    if prog == "hist":
        return validate_hist_lines(raw_lines, grammar_path, profile=profile, start_ln=start_ln)
    return validate_corebn_lines(
        raw_lines, grammar_path, profile=profile, start_ln=start_ln,
        nmat_hint=nmat_hint, igeom_hint=igeom_hint, nregkb_hint=nregkb_hint,
    )


def main():
    ap = argparse.ArgumentParser(description="Validate SRAC2006 COREBN or HIST input file(s) using 07_corebn_hist_grammar.yaml.")
    ap.add_argument("input_files", nargs="+", help="Path(s) to HIST/COREBN input or .sh script")
    ap.add_argument("--mode", choices=["auto", "hist", "corebn"], default="auto", help="Target program (default: auto)")
    ap.add_argument("--grammar", default=os.path.join(WORK_DIR, "07_corebn_hist_grammar.yaml"))
    ap.add_argument("--profile", choices=["crbn100m"], default="crbn100m")
    ap.add_argument("--nmat", type=int, default=None, help="Optional NMAT hint for COREBN when IRCCN6=3")
    ap.add_argument("--igeom", type=int, default=None, help="Optional IGEOM hint for COREBN")
    ap.add_argument("--nregkb", type=int, default=None, help="Optional NREGKB hint for COREBN when ITEMP=0 or >100")
    args = ap.parse_args()

    any_err = False
    for fp in args.input_files:
        diags, meta = validate_file(fp, args.grammar, mode=args.mode, profile=args.profile,
                                    nmat_hint=args.nmat, igeom_hint=args.igeom, nregkb_hint=args.nregkb)
        errs = [d for d in diags if d.severity == "ERROR"]
        warns = [d for d in diags if d.severity == "WARN"]
        if errs:
            any_err = True
        print(f"=== {meta.get('program', '?')} Validator ({args.profile}) ===")
        print(f"File   : {fp}")
        print(f"Meta   : {meta}")
        print(f"Result : {len(errs)} ERROR(s), {len(warns)} WARNING(s)")
        for d in diags:
            print("  " + d.format())
    sys.exit(1 if any_err else 0)


if __name__ == "__main__":
    main()
